import { queryOptions } from '@tanstack/react-query'
import { z } from 'zod'

const amount = z.union([z.number(), z.string().regex(/^-?\d+(?:\.\d+)?(?:e[+-]?\d+)?$/i)]).nullable()
const nullableNumber = z.number().nullable()
const severity = z.enum(['critical', 'warning', 'informational'])
const status = z.enum(['critical', 'warning', 'healthy', 'insufficient_data'])
const period = z.object({ start_date: z.string(), end_date: z.string() })
const metrics = z.object({
  total_requests: amount, total_errors: amount, error_rate_percent: nullableNumber,
  total_cost_usd: amount, average_daily_requests: nullableNumber,
  error_rate_observation_count: z.number(), cost_observation_count: z.number(),
})
const pagination = z.object({ page: z.number(), page_size: z.number(), total_items: z.number(), total_pages: z.number() })
const service = metrics.extend({
  service: z.string(), region: z.string(), status, reasons: z.array(z.string()),
  latest_p95_ms: amount, latest_p95_date: z.string().nullable(), observation_count: z.number(),
  mean_daily_p95_ms: nullableNumber, max_daily_p95_ms: amount, missing_latency_observations: z.number(),
})
const point = z.object({
  date: z.string(), value: amount, observation_count: z.number(),
  status: z.enum(['observed', 'partial', 'unavailable']),
})
const alert = z.object({
  alert_id: z.string(), service: z.string(), region: z.string(), severity, title: z.string(),
  description: z.string(), observed_value: z.number(), threshold: z.number(), unit: z.string(),
  date: z.string(), recommendation: z.string(),
})
const finding = z.object({
  finding_id: z.string(), date: z.string().nullable(), service: z.string().nullable(),
  region: z.string().nullable(), severity, category: z.string(), affected_field: z.string().nullable(),
  description: z.string(), analytical_impact: z.string(), resolution_applied: z.string(),
  source_rows: z.array(z.number()), original_records: z.array(z.unknown()),
  original_records_truncated: z.boolean(),
})

const schemas = {
  health: z.object({
    dataset_records: z.number(), reporting_start: z.string(), reporting_end: z.string(),
    services: z.array(z.string()), regions: z.array(z.string()), dataset_loaded: z.literal(true),
  }),
  overview: z.object({
    period, metrics, services_requiring_attention: z.number(), services_insufficient_data: z.number(),
    expected_observations: z.number(),
    data_quality: z.object({ total_findings: z.number(), affected_records: z.number() }),
    comparison: z.object({
      period, status: z.string(), requests_change_percent: nullableNumber, cost_change_percent: nullableNumber,
      error_rate_change_pp: nullableNumber, requests_status: z.string(), cost_status: z.string(),
      error_rate_status: z.string(),
    }).nullable(),
  }),
  services: z.object({ items: z.array(service), total: z.number(), pagination }),
  usage: z.object({
    items: z.array(z.object({
      date: z.string(), requests: nullableNumber, errors: nullableNumber, error_rate_percent: nullableNumber,
      p95_ms: amount, cost_usd: amount, quality_flags: z.array(z.string()),
    })), pagination,
  }),
  timeseries: z.object({
    metric: z.string(), unit: z.string(), items: z.array(point),
    series: z.array(z.object({ service: z.string().nullable(), region: z.string().nullable(), items: z.array(point) })),
  }),
  alerts: z.object({ items: z.array(alert), total: z.number() }),
  'data-quality': z.object({
    summary: z.object({
      total_findings: z.number(), exact_duplicates: z.number(), conflicting_duplicates: z.number(),
      missing_values: z.number(), invalid_values: z.number(), missing_observations: z.number(),
    }),
    items: z.array(finding), pagination,
  }),
}

export type Payload<K extends keyof typeof schemas> = z.output<(typeof schemas)[K]>
export type Service = z.output<typeof service>
export type Severity = z.output<typeof severity>
export type Finding = z.output<typeof finding>
export type Point = z.output<typeof point>
export type Filters = { start_date: string; end_date: string; service: string; region: string }
export type Metric = 'requests' | 'error_rate' | 'errors' | 'cost' | 'p95'

const base = (import.meta.env.VITE_API_BASE_URL || '/api/v1').replace(/\/$/, '')
const serverError = z.object({ error: z.object({ message: z.string() }) })

export function api<K extends keyof typeof schemas>(endpoint: K, params: Record<string, string | number> = {}) {
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== '') query.set(key, String(value))
  }
  query.sort()
  return queryOptions({
    queryKey: [endpoint, query.toString()],
    queryFn: async ({ signal }): Promise<Payload<K>> => {
      const response = await fetch(`${base}/${endpoint}${query.size ? `?${query}` : ''}`, { signal, cache: 'no-cache' })
      if (!response.ok) {
        const body = serverError.safeParse(await response.json().catch(() => null))
        throw new Error(body.success ? body.data.error.message : `API request failed (${response.status}).`)
      }
      const parsed = z.safeParse(schemas[endpoint], await response.json())
      if (!parsed.success) throw new Error('The API returned data in an unexpected format.')
      // The schema and the payload type both come from the same endpoint key.
      return parsed.data as Payload<K>
    },
  })
}
