const numbers = new Intl.NumberFormat('en-US', { maximumFractionDigits: 2 })
const usd = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' })
const compact = new Intl.NumberFormat('en-US', { notation: 'compact', maximumFractionDigits: 1 })

export function format(value: number | string | null | undefined, unit = '') {
  if (value == null) return '—'
  // Modern Intl accepts numeric strings directly and retains precision before display rounding.
  const formatter = (unit === 'USD' ? usd : numbers).format as (value: number | string) => string
  if (unit === 'USD') return formatter(value)
  return formatter(value) + (unit === '%' ? '%' : unit ? ` ${unit}` : '')
}

export const compactNumber = (value: number) => compact.format(value)
export const label = (value: string) => value.replaceAll('_', ' ').replace(/^./, first => first.toUpperCase())
export const dayLabel = (value: string, full = false) => new Date(`${value}T00:00:00Z`).toLocaleDateString('en-US', {
  timeZone: 'UTC', month: 'short', day: 'numeric', ...(full ? { year: 'numeric' } : {}),
})

export function periodLabel(start: string, end: string) {
  return start === end ? dayLabel(start, true) : `${dayLabel(start, start.slice(0, 4) !== end.slice(0, 4))} – ${dayLabel(end, true)}`
}
