from datetime import timedelta

from django.db.models import Avg, Case, CharField, Count, F, Q, Sum, Value, When
from django.db.models.functions import TruncDate
from django.utils import timezone

from apps.tenants.modules import MODULE_CATALOG

from .models import MediaBlock, Navigation, Page, Post, TenantMember
from .resource_models import RESOURCE_MODELS

CONVERSION_EVENTS = (
    "contact_submitted",
    "lead_created",
    "newsletter_subscribed",
    "order_requested",
    "booking_requested",
    "quote_requested",
    "phone_clicked",
    "directions_clicked",
)
ENGAGEMENT_EVENTS = (*CONVERSION_EVENTS, "engagement", "scroll_depth")

DEDICATED_MODULE_MODELS = {
    "website_pages": (Page, Navigation),
    "media_library": (MediaBlock,),
    "user_management": (TenantMember,),
    "blog": (Post,),
}

MODULE_VALUE_METRICS = {
    "orders": ("amount", "Order value"),
    "payments": ("amount", "Payment value"),
    "quotation": ("amount", "Quoted value"),
    "invoice": ("amount", "Invoice value"),
    "crm": ("estimated_value", "Pipeline value"),
    "reviews": ("rating", "Average rating"),
    "product_catalog": ("price", "Catalog value"),
    "service_catalog": ("price", "Catalog value"),
    "membership": ("price", "Plan value"),
    "subscription": ("price", "Plan value"),
    "menu_management": ("price", "Menu value"),
    "property_listings": ("price", "Listing value"),
}


def _percent(numerator, denominator):
    return round((numerator / denominator) * 100, 1) if denominator else 0.0


def _module_models(module_key):
    models = list(DEDICATED_MODULE_MODELS.get(module_key, ()))
    models.extend(
        model
        for (resource_module, _resource), model in RESOURCE_MODELS.items()
        if resource_module == module_key
    )
    # Blog has dedicated posts plus optional author/category resources.
    return tuple(dict.fromkeys(models))


def _model_label(model):
    return str(model._meta.verbose_name_plural).replace("ss", "s").title()


def _safe_number(value):
    return float(value) if value is not None else 0


def module_analytics(enabled_modules, start, end, previous_start):
    """Summarize every enabled CMS module from its authoritative records."""
    modules = []
    daily_totals = {}
    for module_key in enabled_modules:
        models = _module_models(module_key)
        if module_key == "analytics" or not models:
            continue

        total = created = previous = published = 0
        resources = []
        statuses = {}
        value_metric = MODULE_VALUE_METRICS.get(module_key)
        value_total = 0.0
        value_count = 0

        for model in models:
            queryset = model.objects.all()
            fields = {field.name for field in model._meta.fields}
            model_total = queryset.count()
            model_created = queryset.filter(created_at__gte=start, created_at__lte=end).count()
            model_previous = queryset.filter(created_at__gte=previous_start, created_at__lt=start).count()
            total += model_total
            created += model_created
            previous += model_previous
            if "status" in fields:
                published += queryset.filter(status="published").count()

            status_field = (
                "operational_status" if "operational_status" in fields
                else "status" if "status" in fields
                else "is_active" if "is_active" in fields
                else None
            )
            if status_field:
                for row in queryset.values(status_field).annotate(count=Count("id")):
                    key = str(row[status_field] if row[status_field] not in (None, "") else "unspecified")
                    statuses[key] = statuses.get(key, 0) + row["count"]

            if value_metric and value_metric[0] in fields:
                aggregate = queryset.aggregate(total=Sum(value_metric[0]), average=Avg(value_metric[0]))
                if module_key == "reviews":
                    value_total += _safe_number(aggregate["average"]) * model_total
                    value_count += model_total
                else:
                    value_total += _safe_number(aggregate["total"])

            resources.append({
                "name": _model_label(model),
                "total": model_total,
                "created": model_created,
            })
            for row in (
                queryset.filter(created_at__gte=start, created_at__lte=end)
                .annotate(day=TruncDate("created_at"))
                .values("day")
                .annotate(count=Count("id"))
            ):
                if row["day"]:
                    daily_totals[row["day"]] = daily_totals.get(row["day"], 0) + row["count"]

        change_percent = round(((created - previous) / previous) * 100, 1) if previous else None
        metric_value = value_total / value_count if module_key == "reviews" and value_count else value_total
        modules.append({
            "key": module_key,
            "label": MODULE_CATALOG[module_key][0],
            "description": MODULE_CATALOG[module_key][1],
            "total": total,
            "created": created,
            "previous_created": previous,
            "change_percent": change_percent,
            "published": published,
            "statuses": [
                {"status": key, "count": count}
                for key, count in sorted(statuses.items(), key=lambda item: (-item[1], item[0]))
            ],
            "resources": sorted(resources, key=lambda item: (-item["total"], item["name"])),
            "value_metric": (
                {"label": value_metric[1], "value": round(metric_value, 2)}
                if value_metric else None
            ),
        })
    return modules, daily_totals


def analytics_summary(queryset, days=30, enabled_modules=()):
    end = timezone.now()
    start = end - timedelta(days=days)
    previous_start = start - timedelta(days=days)
    events = queryset.filter(occurred_at__gte=start, occurred_at__lte=end)
    page_views = events.filter(event_name="page_view").count()
    visitors = events.exclude(visitor_id="").values("visitor_id").distinct().count()
    sessions = events.exclude(session_id="").values("session_id").distinct().count()
    conversions = events.filter(event_name__in=CONVERSION_EVENTS).count()

    session_rows = list(
        events.exclude(session_id="")
        .values("session_id")
        .annotate(
            page_views=Count("id", filter=Q(event_name="page_view")),
            engaged=Count("id", filter=Q(event_name__in=ENGAGEMENT_EVENTS)),
        )
    )
    bounces = sum(
        row["page_views"] == 1 and row["engaged"] == 0 for row in session_rows
    )

    daily_rows = {
        row["day"]: row
        for row in events.annotate(day=TruncDate("occurred_at"))
        .values("day")
        .annotate(
            page_views=Count("id", filter=Q(event_name="page_view")),
            visitors=Count("visitor_id", distinct=True, filter=~Q(visitor_id="")),
            conversions=Count("id", filter=Q(event_name__in=CONVERSION_EVENTS)),
        )
        .order_by("day")
    }
    modules, module_daily_totals = module_analytics(
        enabled_modules, start, end, previous_start
    )
    trend = []
    for offset in range(days):
        day = (start + timedelta(days=offset + 1)).date()
        row = daily_rows.get(day, {})
        trend.append(
            {
                "date": day.isoformat(),
                "page_views": row.get("page_views", 0),
                "visitors": row.get("visitors", 0),
                "conversions": row.get("conversions", 0),
                "module_activity": module_daily_totals.get(day, 0),
            }
        )

    top_pages = list(
        events.filter(event_name="page_view")
        .exclude(path="")
        .values("path", "page_title")
        .annotate(
            views=Count("id"),
            visitors=Count("visitor_id", distinct=True, filter=~Q(visitor_id="")),
        )
        .order_by("-views")[:10]
    )
    sources = list(
        events.filter(event_name="page_view")
        .annotate(
            source_name=Case(
                When(~Q(utm_source=""), then=F("utm_source")),
                When(~Q(source=""), then=F("source")),
                default=Value("Direct"),
                output_field=CharField(),
            )
        )
        .values("source_name")
        .annotate(
            visits=Count("session_id", distinct=True, filter=~Q(session_id="")),
            visitors=Count("visitor_id", distinct=True, filter=~Q(visitor_id="")),
        )
        .order_by("-visits")[:10]
    )
    for row in sources:
        row["source"] = row.pop("source_name")
    funnel_rows = (
        events.filter(event_name__in=CONVERSION_EVENTS)
        .values("event_name")
        .annotate(count=Count("id"))
        .order_by("-count")
    )
    recent = list(
        events.filter(event_name__in=CONVERSION_EVENTS)
        .values("event_name", "occurred_at", "path", "source", "utm_source", "metadata")
        .order_by("-occurred_at")[:12]
    )

    return {
        "period": {"days": days, "start": start.isoformat(), "end": end.isoformat()},
        "totals": {
            "visitors": visitors,
            "sessions": sessions,
            "page_views": page_views,
            "conversions": conversions,
            "conversion_rate": _percent(conversions, visitors),
            "bounce_rate": _percent(bounces, len(session_rows)),
        },
        "trend": trend,
        "top_pages": top_pages,
        "sources": sources,
        "funnel": list(funnel_rows),
        "recent_conversions": recent,
        "modules": modules,
        "module_totals": {
            "records": sum(item["total"] for item in modules),
            "created": sum(item["created"] for item in modules),
            "active_modules": len(modules),
        },
    }
