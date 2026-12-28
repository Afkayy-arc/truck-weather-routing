import { memo, useEffect, useRef } from 'react'

import { localTime } from '../format'
import { LEVELS } from '../risk'
import type { Route } from '../types'

interface Props {
  route: Route
  active: number | null
  onSelect: (index: number) => void
}

/** Memoised, because the app re-renders on every frame while the forecast plays. */
export const CheckpointList = memo(function CheckpointList({ route, active, onSelect }: Props) {
  const current = useRef<HTMLTableRowElement>(null)
  useEffect(() => {
    current.current?.scrollIntoView({ block: 'nearest' })
  }, [active])

  return (
    <section className="checkpoints">
      <h2>Checkpoints, {route.name.replace('Via', 'via')}</h2>
      <table>
        <thead>
          <tr>
            <th scope="col">Mile</th>
            <th scope="col">Arrives</th>
            <th scope="col">Wind</th>
            <th scope="col">Rain</th>
            <th scope="col">Snow</th>
            <th scope="col">Risk</th>
          </tr>
        </thead>
        <tbody>
          {route.checkpoints.map((stop, i) => (
            <tr key={i} ref={i === active ? current : null} className={i === active ? 'active' : ''} onClick={() => onSelect(i)}>
              <td>
                <button type="button" aria-label={`Show mile ${Math.round(stop.mile)} on the map`}>{Math.round(stop.mile)}</button>
              </td>
              <td>{localTime(stop.eta, stop.timezone)}</td>
              <td className={stop.causes.includes('wind') ? 'cause' : ''}>{stop.wind}</td>
              <td className={stop.causes.includes('rain') ? 'cause' : ''}>{stop.rain || '0'}</td>
              <td className={stop.causes.includes('snow') ? 'cause' : ''}>{stop.snow || '0'}</td>
              <td style={{ color: LEVELS[stop.level].ink }}>
                <i style={{ background: LEVELS[stop.level].color }} />
                {LEVELS[stop.level].name}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="muted">Wind in mph, rain and snow in inches an hour, at the time the truck gets there. Times are local to each place.</p>
    </section>
  )
})
