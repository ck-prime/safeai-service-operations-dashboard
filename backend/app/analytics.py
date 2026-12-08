from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
from math import ceil, isfinite
from statistics import mean
from typing import TypeVar

from .contracts import (
    Comparison,
    Filters,
    Finding,
    Metrics,
    PageFilters,
    Pagination,
    Period,
    Point,
    QualitySummary,
)
from .dataset import DAY, Dataset, Record, calendar, identifier, iso_date

T = TypeVar("T")
FIELDS = {"requests": "requests", "errors": "errors", "cost": "cost_usd", "p95": "p95_ms"}
UNITS = {"requests": "requests", "errors": "errors", "cost": "USD", "p95": "ms", "error_rate": "%"}


class InvalidFilter(ValueError):
    pass


@dataclass(frozen=True)
class Scope:
    start: date
    end: date
    service: str | None
    region: str | None

    @classmethod
    def resolve(cls, dataset: Dataset, filters: Filters) -> "Scope":
        try:
            start = iso_date(filters.start_date) if filters.start_date else dataset.start
            end = iso_date(filters.end_date) if filters.end_date else dataset.end
            service = identifier(filters.service) if filters.service else None
            region = identifier(filters.region) if filters.region else None
        except ValueError as exc:
            raise InvalidFilter("Provide valid calendar dates and non-empty identifiers.") from exc
        if not dataset.start <= start <= end <= dataset.end:
            raise InvalidFilter(f"Select an ordered range within {dataset.start} and {dataset.end}.")
        if service and service not in dataset.services:
            raise InvalidFilter("Unknown service.")
        if region and region not in dataset.regions:
            raise InvalidFilter("Unknown region.")
        return cls(start, end, service, region)

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1

    @property
    def period(self) -> Period:
        return Period(start_date=self.start, end_date=self.end)

    def matches(self, service: str | None, region: str | None) -> bool:
        return (self.service is None or self.service == service) and (
            self.region is None or self.region == region
        )

    def records(self, dataset: Dataset) -> list[Record]:
        return [
            item
            for day in calendar(self.start, self.end)
            for item in dataset.by_date.get(day, ())
            if self.matches(item.service, item.region)
        ]

    def identities(self, dataset: Dataset) -> list[tuple[str, str]]:
        return sorted(key for key in dataset.identities if self.matches(*key))

    def findings(self, dataset: Dataset) -> list[Finding]:
        return [
            item
            for item in dataset.findings
            if self.matches(item.service, item.region)
            and (item.date is None or self.start <= item.date <= self.end)
        ]


def paginate(items: list[T], filters: PageFilters) -> tuple[list[T], Pagination]:
    offset = (filters.page - 1) * filters.page_size
    return items[offset : offset + filters.page_size], Pagination(
        page=filters.page,
        page_size=filters.page_size,
        total_items=len(items),
        total_pages=ceil(len(items) / filters.page_size),
    )


def sort_rows(items: list[T], field: str, descending: bool) -> list[T]:
    present = [item for item in items if getattr(item, field) is not None]
    missing = [item for item in items if getattr(item, field) is None]
    return sorted(present, key=lambda item: getattr(item, field), reverse=descending) + missing


def sum_measurements(values):
    if not values:
        return None
    if isinstance(values[0], Decimal):
        # Keep 101 integer and 100 fractional digits plus carry from the bounded source.
        with localcontext(prec=208):
            return sum(values)
    return sum(values)


def sum_field(records: list[Record], field: str):
    values = [value for record in records if (value := getattr(record, field)) is not None]
    return sum_measurements(values)


def error_rate(records: list[Record]) -> tuple[float | None, int]:
    paired = [
        (record.requests, record.errors)
        for record in records
        if record.requests is not None and record.errors is not None
    ]
    requests = sum(requests for requests, _ in paired)
    return (sum(errors for _, errors in paired) / requests * 100 if requests else None, len(paired))


def aggregate(records: list[Record], days: int) -> Metrics:
    requests = sum_field(records, "requests")
    rate, paired_count = error_rate(records)
    return Metrics(
        total_requests=requests,
        total_errors=sum_field(records, "errors"),
        error_rate_percent=rate,
        error_rate_observation_count=paired_count,
        total_cost_usd=sum_field(records, "cost_usd"),
        cost_observation_count=sum(record.cost_usd is not None for record in records),
        average_daily_requests=requests / days if requests is not None else None,
    )


def group_days(records: list[Record]) -> dict[date, list[Record]]:
    grouped = defaultdict(list)
    for record in records:
        grouped[record.date].append(record)
    return grouped


def daily_points(records: list[Record], scope: Scope, metric: str, expected: int) -> list[Point]:
    grouped = group_days(records)
    points = []
    for day in calendar(scope.start, scope.end):
        daily = grouped.get(day, [])
        if metric == "error_rate":
            value, count = error_rate(daily)
        else:
            values = [value for row in daily if (value := getattr(row, FIELDS[metric])) is not None]
            count = len(values)
            if metric == "p95" and count > 1:
                raise ValueError("A p95 series must identify one service-region pair")
            value = values[0] if metric == "p95" and values else sum_measurements(values)
        status = "unavailable" if value is None else "partial" if count < expected else "observed"
        points.append(Point(date=day, value=value, observation_count=count, status=status))
    return points


def percent_change(current, baseline) -> float | None:
    if current is None or baseline is None or baseline == 0:
        return None
    with localcontext(prec=208):
        change = float((current - baseline) / baseline * 100)
    return change if isfinite(change) else None


def trend(points: list[Point], end: date) -> float | None:
    current = [
        point.value for point in points if point.value is not None and 0 <= (end - point.date).days <= 2
    ]
    baseline = [
        point.value for point in points if point.value is not None and 3 <= (end - point.date).days <= 9
    ]
    if len(current) < 2 or len(baseline) < 5:
        return None
    with localcontext(prec=208):
        return percent_change(mean(current), mean(baseline))


def compare(dataset: Dataset, scope: Scope, records: list[Record]) -> Comparison | None:
    if (scope.start - dataset.start).days < scope.days:
        return None
    previous = Scope(scope.start - scope.days * DAY, scope.start - DAY, scope.service, scope.region)
    expected = len(scope.identities(dataset))
    old_records = previous.records(dataset)

    def complete(period: Scope, rows: list[Record], metric: str) -> bool:
        return all(point.status == "observed" for point in daily_points(rows, period, metric, expected))

    results = Comparison(period=previous.period, status="insufficient_data")
    for metric in ("requests", "cost", "error_rate"):
        if not (complete(scope, records, metric) and complete(previous, old_records, metric)):
            continue
        results.status = "available"
        if metric == "error_rate":
            results.error_rate_change_pp = error_rate(records)[0] - error_rate(old_records)[0]
            results.error_rate_status = "available"
            continue
        field = FIELDS[metric]
        old = sum_field(old_records, field)
        setattr(results, f"{metric}_status", "zero_baseline" if old == 0 else "available")
        setattr(results, f"{metric}_change_percent", percent_change(sum_field(records, field), old))
    return results


def quality_summary(findings: list[Finding]) -> QualitySummary:
    counts = Counter(item.category for item in findings)
    levels = Counter(item.severity for item in findings)
    return QualitySummary(
        total_findings=len(findings),
        critical=levels["critical"],
        warning=levels["warning"],
        informational=levels["informational"],
        exact_duplicates=counts["exact_duplicate"],
        discarded_duplicate_records=sum(
            len(item.source_rows) - 1 for item in findings if item.category == "exact_duplicate"
        ),
        conflicting_duplicates=counts["conflicting_duplicate"],
        quarantined_records=sum(
            len(item.source_rows) for item in findings if item.category == "conflicting_duplicate"
        ),
        missing_values=counts["missing_value"],
        invalid_values=counts["invalid_value"],
        missing_observations=counts["missing_observation"],
    )
