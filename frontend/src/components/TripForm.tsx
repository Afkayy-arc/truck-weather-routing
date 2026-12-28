import { useState } from 'react'

import { hoursFromNow } from '../format'
import type { Place, TripRequest } from '../types'
import { PlaceInput } from './PlaceInput'

const place = (label: string, lat: number, lon: number): Place => ({ label, lat, lon })
const EXAMPLES: { name: string; origin: Place; destination: Place }[] = [
  {
    name: 'Chicago to Denver',
    origin: place('Chicago, Illinois', 41.8756, -87.6244),
    destination: place('Denver, Colorado', 39.7392, -104.9849),
  },
  {
    name: 'Buffalo to Cleveland',
    origin: place('Buffalo, New York', 42.8867, -78.8784),
    destination: place('Cleveland, Ohio', 41.4997, -81.6937),
  },
  {
    name: 'Cheyenne to Salt Lake City',
    origin: place('Cheyenne, Wyoming', 41.14, -104.8203),
    destination: place('Salt Lake City, Utah', 40.7596, -111.8868),
  },
]

interface Props {
  busy: boolean
  onSubmit: (trip: TripRequest) => void
}

export function TripForm({ busy, onSubmit }: Props) {
  const [origin, setOrigin] = useState<Place | null>(null)
  const [destination, setDestination] = useState<Place | null>(null)
  // Four hours ahead is still in the future when the origin is across the US from the user.
  const [departure, setDeparture] = useState(() => hoursFromNow(4))
  const [load, setLoad] = useState('42000')
  const [interval, setInterval] = useState(25)
  const [missing, setMissing] = useState('')

  function submit(from = origin, to = destination) {
    if (!from || !to) return setMissing('Pick the origin and destination from the suggestions.')
    if (!load || !departure) return setMissing('Enter the departure time and the load weight.')
    setMissing('')
    onSubmit({ origin: from, destination: to, departure, load_lb: Number(load), interval_mi: interval })
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault()
        submit()
      }}
    >
      <PlaceInput label="Origin" placeholder="City or address" value={origin} onChange={setOrigin} />
      <PlaceInput label="Destination" placeholder="City or address" value={destination} onChange={setDestination} />
      <div className="pair">
        <div className="field">
          <label htmlFor="departure">Departure (origin time)</label>
          <input id="departure" type="datetime-local" required value={departure} onChange={(e) => setDeparture(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="load">Load weight (lb)</label>
          <input id="load" type="number" inputMode="numeric" required min={0} max={80000} step={1} value={load} onChange={(e) => setLoad(e.target.value)} />
        </div>
      </div>
      <fieldset className="choices">
        <legend>Check the weather every</legend>
        {[10, 25, 50].map((miles) => (
          <label key={miles}>
            <input type="radio" name="interval" checked={interval === miles} onChange={() => setInterval(miles)} />
            <span>{miles} mi</span>
          </label>
        ))}
      </fieldset>
      {missing && <p className="error" role="alert">{missing}</p>}
      <button className="primary" disabled={busy}>{busy ? 'Comparing routes…' : 'Compare routes'}</button>
      <p className="examples">
        Try{' '}
        {EXAMPLES.map((example) => (
          <button
            type="button"
            key={example.name}
            disabled={busy}
            onClick={() => {
              setOrigin(example.origin)
              setDestination(example.destination)
              submit(example.origin, example.destination)
            }}
          >
            {example.name}
          </button>
        ))}
      </p>
    </form>
  )
}
