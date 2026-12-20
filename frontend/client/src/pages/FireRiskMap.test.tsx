import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, waitFor, act, fireEvent, within } from '@testing-library/react'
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
// Words from the old hard-coded demo content. None of these may ever appear on the page.
const INVENTED = [
  'Alpine National Park', 'Grampians', 'Yarra Ranges', 'Otway',
  'Bairnsdale', 'Ballarat Regional', 'Sale Emergency', 'Great Alpine Road',
  '45 km/h', '42°C', 'Sentinel-2', 'FRP', 'Peak 42', 'Wind Shift', 'Cool Front',
  'EVACUATE IMMEDIATELY', 'Princess & Western',
]
const expectNothingInvented = () => {
  const text = document.body.textContent ?? ''
  for (const word of INVENTED) expect(text).not.toContain(word)
}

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

describe('Fire Risk Map: failed requests show unavailable, never example areas', () => {
  const expectUnavailableAndEmpty = async () => {
    await waitFor(() => expect(badge()).toHaveAttribute('data-status', 'unavailable'))
    expect(badge()).not.toHaveTextContent(/^Live/)
    expect(polygons()).toHaveLength(0)
    expectNothingInvented()
  }

  it('503 from the backend (Redis down or cache corrupt)', async () => {
    mockFetch(() => jsonResponse({ detail: 'Forecast data temporarily unavailable' }, 503))
    render(<FireRiskMap />)
    await expectUnavailableAndEmpty()
  })

  it('503 with a body that looks like a live forecast', async () => {
    mockFetch(() => jsonResponse(forecast(liveMeta()), 503))
    render(<FireRiskMap />)
    await expectUnavailableAndEmpty()
  })

  it('network failure', async () => {
    mockFetch(() => Promise.reject(new TypeError('Failed to fetch')))
    render(<FireRiskMap />)
    await expectUnavailableAndEmpty()
  })

  it('a 200 with null', async () => {
    mockFetch(() => jsonResponse(null))
    render(<FireRiskMap />)
    await expectUnavailableAndEmpty()
  })

  it('a 200 that is not a FeatureCollection', async () => {
    mockFetch(() => jsonResponse({ hello: 'world' }))
    render(<FireRiskMap />)
    await expectUnavailableAndEmpty()
  })

  it('an unavailable update from the server clears the old forecast from the map', async () => {
    const fetchMock = mockFetch(() => jsonResponse(forecast(liveMeta())))
    render(<FireRiskMap />)
    await waitFor(() => expect(polygons()).toHaveLength(2))
    fetchMock.mockImplementation(() => jsonResponse({ detail: 'down' }, 503) as Promise<never>)
    act(() => {
      sockets[0].onmessage?.({ data: JSON.stringify({ type: 'FeatureCollection', features: [], meta: unavailableMeta }) })
    })
    await waitFor(() => expect(badge()).toHaveAttribute('data-status', 'unavailable'))
    expect(polygons()).toHaveLength(0)
  })

  it('Try again recovers to a real forecast', async () => {
    const fetchMock = mockFetch(() => jsonResponse({ detail: 'down' }, 503))
    render(<FireRiskMap />)
    await expectUnavailableAndEmpty()

    fetchMock.mockImplementation(() => jsonResponse(forecast(liveMeta())) as Promise<never>)
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    await waitFor(() => expect(badge()).toHaveAttribute('data-status', 'live'))
    expect(polygons()).toHaveLength(2)
  })
})

describe('Fire Risk Map: loading', () => {
  it('shows Loading and draws nothing while the request runs', () => {
    mockFetch(() => new Promise(() => {}))
    render(<FireRiskMap />)
    expect(badge()).toHaveAttribute('data-status', 'loading')
    expect(polygons()).toHaveLength(0)
    expectNothingInvented()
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
      sockets[0].onmessage?.({ data: JSON.stringify(forecast({ ...staleMeta(), generated_at: liveMeta().generated_at })) })
    })
    await waitFor(() => expect(badge()).toHaveAttribute('data-status', 'stale'))
  })

  it('a good update fills the empty map after a failed load', async () => {
    mockFetch(() => jsonResponse({ detail: 'down' }, 503))
    render(<FireRiskMap />)
    await waitFor(() => expect(badge()).toHaveAttribute('data-status', 'unavailable'))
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


describe('Fire Risk Map: only real data is shown', () => {
  it('shows no invented content on a healthy forecast', async () => {
    mockFetch(() => jsonResponse(forecast(liveMeta())))
    render(<FireRiskMap />)
    await waitFor(() => expect(polygons()).toHaveLength(2))
    expectNothingInvented()
  })

  it('draws no map markers at all (hotspots, wind, shelters and road closures have no data source)', async () => {
    mockFetch(() => jsonResponse(forecast(liveMeta())))
    render(<FireRiskMap />)
    await waitFor(() => expect(polygons()).toHaveLength(2))
    expect(document.querySelectorAll('.leaflet-marker-icon')).toHaveLength(0)
  })

  it('the layers menu says these overlays are not available and has no checkboxes', async () => {
    mockFetch(() => jsonResponse(forecast(liveMeta())))
    render(<FireRiskMap />)
    await userEvent.click(screen.getByTitle('Toggle Map Overlays'))
    expect(screen.getAllByText('Not available').length).toBeGreaterThanOrEqual(3)
    expect(screen.queryAllByRole('checkbox')).toHaveLength(0)
  })

  it('the timeline offers only the latest forecast and marks later hours as not available', async () => {
    mockFetch(() => jsonResponse(forecast(liveMeta())))
    render(<FireRiskMap />)
    const later = screen.getByRole('button', { name: /\+4 hrs/ })
    expect(later).toBeDisabled()
    expect(later).toHaveTextContent('Not available')
    expect(screen.queryByText('Simulate')).toBeNull()
  })
})

describe('Fire Risk Map: critical alert banner uses the real forecast', () => {
  const banner = () => document.querySelector('.critical-alert-banner')

  it('is hidden while loading', () => {
    mockFetch(() => new Promise(() => {}))
    render(<FireRiskMap />)
    expect(banner()).toBeNull()
  })

  it('is hidden when no zone is at Level 1', async () => {
    mockFetch(() => jsonResponse(forecast(liveMeta(), [2, 3, 4])))
    render(<FireRiskMap />)
    await waitFor(() => expect(polygons()).toHaveLength(3))
    expect(banner()).toBeNull()
  })

  it('is hidden when the request failed', async () => {
    mockFetch(() => jsonResponse({ detail: 'down' }, 503))
    render(<FireRiskMap />)
    await waitFor(() => expect(badge()).toHaveAttribute('data-status', 'unavailable'))
    expect(banner()).toBeNull()
  })

  it('counts the real Level 1 zones', async () => {
    mockFetch(() => jsonResponse(forecast(liveMeta(), [1, 1, 3, 1])))
    render(<FireRiskMap />)
    await waitFor(() => expect(banner()).not.toBeNull())
    expect(banner()).toHaveTextContent('3 zone(s) at Level 1')
  })

  it('updates when a WebSocket forecast changes the count', async () => {
    mockFetch(() => jsonResponse(forecast(liveMeta(), [1, 3])))
    render(<FireRiskMap />)
    await waitFor(() => expect(banner()).toHaveTextContent('1 zone(s)'))
    act(() => {
      sockets[0].onmessage?.({ data: JSON.stringify(forecast(liveMeta(0), [4, 5])) })
    })
    await waitFor(() => expect(banner()).toBeNull())
  })
})

describe('Fire Risk Map: zone details and report show only forecast fields', () => {
  const withProbability = {
    type: 'FeatureCollection',
    features: [
      { type: 'Feature', geometry: square(142, -37.5), properties: { risk_factor: 2, fire_probability: 0.62 } },
      { type: 'Feature', geometry: square(143, -37.5), properties: { risk_factor: 4 } },
    ],
    meta: liveMeta(),
  }

  it('clicking a zone shows its risk, probability and centre, and Not available for the rest', async () => {
    mockFetch(() => jsonResponse(withProbability))
    render(<FireRiskMap />)
    await waitFor(() => expect(polygons()).toHaveLength(2))
    fireEvent.click(polygons()[0])
    const drawer = await screen.findByLabelText('Forecast zone details')
    expect(drawer).toHaveTextContent('Level 2: High')
    expect(drawer).toHaveTextContent('62%')
    expect(drawer).toHaveTextContent('Centre: 37.45° S, 142.05° E')
    expect(within(drawer).getAllByText('Not available').length).toBeGreaterThanOrEqual(2)
    expect(drawer).toHaveTextContent('not an official warning')
    expectNothingInvented()
  })

  it('a zone without fire_probability says Not available instead of inventing a number', async () => {
    mockFetch(() => jsonResponse(withProbability))
    render(<FireRiskMap />)
    await waitFor(() => expect(polygons()).toHaveLength(2))
    fireEvent.click(polygons()[1])
    const drawer = await screen.findByLabelText('Forecast zone details')
    expect(drawer).toHaveTextContent('Level 4: Low')
    expect(drawer).not.toHaveTextContent('%')
  })

  it('the report lists the real zones and marks weather, shelters and closures as not available', async () => {
    mockFetch(() => jsonResponse(withProbability))
    render(<FireRiskMap />)
    await waitFor(() => expect(polygons()).toHaveLength(2))
    await userEvent.click(screen.getByTitle(/SITREP|Situation|report/i, { exact: false }))
    const text = document.body.textContent ?? ''
    expect(text).toContain('2 forecast zone(s)')
    expect(text).toContain('Level 2: High')
    expect(text).toContain('62%')
    expect(text).toContain('Weather conditions: Not available')
    expect(text).toContain('Evacuation centres and road closures: Not available')
    expectNothingInvented()
  })

  it('the report says no zones are available when the request failed', async () => {
    mockFetch(() => jsonResponse({ detail: 'down' }, 503))
    render(<FireRiskMap />)
    await waitFor(() => expect(badge()).toHaveAttribute('data-status', 'unavailable'))
    await userEvent.click(screen.getByTitle(/SITREP|Situation|report/i, { exact: false }))
    const text = document.body.textContent ?? ''
    expect(text).toContain('No forecast zones are available')
    expect(text).toContain('Forecast unavailable')
    expectNothingInvented()
  })
})


describe('Fire Risk Map: a live update that arrives while a request is running', () => {
  it('leaves Loading as soon as the WebSocket forecast arrives', async () => {
    mockFetch(() => new Promise(() => {})) // the first request never finishes
    render(<FireRiskMap />)
    expect(badge()).toHaveAttribute('data-status', 'loading')
    act(() => {
      sockets[0].onmessage?.({ data: JSON.stringify(forecast(liveMeta(0))) })
    })
    await waitFor(() => expect(badge()).toHaveAttribute('data-status', 'live'))
    expect(polygons()).toHaveLength(2)
  })

  it('is not overwritten when the slower request then fails', async () => {
    let fail: (e: Error) => void = () => {}
    mockFetch(() => new Promise((_, reject) => { fail = reject }))
    render(<FireRiskMap />)
    act(() => {
      sockets[0].onmessage?.({ data: JSON.stringify(forecast(liveMeta(0))) })
    })
    await waitFor(() => expect(badge()).toHaveAttribute('data-status', 'live'))
    await act(async () => { fail(new TypeError('Failed to fetch')) })
    expect(badge()).toHaveAttribute('data-status', 'live')
    expect(polygons()).toHaveLength(2)
  })

  it('is not overwritten when the slower request then succeeds with older data', async () => {
    let finish: (v: unknown) => void = () => {}
    mockFetch(() => new Promise((resolve) => { finish = resolve }))
    render(<FireRiskMap />)
    act(() => {
      sockets[0].onmessage?.({ data: JSON.stringify(forecast(liveMeta(0), [1, 2, 3])) })
    })
    await waitFor(() => expect(polygons()).toHaveLength(3))
    await act(async () => {
      finish({ ok: true, status: 200, json: () => Promise.resolve(forecast(staleMeta(), [5])) })
    })
    expect(badge()).toHaveAttribute('data-status', 'live')
    expect(polygons()).toHaveLength(3)
  })
})

describe('Forecast validation regression', () => {
  const invalid = [
    { ...forecast(liveMeta()), type: 'invalid' },
    forecast(liveMeta(), [9]),
    { ...forecast(liveMeta()), features: [{ ...feature(1, 142), geometry: { type: 'Polygon', coordinates: [[[142, -37]]] } }] },
    forecast({ ...liveMeta(), age_seconds: -1 }),
    forecast({ ...liveMeta(), generated_at: 'invalid' }),
    forecast({ ...liveMeta(), message: {} }),
  ];
  it.each(invalid.map((value, index) => [index, value] as const))('rejects malformed REST forecast %s', async (_, value) => {
    mockFetch(() => jsonResponse(value));
    render(<FireRiskMap />);
    await waitFor(() => expect(badge()).toHaveAttribute('data-status', 'unavailable'));
    expect(polygons()).toHaveLength(0);
  });
  it('keeps valid data when malformed WebSocket forecasts arrive', async () => {
    mockFetch(() => jsonResponse(forecast(liveMeta(), [1])));
    render(<FireRiskMap />);
    await waitFor(() => expect(polygons()).toHaveLength(1));
    act(() => {
      for (const value of invalid) sockets[0].onmessage?.({ data: JSON.stringify(value) });
    });
    expect(polygons()).toHaveLength(1);
    expect(badge()).toHaveAttribute('data-status', 'live');
  });
  it('suppresses critical alerts for stale forecasts', async () => {
    mockFetch(() => jsonResponse(forecast(staleMeta(), [1])));
    render(<FireRiskMap />);
    await waitFor(() => expect(badge()).toHaveAttribute('data-status', 'stale'));
    expect(document.querySelector('.critical-alert-banner')).toBeNull();
  });
  it('clears selected zone on a replacement forecast', async () => {
    mockFetch(() => jsonResponse(forecast(liveMeta(), [1])));
    render(<FireRiskMap />);
    await waitFor(() => expect(polygons()).toHaveLength(1));
    fireEvent.click(polygons()[0]);
    expect(screen.getByLabelText('Forecast zone details')).toBeInTheDocument();
    act(() => sockets[0].onmessage?.({ data: JSON.stringify(forecast(liveMeta(), [3])) }));
    await waitFor(() => expect(polygons()[0].getAttribute('stroke')).toBe('#ffd043'));
    expect(screen.queryByLabelText('Forecast zone details')).toBeNull();
    expect(document.querySelector('.critical-alert-banner')).toBeNull();
  });
});
