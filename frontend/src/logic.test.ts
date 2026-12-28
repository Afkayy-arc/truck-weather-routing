import { describe, expect, it } from 'vitest'

import { duration, hoursFromNow, localTime } from './format'
import { SCALES, toScale } from './risk'

describe('format', () => {
  it('writes durations', () => {
    expect(duration(59 * 60)).toBe('59 min')
    expect(duration(3 * 3600 - 10)).toBe('3 h 0 min')
  })
  it('uses the timezone of the place', () => {
    const epoch = Date.UTC(2027, 0, 5, 18, 5) / 1000
    expect(localTime(epoch, 'America/Chicago')).toMatch(/^Tue 12:05.PM CST$/)
    expect(localTime(epoch, 'America/Denver')).toMatch(/^Tue 11:05.AM MST$/)
  })
  it('rounds the default departure to the hour', () => {
    expect(hoursFromNow(1, new Date(2026, 11, 31, 23, 40))).toBe('2027-01-01T00:00')
  })
})

describe('colour scale', () => {
  it('puts every threshold exactly on its level', () => {
    for (const { stops } of Object.values(SCALES)) stops.forEach((stop, level) => expect(toScale(stop, stops)).toBe(level))
  })
  it('blends in between and never leaves the scale', () => {
    expect(toScale(30, SCALES.wind.stops)).toBe(1.5)
    expect(toScale(200, SCALES.wind.stops)).toBe(4)
    expect(toScale(-1, SCALES.rain.stops)).toBe(0)
  })
})
