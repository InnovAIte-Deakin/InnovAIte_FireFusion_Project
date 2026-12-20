import { describe, it, expect } from 'vitest'
import { ageSecondsNow, formatAge, getForecastStatus } from './forecastStatus'
import type { ForecastMeta, StatusInput } from './forecastStatus'

const NOW = 1_000_000_000_000

// A normal live answer from the backend. Tests change one thing at a time.
const liveMeta = (over: Partial<ForecastMeta> = {}): ForecastMeta => ({
  status: 'live',
  generated_at: '2026-11-30T00:00:00Z',
  age_seconds: 60,
  stale_after_seconds: 900,
  ...over,
})

const input = (over: Partial<StatusInput> = {}): StatusInput => ({
  loading: false,
  failed: false,
  empty: false,
  meta: liveMeta(),
  receivedAt: NOW,
  now: NOW,
  ...over,
})

describe('getForecastStatus: backend status is followed', () => {
  it('live when the backend says live', () => {
    expect(getForecastStatus(input())).toBe('live')
  })
  it('stale when the backend says stale', () => {
    expect(getForecastStatus(input({ meta: { status: 'stale', age_seconds: 5000, stale_after_seconds: 900 } }))).toBe('stale')
  })
  it('stale even when the backend leaves the age out (age unknown)', () => {
    expect(getForecastStatus(input({ meta: { status: 'stale', stale_after_seconds: 900 } }))).toBe('stale')
  })
  it('unavailable when the backend says unavailable', () => {
    expect(getForecastStatus(input({ meta: { status: 'unavailable', stale_after_seconds: 900 }, empty: true }))).toBe('unavailable')
  })
})

describe('getForecastStatus: things that are never shown as live', () => {
  it('loading wins over everything', () => {
    expect(getForecastStatus(input({ loading: true }))).toBe('loading')
  })
  it('a failed request is unavailable, even if some old meta is around', () => {
    expect(getForecastStatus(input({ failed: true }))).toBe('unavailable')
  })
  it('loading still wins over a failed flag from an earlier try', () => {
    expect(getForecastStatus(input({ failed: true, loading: true }))).toBe('loading')
  })
  it('an empty forecast is unavailable even if it claims to be live', () => {
    expect(getForecastStatus(input({ empty: true }))).toBe('unavailable')
  })
  it('no meta at all is unverified', () => {
    expect(getForecastStatus(input({ meta: null }))).toBe('unverified')
    expect(getForecastStatus(input({ meta: undefined }))).toBe('unverified')
  })
  it('an unknown status word is unverified', () => {
    expect(getForecastStatus(input({ meta: liveMeta({ status: 'fresh' }) }))).toBe('unverified')
  })
  it('live without an age is unverified', () => {
    expect(getForecastStatus(input({ meta: liveMeta({ age_seconds: undefined }) }))).toBe('unverified')
  })
  it('live without a window is unverified', () => {
    expect(getForecastStatus(input({ meta: liveMeta({ stale_after_seconds: undefined }) }))).toBe('unverified')
  })
  it('a negative age is unverified', () => {
    expect(getForecastStatus(input({ meta: liveMeta({ age_seconds: -5 }) }))).toBe('unverified')
  })
})

describe('getForecastStatus: the limit comes from the backend, not from us', () => {
  it('uses the limit the backend sent (no built-in limit)', () => {
    const meta = liveMeta({ age_seconds: 1000, stale_after_seconds: 7200 })
    expect(getForecastStatus(input({ meta }))).toBe('live') // would be stale under 900
  })
  it('a different backend limit changes the answer', () => {
    const meta = liveMeta({ age_seconds: 1000, stale_after_seconds: 600 })
    expect(getForecastStatus(input({ meta }))).toBe('stale')
  })
  it('exactly at the limit is still live', () => {
    expect(getForecastStatus(input({ meta: liveMeta({ age_seconds: 900 }) }))).toBe('live')
  })
  it('turns stale when the page has been open past the limit', () => {
    const meta = liveMeta({ age_seconds: 800 })
    expect(getForecastStatus(input({ meta, now: NOW + 99_000 }))).toBe('live')
    expect(getForecastStatus(input({ meta, now: NOW + 101_000 }))).toBe('stale')
  })
})

describe('ageSecondsNow', () => {
  it('adds the time since the forecast arrived to the backend age', () => {
    expect(ageSecondsNow(liveMeta({ age_seconds: 60 }), NOW, NOW + 30_000)).toBe(90)
  })
  it('does not use the browser clock against generated_at', () => {
    // generated_at is years away from "now", but the answer only uses age_seconds
    expect(ageSecondsNow(liveMeta({ generated_at: '2001-01-01T00:00:00Z', age_seconds: 10 }), NOW, NOW)).toBe(10)
  })
  it('never goes backwards if the clock moves back', () => {
    expect(ageSecondsNow(liveMeta({ age_seconds: 60 }), NOW, NOW - 50_000)).toBe(60)
  })
  it('is null when the age is unknown', () => {
    expect(ageSecondsNow({ status: 'stale' }, NOW, NOW)).toBeNull()
    expect(ageSecondsNow(null, NOW, NOW)).toBeNull()
  })
})

describe('formatAge', () => {
  it.each([
    [0, 'just now'],
    [59, 'just now'],
    [60, '1 min ago'],
    [59 * 60, '59 min ago'],
    [60 * 60, '1 h ago'],
    [47 * 3600, '47 h ago'],
    [48 * 3600, '2 days ago'],
  ])('%s seconds -> %s', (seconds, text) => {
    expect(formatAge(seconds)).toBe(text)
  })
  it('is null for unknown or broken values', () => {
    expect(formatAge(null)).toBeNull()
    expect(formatAge(Number.NaN)).toBeNull()
  })
})
