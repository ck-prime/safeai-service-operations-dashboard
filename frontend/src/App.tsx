import { useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Activity, ArrowUpRight, ChartNoAxesCombined, Database, Gauge, LayoutDashboard, RefreshCw,
  Moon, Server, ShieldAlert, Sun, TriangleAlert, Wallet,
} from 'lucide-react'
import { useEffect, useLayoutEffect, useState } from 'react'
import { api, type Filters, type Payload, type Service } from './api'
import { UsageChart } from './charts'
import { DatasetGate, Feedback, FilterBar, ReportingPeriod } from './components'
import { format, periodLabel } from './format'
import { AlertsPanel, QualityPanel } from './insights'
import { ServiceDetails, ServiceTable } from './services'

const navigation = [
  ['overview', 'Overview', LayoutDashboard], ['services', 'Services', Server],
  ['alerts', 'Alerts', ShieldAlert], ['quality', 'Data quality', Database],
] as const

function Kpis({ filters }: { filters: Filters }) {
  const query = useQuery(api('overview', filters))
  if (query.isPending) return <div className="kpi-grid" role="status">
    <span className="sr-only">Loading data…</span>
    {Array.from({ length: 4 }, (_, index) => <div className="kpi panel kpi-placeholder" key={index} aria-hidden="true">
      <i /><i /><i /><i />
    </div>)}
  </div>
  if (!query.data) return <div className="panel"><Feedback pending={false} error={query.error} retry={query.refetch} /></div>
  const { metrics, comparison, expected_observations } = query.data
  const context = (value: number | null | undefined, unit: string, status?: string) => {
    if (value != null) return `${value > 0 ? '+' : ''}${format(value, unit)} vs prior period`
    if (status === 'zero_baseline') return 'Prior period baseline is zero'
    return comparison ? 'Prior comparison unavailable' : 'Equal-length prior period unavailable'
  }
  const cards = [
    { title: 'Total requests', value: format(metrics.total_requests), detail: context(comparison?.requests_change_percent, '%', comparison?.requests_status),
      Icon: ChartNoAxesCombined, color: 'blue', formula: 'Sum of valid request counts in the selected period.' },
    { title: 'Overall error rate', value: format(metrics.error_rate_percent, '%'), detail: context(comparison?.error_rate_change_pp, 'pp'),
      Icon: Gauge, color: 'purple', coverage: metrics.error_rate_observation_count, formula: 'Valid paired errors divided by paired requests, multiplied by 100.' },
    { title: 'Total valid cost', value: format(metrics.total_cost_usd, 'USD'), detail: context(comparison?.cost_change_percent, '%', comparison?.cost_status),
      Icon: Wallet, color: 'teal', coverage: metrics.cost_observation_count, formula: 'Sum of valid non-negative USD costs in the selected period.' },
    { title: 'Services requiring attention', value: format(query.data.services_requiring_attention),
      detail: query.data.services_insufficient_data ? `${query.data.services_insufficient_data} with insufficient data` : 'Warning or critical health',
      Icon: TriangleAlert, color: 'amber', formula: 'Distinct services with a warning or critical health rule in at least one region.' },
  ]
  return <div className="kpi-grid results-ready">
    {cards.map(({ title, value, detail, Icon, color, formula, coverage }) => <article className="kpi panel" key={title}>
      <div className="kpi-head"><span className={`kpi-icon ${color}`}><Icon size={19} /></span>
        <details className="formula"><summary aria-label={`How ${title.toLowerCase()} is calculated`}>?</summary><p>{formula}</p></details></div>
      <h2>{title}</h2><strong>{value}</strong><p>{detail}</p>
      {coverage != null && coverage < expected_observations &&
        <p>Coverage {coverage} of {expected_observations} service-region days</p>}
    </article>)}
  </div>
}

function Dashboard({ health }: { health: Payload<'health'> }) {
  const [filters, setFilters] = useState<Filters>({
    start_date: health.reporting_start, end_date: health.reporting_end, service: '', region: '',
  })
  const [selected, setSelected] = useState<Service | null>(null)
  const [refresh, setRefresh] = useState<'idle' | 'pending' | 'error' | 'done'>('idle')
  const client = useQueryClient()
  useEffect(() => {
    const section = window.location.hash.slice(1)
    if (section && section !== 'overview') document.getElementById(section)?.scrollIntoView()
  }, [])
  const refreshData = async () => {
    setRefresh('pending')
    client.removeQueries({ type: 'inactive' })
    try {
      await client.refetchQueries({ type: 'active' }, { throwOnError: true })
      setRefresh('done')
    } catch {
      setRefresh('error')
    }
  }
  return <>
    <div className="page-heading"><div><h1>Usage and health overview</h1>
      <p>Monitor traffic, service health, and spend across the reporting period.</p></div>
      <ReportingPeriod health={health} /></div>
    <div className="toolbar"><div><span className="live-dot" /> Selected dates
      <span className="toolbar-date">{periodLabel(filters.start_date, filters.end_date)}</span></div>
      <button className="button" type="button" disabled={refresh === 'pending'} onClick={() => void refreshData()}><RefreshCw size={14} /> Refresh</button></div>
    {refresh === 'error' && <p className="form-error" role="alert">Some panels could not refresh. Previously loaded data may be out of date.</p>}
    <span className="sr-only" role="status">{refresh === 'pending' ? 'Refreshing dashboard' : refresh === 'done' ? 'Dashboard refreshed' : ''}</span>
    <FilterBar health={health} filters={filters} setFilters={setFilters} />
    <Kpis filters={filters} />
    <div className="analysis-grid"><UsageChart filters={filters} /><AlertsPanel filters={filters} /></div>
    <ServiceTable filters={filters} open={setSelected} />
    <QualityPanel filters={filters} />
    {selected && <ServiceDetails item={selected} filters={filters} close={() => setSelected(null)} />}
    <footer className="footer"><span>SafeAI · Service Operations</span><span>Reporting dataset · {periodLabel(health.reporting_start, health.reporting_end)}</span></footer>
  </>
}

export default function App() {
  const [active, setActive] = useState(() => window.location.hash.slice(1) || 'overview')
  const [theme, setTheme] = useState<'light' | 'dark'>(() => {
    const saved = document.documentElement.dataset.theme
    if (saved === 'light' || saved === 'dark') return saved
    return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
  })
  useLayoutEffect(() => {
    document.documentElement.dataset.theme = theme
  }, [theme])
  const toggleTheme = () => {
    const next = theme === 'dark' ? 'light' : 'dark'
    setTheme(next)
    try { localStorage.setItem('safeai-theme', next) } catch { /* The theme still applies for this visit. */ }
  }
  useEffect(() => {
    const update = () => setActive(window.location.hash.slice(1) || 'overview')
    window.addEventListener('hashchange', update)
    return () => window.removeEventListener('hashchange', update)
  }, [])
  return <div className="app-shell">
    <a href="#overview" className="skip-link">Skip to dashboard</a>
    <aside className="sidebar">
      <a className="brand" href="#overview" onClick={() => setActive('overview')}><span className="brand-icon"><Activity size={23} /></span>
        <span><strong>Service Operations</strong><small>SafeAI Analytics</small></span></a>
      <nav aria-label="Dashboard sections">{navigation.map(([id, name, Icon]) =>
        <a className={active === id ? 'active' : ''} aria-current={active === id ? 'location' : undefined} key={id}
          href={`#${id}`} onClick={() => setActive(id)}><Icon size={17} /><span>{name}</span></a>)}</nav>
      <button className="theme-toggle" type="button" aria-label="Dark mode" aria-pressed={theme === 'dark'} onClick={toggleTheme}>
        {theme === 'dark' ? <Sun size={16} aria-hidden="true" /> : <Moon size={16} aria-hidden="true" />} <span>Dark mode</span>
      </button>
      <a className="api-link" href={import.meta.env.VITE_API_DOCS_URL || '/docs'} target="_blank" rel="noreferrer">
        API reference <ArrowUpRight size={14} /></a>
    </aside>
    <main id="overview" className="workspace" tabIndex={-1}><DatasetGate>{health =>
      <Dashboard key={JSON.stringify([health.reporting_start, health.reporting_end, health.services, health.regions])} health={health} />
    }</DatasetGate></main>
  </div>
}
