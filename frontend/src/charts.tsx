import { useQuery } from '@tanstack/react-query'
import { Activity, ChartNoAxesCombined } from 'lucide-react'
import { useId, useState } from 'react'
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api, type Filters, type Metric, type Point } from './api'
import { Feedback, Panel } from './components'
import { compactNumber, dayLabel, format } from './format'

const metrics: Record<Metric, string> = {
  requests: 'Requests', error_rate: 'Error rate', cost: 'Cost', p95: 'Daily p95', errors: 'Errors',
}

function Chart({ points, metric, unit }: { points: Point[]; metric: Metric; unit: string }) {
  const id = useId().replaceAll(':', '')
  const data = points.map(point => ({ ...point, rawValue: point.value, value: point.value === null ? null : Number(point.value) }))
  const gaps = data.filter(point => point.status === 'unavailable').length
  const partial = data.filter(point => point.status === 'partial').length
  const hasValues = data.some(point => point.value !== null)

  return <>
    {hasValues ? <div className="chart" role="group" aria-label={`${metrics[metric]} by date. Daily values and coverage are available in the table below.`}>
      <ResponsiveContainer width="100%" height="100%" minWidth={0}>
        <AreaChart data={data} margin={{ top: 12, right: 18, left: 2, bottom: 0 }} accessibilityLayer>
          <defs><linearGradient id={id} x1="0" x2="0" y1="0" y2="1">
            <stop offset="0%" stopColor="var(--chart-line)" stopOpacity={0.24} />
            <stop offset="100%" stopColor="var(--chart-line)" stopOpacity={0.025} />
          </linearGradient></defs>
          <CartesianGrid vertical={false} stroke="var(--border)" strokeDasharray="4 4" />
          <XAxis dataKey="date" tickFormatter={value => dayLabel(value)} axisLine={false} tickLine={false}
            tick={{ fill: 'var(--muted)', fontSize: 11 }} minTickGap={26} tickMargin={10} />
          <YAxis width={53} axisLine={false} tickLine={false} tick={{ fill: 'var(--muted)', fontSize: 11 }}
            tickFormatter={value => unit === '%' ? format(value, unit) : compactNumber(value)} />
          <Tooltip labelFormatter={value => dayLabel(String(value), true)}
            formatter={(value, _name, item) => [format(item.payload?.rawValue ?? Number(value), unit), metrics[metric]]}
            contentStyle={{ borderRadius: 10, borderColor: 'var(--border)', background: 'var(--surface)', color: 'var(--text)', fontSize: 13 }}
            labelStyle={{ fontWeight: 700, marginBottom: 5 }} />
          <Area type="linear" dataKey="value" stroke="var(--chart-line)" strokeWidth={2.3} fill={`url(#${id})`}
            connectNulls={false} isAnimationActive={false}
            dot={data.filter(point => point.value !== null).length === 1 ? { r: 4 } : false} />
        </AreaChart>
      </ResponsiveContainer>
    </div> : <div className="state"><ChartNoAxesCombined size={20} />
      <strong>No observations</strong><span>There are no valid values for these filters and dates.</span></div>}
    <div className="chart-foot"><span className="legend"><i />{metrics[metric]}</span>
      <span>{gaps} unavailable · {partial} partial {partial === 1 ? 'day' : 'days'}</span></div>
    <details className="data-details"><summary>View daily values</summary>
      <div className="table-scroll" tabIndex={0} role="region" aria-label={`Daily ${metrics[metric].toLowerCase()} table`}><table><thead><tr><th scope="col">Date</th><th scope="col">{metrics[metric]}</th><th scope="col">Coverage</th></tr></thead>
        <tbody>{points.map(point => <tr key={point.date}><td>{dayLabel(point.date)}</td><td>{format(point.value, unit)}</td>
          <td>{point.status} · {point.observation_count}</td></tr>)}</tbody>
      </table></div>
    </details>
  </>
}

export function UsageChart({ filters }: { filters: Filters }) {
  const [metric, setMetric] = useState<Metric>('requests')
  const query = useQuery(api('timeseries', { ...filters, metric }))
  return <Panel className="usage-panel" title="Usage trends" description="Daily activity across your selected filters" loading={query.isPending}
    action={<label className="sr-only-wrap"><span className="sr-only">Chart metric</span>
      <select value={metric} onChange={event => setMetric(event.target.value as Metric)}>
        {(['requests', 'error_rate', 'errors', 'cost'] as const).map(value => <option key={value} value={value}>{metrics[value]}</option>)}
      </select></label>}>
    {query.data ? <Chart points={query.data.items} metric={metric} unit={query.data.unit} />
      : <Feedback shape="chart" pending={query.isPending} error={query.error} retry={query.refetch} />}
  </Panel>
}

export function ServiceChart({ filters }: { filters: Filters }) {
  const [metric, setMetric] = useState<Metric>('requests')
  const query = useQuery(api('timeseries', { ...filters, metric }))
  return <Panel title="Daily service metrics" loading={query.isPending} action={<Activity size={18} />}>
    <div className="metric-tabs" role="group" aria-label="Daily service metric">
      {(['requests', 'error_rate', 'p95', 'cost'] as const).map(value =>
        <button key={value} type="button" aria-pressed={value === metric} onClick={() => setMetric(value)}>{metrics[value]}</button>)}
    </div>
    {query.data ? <Chart points={query.data.items} metric={metric} unit={query.data.unit} />
      : <Feedback shape="chart" pending={query.isPending} error={query.error} retry={query.refetch} />}
  </Panel>
}
