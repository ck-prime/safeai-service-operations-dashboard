import json

import pytest

from backend.app import contracts
from backend.app.settings import Settings

PREFIX = "/api/v1"
ENDPOINTS = {
    "health": contracts.Health,
    "overview": contracts.Overview,
    "services": contracts.Services,
    "usage": contracts.Usage,
    "timeseries": contracts.Timeseries,
    "alerts": contracts.Alerts,
    "data-quality": contracts.Quality,
}


@pytest.mark.parametrize("name", ENDPOINTS)
def test_endpoint_contracts_and_cache(client, name):
    response = client.get(f"{PREFIX}/{name}")
    assert response.status_code == 200, response.text
    ENDPOINTS[name].model_validate(response.json())
    assert response.headers["cache-control"] == ("no-store" if name == "health" else "private, max-age=60")
    assert response.headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize(
    ("query", "status"),
    [
        ("start_date=2026-10-32", 400),
        ("start_date=20261001", 422),
        ("start_date=2026-10-30&end_date=2026-10-10", 400),
        ("start_date=2026-09-30", 400),
        ("service=unknown", 400),
        ("region=unknown", 400),
        ("page_size=101", 422),
        ("page=0", 422),
        ("sort_by=anything", 422),
        ("sort_order=other", 422),
        ("unknown_parameter=1", 422),
        ("page=0&page=1", 422),
    ],
)
def test_invalid_query_envelope(client, query, status):
    response = client.get(f"{PREFIX}/usage?{query}")
    assert response.status_code == status, response.text
    assert contracts.ErrorResponse.model_validate(response.json()).error.message


def test_docs_method_and_cors(client):
    assert client.get("/docs").status_code == 200
    assert client.get("/redoc").status_code == 200
    schema = client.get("/openapi.json").json()
    assert set(schema["paths"]) == {f"{PREFIX}/{name}" for name in ENDPOINTS}
    assert client.post(f"{PREFIX}/usage").status_code == 405
    assert client.get(f"{PREFIX}/timeseries?metric=bad").status_code == 422
    assert client.get(f"{PREFIX}/alerts?severity=bad").status_code == 422
    assert client.get(f"{PREFIX}/usage?service=" + "x" * 2050).status_code == 414
    assert (
        "access-control-allow-origin"
        not in client.get(f"{PREFIX}/health", headers={"Origin": "https://unknown.example"}).headers
    )
    assert (
        client.get(f"{PREFIX}/health", headers={"Origin": "http://127.0.0.1:5173"}).headers[
            "access-control-allow-origin"
        ]
        == "http://127.0.0.1:5173"
    )


def test_filter_sort_and_pagination(client):
    params = {"region": " AP-SOUTH-1 ", "sort_by": "requests", "sort_order": "asc", "page_size": 5}
    first = client.get(f"{PREFIX}/usage", params=params).json()
    second = client.get(f"{PREFIX}/usage", params={**params, "page": 2}).json()
    requests = [item["requests"] for item in first["items"] + second["items"]]
    assert requests == sorted(requests)
    assert len(requests) == 10
    assert first["items"] != second["items"]
    assert all(item["region"] == "ap-south-1" for item in first["items"])
    services = client.get(f"{PREFIX}/services?page_size=3&sort_by=service&sort_order=asc").json()
    assert services["total"] == 8 and services["pagination"]["total_pages"] == 3
    assert [item["service"] for item in services["items"]] == ["auth-api", "ledger", "media-resize"]


def test_quality_pagination_and_original_rows(client):
    report = client.get(f"{PREFIX}/data-quality?page_size=1&category=conflicting_duplicate").json()
    assert report["summary"]["quarantined_records"] == 2
    (item,) = report["items"]
    assert [row["service"] for row in item["original_records"]] == ["payments-api", "Payments-API"]
    params = {"start_date": "2026-10-19", "end_date": "2026-10-19", "service": "payments-api"}
    assert client.get(f"{PREFIX}/usage", params=params).json()["items"] == []
    (point,) = client.get(f"{PREFIX}/timeseries", params=params).json()["items"]
    assert point == {"date": "2026-10-19", "value": None, "observation_count": 0, "status": "unavailable"}


def test_p95_series_and_partial_totals(client):
    response = client.get(f"{PREFIX}/timeseries?metric=p95").json()
    assert len(response["series"]) == 8
    assert all(point["value"] is None for point in response["items"])
    search = client.get(f"{PREFIX}/timeseries?metric=cost&service=search").json()
    assert search["items"][8]["value"] is None
    overall = client.get(f"{PREFIX}/timeseries?metric=requests").json()
    assert overall["items"][18]["observation_count"] == 6
    assert overall["items"][18]["status"] == "partial"


@pytest.mark.parametrize(("query", "status"), [("page=1&page=2", 422), ("q=" + "x" * 2050, 414)])
def test_allowed_cors_on_early_errors(client, query, status):
    origin = "http://127.0.0.1:5173"
    response = client.get(f"{PREFIX}/usage?{query}", headers={"Origin": origin})
    assert response.status_code == status
    assert response.headers["access-control-allow-origin"] == origin
    assert response.headers["cache-control"] == "no-store"
    assert "origin" in response.headers["vary"].lower()


def test_filtered_metrics_keep_coverage_and_exact_large_counts(custom_client, row):
    large = 2**53 - 1
    rows = [
        {**row, "requests": large, "errors": 20, "cost_usd": 10**30},
        {**row, "region": "other", "requests": large, "errors": -1, "cost_usd": -1},
        {**row, "service": "unrelated", "requests": 500, "errors": 100},
    ]
    with custom_client(json.dumps(rows)) as client:
        queries = {"service": row["service"]}
        overview = client.get(f"{PREFIX}/overview", params=queries).json()
        assert overview["metrics"]["total_requests"] == str(2 * large)
        assert overview["expected_observations"] == 2
        assert overview["metrics"]["error_rate_observation_count"] == 1
        assert overview["metrics"]["cost_observation_count"] == 1
        assert overview["metrics"]["error_rate_percent"] == pytest.approx(20 / large * 100, rel=1e-12, abs=0)
        (point,) = client.get(f"{PREFIX}/timeseries", params=queries).json()["items"]
        assert point["value"] == str(2 * large)
        queries["region"] = "other"
        assert (
            client.get(f"{PREFIX}/overview", params=queries).json()["metrics"]["error_rate_percent"] is None
        )


def test_quality_evidence_preserves_numeric_text_and_excludes_extra_fields(custom_client, row):
    rows = [{**row, "cost_usd": -0.1, "private_note": "private", "p95_ms": {"internal": "private"}}] * 21
    with custom_client(json.dumps(rows)) as client:
        (item,) = client.get(f"{PREFIX}/data-quality?category=exact_duplicate").json()["items"]
        assert len(item["source_rows"]) == 21
        assert len(item["original_records"]) == 20
        assert item["original_records_truncated"]
        assert item["original_records"][0]["cost_usd"] == "-0.1"
        assert item["original_records"][0]["p95_ms"] == "[structured value omitted]"
        assert "private_note" not in item["original_records"][0]


@pytest.mark.parametrize("order", ["asc", "desc"])
def test_usage_sort_keeps_unavailable_values_last(client, order):
    data = client.get(
        f"{PREFIX}/usage?service=search&sort_by=cost_usd&sort_order={order}&page_size=100"
    ).json()
    assert data["items"][-1]["cost_usd"] is None
    assert data["items"][-1]["date"] == "2026-10-09"


@pytest.mark.parametrize(
    "origin", ["https://example.test/path", "http://user@example.test", "http://host:bad"]
)
def test_origin_configuration_rejects_non_origin_urls(monkeypatch, origin):
    monkeypatch.setenv("CORS_ORIGINS", origin)
    with pytest.raises(ValueError, match="explicit HTTP origins"):
        Settings.from_env()
