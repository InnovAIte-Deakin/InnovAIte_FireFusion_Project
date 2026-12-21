import type { CSSProperties } from 'react'
import { ageSecondsNow, formatAge } from '../../utils/forecastStatus'
import type { ForecastMeta, ForecastStatus } from '../../utils/forecastStatus'

interface ForecastStatusBadgeProps {
  status: ForecastStatus
  meta: ForecastMeta | null
  receivedAt: number | null // browser time (ms) when the forecast arrived
  now: number // browser time (ms) right now
  empty?: boolean // true when the request worked but there are no forecast areas
  onRetry?: () => void
}

// Each state has an icon AND words, so it does not rely on colour alone.
const LOOK: Record<ForecastStatus, { icon: string; label: string; background: string; color: string }> = {
  loading: { icon: '⏳', label: 'Loading forecast…', background: '#eef2f5', color: '#2c3e50' },
  live: { icon: '🟢', label: 'Live', background: '#e6f6ea', color: '#176b2c' },
  stale: { icon: '🟡', label: 'Stale', background: '#fff4d6', color: '#7a5200' },
  unverified: { icon: '❔', label: 'Freshness unverified', background: '#eceff1', color: '#455a64' },
  unavailable: { icon: '🔴', label: 'Forecast unavailable', background: '#fdeaea', color: '#a12626' },
}

function describe(
  status: ForecastStatus,
  meta: ForecastMeta | null,
  receivedAt: number | null,
  now: number,
  empty?: boolean,
) {
  const age = formatAge(ageSecondsNow(meta, receivedAt, now))
  switch (status) {
    case 'loading':
      return 'Waiting for the forecast from the server.'
    case 'live':
      if (empty) {
        return age
          ? `No areas exceed the prediction threshold. Updated ${age}`
          : 'No areas exceed the prediction threshold.'
      }
      return age ? `Updated ${age}` : ''
    case 'stale':
      // The backend writes this message to be shown as-is. If the backend said "live" and the
      // forecast has since aged out on this page, there is no message, so we use our own.
      if (meta?.status === 'stale' && meta.message) return meta.message
      return age
        ? `${empty ? 'No areas exceed the prediction threshold. ' : ''}Last updated ${age}. This forecast may be out of date.`
        : `${empty ? 'No areas exceed the prediction threshold. ' : ''}This forecast may be out of date.`
    case 'unverified':
      return 'The forecast did not say how old it is, so we cannot confirm it is current.'
    case 'unavailable':
      if (meta?.status === 'unavailable' && meta.message) return meta.message
      return empty ? 'No forecast data is available right now.' : 'The forecast could not be loaded.'
    default:
      return ''
  }
}

// Sits in the left column, directly under the critical alert banner (search bar, banner, badge).
const wrapperStyle: CSSProperties = {
  position: 'absolute',
  top: 134,
  left: 20,
  zIndex: 1000,
  width: 320,
  boxSizing: 'border-box',
  padding: '8px 12px',
  borderRadius: 10,
  boxShadow: '0 4px 14px rgba(0,0,0,0.25)',
  fontFamily: 'system-ui, sans-serif',
  fontSize: 14,
  lineHeight: 1.4,
}

export default function ForecastStatusBadge({
  status,
  meta,
  receivedAt,
  now,
  empty,
  onRetry,
}: ForecastStatusBadgeProps) {
  const look = LOOK[status]
  const detail = describe(status, meta, receivedAt, now, empty)
  const canRetry = onRetry && status === 'unavailable'

  return (
    <div
      role="status"
      aria-live="polite"
      data-testid="forecast-status-badge"
      data-status={status}
      style={{ ...wrapperStyle, background: look.background, color: look.color }}
    >
      <div style={{ fontWeight: 600 }}>
        <span aria-hidden="true">{look.icon}</span> {look.label}
      </div>
      {detail && <div style={{ fontSize: 12 }}>{detail}</div>}
      {canRetry && (
        <button type="button" onClick={onRetry} style={{ marginTop: 6, cursor: 'pointer' }}>
          Try again
        </button>
      )}
    </div>
  )
}
