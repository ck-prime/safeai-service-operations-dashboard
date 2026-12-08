# Dataset audit

`data/service-usage.json` is the original JSON array supplied with the assignment. SHA-256 is `b819e48538d09905f4a7a8b7c9cafab2da390ae0dc642480c698ec87220412c3`.

The reporting window is October 1–30, 2026. All 241 source objects have the seven expected fields and valid canonical identities. Dates and identifiers are strings, requests and errors are integers, p95 values are integers or null, and costs are JSON numbers. No additional casing or whitespace changes were required.

| Normalized service | Region | Source rows |
|---|---|---:|
| auth-api | ap-south-1 | 30 |
| ledger | ap-south-1 | 30 |
| media-resize | us-east-1 | 30 |
| notifications | ap-south-1 | 30 |
| payments-api | ap-south-1 | 32 |
| reports | eu-west-1 | 30 |
| search | ap-southeast-1 | 30 |
| web-gateway | ap-south-1 | 29 |

| Date | Service | Finding and applied handling |
|---|---|---|
| Oct 5 | media-resize | Missing p95 at row 38. Latency unavailable. |
| Oct 9 | search | Cost of −$130.28 at row 67 excluded from cost. Traffic, errors and latency retained. |
| Oct 12 | payments-api | Identical rows 90 and 91. One copy contributes 92,895 requests, 280 errors, 167 ms p95, and $92.04. |
| Oct 15 | auth-api | Missing p95 at row 114. Latency unavailable. |
| Oct 19 | payments-api | Row 152 normalized from `Payments-API`. |
| Oct 19 | payments-api | Rows 147 and 152 conflict after normalization. Both copies are quarantined, so this service-day contributes no measurements. |
| Oct 19 | web-gateway | No source row. Charts preserve a gap. |

The pipeline produces 238 analytical observations, 236 valid per-row latency measurements and 237 valid costs. The global October 19 traffic series has six contributors out of eight and shows partial coverage. Seven distinct source rows are associated with the findings. The count deduplicates overlapping evidence and excludes the missing observation, which has no source row.

## Policy

- Validate identity and metrics independently. Missing or invalid identity removes the row from all calculations. Invalid measurements remain null.
- The validated requests and errors totals have independent coverage. Error rate uses rows with both counts valid. An error count exceeding the request count is invalid.
- Source rows retain their positions and original text internally. The quality API returns a bounded preview of recognized fields. Repeated keys inside JSON objects cause startup validation to reject the source before any values can silently overwrite one another. Normalized identities drive grouping. Exact duplicate groups retain one canonical row. Conflicting groups retain their evidence in the findings.
- The expected service-region roster is inferred from the whole source and applied to each date between its first and last valid observation. A missing pair gets a finding scoped to its region. An ambiguous duplicate remains a conflict finding even if all its measurements are unavailable.
- The source is limited to 10 MB, 366 calendar days and 25,000 expected service-region days. Costs and latency accept finite, non-negative numbers up to 10¹⁰⁰ with at most 100 decimal places.
- Each reporting day appears in the timeseries. No valid contributions yield null. Fewer contributors than the selected source roster yield partial coverage.
- `python -m scripts.verify_dataset` emits the digest, types, ranges, roster, findings and verified aggregate totals as JSON.
