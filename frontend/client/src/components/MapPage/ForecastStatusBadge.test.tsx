import { describe, it, expect, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import ForecastStatusBadge from './ForecastStatusBadge'
import type { ForecastMeta, ForecastStatus } from '../../utils/forecastStatus'

const NOW = 1_000_000_000_000

const show = (
  status: ForecastStatus,
  meta: ForecastMeta | null = null,
  extra: { empty?: boolean; onRetry?: () => void; now?: number } = {},
) =>
  render(
    <ForecastStatusBadge
      status={status}
      meta={meta}
      receivedAt={NOW}
      now={extra.now ?? NOW}
      empty={extra.empty}
      onRetry={extra.onRetry}
    />,
  )

const badge = () => screen.getByTestId('forecast-status-badge')

describe('ForecastStatusBadge: every state has words, not just colour', () => {
  it.each([
    ['loading', 'Loading forecast'],
    ['live', 'Live'],
    ['stale', 'Stale'],
    ['unverified', 'Freshness unverified'],
    ['unavailable', 'Forecast unavailable'],
  ] as const)('%s shows "%s"', (status, label) => {
    show(status)
    expect(badge()).toHaveAttribute('data-status', status)
    expect(badge()).toHaveTextContent(label)
  })

  it('is announced politely to screen readers', () => {
    show('live')
    expect(screen.getByRole('status')).toHaveAttribute('aria-live', 'polite')
  })
})

describe('ForecastStatusBadge: backend message and age', () => {
  const live: ForecastMeta = { status: 'live', age_seconds: 300, stale_after_seconds: 900 }

  it('live shows how long ago it was updated', () => {
    show('live', live)
    expect(badge()).toHaveTextContent('Updated 5 min ago')
  })
  it('live age keeps growing while the page stays open', () => {
    show('live', live, { now: NOW + 5 * 60_000 })
    expect(badge()).toHaveTextContent('Updated 10 min ago')
  })
  it('stale shows the backend message as written', () => {
    show('stale', { status: 'stale', age_seconds: 4000, stale_after_seconds: 900, message: 'Forecast data is 67 minutes old.' })
    expect(badge()).toHaveTextContent('Forecast data is 67 minutes old.')
  })
  it('stale without a message builds its own text from the age', () => {
    show('stale', { status: 'stale', age_seconds: 4000, stale_after_seconds: 900 })
    expect(badge()).toHaveTextContent('Last updated 1 h ago')
  })
  it('stale with no age at all still warns', () => {
    show('stale', { status: 'stale', stale_after_seconds: 900 })
    expect(badge()).toHaveTextContent('may be out of date')
  })
  it('a live forecast that aged out on this page uses our text, not a missing message', () => {
    show('stale', live, { now: NOW + 20 * 60_000 })
    expect(badge()).toHaveTextContent('may be out of date')
  })
  it('unavailable shows the backend message', () => {
    show('unavailable', { status: 'unavailable', stale_after_seconds: 900, message: 'No forecast is available yet.' }, { empty: true })
    expect(badge()).toHaveTextContent('No forecast is available yet.')
  })
  it('unavailable without meta says the request failed', () => {
    show('unavailable')
    expect(badge()).toHaveTextContent('could not be loaded')
  })
  it('loading says it is waiting for the server and mentions no example areas', () => {
    show('loading')
    expect(badge()).toHaveTextContent('Waiting for the forecast')
    expect(badge()).not.toHaveTextContent(/example|sample/i)
  })
  it('never contains a fixed hour limit', () => {
    show('stale', { status: 'stale', age_seconds: 4000, stale_after_seconds: 900 })
    expect(badge()).not.toHaveTextContent(/2 ?h(our)?s?\b/i)
  })
})

describe('ForecastStatusBadge: Try again button', () => {
  it.each(['unavailable'] as const)('is offered when %s', async (status) => {
    const onRetry = vi.fn()
    show(status, null, { onRetry })
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(onRetry).toHaveBeenCalledTimes(1)
  })
  it.each(['loading', 'live', 'stale', 'unverified'] as const)('is not offered when %s', (status) => {
    show(status, null, { onRetry: vi.fn() })
    expect(screen.queryByRole('button')).toBeNull()
  })
  it('is not offered when no retry function is given', () => {
    show('unavailable')
    expect(screen.queryByRole('button')).toBeNull()
  })
})
