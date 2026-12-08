import { useQuery } from '@tanstack/react-query'
import { AlertTriangle, Database, ShieldCheck } from 'lucide-react'
import { useState } from 'react'
import { api, type Filters, type Severity } from './api'
import { Badge, Feedback, Pagination, Panel, useScopedPage } from './components'
import { dayLabel, format, label } from './format'

export function AlertsPanel({ filters }: { filters: Filters }) {
  const [severity, setSeverity] = useState<Severity | ''>('')
  const [expanded, setExpanded] = useState(false)
  const query = useQuery(api('alerts', { ...filters, severity }))
  const items = query.data?.items ?? []
  const shown = expanded ? items : items.slice(0, 3)
  return <Panel id="alerts" title="Operational alerts" loading={query.isPending} description={query.data ? `${query.data.total} findings in this view` : 'Thresholds and recent changes'}
    action={<select aria-label="Alert severity" value={severity} onChange={event => { setSeverity(event.target.value as Severity | ''); setExpanded(false) }}>
      <option value="">All severities</option><option value="critical">Critical</option>
      <option value="warning">Warning</option><option value="informational">Informational</option>
    </select>}>
    {!query.data && <Feedback shape="alerts" pending={query.isPending} error={query.error} retry={query.refetch} />}
    {query.data && !items.length && <div className="state"><ShieldCheck size={21} /><strong>No alerts match this view</strong>
      <span>Review service coverage in the performance table.</span></div>}
    <div className="alert-list">{shown.map(item => <details className="alert-item" key={item.alert_id}>
      <summary><span className={`alert-icon ${item.severity}`}><AlertTriangle size={15} /></span>
        <span className="alert-copy"><strong>{item.title}</strong><small>{item.service} · {format(item.observed_value, item.unit)}</small></span>
        <Badge value={item.severity} /></summary>
      <div className="alert-detail"><p>{item.description}</p>
        <p>Threshold {format(item.threshold, item.unit)} · {dayLabel(item.date)} · {item.region}</p>
        <p><b>Investigate</b> {item.recommendation}</p></div>
    </details>)}</div>
    {items.length > 3 && <button className="text-button alert-more" type="button" onClick={() => setExpanded(!expanded)}>
      {expanded ? 'Show fewer alerts' : `Show all ${items.length} alerts`}
    </button>}
  </Panel>
}

export function QualityPanel({ filters, embedded = false }: { filters: Filters; embedded?: boolean }) {
  const [category, setCategory] = useState('')
  const [page, setPage] = useScopedPage(JSON.stringify(filters))
  const query = useQuery(api('data-quality', { ...filters, page, page_size: 5, category }))
  const summary = query.data?.summary
  return <Panel id={embedded ? undefined : 'quality'} title="Data quality" loading={query.isPending} description="Source issues and their effect on reported metrics"
    action={<select aria-label="Finding category" value={category} onChange={event => { setCategory(event.target.value); setPage(1) }}>
      <option value="">All categories</option>
      {['exact_duplicate', 'conflicting_duplicate', 'missing_value', 'invalid_value', 'missing_observation', 'normalized_identity']
        .map(value => <option key={value} value={value}>{label(value)}</option>)}
    </select>}>
    {!query.data && <Feedback shape="quality" pending={query.isPending} error={query.error} retry={query.refetch} />}
    {summary && <div className="quality-stats">
      {([['Findings', summary.total_findings], ['Exact duplicates', summary.exact_duplicates],
        ['Conflicting duplicates', summary.conflicting_duplicates], ['Missing values', summary.missing_values],
        ['Invalid values', summary.invalid_values], ['Missing observations', summary.missing_observations]] as const)
        .map(([title, value]) => <div key={title}><strong>{value}</strong><span>{title}</span></div>)}
    </div>}
    {query.data?.items.length === 0 && <div className="state"><Database size={20} /><strong>No findings match this view</strong></div>}
    {query.data?.items.map(item => <details key={item.finding_id} className="finding">
      <summary><span><strong>{label(item.category)}{item.affected_field ? ` · ${item.affected_field}` : ''}</strong>
        <small>{[item.date && dayLabel(item.date), item.service, item.region].filter(Boolean).join(' · ')}</small></span>
        <Badge value={item.severity} /></summary>
      <div className="finding-detail"><p>{item.description}</p>
        <p><b>Impact</b> {item.analytical_impact}</p><p><b>Handling</b> {item.resolution_applied}</p>
        {item.original_records.length > 0 && <details><summary>Inspect source rows {item.source_rows.slice(0, item.original_records.length).join(', ')}</summary>
          {item.original_records_truncated && <p>Showing {item.original_records.length} of {item.source_rows.length} source rows.</p>}
          <pre>{JSON.stringify(item.original_records, null, 2)}</pre></details>}</div>
    </details>)}
    {query.data && query.data.pagination.total_items > 0 && (query.data.pagination.total_pages > 1 || page > 1) &&
      <Pagination data={query.data.pagination} change={setPage} />}
  </Panel>
}
