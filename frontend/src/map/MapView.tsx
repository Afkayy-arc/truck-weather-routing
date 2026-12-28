import * as maplibregl from 'maplibre-gl'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'
import { memo, useEffect, useRef, useState } from 'react'

import { duration, localTime, miles } from '../format'
import { causeText, LEVELS } from '../risk'
import type { Checkpoint, Metric, Plan, Route } from '../types'
import { HeatField } from './heatField'

maplibregl.setWorkerUrl(workerUrl)

const STYLE = 'https://tiles.openfreemap.org/styles/positron'
const LEVEL_COLOR: maplibregl.ExpressionSpecification = [
  'match', ['get', 'level'], ...LEVELS.flatMap(({ color }, level) => [level, color]), '#888',
] as unknown as maplibregl.ExpressionSpecification
const IS_SELECTED: maplibregl.ExpressionSpecification = ['==', ['get', 'rank'], ['global-state', 'selected']]

interface Props {
  plan: Plan | null
  selected: number // rank of the chosen route
  checkpoint: number | null
  metric: Metric
  hour: number
  onSelectRoute: (rank: number) => void
  onSelectCheckpoint: (index: number | null, rank?: number) => void
}

export const MapView = memo(function MapView(props: Props) {
  const { plan, selected, checkpoint, metric, hour } = props
  const container = useRef<HTMLDivElement>(null)
  const heat = useRef<HeatField | null>(null)
  const truck = useRef<maplibregl.Marker | null>(null)
  const [map, setMap] = useState<maplibregl.Map | null>(null)
  const [failed, setFailed] = useState(false)
  const route = plan?.routes.find((r) => r.rank === selected)

  const handlers = useRef(props)
  useEffect(() => {
    handlers.current = props
  })

  useEffect(() => {
    let instance: maplibregl.Map
    try {
      instance = new maplibregl.Map({
        container: container.current!,
        style: STYLE,
        bounds: [-124, 25, -67, 49],
        attributionControl: { compact: true },
        dragRotate: false,
        pitchWithRotate: false,
      })
    } catch {
      queueMicrotask(() => setFailed(true)) // no WebGL
      return
    }
    instance.touchZoomRotate.disableRotation()
    instance.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right')
    instance.on('load', () => {
      addLayers(instance)
      instance.on('click', (event) => {
        const box: [maplibregl.PointLike, maplibregl.PointLike] = [
          [event.point.x - 6, event.point.y - 6],
          [event.point.x + 6, event.point.y + 6],
        ]
        const hits = instance.queryRenderedFeatures(box, { layers: ['checkpoints', 'routes'] })
        const dots = hits.filter((hit) => hit.layer.id === 'checkpoints')
        const dot = dots.find((hit) => hit.properties.rank === handlers.current.selected) ?? dots[0]
        if (dot) return handlers.current.onSelectCheckpoint(dot.properties.index, dot.properties.rank)
        handlers.current.onSelectCheckpoint(null)
        if (hits[0]) handlers.current.onSelectRoute(hits[0].properties.rank)
      })
      for (const layer of ['checkpoints', 'routes']) {
        instance.on('mouseenter', layer, () => (instance.getCanvas().style.cursor = 'pointer'))
        instance.on('mouseleave', layer, () => (instance.getCanvas().style.cursor = ''))
      }
      setMap(instance)
    })
    return () => instance.remove()
  }, [])

  // A new plan: routes, end markers, heatmap, and a view that fits everything.
  useEffect(() => {
    if (!map || !plan) return
    const lines = plan.routes.flatMap(({ rank, segments }) =>
      segments.map(({ level, coordinates }) => feature('LineString', coordinates, { rank, level })),
    )
    setData(map, 'routes', lines)
    const dots = plan.routes.flatMap(({ rank, checkpoints }) =>
      checkpoints.map(({ lon, lat, level }, index) => feature('Point', [lon, lat], { rank, level, index })),
    )
    setData(map, 'checkpoints', dots)
    const labels = plan.routes.map((item) =>
      new maplibregl.Marker({ element: routeLabel(item, () => handlers.current.onSelectRoute(item.rank)) })
        .setLngLat(labelPosition(item, plan.routes))
        .addTo(map),
    )

    const field = new HeatField(plan.heatmap)
    heat.current = field
    map.addSource('heat', { type: 'canvas', canvas: field.canvas, coordinates: field.corners, animate: false })
    map.addLayer(
      { id: 'heat', type: 'raster', source: 'heat', paint: { 'raster-fade-duration': 0, 'raster-resampling': 'linear' } },
      firstLabel(map),
    )

    const { checkpoints } = plan.routes[0]
    const ends = [checkpoints[0], checkpoints[checkpoints.length - 1]].map(({ lon, lat }, i) =>
      new maplibregl.Marker({ element: badge(i ? 'B' : 'A'), anchor: 'bottom' }).setLngLat([lon, lat]).addTo(map),
    )
    const bounds = new maplibregl.LngLatBounds()
    lines.forEach((line) => (line.geometry.coordinates as [number, number][]).forEach((point) => bounds.extend(point)))
    map.fitBounds(bounds, { padding: { top: 60, right: 60, bottom: 60, left: 50 }, duration: 700 })

    return () => {
      ;[...ends, ...labels, truck.current].forEach((marker) => marker?.remove())
      if (!map.style) return // the map itself was removed
      setData(map, 'routes', [])
      setData(map, 'checkpoints', [])
      map.removeLayer('heat')
      map.removeSource('heat')
      heat.current = null
    }
  }, [map, plan])

  useEffect(() => {
    if (!map || !route) return
    map.setGlobalStateProperty('selected', route.rank)
    container.current?.querySelectorAll<HTMLElement>('.route-label').forEach((label) => {
      label.setAttribute('aria-pressed', String(label.dataset.rank === String(route.rank)))
    })
  }, [map, route])

  // The slider: repaint the heatmap and move the truck.
  useEffect(() => {
    if (!map || !heat.current) return
    heat.current.draw(metric, hour)
    const source = map.getSource<maplibregl.CanvasSource>('heat')
    source?.play()
    source?.pause() // uploads this one frame, so the map can rest when the slider is still
    map.triggerRepaint()
  }, [map, plan, metric, hour])

  useEffect(() => {
    if (!map || !route) return
    truck.current ??= new maplibregl.Marker({ element: truckIcon() })
    truck.current.setLngLat(positionAt(route, hour * 3600)).addTo(map)
  }, [map, route, hour])

  useEffect(() => {
    const stop = checkpoint === null ? undefined : route?.checkpoints[checkpoint]
    if (!map || !stop) return
    const popup = new maplibregl.Popup({ offset: 12, closeButton: false, closeOnClick: false, maxWidth: '260px' })
      .setLngLat([stop.lon, stop.lat])
      .setDOMContent(popupContent(stop))
      .addTo(map)
    if (!map.getBounds().contains([stop.lon, stop.lat])) map.easeTo({ center: [stop.lon, stop.lat] })
    return () => void popup.remove()
  }, [map, route, checkpoint])

  return (
    <div className="map" ref={container} role="region" aria-label="Route map">
      {failed && <p className="map-error">This browser cannot draw the map. Route details still work in the panel.</p>}
    </div>
  )
})

function addLayers(map: maplibregl.Map) {
  const empty: GeoJSON.FeatureCollection = { type: 'FeatureCollection', features: [] }
  map.setGlobalStateProperty('selected', 1)
  map.addSource('routes', { type: 'geojson', data: empty })
  map.addSource('checkpoints', { type: 'geojson', data: empty })
  const line = { 'line-cap': 'round', 'line-join': 'round' } as const
  const order: maplibregl.ExpressionSpecification = ['case', IS_SELECTED, 1, 0]
  map.addLayer({
    id: 'route-casing',
    type: 'line',
    source: 'routes',
    layout: line,
    paint: { 'line-color': ['case', IS_SELECTED, '#16324a', '#ffffff'], 'line-width': ['case', IS_SELECTED, 9, 6], 'line-opacity': 0.9 },
  })
  map.addLayer({
    id: 'routes',
    type: 'line',
    source: 'routes',
    layout: { ...line, 'line-sort-key': order },
    paint: { 'line-color': LEVEL_COLOR, 'line-width': ['case', IS_SELECTED, 5, 3], 'line-opacity': ['case', IS_SELECTED, 1, 0.75] },
  })
  map.addLayer({
    id: 'checkpoints',
    type: 'circle',
    source: 'checkpoints',
    layout: { 'circle-sort-key': order },
    paint: {
      'circle-color': LEVEL_COLOR,
      'circle-radius': ['interpolate', ['linear'], ['zoom'], 4, ['case', IS_SELECTED, 3.5, 2], 8, ['case', IS_SELECTED, 7, 4.5]],
      'circle-stroke-color': '#ffffff',
      'circle-stroke-width': ['case', IS_SELECTED, 2, 1],
    },
  })
}

function feature<T extends 'Point' | 'LineString'>(type: T, coordinates: unknown, properties: Record<string, number>) {
  return { type: 'Feature', geometry: { type, coordinates }, properties } as GeoJSON.Feature<GeoJSON.LineString>
}

function setData(map: maplibregl.Map, source: string, features: GeoJSON.Feature[]) {
  map.getSource<maplibregl.GeoJSONSource>(source)?.setData({ type: 'FeatureCollection', features })
}

/** The heatmap goes under place names and under our own routes. */
function firstLabel(map: maplibregl.Map) {
  return map.getStyle().layers.find((layer) => layer.type === 'symbol')?.id ?? 'route-casing'
}

export function positionAt({ track }: Pick<Route, 'track'>, seconds: number): [number, number] {
  const next = track.findIndex(([time]) => time >= seconds)
  if (next === 0) return [track[0][1], track[0][2]]
  if (next < 0) return [track[track.length - 1][1], track[track.length - 1][2]]
  const [t1, lon1, lat1] = track[next - 1]
  const [t2, lon2, lat2] = track[next]
  const share = (seconds - t1) / (t2 - t1 || 1)
  return [lon1 + (lon2 - lon1) * share, lat1 + (lat2 - lat1) * share]
}

/** Where a route is furthest from the others, so its label is clearly its own. */
function labelPosition(route: Route, routes: Route[]): [number, number] {
  const others = routes.filter((other) => other !== route).flatMap(({ track }) => track.filter((_, i) => i % 8 === 0))
  let best = route.track[Math.floor(route.track.length / 2)]
  let furthest = 0
  for (const point of route.track.filter((_, i) => i % 8 === 0)) {
    const nearest = Math.min(...others.map(([, lon, lat]) => Math.hypot(lon - point[1], lat - point[2])))
    if (nearest < Infinity && nearest > furthest) [furthest, best] = [nearest, point]
  }
  return [best[1], best[2]]
}

function routeLabel(route: Route, onClick: () => void) {
  const worst = route.miles_by_level.findLastIndex((length) => length > 0)
  const element = document.createElement('button')
  element.type = 'button'
  element.className = 'route-label'
  element.dataset.rank = String(route.rank)
  element.style.borderLeftColor = LEVELS[worst].color
  const title = document.createElement('strong')
  title.textContent = `${route.rank}. ${duration(route.seconds)}, ${miles(route.miles)}`
  element.append(title, worst ? `${miles(route.miles_by_level[worst])} ${LEVELS[worst].name}` : 'Low risk')
  element.addEventListener('click', (event) => {
    event.stopPropagation() // not a click on the map underneath
    onClick()
  })
  return element
}

function badge(letter: string) {
  const element = document.createElement('div')
  element.className = 'end-badge'
  element.textContent = letter
  return element
}

function truckIcon() {
  const element = document.createElement('div')
  element.className = 'truck'
  element.title = 'Where the truck will be at this time'
  element.innerHTML =
    '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path fill="currentColor" d="M2 6h12v10H2zM15 9h4l3 4v3h-7z"/><circle cx="7" cy="17.5" r="2.2" fill="currentColor"/><circle cx="18" cy="17.5" r="2.2" fill="currentColor"/></svg>'
  return element
}

/** Built from text nodes, so nothing from an API is ever read as HTML. */
function popupContent(stop: Checkpoint) {
  const box = document.createElement('div')
  box.className = 'popup'
  const add = (className: string, text: string) => {
    const row = document.createElement('p')
    row.className = className
    row.textContent = text
    box.append(row)
    return row
  }
  add('popup-level', LEVELS[stop.level].name).style.color = LEVELS[stop.level].ink
  add('popup-time', `Mile ${stop.mile}, ${localTime(stop.eta, stop.timezone)}`)
  add('', `Wind ${stop.wind} mph, gusts ${stop.gust}`)
  add('', `Rain ${stop.rain} in/hr, snow ${stop.snow} in/hr`)
  if (stop.causes.length) add('popup-why', `Set by ${causeText(stop)}`)
  if (stop.load_rule) add('popup-why', `Load rule: ${stop.load_rule}`)
  return box
}
