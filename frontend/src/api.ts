import type { Place, Plan, TripRequest } from './types'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(path, init)
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new Error('Could not reach the server. Check your connection and try again.', { cause: error })
  }
  const body = await response.json().catch(() => null)
  if (response.status === 429) throw new Error('Too many requests. Wait a minute and try again.')
  if (!response.ok || !body) throw new Error(body?.detail ?? 'Something went wrong. Try again shortly.')
  return body
}

export async function searchPlaces(text: string, signal: AbortSignal): Promise<Place[]> {
  const { places } = await request<{ places: Place[] }>(`/api/geocode?q=${encodeURIComponent(text)}`, { signal })
  return places
}

export function planTrip(trip: TripRequest, signal: AbortSignal): Promise<Plan> {
  return request('/api/plan', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(trip),
    signal,
  })
}
