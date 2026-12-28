import { duration, localTime, miles } from '../format'
import { LEVELS } from '../risk'
import type { Route } from '../types'

interface Props {
  route: Route
  selected: boolean
  recommended: boolean
  onSelect: () => void
}

export function RouteCard({ route, selected, recommended, onSelect }: Props) {
  const risky = route.miles_by_level.map((value, level) => ({ value, level })).filter(({ value, level }) => level > 0 && value > 0)
  return (
    <button type="button" className="card" aria-pressed={selected} onClick={onSelect}>
      <span className="card-top">
        <span className="card-name">{route.name}</span>
        {recommended && <span className="tag">Recommended</span>}
        {!route.passable && <span className="tag blocked">No Travel</span>}
      </span>
      <span className="card-main">
        <strong>{duration(route.seconds)}</strong>
        <span>{miles(route.miles)}</span>
        <span>Arrives {localTime(route.arrival, route.arrival_timezone)}</span>
      </span>
      <RiskStrip route={route} />
      <span className="card-risk">
        {risky.length
          ? risky.reverse().map(({ value, level }) => (
              <span key={level} style={{ color: LEVELS[level].ink }}>
                {miles(value)} {LEVELS[level].name}
              </span>
            ))
          : 'Low risk all the way'}
        <span className="muted">Average risk {route.average_risk.toFixed(1)} of 4</span>
      </span>
    </button>
  )
}

/** The road from start to finish, coloured by the risk at the time the truck gets there. */
function RiskStrip({ route }: { route: Route }) {
  const { checkpoints } = route
  return (
    <span className="strip" aria-hidden="true">
      {checkpoints.map((checkpoint, i) => {
        const before = checkpoints[i - 1]?.mile ?? checkpoint.mile
        const after = checkpoints[i + 1]?.mile ?? checkpoint.mile
        return <span key={i} style={{ flexGrow: (after - before) / 2, background: LEVELS[checkpoint.level].color }} />
      })}
    </span>
  )
}
