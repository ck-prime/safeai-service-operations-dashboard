from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, field_serializer

Severity = Literal["critical", "warning", "informational"]
Status = Literal["critical", "warning", "healthy", "insufficient_data"]
Category = Literal[
    "exact_duplicate",
    "conflicting_duplicate",
    "missing_value",
    "invalid_value",
    "missing_observation",
    "normalized_identity",
]
Metric = Literal["requests", "errors", "error_rate", "cost", "p95"]
SortOrder = Literal["asc", "desc"]
DateStr = Annotated[str, Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")]
MAX_SAFE_COUNT = 2**53 - 1


def serialize_count(value: int) -> int | str:
    return value if abs(value) <= MAX_SAFE_COUNT else str(value)


Count = Annotated[int, PlainSerializer(serialize_count, when_used="json")]


class Filters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start_date: DateStr | None = None
    end_date: DateStr | None = None
    service: str | None = Field(None, min_length=1, max_length=80)
    region: str | None = Field(None, min_length=1, max_length=80)


class PageFilters(Filters):
    page: int = Field(1, ge=1, le=100_000)
    page_size: int = Field(20, ge=1, le=100)


class UsageFilters(PageFilters):
    sort_by: Literal["date", "requests", "errors", "error_rate_percent", "p95_ms", "cost_usd"] = "date"
    sort_order: SortOrder = "desc"


class ServiceFilters(PageFilters):
    sort_by: Literal[
        "service",
        "region",
        "total_requests",
        "total_errors",
        "error_rate_percent",
        "latest_p95_ms",
        "total_cost_usd",
        "status",
    ] = "total_requests"
    sort_order: SortOrder = "desc"


class SeriesFilters(Filters):
    metric: Metric = "requests"


class AlertFilters(Filters):
    severity: Severity | None = None


class QualityFilters(PageFilters):
    severity: Severity | None = None
    category: Category | None = None


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorDetail


class Period(BaseModel):
    start_date: date
    end_date: date


class Selection(BaseModel):
    service: str | None
    region: str | None


class Health(BaseModel):
    status: Literal["healthy"]
    dataset_loaded: bool
    dataset_records: int
    reporting_start: date
    reporting_end: date
    services: list[str]
    regions: list[str]


class Metrics(BaseModel):
    total_requests: Count | None
    total_errors: Count | None
    error_rate_percent: float | None
    total_cost_usd: Decimal | None
    average_daily_requests: float | None
    error_rate_observation_count: int
    cost_observation_count: int


class Comparison(BaseModel):
    period: Period
    status: Literal["available", "insufficient_data"]
    requests_change_percent: float | None = None
    cost_change_percent: float | None = None
    error_rate_change_pp: float | None = None
    requests_status: Literal["available", "zero_baseline", "insufficient_data"] = "insufficient_data"
    cost_status: Literal["available", "zero_baseline", "insufficient_data"] = "insufficient_data"
    error_rate_status: Literal["available", "insufficient_data"] = "insufficient_data"


class QualityCount(BaseModel):
    total_findings: int
    affected_records: int


class Overview(BaseModel):
    period: Period
    filters: Selection
    metrics: Metrics
    services_requiring_attention: int
    services_insufficient_data: int
    expected_observations: int
    data_quality: QualityCount
    comparison: Comparison | None


class Pagination(BaseModel):
    page: int
    page_size: int
    total_items: int
    total_pages: int


class ServiceItem(Metrics):
    service: str
    region: str
    regions: list[str]
    observation_count: int
    latest_p95_ms: Decimal | None
    latest_p95_date: date | None
    mean_daily_p95_ms: float | None
    max_daily_p95_ms: Decimal | None
    missing_latency_observations: int
    status: Status
    reasons: list[str]


class Services(BaseModel):
    items: list[ServiceItem]
    total: int
    pagination: Pagination


class UsageItem(BaseModel):
    date: date
    service: str
    region: str
    requests: int | None
    errors: int | None
    error_rate_percent: float | None
    p95_ms: Decimal | None
    cost_usd: Decimal | None
    metric_validity: dict[str, bool]
    quality_flags: list[Category]


class Usage(BaseModel):
    items: list[UsageItem]
    pagination: Pagination


class Point(BaseModel):
    date: date
    value: int | float | Decimal | None
    observation_count: int
    status: Literal["observed", "partial", "unavailable"]

    @field_serializer("value", when_used="json")
    def serialize_value(self, value: float | Decimal | None) -> int | float | str | None:
        if isinstance(value, Decimal):
            return str(value)
        return serialize_count(value) if isinstance(value, int) else value


class Series(BaseModel):
    service: str | None
    region: str | None
    items: list[Point]


class Timeseries(BaseModel):
    metric: Metric
    unit: str
    items: list[Point]
    series: list[Series]


class Alert(BaseModel):
    alert_id: str
    service: str
    region: str
    severity: Severity
    category: str
    title: str
    description: str
    observed_value: float
    threshold: float
    unit: str
    date: date
    recommendation: str


class Alerts(BaseModel):
    items: list[Alert]
    total: int


class Finding(BaseModel):
    finding_id: str
    date: date | None
    service: str | None
    region: str | None
    severity: Severity
    category: Category
    affected_field: str | None
    description: str
    analytical_impact: str
    resolution_applied: str
    source_rows: tuple[int, ...]


class QualitySummary(BaseModel):
    total_findings: int
    critical: int
    warning: int
    informational: int
    exact_duplicates: int
    discarded_duplicate_records: int
    conflicting_duplicates: int
    quarantined_records: int
    missing_values: int
    invalid_values: int
    missing_observations: int


class QualityItem(Finding):
    original_records: list[object]
    original_records_truncated: bool


class Quality(BaseModel):
    summary: QualitySummary
    items: list[QualityItem]
    pagination: Pagination
