import { useQuery } from '@tanstack/react-query'
import { AlertCircle, CalendarDays, ChevronLeft, ChevronRight, Database, RotateCcw } from 'lucide-react'
import type { FormEvent, ReactNode } from 'react'
import { useState } from 'react'
import { api, type Filters, type Payload } from './api'
import { label, periodLabel } from './format'
import { DateRange } from './DateRange'

type SkeletonShape = 'dashboard' | 'chart' | 'alerts' | 'table' | 'quality'

export function Skeleton({ shape }: { shape: SkeletonShape }) {
  const rows = { dashboard: 4, chart: 1, alerts: 3, table: 7, quality: 5 }[shape]
  return <div className={`loading-skeleton skeleton-${shape}`} role="status">
    <span className="sr-only">Loading data…</span>
    {Array.from({ length: rows }, (_, index) => <div key={index} className="skeleton-row" aria-hidden="true">
      <i /><i /><i />
    </div>)}
  </div>
}

export function Feedback({ pending, error, retry, shape = 'table' }: { pending: boolean; error: Error | null; retry: () => void; shape?: SkeletonShape }) {
  if (pending) return <Skeleton shape={shape} />
  if (error) return <div className="state" role="alert"><AlertCircle size={20} /><strong>Couldn’t load data</strong>
    <span>{error.message}</span><button type="button" className="button" onClick={retry}>Try again</button></div>
  return null
}

export function Badge({ value }: { value: string }) {
  return <span className={`badge ${value}`}><i />{label(value)}</span>
}

export function Panel({ title, description, action, children, className = '', id, loading }:
  { title: string; description?: string; action?: ReactNode; children: ReactNode; className?: string; id?: string; loading?: boolean }) {
  return <section id={id} className={`panel ${className}`}>
    <header className="panel-heading"><div><h2>{title}</h2>{description && <p>{description}</p>}</div>{action}</header>
    <div className="panel-body" data-ready={loading === undefined ? undefined : !loading}>{children}</div>
  </section>
}

export function Pagination({ data, change }: { data: { page: number; page_size: number; total_items: number; total_pages: number }; change: (page: number) => void }) {
  const start = data.total_items ? (data.page - 1) * data.page_size + 1 : 0
  const beyondResults = data.page > data.total_pages && data.total_pages > 0
  return <div className="pagination">
    <span aria-live="polite">{beyondResults ? 'Page unavailable' : `${start}–${Math.min(data.page * data.page_size, data.total_items)} of ${data.total_items}`}</span>
    <div><button type="button" className="icon-button" aria-label="Previous page" disabled={data.page <= 1} onClick={() => change(Math.min(data.page - 1, Math.max(1, data.total_pages)))}><ChevronLeft size={16} /></button>
    <button type="button" className="icon-button" aria-label="Next page" disabled={data.page >= data.total_pages} onClick={() => change(data.page + 1)}><ChevronRight size={16} /></button></div>
  </div>
}

export function useScopedPage(scope: string) {
  const [selection, setSelection] = useState({ scope, page: 1 })
  if (selection.scope !== scope) setSelection({ scope, page: 1 })
  return [selection.scope === scope ? selection.page : 1, (page: number) => setSelection({ scope, page })] as const
}

export function FilterBar({ health, filters, setFilters }: {
  health: Payload<'health'>; filters: Filters; setFilters: (filters: Filters) => void
}) {
  const [draft, setDraft] = useState(filters)
  const dirty = Object.keys(draft).some(key => draft[key as keyof Filters] !== filters[key as keyof Filters])
  const apply = (event: FormEvent) => {
    event.preventDefault()
    if (dirty) setFilters(draft)
  }
  const reset = () => {
    const next = { start_date: health.reporting_start, end_date: health.reporting_end, service: '', region: '' }
    setDraft(next)
    setFilters(next)
  }
  return <form className="filters filter-controls" aria-label="Dashboard filters" onSubmit={apply}>
      <label>Service<select value={draft.service} onChange={event => setDraft({ ...draft, service: event.target.value })}>
        <option value="">All services</option>{health.services.map(service => <option key={service}>{service}</option>)}
      </select></label>
      <label>Region<select value={draft.region} onChange={event => setDraft({ ...draft, region: event.target.value })}>
        <option value="">All regions</option>{health.regions.map(region => <option key={region}>{region}</option>)}
      </select></label>
      <DateRange value={draft} min={health.reporting_start} max={health.reporting_end}
        onChange={range => setDraft({ ...draft, ...range })} />
      <div className="filter-actions">
        <button className="button primary" type="submit" aria-disabled={!dirty}>Apply Filter</button>
        <button className="button" type="button" onClick={reset}><RotateCcw size={14} /> Reset</button>
      </div>
  </form>
}

export function ReportingPeriod({ health }: { health: Payload<'health'> }) {
  return <div className="reporting"><p><CalendarDays size={16} /> {periodLabel(health.reporting_start, health.reporting_end)}</p>
    <span><Database size={13} /> Static dataset · {health.dataset_records} source rows</span></div>
}

export function DatasetGate({ children }: { children: (health: Payload<'health'>) => ReactNode }) {
  const query = useQuery(api('health'))
  return query.data ? children(query.data) : <Feedback shape="dashboard" pending={query.isPending} error={query.error} retry={query.refetch} />
}
