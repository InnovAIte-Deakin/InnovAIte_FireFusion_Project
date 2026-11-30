import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, waitFor, act } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

// ---- Fakes for the parts that are not under test -------------------------
vi.mock('../components/Layout', () => ({
  default: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
}))
vi.mock('../components/MapPage/SearchLocation', () => ({ default: () => null }))
vi.mock('../components/MapPage/MapLegend', () => ({ default: () => null }))

// A fake WebSocket so a test can "push" a new forecast from the server.
const { sockets, FakeSocket } = vi.hoisted(() => {
  const sockets: Array<{ onmessage: ((e: { data: string }) => void) | null }> = []
  class FakeSocket {
    onmessage: ((e: { data: string }) => void) | null = null
    onerror: ((e: unknown) => void) | null = null
    constructor(public url: string) {
      sockets.push(this)
    }
    close() {}
  }
  return { sockets, FakeSocket }
})
vi.mock('reconnecting-websocket', () => ({ default: FakeSocket }))

import FireRiskMap from './FireRiskMap'

// ---- Forecasts shaped like the real backend (see the graceful degradation doc) ----
const NOW = Date.parse('2026-11-30T12:00:00Z')

const square = (lon: number, lat: number) => ({
  type: 'Polygon',
  coordinates: [[[lon, lat], [lon + 0.1, lat], [lon + 0.1, lat + 0.1], [lon, lat + 0.1], [lon, lat]]],
})
const feature = (risk: number, lon: number) => ({
  type: 'Feature',
  geometry: square(lon, -37.5),
  properties: { risk_factor: risk, fire_probability: 0.5 },
})

type Meta = Record<string, unknown>
const forecast = (meta?: Meta, risks = [1, 3]) => ({
  type: 'FeatureCollection',
  features: risks.map((r, i) => feature(r, 142 + i * 0.3)),
  ...(meta ? { meta } : {}),
})

const liveMeta = (age_seconds = 300, stale_after_seconds = 900): Meta => ({
  status: 'live',
  generated_at: '2026-11-30T11:55:00Z',
  age_seconds,
  stale_after_seconds,
})
const staleMeta = (message = 'Forecast data is 67 minutes old.'): Meta => ({
  status: 'stale',
  generated_at: '2026-11-30T10:53:00Z',
  age_seconds: 4020,
  stale_after_seconds: 900,
  message,
})
const unavailableMeta: Meta = {
  status: 'unavailable',
  stale_after_seconds: 900,
  message: 'No forecast is available yet.',
}

// ---- Helpers -------------------------------------------------------------
const jsonResponse = (body: unknown, status = 200) =>
  Promise.resolve({ ok: status >= 200 && status < 300, status, json: () => Promise.resolve(body) })

const mockFetch = (impl: () => Promise<unknown>) => {
  const fn = vi.fn(impl)
  vi.stubGlobal('fetch', fn)
  return fn
}

const badge = () => screen.getByTestId('forecast-status-badge')
const polygons = () => document.querySelectorAll('path.leaflet-interactive')
const SAMPLE_AREAS = 4 // the page's own built-in example areas

beforeEach(() => {
  sockets.length = 0
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval', 'Date'] })
  vi.setSystemTime(NOW)
  vi.spyOn(console, 'error').mockImplementation(() => {})
  vi.spyOn(console, 'warn').mockImplementation(() => {})
  vi.spyOn(console, 'log').mockImplementation(() => {})
})

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('Fire Risk Map: live forecast (backend meta.status = live)', () => {
  it('draws one polygon for each forecast area', async () => {
    mockFetch(() => jsonResponse(forecast(liveMeta())))
    render(<FireRiskMap />)
    await waitFor(() => expect(polygons()).toHaveLength(2))
  })

  it('colours polygons by risk (1 is the most severe)', async () => {
    mockFetch(() => jsonResponse(forecast(liveMeta(), [1, 2, 3, 4, 5])))
    render(<FireRiskMap />)
    await waitFor(() => expect(polygons()).toHaveLength(5))
    const colours = Array.from(polygons()).map((p) => p.getAttribute('stroke'))
    expect(colours).toEqual(['#cc2e2e', '#cd5c00', '#ffd043', '#37d90f', '#95a5a6'])
  })

  it('shows Live and the age', async () => {
    mockFetch(() => jsonResponse(forecast(liveMeta(300))))
    render(<FireRiskMap />)
    await waitFor(() => expect(badge()).toHaveAttribute('data-status', 'live'))
    expect(badge()).toHaveTextContent('Updated 5 min ago')
  })

  it('goes Live to Stale by itself using the limit the backend sent', async () => {
    mockFetch(() => jsonResponse(forecast(liveMeta(840, 900)))) // 60 s before the limit
    render(<FireRiskMap />)
    await waitFor(() => expect(badge()).toHaveAttribute('data-status', 'live'))
    await act(async () => {
      vi.advanceTimersByTime(120_000)
    })
    expect(badge()).toHaveAttribute('data-status', 'stale')
  })

  it('does not decide the limit itself: a longer backend limit keeps it live', async () => {
    mockFetch(() => jsonResponse(forecast(liveMeta(3 * 3600, 6 * 3600))))
    render(<FireRiskMap />)
    await waitFor(() => expect(badge()).toHaveAttribute('data-status', 'live'))
  })
})

describe('Fire Risk Map: stale forecast (backend meta.status = stale)', () => {
  it('shows Stale with the backend message and still draws the areas', async () => {
    mockFetch(() => jsonResponse(forecast(staleMeta())))
    render(<FireRiskMap />)
    await waitFor(() => expect(badge()).toHaveAttribute('data-status', 'stale'))
    expect(badge()).toHaveTextContent('Forecast data is 67 minutes old.')
    expect(polygons()).toHaveLength(2)
  })

  it('shows Stale (not Live) when the backend does not know the age', async () => {
    mockFetch(() => jsonResponse(forecast({ status: 'stale', stale_after_seconds: 900, message: 'Forecast age unknown.' })))
    render(<FireRiskMap />)
    await waitFor(() => expect(badge()).toHaveAttribute('data-status', 'stale'))
    expect(badge()).toHaveTextContent('Forecast age unknown.')
  })
})

describe('Fire Risk Map: unavailable forecast', () => {
  it('shows the backend message when meta.status is unavailable (empty features)', async () => {
    mockFetch(() => jsonResponse({ type: 'FeatureCollection', features: [], meta: unavailableMeta }))
    render(<FireRiskMap />)
    await waitFor(() => expect(badge()).toHaveAttribute('data-status', 'unavailable'))
    expect(badge()).toHaveTextContent('No forecast is available yet.')
    expect(polygons()).toHaveLength(0)
  })

  it('shows Unavailable for an empty forecast even if it claims to be live', async () => {
    mockFetch(() => jsonResponse({ ...forecast(liveMeta()), features: [] }))
    render(<FireRiskMap />)
    await waitFor(() => expect(badge()).toHaveAttribute('data-status', 'unavailable'))
  })

  it('recovers with Try again once the backend has a forecast', async () => {
    const fetchMock = mockFetch(() => jsonResponse({ type: 'FeatureCollection', features: [], meta: unavailableMeta }))
    render(<FireRiskMap />)
    await waitFor(() => expect(badge()).toHaveAttribute('data-status', 'unavailable'))

    fetchMock.mockImplementation(() => jsonResponse(forecast(liveMeta())) as Promise<never>)
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))

    await waitFor(() => expect(badge()).toHaveAttribute('data-status', 'live'))
    expect(polygons()).toHaveLength(2)
    expect(fetchMock).toHaveBeenCalledTimes(2)
  })
})

describe('Fire Risk Map: failed requests never look live', () => {
  // On failure the page shows its own built-in example areas. The badge must say so.
  const expectSampleNotLive = async () => {
    await waitFor(() => expect(badge()).toHaveAttribute('data-status', 'sample'))
    expect(badge()).not.toHaveTextContent(/^Live/)
    expect(polygons()).toHaveLength(SAMPLE_AREAS)
  }

  it('503 from the backend (Redis down or cache corrupt)', async () => {
    mockFetch(() => jsonResponse({ detail: 'Forecast data temporarily unavailable' }, 503))
    render(<FireRiskMap />)
    await expectSampleNotLive()
  })

  it('503 with a body that looks like a live forecast', async () => {
    mockFetch(() => jsonResponse(forecast(liveMeta()), 503))
    render(<FireRiskMap />)
    await expectSampleNotLive()
  })

  it('network failure', async () => {
    mockFetch(() => Promise.reject(new TypeError('Failed to fetch')))
    render(<FireRiskMap />)
    await expectSampleNotLive()
  })

  it('a 200 with null', async () => {
    mockFetch(() => jsonResponse(null))
    render(<FireRiskMap />)
    await expectSampleNotLive()
  })

  it('a 200 that is not a FeatureCollection', async () => {
    mockFetch(() => jsonResponse({ hello: 'world' }))
    render(<FireRiskMap />)
    await expectSampleNotLive()
  })

  it('Try again recovers to a real forecast', async () => {
    const fetchMock = mockFetch(() => jsonResponse({ detail: 'down' }, 503))
    render(<FireRiskMap />)
    await expectSampleNotLive()

    fetchMock.mockImplementation(() => jsonResponse(forecast(liveMeta())) as Promise<never>)
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    await waitFor(() => expect(badge()).toHaveAttribute('data-status', 'live'))
    expect(polygons()).toHaveLength(2)
  })
})

describe('Fire Risk Map: loading', () => {
  it('shows Loading, and says the areas are examples, while the request runs', () => {
    mockFetch(() => new Promise(() => {}))
    render(<FireRiskMap />)
    expect(badge()).toHaveAttribute('data-status', 'loading')
    expect(badge()).toHaveTextContent('examples, not a real forecast')
  })

  it('leaves Loading once the forecast arrives', async () => {
    mockFetch(() => jsonResponse(forecast(liveMeta())))
    render(<FireRiskMap />)
    expect(badge()).toHaveAttribute('data-status', 'loading')
    await waitFor(() => expect(badge()).toHaveAttribute('data-status', 'live'))
  })
})

describe('Fire Risk Map: no meta block (older backend or proxy)', () => {
  // Decision: we do not assume it is live. See TESTING.md and the PR description.
  it('shows Freshness unverified, not Live', async () => {
    mockFetch(() => jsonResponse(forecast()))
    render(<FireRiskMap />)
    await waitFor(() => expect(badge()).toHaveAttribute('data-status', 'unverified'))
    expect(polygons()).toHaveLength(2)
  })
})

describe('Fire Risk Map: WebSocket updates (same meta shape as REST)', () => {
  it('applies a fresh live update with age 0', async () => {
    mockFetch(() => jsonResponse(forecast(liveMeta(), [1])))
    render(<FireRiskMap />)
    await waitFor(() => expect(polygons()).toHaveLength(1))
    act(() => {
      sockets[0].onmessage?.({ data: JSON.stringify(forecast(liveMeta(0), [2, 3, 4])) })
    })
    await waitFor(() => expect(polygons()).toHaveLength(3))
    expect(badge()).toHaveAttribute('data-status', 'live')
    expect(badge()).toHaveTextContent('Updated just now')
  })

  it('a stale update replaces a live label', async () => {
    mockFetch(() => jsonResponse(forecast(liveMeta())))
    render(<FireRiskMap />)
    await waitFor(() => expect(badge()).toHaveAttribute('data-status', 'live'))
    act(() => {
      sockets[0].onmessage?.({ data: JSON.stringify(forecast(staleMeta())) })
    })
    await waitFor(() => expect(badge()).toHaveAttribute('data-status', 'stale'))
  })

  it('a good update replaces the example areas after a failed load', async () => {
    mockFetch(() => jsonResponse({ detail: 'down' }, 503))
    render(<FireRiskMap />)
    await waitFor(() => expect(badge()).toHaveAttribute('data-status', 'sample'))
    act(() => {
      sockets[0].onmessage?.({ data: JSON.stringify(forecast(liveMeta(0))) })
    })
    await waitFor(() => expect(badge()).toHaveAttribute('data-status', 'live'))
    expect(polygons()).toHaveLength(2)
  })

  it('ignores a broken message and keeps the last good state', async () => {
    mockFetch(() => jsonResponse(forecast(liveMeta())))
    render(<FireRiskMap />)
    await waitFor(() => expect(badge()).toHaveAttribute('data-status', 'live'))
    act(() => {
      sockets[0].onmessage?.({ data: 'not json' })
      sockets[0].onmessage?.({ data: JSON.stringify({ hello: 'world' }) })
    })
    expect(badge()).toHaveAttribute('data-status', 'live')
    expect(polygons()).toHaveLength(2)
  })
})
