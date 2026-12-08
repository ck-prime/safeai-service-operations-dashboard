from datetime import date, timedelta
from decimal import Decimal

import pytest

from backend.app.analytics import Scope, aggregate, compare, daily_points, trend
from backend.app.operations import assess
from backend.app.settings import Settings

START = date(2026, 10, 1)


def test_aggregation_and_field_coverage(row, make_dataset):
    dataset = make_dataset(
        row, {**row, "date": "2026-10-03", "requests": 900, "errors": 9, "cost_usd": -1, "p95_ms": None}
    )
    metrics = aggregate(list(dataset.records), 3)
    assert metrics.total_requests == 1000
    assert metrics.total_errors == 11
    assert metrics.error_rate_percent == pytest.approx(1.1)
    assert metrics.total_cost_usd == Decimal("0.1")
    assert metrics.average_daily_requests == pytest.approx(1000 / 3)
    scope = Scope(dataset.start, dataset.end, None, None)
    assert [(item.value, item.status) for item in daily_points(list(dataset.records), scope, "p95", 1)] == [
        (120, "observed"),
        (None, "unavailable"),
        (None, "unavailable"),
    ]


def test_invalid_pair_and_zero_requests(row, make_dataset):
    dataset = make_dataset({**row, "requests": 0, "errors": 0}, {**row, "date": "2026-10-02", "errors": 101})
    result = aggregate(list(dataset.records), 2)
    assert result.total_requests == 100
    assert result.total_errors == 0
    assert result.error_rate_percent is None


def test_filter_includes_calendar_gaps(real_dataset):
    scope = Scope(date(2026, 10, 18), date(2026, 10, 20), "web-gateway", "ap-south-1")
    rows = scope.records(real_dataset)
    assert {item.service for item in rows} == {"web-gateway"}
    assert {item.region for item in rows} == {"ap-south-1"}
    assert [item.date.day for item in rows] == [18, 20]
    assert daily_points(rows, scope, "requests", 1)[1].value is None


def test_period_comparison(row, make_dataset):
    dataset = make_dataset(row, {**row, "date": "2026-10-02", "requests": 150, "errors": 6, "cost_usd": 0.2})
    scope = Scope(dataset.end, dataset.end, None, None)
    result = compare(dataset, scope, scope.records(dataset))
    assert result.status == "available"
    assert result.requests_change_percent == 50
    assert result.error_rate_change_pp == 2
    assert result.cost_change_percent == 100
    assert compare(dataset, Scope(dataset.start, dataset.end, None, None), list(dataset.records)) is None


def test_zero_comparison_baseline(row, make_dataset):
    dataset = make_dataset({**row, "requests": 0, "errors": 0, "cost_usd": 0}, {**row, "date": "2026-10-02"})
    scope = Scope(dataset.end, dataset.end, None, None)
    result = compare(dataset, scope, scope.records(dataset))
    assert result.requests_status == "zero_baseline"
    assert result.cost_change_percent is None
    assert result.error_rate_status == "insufficient_data"


@pytest.mark.parametrize(
    ("baseline", "current", "expected"),
    [
        (0, 20, None),
        (20, 25, 25),
        (20, 20, 0),
    ],
)
def test_trend_baselines(row, make_dataset, baseline, current, expected):
    dataset = make_dataset(
        *[
            {
                **row,
                "date": str(START + timedelta(days=index)),
                "cost_usd": baseline if index < 7 else current,
            }
            for index in range(10)
        ]
    )
    scope = Scope(dataset.start, dataset.end, None, None)
    points = daily_points(list(dataset.records), scope, "cost", 1)
    assert trend(points, scope.end) == expected
    assert trend(points[-4:], scope.end) is None


def test_thresholds_and_trend_severity(row, make_dataset):
    dataset = make_dataset(
        *[
            {
                **row,
                "date": str(START + timedelta(days=index)),
                "requests": 100 if index < 7 else 150,
                "errors": 6,
                "cost_usd": 20 if index < 7 else 25,
                "p95_ms": 1200,
            }
            for index in range(10)
        ]
    )
    scope = Scope(dataset.start, dataset.end, None, None)
    services, alerts = assess(dataset, scope, list(dataset.records), Settings())
    assert services[0].status == "critical"
    assert {alert.category: alert.severity for alert in alerts} == {
        "high_latency": "critical",
        "high_error_rate": "critical",
        "cost_increase": "warning",
        "requests_increase": "informational",
    }
    services, alerts = assess(dataset, scope, [], Settings())
    assert services[0].status == "insufficient_data"
    assert alerts == []


def test_large_decimal_total_keeps_small_contribution(row, make_dataset):
    dataset = make_dataset(row, {**row, "region": "other", "cost_usd": 10**30})
    rows = list(dataset.records)
    scope = Scope(dataset.start, dataset.end, None, None)
    expected = Decimal("1000000000000000000000000000000.1")
    assert aggregate(rows, 1).total_cost_usd == expected
    assert daily_points(rows, scope, "cost", 2)[0].value == expected
    with pytest.raises(ValueError, match="one service-region pair"):
        daily_points(rows, scope, "p95", 2)
