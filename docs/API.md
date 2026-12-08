# REST API

Canonical response and query schemas are available in Swagger UI at `/docs`, ReDoc at `/redoc`, and JSON at `/openapi.json` on the API origin.

## Query parameters

Read endpoints use GET under `/api/v1`. All endpoints except health accept `start_date`, `end_date`, `service`, and `region`. Dates are inclusive YYYY-MM-DD calendar dates within the source reporting window. Omitted date bounds default to the source bounds. Service and region filters trim whitespace and normalize casing. Both identities must be independently known. An unmatched valid combination returns empty or unavailable data.

Paged endpoints accept `page` (1–100,000, default 1) and `page_size` (1–100, default 20). `pagination` contains `page`, `page_size`, `total_items`, and `total_pages`. Pages past the final result are empty. Sorted results put null values last.

| GET endpoint | Additional parameters | Response |
|---|---|---|
| `/health` | None | Readiness, source row count, reporting dates, normalized service and region rosters |
| `/overview` | None | Period, filters, metric totals, attention and insufficient-data counts, quality counts, optional comparison |
| `/services` | Paging, `sort_by`, `sort_order` | Service-region summaries with counts, period metrics, latency statistics, health and reasons |
| `/usage` | Paging, `sort_by`, `sort_order` | Validated daily observations, per-field validity, per-row rate and quality flags |
| `/timeseries` | `metric` | Unit, daily points, and series metadata |
| `/alerts` | `severity` | Findings with rule category, reason, value, threshold and investigation |
| `/data-quality` | Paging, `severity`, `category` | Filtered severity and anomaly counts, findings and original rows |

`sort_order` is `asc` or `desc`, with default `desc`. Service sort fields are `service`, `region`, `total_requests` (default), `total_errors`, `error_rate_percent`, `latest_p95_ms`, `total_cost_usd`, and `status`. Usage sort fields are `date` (default), `requests`, `errors`, `error_rate_percent`, `p95_ms`, and `cost_usd`.

Time-series metrics are `requests` (default), `errors`, `error_rate`, `cost`, and `p95`. Points carry date, value, metric observation count, and coverage status (`observed`, `partial`, or `unavailable`). Latency returns separate series by service and region. With multiple latency series, only `series[].items` carries values. The compatibility `items` array consists of unavailable daily points in that case.

Severity values are `critical`, `warning`, and `informational`. Quality categories are `exact_duplicate`, `conflicting_duplicate`, `missing_value`, `invalid_value`, `missing_observation`, and `normalized_identity`. The quality summary counts the filtered set before pagination.

Decimal response values are JSON strings. Counts outside JavaScript's safe integer range are also strings in aggregate and chart responses. Metrics with no valid contributions are null. Real zero values remain zero. Error rate is null if paired requests sum to zero. A comparison reports overall and metric-specific availability. A zero baseline suppresses relative change, and error rate changes are in percentage points. Overview includes the expected service-region days in the scope. Metric objects include the number of valid error/request pairs and valid cost observations contributing to their calculations.

Quality findings retain all source row numbers. `original_records` previews up to 20 rows using the recognized source fields. Fractional numeric tokens are represented as strings to preserve their precision, extra fields and nested values are omitted, and strings are limited to 256 characters plus a truncation marker. `original_records_truncated` indicates when more source rows are linked than shown.

## Examples

`GET /api/v1/timeseries?service=web-gateway&start_date=2026-10-19&end_date=2026-10-19` includes the following item.

```json
{"date":"2026-10-19","value":null,"observation_count":0,"status":"unavailable"}
```

`GET /api/v1/usage?service=payments-api&page=1&page_size=5&sort_by=requests` retrieves the highest-request validated rows for payments.

`GET /api/v1/overview?service=unknown` returns HTTP 400 with this error body.

```json
{"error":{"code":"invalid_filter","message":"Unknown service."}}
```

| HTTP status | Meaning |
|---|---|
| 400 | Invalid calendar date, range or unknown identifier |
| 404 / 405 | Resource or method unavailable |
| 414 | Query string exceeds 2,048 bytes |
| 422 | Invalid parameter syntax, unknown parameter or value outside its allowed range |
| 500 | Unexpected server failure with a generic public message |

Filtered GET responses use private 60-second caching. Health responses are uncached. Eligible responses are compressed when the client supports gzip.
