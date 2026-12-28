import { useCallback, useEffect, useRef, useState } from 'react'

import { planTrip } from './api'
import { CheckpointList } from './components/CheckpointList'
import { RouteCard } from './components/RouteCard'
import { Timeline } from './components/Timeline'
import { TripForm } from './components/TripForm'
import { MapView } from './map/MapView'
import type { Metric, Plan, TripRequest } from './types'

export function App() {
  const [plan, setPlan] = useState<Plan | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [selected, setSelected] = useState(1)
  const [checkpoint, setCheckpoint] = useState<number | null>(null)
  const [metric, setMetric] = useState<Metric>('risk')
  const [hour, setHour] = useState(0)
  const request = useRef<AbortController | null>(null)
  const results = useRef<HTMLElement>(null)
  useEffect(() => () => request.current?.abort(), [])
  useEffect(() => {
    if (plan) results.current?.focus()
  }, [plan])

  const selectRoute = useCallback((rank: number) => {
    setSelected(rank)
    setCheckpoint(null)
  }, [])

  const selectCheckpoint = useCallback((index: number | null, rank?: number) => {
    if (rank) setSelected(rank)
    setCheckpoint(index)
  }, [])

  async function submit(trip: TripRequest) {
    request.current?.abort()
    const controller = (request.current = new AbortController())
    setBusy(true)
    setError('')
    try {
      const next = await planTrip(trip, controller.signal)
      setPlan(next)
      selectRoute(1)
      setHour(0)
    } catch (problem) {
      if (controller.signal.aborted) return
      setPlan(null)
      setError((problem as Error).message)
    }
    setBusy(false)
  }

  const route = plan?.routes.find((r) => r.rank === selected)
  return (
    <div className={plan ? 'app planned' : 'app'}>
      <aside>
        <header>
          <h1>Truck Weather Routing</h1>
          <p>Three truck routes, ranked by the weather you will drive through.</p>
        </header>
        <TripForm busy={busy} onSubmit={submit} />
        {error && <p className="error" role="alert">{error}</p>}
        {plan && route && (
          <section className="results" ref={results} tabIndex={-1} aria-label="Routes" aria-busy={busy}>
            <div className={plan.recommendation.safe ? 'verdict' : 'verdict danger'}>
              <h2>{plan.recommendation.safe ? `Go ${plan.routes[0].name.replace('Via', 'via')}` : 'Do not travel at this time'}</h2>
              <p>{plan.recommendation.reason}</p>
            </div>
            {plan.notices.map((notice) => <p className="notice" key={notice}>{notice}</p>)}
            {plan.routes.map((r) => (
              <RouteCard
                key={r.rank}
                route={r}
                selected={r.rank === selected}
                recommended={r.rank === 1 && plan.recommendation.safe}
                onSelect={() => selectRoute(r.rank)}
              />
            ))}
            <CheckpointList route={route} active={checkpoint} onSelect={setCheckpoint} />
          </section>
        )}
      </aside>
      <main>
        <MapView
          plan={plan}
          selected={selected}
          checkpoint={checkpoint}
          metric={metric}
          hour={hour}
          onSelectRoute={selectRoute}
          onSelectCheckpoint={selectCheckpoint}
        />
        {plan && route && (
          <Timeline plan={plan} route={route} hour={hour} metric={metric} onHour={setHour} onMetric={setMetric} />
        )}
      </main>
    </div>
  )
}
