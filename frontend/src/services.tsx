import { useQuery } from '@tanstack/react-query'
import { ArrowDown, ArrowDownUp, ArrowRight, ArrowUp, Server, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api, type Filters, type Service } from './api'
import { ServiceChart } from './charts'
import { Badge, Feedback, Pagination, Panel, useScopedPage } from './components'
import { dayLabel, format, label } from './format'
import { QualityPanel } from './insights'

const columns = [
  ['service', 'Service'], ['region', 'Region'], ['total_requests', 'Requests'], ['total_errors', 'Errors'],
  ['error_rate_percent', 'Error rate'], ['latest_p95_ms', 'Latest p95'], ['total_cost_usd', 'Valid cost'], ['status', 'Health'],
] as const

export function ServiceTable({ filters, open }: { filters: Filters; open: (service: Service) => void }) {
  const [sort, setSort] = useState<{ key: typeof columns[number][0]; order: 'asc' | 'desc' }>({ key: 'total_requests', order: 'desc' })
  const [page, setPage] = useScopedPage(JSON.stringify(filters))
  const query = useQuery(api('services', { ...filters, page, page_size: 6, sort_by: sort.key, sort_order: sort.order }))
  return <Panel id="services" title="Service performance" loading={query.isPending} description="Period totals and latest observed latency"
    action={query.data && <span className="subtle-pill"><Server size={14} /> {query.data.total} service-region pairs</span>}>
    {query.data ? <>
      {query.data.items.length ? <div className="table-scroll" tabIndex={0} role="region" aria-label="Service performance table"><table>
        <thead><tr>{columns.map(([key, name]) => {
          const active = sort.key === key
          const Icon = active ? (sort.order === 'asc' ? ArrowUp : ArrowDown) : ArrowDownUp
          return <th key={key} scope="col" aria-sort={active ? (sort.order === 'asc' ? 'ascending' : 'descending') : undefined}>
            <button type="button" onClick={() => { setSort({ key, order: active && sort.order === 'asc' ? 'desc' : 'asc' }); setPage(1) }}>
              {name}<Icon size={12} /></button></th>
        })}<th scope="col" aria-label="Service details" /></tr></thead>
        <tbody>{query.data.items.map(item => <tr key={JSON.stringify([item.service, item.region])}>
          <th scope="row"><button type="button" className="service-link" onClick={() => open(item)}>
            <span className="service-icon"><Server size={14} /></span>{item.service}</button></th>
          <td>{item.region}</td><td>{format(item.total_requests)}</td><td>{format(item.total_errors)}</td>
          <td>{format(item.error_rate_percent, '%')}</td><td>{format(item.latest_p95_ms, 'ms')}
            {item.latest_p95_date && item.latest_p95_date !== filters.end_date && <small className="block">{dayLabel(item.latest_p95_date)}</small>}</td>
          <td>{format(item.total_cost_usd, 'USD')}</td><td><Badge value={item.status} /></td>
          <td><button type="button" className="icon-button row-open" aria-label={`View ${item.service} details in ${item.region}`} onClick={() => open(item)}><ArrowRight size={15} /></button></td>
      </tr>)}</tbody></table></div> : <div className="state"><Server size={20} /><strong>{query.data.total ? 'No services on this page' : 'No services match these filters'}</strong></div>}
      {query.data.total > 0 && <Pagination data={query.data.pagination} change={setPage} />}
    </> : <Feedback pending={query.isPending} error={query.error} retry={query.refetch} />}
  </Panel>
}

export function ServiceDetails({ item, filters, close }: { item: Service; filters: Filters; close: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [showUsage, setShowUsage] = useState(false)
  useEffect(() => {
    const element = dialog.current
    const opener = document.activeElement
    element?.showModal()
    return () => {
      element?.close()
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus()
    }
  }, [])
  const detailFilters = { ...filters, service: item.service, region: item.region }
  return <dialog ref={dialog} className="service-dialog" onCancel={close} aria-labelledby="service-title">
    <div className="dialog-heading"><div><p>{item.region}</p><h2 id="service-title">{item.service}</h2></div>
      <button type="button" className="icon-button" onClick={close} aria-label="Close service details"><X size={19} /></button></div>
    <div className="dialog-body">
      <div className="detail-summary"><Badge value={item.status} />
        <ul>{item.reasons.map(reason => <li key={reason}>{reason}</li>)}</ul>
        <dl>
          <div><dt>Latest p95 {item.latest_p95_date ? `· ${dayLabel(item.latest_p95_date)}` : ''}</dt><dd>{format(item.latest_p95_ms, 'ms')}</dd></div>
          <div><dt>Mean daily p95</dt><dd>{format(item.mean_daily_p95_ms, 'ms')}</dd></div>
          <div><dt>Maximum daily p95</dt><dd>{format(item.max_daily_p95_ms, 'ms')}</dd></div>
          <div><dt>Rows without valid latency</dt><dd>{item.missing_latency_observations}</dd></div>
        </dl>
      </div>
      <ServiceChart filters={detailFilters} />
      <Panel title="Daily usage records" description="Validated source observations">
        <button className="button usage-toggle" type="button" aria-expanded={showUsage} onClick={() => setShowUsage(!showUsage)}>
          {showUsage ? 'Hide daily records' : 'Show daily records'}
        </button>
        {showUsage && <DailyRecords filters={detailFilters} />}
      </Panel>
      <QualityPanel filters={detailFilters} embedded />
    </div>
  </dialog>
}

function DailyRecords({ filters }: { filters: Filters }) {
  const [page, setPage] = useState(1)
  const query = useQuery(api('usage', { ...filters, page, page_size: 7 }))
  if (!query.data) return <Feedback pending={query.isPending} error={query.error} retry={query.refetch} />
  if (!query.data.items.length && !query.data.pagination.total_items) {
    return <div className="state"><strong>No usage records in this period</strong></div>
  }
  return <>
    <div className="table-scroll" tabIndex={0} role="region" aria-label="Daily usage records table"><table><thead><tr>
      {['Date', 'Requests', 'Errors', 'Error rate', 'Daily p95', 'Valid cost', 'Quality flags'].map(title =>
        <th key={title} scope="col">{title}</th>)}
    </tr></thead><tbody>{query.data.items.map(row => <tr key={row.date}>
      <th scope="row">{dayLabel(row.date)}</th><td>{format(row.requests)}</td><td>{format(row.errors)}</td>
      <td>{format(row.error_rate_percent, '%')}</td><td>{format(row.p95_ms, 'ms')}</td>
      <td>{format(row.cost_usd, 'USD')}</td><td>{row.quality_flags.map(label).join(', ') || '—'}</td>
    </tr>)}</tbody></table></div>
    <Pagination data={query.data.pagination} change={setPage} />
  </>
}
