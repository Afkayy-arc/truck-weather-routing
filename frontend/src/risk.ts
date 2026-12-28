import type { Checkpoint, Metric } from './types'

/** Names and colours only. The rules that decide a level live in the API (backend/planner/risk.py). */
export const LEVELS = [
  { name: 'Low', color: '#2f9e6e', ink: '#1c6e4b' },
  { name: 'Moderate', color: '#e9bd1c', ink: '#7a5d00' },
  { name: 'High', color: '#ee7a1a', ink: '#a44a00' },
  { name: 'Severe', color: '#d2202f', ink: '#b01524' },
  { name: 'No Travel', color: '#5c1a78', ink: '#5c1a78' },
] as const

/** Where each level starts, so wind, rain and snow share one colour scale with risk. */
export const SCALES: Record<Metric, { label: string; unit: string; stops: number[] }> = {
  risk: { label: 'Risk', unit: '', stops: [0, 1, 2, 3, 4] },
  wind: { label: 'Wind', unit: 'mph', stops: [0, 25, 35, 45, 55] },
  rain: { label: 'Rain', unit: 'in/hr', stops: [0, 0.1, 0.25, 0.5, 1] },
  snow: { label: 'Snow', unit: 'in/hr', stops: [0, 0.5, 1, 2, 3] },
}

/** Turns a reading into a position on the 0 to 4 colour scale. */
export function toScale(value: number, stops: number[]): number {
  if (value <= stops[0]) return 0
  for (let i = 1; i < stops.length; i++) {
    if (value < stops[i]) return i - 1 + (value - stops[i - 1]) / (stops[i] - stops[i - 1])
  }
  return stops.length - 1
}

export function causeText(checkpoint: Checkpoint): string {
  const { causes, wind, rain, snow } = checkpoint
  const readings: Record<string, string> = { wind: `wind ${wind} mph`, rain: `rain ${rain} in/hr`, snow: `snow ${snow} in/hr` }
  return causes.map((cause) => readings[cause]).join(', ')
}
