import { useEffect, useRef, useState } from 'react'

import { localTime } from '../format'
import { LEVELS, SCALES } from '../risk'
import type { Metric, Plan, Route } from '../types'

const HOURS_PER_SECOND = 4

interface Props {
  plan: Plan
  route: Route
  hour: number
  metric: Metric
  onHour: (hour: number) => void
  onMetric: (metric: Metric) => void
}

/** The 0 to 48 hour slider, the choice of heatmap, and its legend. */
export function Timeline({ plan, route, hour, metric, onHour, onMetric }: Props) {
  const [playing, setPlaying] = useState(false)
  const { hours, start } = plan.heatmap
  const latest = useRef(hour)
  useEffect(() => {
    latest.current = hour
  }, [hour])

  useEffect(() => {
    if (!playing) return
    let frame = 0
    let previous = performance.now()
    const step = (now: number) => {
      const next = latest.current + ((now - previous) / 1000) * HOURS_PER_SECOND
      previous = now
      latest.current = Math.min(next, hours)
      onHour(latest.current)
      if (next >= hours) return setPlaying(false)
      frame = requestAnimationFrame(step)
    }
    frame = requestAnimationFrame(step)
    return () => cancelAnimationFrame(frame)
  }, [playing, hours, onHour])

  const { stops, unit } = SCALES[metric]
  const time = localTime(start + hour * 3600, plan.trip.timezone)
  const driving = Math.min((route.seconds / 3600 / hours) * 100, 100)
  return (
    <section className="timeline" aria-label="Forecast time">
      <div className="timeline-top">
        <p className="now">
          <strong>+{Math.floor(hour)} h</strong> {time}
        </p>
        <div className="metrics" role="group" aria-label="Heatmap shows">
          {(Object.keys(SCALES) as Metric[]).map((name) => (
            <button type="button" key={name} aria-pressed={name === metric} onClick={() => onMetric(name)}>
              {SCALES[name].label}
            </button>
          ))}
        </div>
      </div>
      <div className="slider">
        <button
          type="button"
          className="play"
          aria-label={playing ? 'Pause' : 'Play the forecast'}
          onClick={() => {
            if (!playing && hour >= hours) onHour(0)
            if (!playing && hour >= hours) latest.current = 0
            setPlaying(!playing)
          }}
        >
          <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
            <path fill="currentColor" d={playing ? 'M3 2h4v12H3zM9 2h4v12H9z' : 'M4 2l10 6-10 6z'} />
          </svg>
        </button>
        <div className="track">
          <input
            type="range"
            min={0}
            max={hours}
            step={0.25}
            value={hour}
            aria-label="Hours after departure"
            aria-valuetext={`${Math.floor(hour)} hours after departure, ${time}`}
            onChange={(event) => {
              setPlaying(false)
              onHour(Number(event.target.value))
            }}
          />
          <span className="driving" style={{ width: `${driving}%` }} title="While the truck is on the selected route" />
          <span className="ticks" aria-hidden="true">
            {[0, 12, 24, 36, 48].map((tick) => <span key={tick}>{tick} h</span>)}
          </span>
        </div>
      </div>
      <ul className="legend">
        {LEVELS.map(({ name, color }, level) => (
          <li key={name}>
            <i style={{ background: color }} />
            {name}
            {unit && <span className="muted">{level ? `${stops[level]}+` : `under ${stops[1]}`}</span>}
          </li>
        ))}
        {unit && <li className="muted">{unit}</li>}
      </ul>
    </section>
  )
}
