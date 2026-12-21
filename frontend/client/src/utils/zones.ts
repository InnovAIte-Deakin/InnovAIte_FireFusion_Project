// Helpers for reading a forecast zone (one GeoJSON feature from the backend).
// The backend sends only geometry, risk_factor and (optionally) fire_probability,
// so everything shown about a zone must come from those fields.

export interface ForecastZone {
  type: 'Feature'
  properties?: { risk_factor?: number; fire_probability?: number | null; [key: string]: unknown }
  geometry?: { type?: string; coordinates?: number[][][] }
}

// Middle of the zone as [latitude, longitude], or null if there is no usable polygon.
export function getZoneCenter(zone: ForecastZone | null | undefined): [number, number] | null {
  const ring = zone?.geometry?.coordinates?.[0]
  if (!Array.isArray(ring) || ring.length < 3) return null

  // The last point repeats the first one, so leave it out of the average.
  const points = ring.slice(0, -1).filter(
    (p) => Array.isArray(p) && Number.isFinite(p[0]) && Number.isFinite(p[1]),
  )
  if (points.length === 0) return null

  const lon = points.reduce((sum, p) => sum + p[0], 0) / points.length
  const lat = points.reduce((sum, p) => sum + p[1], 0) / points.length
  return [lat, lon]
}

export function formatCoordinates(center: [number, number] | null): string | null {
  if (!center) return null
  const [lat, lon] = center
  return `${Math.abs(lat).toFixed(2)}° ${lat < 0 ? 'S' : 'N'}, ${Math.abs(lon).toFixed(2)}° ${lon < 0 ? 'W' : 'E'}`
}

export function getRisk(zone: ForecastZone | null | undefined): number | null {
  const risk = zone?.properties?.risk_factor
  return typeof risk === 'number' && risk >= 1 && risk <= 5 ? risk : null
}

// Probability 0 to 1 -> "62%". Null when the model did not supply it.
export function formatProbability(zone: ForecastZone | null | undefined): string | null {
  const p = zone?.properties?.fire_probability
  return typeof p === 'number' && p >= 0 && p <= 1 ? `${Math.round(p * 100)}%` : null
}

export function getFeatures(data: unknown): ForecastZone[] {
  const features = (data as { features?: unknown })?.features
  return Array.isArray(features) ? (features as ForecastZone[]) : []
}

export const RISK_LABELS: Record<number, string> = {
  1: 'Level 1: Extreme',
  2: 'Level 2: High',
  3: 'Level 3: Medium',
  4: 'Level 4: Low',
  5: 'Level 5: Very Low',
}

export function isForecastCollection(data: any): boolean {
  if (!data || data.type !== 'FeatureCollection' || !Array.isArray(data.features)) return false;
  if (data.meta != null && (typeof data.meta !== 'object' || Array.isArray(data.meta))) return false;
  const meta = data.meta;
  if (meta) {
    if (meta.status != null && typeof meta.status !== 'string') return false;
    if (meta.generated_at != null && (typeof meta.generated_at !== 'string' || !Number.isFinite(Date.parse(meta.generated_at)))) return false;
    if (meta.age_seconds != null && (!Number.isFinite(meta.age_seconds) || meta.age_seconds < 0)) return false;
    if (meta.stale_after_seconds != null && (!Number.isFinite(meta.stale_after_seconds) || meta.stale_after_seconds <= 0)) return false;
    if (meta.message != null && typeof meta.message !== 'string') return false;
    if (meta.status === 'unavailable' && data.features.length !== 0) return false;
  }
  return data.features.every((f: any) => {
    const risk = f?.properties?.risk_factor;
    const probability = f?.properties?.fire_probability;
    const rings = f?.geometry?.coordinates;
    return f?.type === 'Feature' && Number.isInteger(risk) && risk >= 1 && risk <= 5 &&
      (probability == null || (Number.isFinite(probability) && probability >= 0 && probability <= 1)) &&
      f.geometry?.type === 'Polygon' && Array.isArray(rings) && rings.length > 0 &&
      rings.every((ring: any) => Array.isArray(ring) && ring.length >= 4 &&
        ring.every((p: any) => Array.isArray(p) && p.length === 2 &&
          Number.isFinite(p[0]) && Number.isFinite(p[1]) && Math.abs(p[0]) <= 180 && Math.abs(p[1]) <= 90) &&
        ring[0][0] === ring[ring.length - 1][0] && ring[0][1] === ring[ring.length - 1][1]);
  });
}
