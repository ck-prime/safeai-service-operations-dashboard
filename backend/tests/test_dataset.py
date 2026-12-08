import json
from collections import Counter
from datetime import date
from hashlib import sha256

import pytest

from backend.app.dataset import load_dataset
from backend.app.settings import Settings


def test_source_audit(real_dataset):
    dataset = real_dataset
    assert sha256(Settings().dataset.read_bytes()).hexdigest() == (
        "b819e48538d09905f4a7a8b7c9cafab2da390ae0dc642480c698ec87220412c3"
    )
    assert len(dataset.raw) == len(dataset.normalized) == 241
    assert len(dataset.records) == 238
    assert (dataset.start, dataset.end) == (date(2026, 10, 1), date(2026, 10, 30))
    assert set(dataset.services) == {
        "auth-api",
        "payments-api",
        "search",
        "notifications",
        "reports",
        "media-resize",
        "web-gateway",
        "ledger",
    }
    assert set(dataset.regions) == {"ap-south-1", "ap-southeast-1", "eu-west-1", "us-east-1"}
    assert Counter(item.category for item in dataset.findings) == {
        "exact_duplicate": 1,
        "conflicting_duplicate": 1,
        "invalid_value": 1,
        "missing_value": 2,
        "missing_observation": 1,
        "normalized_identity": 1,
    }
    (missing,) = (item for item in dataset.findings if item.category == "missing_observation")
    assert (missing.date, missing.service) == (date(2026, 10, 19), "web-gateway")
    (conflict,) = (item for item in dataset.findings if item.category == "conflicting_duplicate")
    assert {json.loads(dataset.raw[index - 1])["service"] for index in conflict.source_rows} == {
        "payments-api",
        "Payments-API",
    }


@pytest.mark.parametrize("source", ["{broken", "{}", "[]", "[{}]", "[false]"])
def test_invalid_source(tmp_path, source):
    path = tmp_path / "test.json"
    path.write_text(source, encoding="utf-8")
    with pytest.raises(ValueError, match="Source"):
        load_dataset(path)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("requests", True),
        ("requests", 1.0),
        ("requests", "100"),
        ("requests", -1),
        ("errors", 101),
        ("errors", -1),
        ("p95_ms", -1),
        ("p95_ms", float("nan")),
        ("p95_ms", float("inf")),
        ("p95_ms", True),
        ("cost_usd", "-3"),
        ("cost_usd", -3),
        ("cost_usd", float("-inf")),
    ],
)
def test_invalid_metric_keeps_other_fields(row, make_dataset, field, value):
    dataset = make_dataset({**row, field: value})
    (record,) = dataset.records
    assert getattr(record, field) is None
    assert any(
        finding.affected_field == field and finding.category == "invalid_value"
        for finding in dataset.findings
    )
    assert record.service == row["service"]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("date", "2026-02-29"),
        ("date", "20261001"),
        ("service", "  "),
        ("region", None),
    ],
)
def test_invalid_identity(row, make_dataset, field, value):
    dataset = make_dataset(row, {**row, field: value})
    assert len(dataset.records) == 1
    assert dataset.findings[0].affected_field == field
    assert dataset.findings[0].resolution_applied == "Row excluded."


def test_missing_metrics(row, make_dataset):
    row.pop("cost_usd")
    dataset = make_dataset({**row, "p95_ms": None})
    (record,) = dataset.records
    assert record.cost_usd is None and record.p95_ms is None
    assert {item.affected_field for item in dataset.findings} == {"cost_usd", "p95_ms"}


def test_normalized_exact_and_conflicting_duplicates(row, make_dataset):
    repeated = {**row, "service": " Sample-API ", "region": " SAMPLE-REGION "}
    dataset = make_dataset(row, repeated)
    assert len(dataset.records) == 1
    assert dataset.records[0].service == "sample-api"
    assert dataset.records[0].region == "sample-region"
    assert "exact_duplicate" in dataset.records[0].quality_flags
    dataset = make_dataset(row, {**repeated, "requests": 400})
    assert dataset.records == ()
    (finding,) = (item for item in dataset.findings if item.category == "conflicting_duplicate")
    assert finding.source_rows == (1, 2)
    assert json.loads(dataset.raw[1])["service"] == " Sample-API "


def test_repeated_json_key_rejected(tmp_path):
    path = tmp_path / "ambiguous.json"
    path.write_text('[{"requests": 1, "requests": 2}]', encoding="utf-8")
    with pytest.raises(ValueError, match="repeated object key"):
        load_dataset(path)


def test_gap_and_conflict_are_distinct_per_region(row, make_dataset):
    dataset = make_dataset(
        row,
        {**row, "region": "other"},
        {**row, "region": "other", "requests": 200},
        {**row, "date": "2026-10-02"},
    )
    (gap,) = [item for item in dataset.findings if item.category == "missing_observation"]
    (conflict,) = [item for item in dataset.findings if item.category == "conflicting_duplicate"]
    assert (gap.date.day, gap.region) == (2, "other")
    assert (conflict.date.day, conflict.region) == (1, "other")
    assert len(dataset.records) == 2


def test_sparse_source_cannot_expand_past_calendar_budget(row, make_dataset):
    rows = [{**row, "region": f"region-{index}"} for index in range(70)]
    rows.append({**rows[0], "date": "2027-10-01"})
    with pytest.raises(ValueError, match="25,000 service-region days"):
        make_dataset(*rows)
