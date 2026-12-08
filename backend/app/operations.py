import json
from collections import defaultdict
from statistics import mean

from .analytics import Scope, aggregate, daily_points, trend
from .contracts import Alert, ServiceItem, Severity, Status
from .dataset import DAY, Dataset, Record
from .settings import Settings

HEALTH_ORDER = {"healthy": 0, "insufficient_data": 1, "warning": 2, "critical": 3}
INVESTIGATIONS = {
    "error_rate": "Review error responses and recent changes for this service and region.",
    "p95": "Inspect slow requests and compare endpoint latency over the selected dates.",
    "cost": "Review usage and cost drivers across the two windows.",
    "requests": "Check whether the traffic change matches expected demand.",
}


def assess(
    dataset: Dataset, scope: Scope, records: list[Record], settings: Settings
) -> tuple[list[ServiceItem], list[Alert]]:
    grouped = defaultdict(list)
    for record in records:
        grouped[(record.service, record.region)].append(record)
    services = []
    alerts = []
    for service, region in scope.identities(dataset):
        item_scope = Scope(scope.start, scope.end, service, region)
        rows = grouped[(service, region)]
        item, flags = assess_service(item_scope, service, region, rows, settings)
        services.append(item)
        alerts.extend(flags)
    priority = {"critical": 0, "warning": 1, "informational": 2}
    alerts.sort(key=lambda alert: (priority[alert.severity], -alert.date.toordinal(), alert.alert_id))
    return services, alerts


def assess_service(
    scope: Scope, service: str, region: str, rows: list[Record], settings: Settings
) -> tuple[ServiceItem, list[Alert]]:
    metrics = aggregate(rows, scope.days)
    latency = [row for row in rows if row.p95_ms is not None]
    latest = latency[-1] if latency else None
    flags: list[Alert] = []

    def add(
        category: str,
        title: str,
        severity: Severity,
        value: float,
        threshold: float,
        unit: str,
        metric: str,
        day=scope.end,
        description: str = "",
    ) -> None:
        flags.append(
            Alert(
                alert_id=json.dumps([str(day), service, region, category], separators=(",", ":")),
                service=service,
                region=region,
                severity=severity,
                category=category,
                title=title,
                observed_value=value,
                threshold=threshold,
                unit=unit,
                date=day,
                description=description,
                recommendation=INVESTIGATIONS[metric],
            )
        )

    if metrics.error_rate_percent is not None and metrics.error_rate_percent > settings.error_warning:
        critical = metrics.error_rate_percent > settings.error_critical
        add(
            "high_error_rate",
            "Error rate above threshold",
            "critical" if critical else "warning",
            metrics.error_rate_percent,
            settings.error_critical if critical else settings.error_warning,
            "%",
            "error_rate",
            description="Weighted error rate across the selected period.",
        )
    if latest and latest.p95_ms > settings.latency_warning:
        critical = latest.p95_ms > settings.latency_critical
        add(
            "high_latency",
            "Latest p95 above threshold",
            "critical" if critical else "warning",
            latest.p95_ms,
            settings.latency_critical if critical else settings.latency_warning,
            "ms",
            "p95",
            latest.date,
            "Latest available daily p95 in the selected period.",
        )

    trend_start = scope.end - min(9, scope.days - 1) * DAY
    trend_scope = Scope(trend_start, scope.end, service, region)
    recent_rows = [row for row in rows if row.date >= trend_start]
    for metric, label in (
        ("error_rate", "Error rate"),
        ("p95", "Latency"),
        ("cost", "Cost"),
        ("requests", "Traffic"),
    ):
        change = trend(daily_points(recent_rows, trend_scope, metric, 1), scope.end)
        if change is not None and change >= settings.trend_warning:
            add(
                f"{metric}_increase",
                f"{label} increasing",
                "informational" if metric == "requests" else "warning",
                change,
                settings.trend_warning,
                "%",
                metric,
                description="Mean of observed daily values in the recent 3-day window versus the preceding 7 days (heuristic).",
            )

    reasons = [flag.title for flag in flags if flag.severity != "informational"]
    missing = (
        metrics.error_rate_percent is None
        or not latest
        or not rows
        or rows[-1].date != scope.end
        or rows[-1].p95_ms is None
        or not rows[-1].requests
        or rows[-1].errors is None
    )
    status: Status = "healthy"
    if missing:
        status = "insufficient_data"
        reasons.append("End-of-period error-rate or latency coverage is incomplete.")
    if any(flag.severity == "critical" for flag in flags):
        status = "critical"
    elif any(flag.severity == "warning" for flag in flags):
        status = "warning"

    service_item = ServiceItem(
        **metrics.model_dump(),
        service=service,
        region=region,
        regions=[region],
        observation_count=len(rows),
        latest_p95_ms=latest.p95_ms if latest else None,
        latest_p95_date=latest.date if latest else None,
        mean_daily_p95_ms=float(mean(row.p95_ms for row in latency)) if latency else None,
        max_daily_p95_ms=max((row.p95_ms for row in latency), default=None),
        missing_latency_observations=len(rows) - len(latency),
        status=status,
        reasons=reasons,
    )
    return service_item, flags
