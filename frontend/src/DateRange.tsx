import { CalendarDays, ChevronLeft, ChevronRight, X } from 'lucide-react'
import { useId, useRef, useState, type KeyboardEvent } from 'react'
import { dayLabel, periodLabel } from './format'

type Range = { start_date: string; end_date: string }
const weekdays = ['Su', 'Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa']
const keySteps: Partial<Record<string, number>> = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }
const parse = (day: string) => new Date(`${day}T00:00:00Z`)
const iso = (day: Date) => day.toISOString().slice(0, 10)
const monthStart = (day: string) => `${day.slice(0, 7)}-01`
const monthLabel = new Intl.DateTimeFormat('en-US', { month: 'long', year: 'numeric', timeZone: 'UTC' })

function shift(day: string, days: number) {
  const date = parse(day)
  date.setUTCDate(date.getUTCDate() + days)
  return iso(date)
}

function shiftMonth(month: string, amount: number) {
  const date = parse(month)
  date.setUTCMonth(date.getUTCMonth() + amount)
  return iso(date)
}

export function DateRange({ value, min, max, onChange }: {
  value: Range; min: string; max: string; onChange: (value: Range) => void
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const id = useId()
  const [month, setMonth] = useState(monthStart(value.start_date))
  const [anchor, setAnchor] = useState<string | null>(null)
  const [focusDay, setFocusDay] = useState(value.start_date)
  const start = parse(month)
  const offset = start.getUTCDay()
  const nextMonth = shiftMonth(month, 1)
  const monthEnd = parse(month)
  monthEnd.setUTCMonth(start.getUTCMonth() + 1, 0)
  const days = monthEnd.getUTCDate()
  const select = (day: string) => {
    if (!anchor) {
      setAnchor(day)
      return
    }
    const [start_date, end_date] = [anchor, day].sort()
    onChange({ start_date, end_date })
    setAnchor(null)
    dialog.current?.close()
  }
  const move = (event: KeyboardEvent<HTMLButtonElement>, day: string) => {
    const step = keySteps[event.key]
    if (step === undefined) return
    event.preventDefault()
    const next = shift(day, step)
    if (next < min || next > max) return
    setFocusDay(next)
    setMonth(monthStart(next))
    requestAnimationFrame(() => dialog.current?.querySelector<HTMLButtonElement>(`[data-day="${next}"]`)?.focus())
  }
  const changeMonth = (next: string) => {
    setMonth(next)
    setFocusDay(next < min ? min : next)
  }
  const open = () => {
    setAnchor(null)
    setMonth(monthStart(value.start_date))
    setFocusDay(value.start_date)
    dialog.current?.showModal()
    requestAnimationFrame(() => dialog.current?.querySelector<HTMLButtonElement>(`[data-day="${value.start_date}"]`)?.focus())
  }
  return <div className="range-field">
    <span id={`${id}-label`}>Date range</span>
    <button type="button" className="button range-trigger" aria-haspopup="dialog"
      aria-labelledby={`${id}-label ${id}-value`} onClick={open}>
      <CalendarDays size={16} aria-hidden="true" /><span id={`${id}-value`}>{periodLabel(value.start_date, value.end_date)}</span>
    </button>
    <dialog className="calendar-dialog" ref={dialog} aria-labelledby={`${id}-title`}>
      <header className="calendar-header">
        <h2 id={`${id}-title`}>Select date range</h2>
        <button type="button" className="icon-button" aria-label="Close calendar" onClick={() => dialog.current?.close()}><X size={16} /></button>
      </header>
      <div className="calendar-month">
        <button type="button" className="icon-button" aria-label="Previous month" disabled={month <= monthStart(min)}
          onClick={() => changeMonth(shiftMonth(month, -1))}><ChevronLeft size={16} /></button>
        <strong aria-live="polite">{monthLabel.format(start)}</strong>
        <button type="button" className="icon-button" aria-label="Next month" disabled={month >= monthStart(max)}
          onClick={() => changeMonth(nextMonth)}><ChevronRight size={16} /></button>
      </div>
      <div className="calendar-grid" role="group" aria-label="Calendar days">
        {weekdays.map(day => <span className="calendar-weekday" aria-hidden="true" key={day}>{day}</span>)}
        {Array.from({ length: offset }, (_, index) => <span key={`blank-${index}`} />)}
        {Array.from({ length: days }, (_, index) => {
          const day = shift(month, index)
          const endpoint = anchor ? day === anchor : day === value.start_date || day === value.end_date
          const inRange = !anchor && day >= value.start_date && day <= value.end_date
          return <button key={day} type="button" data-day={day} disabled={day < min || day > max}
            className={`calendar-day${inRange ? ' in-range' : ''}${endpoint ? ' endpoint' : ''}`}
            aria-label={dayLabel(day, true)} aria-pressed={endpoint || inRange}
            tabIndex={day === focusDay ? 0 : -1} onFocus={() => setFocusDay(day)}
            onKeyDown={event => move(event, day)} onClick={() => select(day)}>{index + 1}</button>
        })}
      </div>
      <p aria-live="polite">{anchor ? `${dayLabel(anchor)} selected. Choose the other date.` : 'Choose the first date, then the last.'}</p>
    </dialog>
  </div>
}
