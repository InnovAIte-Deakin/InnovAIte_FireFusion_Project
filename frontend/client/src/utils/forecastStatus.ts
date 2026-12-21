// Works out which status badge the Fire Risk Map should show.
//
// The backend decides whether a forecast is live, stale or unavailable and sends that in
// the `meta` block of the response (see backend/docs/fire-risk-map-graceful-degradation.md).
// This file does NOT choose its own freshness limit. It uses the backend's
// `stale_after_seconds`, so the limit can be changed in one place (the backend).

export type ForecastStatus =
  | 'loading' // the request is still running
  | 'live' // backend says live, and it is still inside its freshness window
  | 'stale' // backend says stale, or a live forecast has aged out while the page was open
  | 'unavailable' // backend says there is no forecast, or the forecast has no areas
  | 'unverified' // we cannot prove how fresh it is, so we never call it live

// The `meta` block sent by the backend. Fields are optional because the backend omits
// anything it cannot know (it never sends null or 0 for an unknown age).
export interface ForecastMeta {
  status?: string // "live" | "stale" | "unavailable"
  generated_at?: string // ISO 8601 UTC
  age_seconds?: number
  stale_after_seconds?: number
  message?: string // written by the backend to be shown to the user as-is
}

export interface StatusInput {
  loading: boolean
  failed: boolean // true when the forecast request failed or the answer was not a forecast
  empty: boolean // true when the forecast has no areas
  meta: ForecastMeta | null | undefined
  receivedAt: number | null // browser time (ms) when the forecast arrived
  now: number // browser time (ms) right now
}

const BACKEND_STATUSES = ['live', 'stale', 'unavailable']

function isNumber(value: unknown): value is number {
  return typeof value === 'number' && Number.isFinite(value)
}

function hasValidGeneratedAt(meta: ForecastMeta | null | undefined): boolean {
  return typeof meta?.generated_at === 'string' && Number.isFinite(Date.parse(meta.generated_at))
}

// How old the forecast is right now, in seconds.
// = the age the backend reported + the time that has passed since we received it.
// This avoids comparing the backend's timestamp with the browser clock.
// Returns null when the backend did not say how old it is.
export function ageSecondsNow(
  meta: ForecastMeta | null | undefined,
  receivedAt: number | null,
  now: number,
): number | null {
  if (!meta || !isNumber(meta.age_seconds) || meta.age_seconds < 0) return null
  const sinceReceived = receivedAt === null ? 0 : Math.max(0, (now - receivedAt) / 1000)
  return meta.age_seconds + sinceReceived
}

export function getForecastStatus({
  loading,
  failed,
  empty,
  meta,
  receivedAt,
  now,
}: StatusInput): ForecastStatus {
  if (loading) return 'loading'

  // The request failed, so there is no forecast to show. The page never shows example areas.
  if (failed) return 'unavailable'

  // No (or unreadable) freshness information: we cannot prove it is live.
  if (!meta || typeof meta !== 'object' || !BACKEND_STATUSES.includes(meta.status ?? '')) {
    return 'unverified'
  }

  if (meta.status === 'unavailable') return 'unavailable'
  if (meta.status === 'stale') return 'stale'

  // A valid ConvLSTM forecast may contain zero cells exceeding the prediction threshold.
  // Only classify as live when generation timestamp, age, and freshness window are all valid.
  const age = ageSecondsNow(meta, receivedAt, now)
  if (!hasValidGeneratedAt(meta) || age === null || !isNumber(meta.stale_after_seconds) || meta.stale_after_seconds <= 0) {
    return 'unverified'
  }
  return age > meta.stale_after_seconds ? 'stale' : 'live'
}

// Turns a number of seconds into friendly text like "5 min ago". Returns null if unknown.
export function formatAge(seconds: number | null): string | null {
  if (seconds === null || !Number.isFinite(seconds)) return null

  const minutes = Math.max(0, Math.floor(seconds / 60))
  if (minutes < 1) return 'just now'
  if (minutes < 60) return `${minutes} min ago`

  const hours = Math.floor(minutes / 60)
  if (hours < 48) return `${hours} h ago`

  return `${Math.floor(hours / 24)} days ago`
}
