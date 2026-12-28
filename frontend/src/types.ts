/** The shape of the API's answers. Times are epoch seconds. */
export type Level = 0 | 1 | 2 | 3 | 4
export type Metric = 'risk' | 'wind' | 'rain' | 'snow'

export interface Place {
  label: string
  lat: number
  lon: number
}

export interface TripRequest {
  origin: Place
  destination: Place
  departure: string
  load_lb: number
  interval_mi: number
}

export interface Checkpoint {
  mile: number
  lat: number
  lon: number
  eta: number
  timezone: string
  wind: number
  gust: number
  rain: number
  snow: number
  level: Level
  causes: string[]
  load_rule: string | null
}

export interface Route {
  rank: number
  name: string
  miles: number
  seconds: number
  arrival: number
  arrival_timezone: string
  passable: boolean
  miles_by_level: number[]
  average_risk: number
  checkpoints: Checkpoint[]
  segments: { level: Level; coordinates: [number, number][] }[]
  track: [seconds: number, lon: number, lat: number][]
}

export type HeatPoint = { lat: number; lon: number } & Record<Metric, number[]>

export interface Heatmap {
  start: number
  hours: number
  points: HeatPoint[]
}

export interface Plan {
  trip: { departure: number; timezone: string; load_lb: number; interval_mi: number }
  recommendation: { safe: boolean; reason: string }
  notices: string[]
  routes: Route[]
  heatmap: Heatmap
}
