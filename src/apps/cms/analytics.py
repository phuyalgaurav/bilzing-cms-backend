from datetime import timedelta

from django.db.models import Case, CharField, Count, F, Q, Value, When
from django.db.models.functions import TruncDate
from django.utils import timezone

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


def _percent(numerator, denominator):
    return round((numerator / denominator) * 100, 1) if denominator else 0.0


def analytics_summary(queryset, days=30):
    end = timezone.now()
    start = end - timedelta(days=days)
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
    }
