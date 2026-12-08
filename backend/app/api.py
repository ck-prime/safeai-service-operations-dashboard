import json
from typing import Annotated

from fastapi import APIRouter, Query, Request

from .analytics import (
    UNITS,
    InvalidFilter,
    Scope,
    aggregate,
    compare,
    daily_points,
    paginate,
    quality_summary,
    sort_rows,
)
from .contracts import (
    AlertFilters,
    Alerts,
    ErrorResponse,
    Filters,
    Health,
    Overview,
    Quality,
    QualityFilters,
    QualityItem,
    Selection,
    Series,
    SeriesFilters,
    ServiceFilters,
    Services,
    Timeseries,
    Usage,
    UsageFilters,
    UsageItem,
    serialize_count,
)
from .dataset import IDENTIFIERS, METRICS, Record
from .operations import HEALTH_ORDER, assess

router = APIRouter(
    prefix="/api/v1",
    responses={
        400: {"model": ErrorResponse},
        414: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
    },
)
EVIDENCE_LIMIT = 20


def selection(request: Request, filters: Filters):
    dataset = request.app.state.dataset
    scope = Scope.resolve(dataset, filters)
    return dataset, scope, scope.records(dataset)


@router.get("/health", summary="Check dataset readiness")
def health(request: Request) -> Health:
    if request.query_params:
        raise InvalidFilter("Health does not accept filters.")
    dataset = request.app.state.dataset
    return Health(
        status="healthy",
        dataset_loaded=True,
        dataset_records=len(dataset.raw),
        reporting_start=dataset.start,
        reporting_end=dataset.end,
        services=list(dataset.services),
        regions=list(dataset.regions),
    )


@router.get("/overview", summary="Read dashboard KPIs and period comparison")
def overview(request: Request, filters: Annotated[Filters, Query()]) -> Overview:
    dataset, scope, records = selection(request, filters)
    services, _ = assess(dataset, scope, records, request.app.state.settings)
    findings = scope.findings(dataset)
    return Overview(
        period=scope.period,
        filters=Selection(service=scope.service, region=scope.region),
        metrics=aggregate(records, scope.days),
        expected_observations=len(services) * scope.days,
        comparison=compare(dataset, scope, records),
        services_requiring_attention=len(
            {item.service for item in services if item.status in ("critical", "warning")}
        ),
        services_insufficient_data=len(
            {item.service for item in services if item.status == "insufficient_data"}
        ),
        data_quality={
            "total_findings": len(findings),
            "affected_records": len({row for item in findings for row in item.source_rows}),
        },
    )


@router.get("/services", summary="Read service and region performance")
def services(request: Request, filters: Annotated[ServiceFilters, Query()]) -> Services:
    dataset, scope, records = selection(request, filters)
    items, _ = assess(dataset, scope, records, request.app.state.settings)
    descending = filters.sort_order == "desc"
    if filters.sort_by == "status":
        items.sort(key=lambda item: HEALTH_ORDER[item.status], reverse=descending)
    else:
        items = sort_rows(items, filters.sort_by, descending)
    page, pagination = paginate(items, filters)
    return Services(items=page, total=len(items), pagination=pagination)


@router.get("/usage", summary="Read paginated analytical daily usage")
def usage(request: Request, filters: Annotated[UsageFilters, Query()]) -> Usage:
    _, _, records = selection(request, filters)
    if filters.sort_by == "error_rate_percent":
        present = [record for record in records if row_error_rate(record) is not None]
        missing = [record for record in records if row_error_rate(record) is None]
        ordered = sorted(present, key=row_error_rate, reverse=filters.sort_order == "desc") + missing
    else:
        ordered = sort_rows(records, filters.sort_by, filters.sort_order == "desc")
    page, pagination = paginate(ordered, filters)
    items = [
        UsageItem(
            **record.model_dump(exclude={"source_row"}),
            error_rate_percent=row_error_rate(record),
            metric_validity={
                field: getattr(record, field) is not None
                for field in ("requests", "errors", "p95_ms", "cost_usd")
            },
        )
        for record in page
    ]
    return Usage(items=items, pagination=pagination)


def row_error_rate(record: Record) -> float | None:
    return record.errors / record.requests * 100 if record.requests and record.errors is not None else None


@router.get("/timeseries", summary="Read one point per calendar day and series")
def timeseries(request: Request, filters: Annotated[SeriesFilters, Query()]) -> Timeseries:
    """Return calendar-aligned aggregates or individual service-region p95 observations."""
    dataset, scope, records = selection(request, filters)
    identities = scope.identities(dataset)
    if filters.metric == "p95":
        grouped = {}
        for item in records:
            grouped.setdefault((item.service, item.region), []).append(item)
        series = [
            Series(
                service=service,
                region=region,
                items=daily_points(grouped.get((service, region), []), scope, "p95", 1),
            )
            for service, region in identities
        ]
        items = series[0].items if len(series) == 1 else daily_points([], scope, "p95", 1)
    else:
        items = daily_points(records, scope, filters.metric, len(identities))
        series = []
    return Timeseries(metric=filters.metric, unit=UNITS[filters.metric], items=items, series=series)


@router.get("/alerts", summary="Read threshold breaches and trend findings")
def alerts(request: Request, filters: Annotated[AlertFilters, Query()]) -> Alerts:
    dataset, scope, records = selection(request, filters)
    _, items = assess(dataset, scope, records, request.app.state.settings)
    items = [item for item in items if filters.severity is None or item.severity == filters.severity]
    return Alerts(items=items, total=len(items))


@router.get("/data-quality", summary="Inspect findings and original source records")
def quality(request: Request, filters: Annotated[QualityFilters, Query()]) -> Quality:
    dataset = request.app.state.dataset
    scope = Scope.resolve(dataset, filters)
    findings = [
        item
        for item in scope.findings(dataset)
        if (filters.severity is None or item.severity == filters.severity)
        and (filters.category is None or item.category == filters.category)
    ]
    page, pagination = paginate(findings, filters)
    return Quality(
        summary=quality_summary(findings),
        items=[
            QualityItem(
                **item.model_dump(),
                original_records=[
                    source_preview(dataset.raw[row - 1]) for row in item.source_rows[:EVIDENCE_LIMIT]
                ],
                original_records_truncated=len(item.source_rows) > EVIDENCE_LIMIT,
            )
            for item in page
        ],
        pagination=pagination,
    )


def source_preview(text: str) -> dict | str | int | float | bool | None:
    def safe_scalar(value):
        if type(value) is int:
            return serialize_count(value)
        if isinstance(value, str):
            clean = value[:256].encode("utf-8", errors="backslashreplace").decode("utf-8")
            return clean + "…" if len(value) > 256 else clean
        if isinstance(value, (dict, list)):
            return "[structured value omitted]"
        return value

    row = json.loads(text, parse_constant=str, parse_float=str)
    if not isinstance(row, dict):
        return safe_scalar(row)
    return {field: safe_scalar(row[field]) for field in (*IDENTIFIERS, *METRICS) if field in row}
