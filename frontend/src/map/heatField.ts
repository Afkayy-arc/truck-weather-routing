import { LEVELS, SCALES, toScale } from '../risk'
import type { Heatmap, Metric } from '../types'

/**
 * Paints the corridor forecast onto a canvas that the map shows as an image.
 *
 * MapLibre's own heatmap layer adds up nearby points, so closely spaced calm readings would
 * look worse than one storm. This averages them instead, so a colour always means a real value.
 * Each pixel's neighbours are found once; a frame is then only a weighted sum, which is cheap
 * enough to redraw on every step of the slider.
 */
const WIDTH = 360
const NEIGHBOURS = 5

const mercatorY = (lat: number) => Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360))
const latitude = (y: number) => (Math.atan(Math.exp(y)) * 360) / Math.PI - 90

type Corner = [number, number]

export class HeatField {
  readonly canvas = document.createElement('canvas')
  readonly corners: [Corner, Corner, Corner, Corner]
  private readonly context: CanvasRenderingContext2D
  private readonly image: ImageData
  private readonly pixels: Uint32Array
  private readonly neighbours: Uint16Array
  private readonly weights: Float32Array
  private readonly fade: Float32Array
  private readonly values: Record<Metric, Float32Array[]>
  private readonly current: Float32Array

  constructor(private readonly heatmap: Heatmap) {
    const { points } = heatmap
    const xs = points.map((p) => (p.lon * Math.PI) / 180)
    const ys = points.map((p) => mercatorY(p.lat))
    const reach = spacing(xs, ys) * 1.9
    const west = Math.min(...xs) - reach
    const east = Math.max(...xs) + reach
    const south = Math.min(...ys) - reach
    const north = Math.max(...ys) + reach

    // Long, thin trips keep a sensible number of pixels in both directions.
    const cell = Math.max(east - west, north - south) / WIDTH
    const width = Math.max(2, Math.ceil((east - west) / cell))
    const height = Math.max(2, Math.ceil((north - south) / cell))
    this.canvas.width = width
    this.canvas.height = height
    this.context = this.canvas.getContext('2d')!
    this.image = this.context.createImageData(width, height)
    const lon = (x: number) => (x * 180) / Math.PI
    this.corners = [
      [lon(west), latitude(north)],
      [lon(east), latitude(north)],
      [lon(east), latitude(south)],
      [lon(west), latitude(south)],
    ]

    const used: number[] = []
    const neighbours: number[] = []
    const weights: number[] = []
    const fade: number[] = []
    for (let row = 0; row < height; row++) {
      const y = north - ((row + 0.5) / height) * (north - south)
      for (let column = 0; column < width; column++) {
        const x = west + ((column + 0.5) / width) * (east - west)
        const near: [number, number][] = []
        for (let i = 0; i < points.length; i++) {
          const distance = Math.hypot(xs[i] - x, ys[i] - y)
          if (distance < reach) near.push([distance, i])
        }
        if (!near.length) continue
        near.sort((a, b) => a[0] - b[0])
        const shares = Array.from({ length: NEIGHBOURS }, (_, k) => near[k] ? weight(near[k][0] / reach) : 0)
        const total = shares.reduce((sum, share) => sum + share, 0)
        used.push(row * width + column)
        for (let k = 0; k < NEIGHBOURS; k++) {
          neighbours.push(near[k]?.[1] ?? 0)
          weights.push(shares[k] / total)
        }
        fade.push(Math.min(1, (1 - near[0][0] / reach) * 2))
      }
    }
    this.pixels = Uint32Array.from(used)
    this.neighbours = Uint16Array.from(neighbours)
    this.weights = Float32Array.from(weights)
    this.fade = Float32Array.from(fade)
    this.current = new Float32Array(points.length)
    const scaled = (metric: Metric) =>
      points.map((p) => Float32Array.from(p[metric], (value) => toScale(value, SCALES[metric].stops)))
    this.values = { risk: scaled('risk'), wind: scaled('wind'), rain: scaled('rain'), snow: scaled('snow') }
  }

  /** Draws one moment. Hours can be fractions, which blend the forecasts on both sides. */
  draw(metric: Metric, hour: number): void {
    const before = Math.min(Math.floor(hour), this.heatmap.hours)
    const after = Math.min(before + 1, this.heatmap.hours)
    const share = hour - before
    this.values[metric].forEach((series, i) => {
      this.current[i] = series[before] * (1 - share) + series[after] * share
    })

    const { data } = this.image
    for (let n = 0; n < this.pixels.length; n++) {
      let value = 0
      for (let k = 0; k < NEIGHBOURS; k++) {
        value += this.current[this.neighbours[n * NEIGHBOURS + k]] * this.weights[n * NEIGHBOURS + k]
      }
      const color = Math.round((value / 4) * 255) * 4
      const pixel = this.pixels[n] * 4
      data[pixel] = PALETTE[color]
      data[pixel + 1] = PALETTE[color + 1]
      data[pixel + 2] = PALETTE[color + 2]
      data[pixel + 3] = PALETTE[color + 3] * this.fade[n]
    }
    this.context.putImageData(this.image, 0, 0)
  }
}

/** Very large at a point itself, so its own reading shows there, and zero at the edge of reach. */
const weight = (distance: number) => ((1 - distance) / (distance + 0.02)) ** 2 + 1e-9

/** The usual gap between neighbouring points. */
function spacing(xs: number[], ys: number[]): number {
  const nearest = xs.map((x, i) =>
    xs.reduce((best, other, j) => (i === j ? best : Math.min(best, Math.hypot(other - x, ys[j] - ys[i]))), Infinity),
  )
  const middle = nearest.sort((a, b) => a - b)[Math.floor(nearest.length / 2)]
  return Number.isFinite(middle) ? middle : 0.002
}

/** 256 blended colours, more solid as the risk grows. */
const PALETTE = (() => {
  const palette = new Uint8ClampedArray(256 * 4)
  const colors = LEVELS.map(({ color }) => [1, 3, 5].map((i) => parseInt(color.slice(i, i + 2), 16)))
  for (let i = 0; i < 256; i++) {
    const position = (i / 255) * 4
    const from = Math.min(Math.floor(position), 3)
    const share = position - from
    for (let c = 0; c < 3; c++) palette[i * 4 + c] = colors[from][c] * (1 - share) + colors[from + 1][c] * share
    palette[i * 4 + 3] = 255 * (0.26 + 0.44 * Math.min(1, position / 3))
  }
  return palette
})()
