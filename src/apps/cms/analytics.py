from collections import Counter, defaultdict
from datetime import timedelta
from urllib.parse import urlparse

from django.db.models import Avg, Count, Q, Sum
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
    "application_submitted",
    "review_submitted",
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


def _change(current, previous):
    if not previous:
        return 0.0 if not current else None
    return round(((current - previous) / previous) * 100, 1)


def _session_key(row):
    if row["session_id"]:
        return f"session:{row['session_id']}"
    if row["visitor_id"]:
        return f"visitor:{row['visitor_id']}"
    return f"event:{row['id']}"


def _source_name(row):
    if row["utm_source"]:
        return row["utm_source"]
    if row["source"]:
        return row["source"]
    if row["referrer"]:
        hostname = urlparse(row["referrer"]).hostname
        if hostname:
            return hostname.removeprefix("www.")
    return "Direct"


def _first_page_views(events):
    rows = events.filter(event_name="page_view").values(
        "id",
        "session_id",
        "visitor_id",
        "path",
        "landing_page",
        "source",
        "referrer",
        "utm_source",
        "utm_medium",
        "utm_campaign",
        "device_type",
        "occurred_at",
    ).order_by("occurred_at", "id")
    first = {}
    for row in rows:
        first.setdefault(_session_key(row), row)
    return list(first.values())


def _period_metrics(queryset, start, end):
    events = queryset.filter(occurred_at__gte=start, occurred_at__lte=end)
    page_events = events.filter(event_name="page_view")
    page_views = page_events.count()
    visitors = page_events.exclude(visitor_id="").values("visitor_id").distinct().count()
    sessions = page_events.exclude(session_id="").values("session_id").distinct().count()
    conversions = events.filter(event_name__in=CONVERSION_EVENTS).count()
    converted_visitors = (
        events.filter(event_name__in=CONVERSION_EVENTS)
        .exclude(visitor_id="")
        .values("visitor_id")
        .distinct()
        .count()
    )
    session_rows = list(
        events.exclude(session_id="")
        .values("session_id")
        .annotate(
            page_views=Count("id", filter=Q(event_name="page_view")),
            engagement_events=Count("id", filter=Q(event_name__in=ENGAGEMENT_EVENTS)),
            duration_ms=Sum("duration_ms"),
        )
        .filter(page_views__gt=0)
    )
    engaged_sessions = sum(
        row["page_views"] > 1 or row["engagement_events"] > 0
        for row in session_rows
    )
    bounces = len(session_rows) - engaged_sessions
    durations = [row["duration_ms"] for row in session_rows if row["duration_ms"]]
    average_session_seconds = (
        round(sum(durations) / len(durations) / 1000, 1) if durations else 0.0
    )
    visitor_ids = list(
        page_events.exclude(visitor_id="")
        .values_list("visitor_id", flat=True)
        .distinct()
    )
    returning_visitors = (
        queryset.filter(
            event_name="page_view",
            occurred_at__lt=start,
            visitor_id__in=visitor_ids,
        )
        .values("visitor_id")
        .distinct()
        .count()
        if visitor_ids
        else 0
    )
    return events, {
        "visitors": visitors,
        "new_visitors": max(visitors - returning_visitors, 0),
        "returning_visitors": returning_visitors,
        "sessions": sessions,
        "page_views": page_views,
        "pages_per_session": round(page_views / sessions, 2) if sessions else 0.0,
        "conversions": conversions,
        "converted_visitors": converted_visitors,
        "conversion_rate": _percent(converted_visitors, visitors),
        "bounce_rate": _percent(bounces, len(session_rows)),
        "engagement_rate": _percent(engaged_sessions, len(session_rows)),
        "average_session_seconds": average_session_seconds,
    }


def _acquisition_breakdowns(events):
    first_views = _first_page_views(events)
    sources = defaultdict(lambda: {"sessions": 0, "visitors": set()})
    devices = defaultdict(lambda: {"sessions": 0, "visitors": set()})
    campaigns = defaultdict(
        lambda: {"sessions": 0, "visitors": set(), "source": Counter()}
    )
    landing_pages = defaultdict(lambda: {"sessions": 0, "visitors": set()})
    for row in first_views:
        source = _source_name(row)
        visitor = row["visitor_id"]
        sources[source]["sessions"] += 1
        if visitor:
            sources[source]["visitors"].add(visitor)
        device = row["device_type"] or "Unknown"
        devices[device]["sessions"] += 1
        if visitor:
            devices[device]["visitors"].add(visitor)
        campaign = row["utm_campaign"]
        if campaign:
            campaigns[campaign]["sessions"] += 1
            campaigns[campaign]["source"][source] += 1
            if visitor:
                campaigns[campaign]["visitors"].add(visitor)
        landing_page = row["landing_page"] or row["path"] or "/"
        landing_pages[landing_page]["sessions"] += 1
        if visitor:
            landing_pages[landing_page]["visitors"].add(visitor)

    def ranked(values, label):
        return sorted(
            (
                {
                    label: key,
                    "sessions": value["sessions"],
                    "visitors": len(value["visitors"]),
                }
                for key, value in values.items()
            ),
            key=lambda item: (-item["sessions"], str(item[label]).casefold()),
        )[:10]

    campaign_rows = sorted(
        (
            {
                "campaign": name,
                "source": value["source"].most_common(1)[0][0],
                "sessions": value["sessions"],
                "visitors": len(value["visitors"]),
            }
            for name, value in campaigns.items()
        ),
        key=lambda item: (-item["sessions"], item["campaign"].casefold()),
    )[:10]
    return {
        "sources": [
            {"source": row["source"], "visits": row["sessions"], "visitors": row["visitors"]}
            for row in ranked(sources, "source")
        ],
        "devices": ranked(devices, "device"),
        "campaigns": campaign_rows,
        "landing_pages": ranked(landing_pages, "path"),
    }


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
    events, totals = _period_metrics(queryset, start, end)
    _previous_events, previous_totals = _period_metrics(
        queryset, previous_start, start - timedelta(microseconds=1)
    )
    comparison_keys = (
        "visitors",
        "sessions",
        "page_views",
        "converted_visitors",
        "conversion_rate",
        "engagement_rate",
        "average_session_seconds",
    )
    comparison = {
        key: {
            "current": totals[key],
            "previous": previous_totals[key],
            "change_percent": _change(totals[key], previous_totals[key]),
        }
        for key in comparison_keys
    }

    daily_rows = {
        row["day"]: row
        for row in events.annotate(day=TruncDate("occurred_at"))
        .values("day")
        .annotate(
            page_views=Count("id", filter=Q(event_name="page_view")),
            sessions=Count("session_id", distinct=True, filter=~Q(session_id="")),
            visitors=Count("visitor_id", distinct=True, filter=~Q(visitor_id="")),
            conversions=Count("id", filter=Q(event_name__in=CONVERSION_EVENTS)),
            converted_visitors=Count(
                "visitor_id",
                distinct=True,
                filter=Q(event_name__in=CONVERSION_EVENTS) & ~Q(visitor_id=""),
            ),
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
                "sessions": row.get("sessions", 0),
                "visitors": row.get("visitors", 0),
                "conversions": row.get("conversions", 0),
                "conversion_rate": _percent(
                    row.get("converted_visitors", 0), row.get("visitors", 0)
                ),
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
    acquisition = _acquisition_breakdowns(events)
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
    event_breakdown = list(
        events.values("event_name")
        .annotate(count=Count("id"))
        .order_by("-count", "event_name")[:12]
    )
    journey = [
        {"stage": "Visitors", "count": totals["visitors"]},
        {
            "stage": "Engaged visitors",
            "count": events.filter(event_name__in=ENGAGEMENT_EVENTS)
            .exclude(visitor_id="")
            .values("visitor_id")
            .distinct()
            .count(),
        },
        {"stage": "Converted visitors", "count": totals["converted_visitors"]},
    ]
    conversion_value_rows = list(
        events.filter(event_name__in=CONVERSION_EVENTS, value__isnull=False)
        .values("currency")
        .annotate(value=Sum("value"), conversions=Count("id"))
        .order_by("currency")
    )

    return {
        "period": {"days": days, "start": start.isoformat(), "end": end.isoformat()},
        "totals": totals,
        "previous_totals": previous_totals,
        "comparison": comparison,
        "trend": trend,
        "top_pages": top_pages,
        **acquisition,
        "funnel": list(funnel_rows),
        "journey": journey,
        "events": event_breakdown,
        "conversion_value": conversion_value_rows,
        "recent_conversions": recent,
        "modules": modules,
        "module_totals": {
            "records": sum(item["total"] for item in modules),
            "created": sum(item["created"] for item in modules),
            "active_modules": len(modules),
        },
    }
