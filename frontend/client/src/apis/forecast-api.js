import axiosClient from "./axios-client";

const BASE_FORECAST_PATH = "/bushfire-forecast";

/**
 * Resolve the REST API base URL for bushfire forecast requests.
 * Defaults to same-origin "/api" so deployed containers (where VITE_API_BASE_URL
 * is unset) route through the host ingress/reverse proxy instead of localhost:8080,
 * while preserving the VITE_API_BASE_URL override when explicitly configured.
 */
export function getForecastApiBaseUrl() {
  const envApiBase =
    typeof import.meta !== "undefined" && import.meta.env?.VITE_API_BASE_URL;
  return (envApiBase || "/api").replace(/\/+$/, "");
}

/**
 * Resolve the WebSocket endpoint URL for live bushfire forecast updates.
 * Supports explicit VITE_WS_URL, derivation from VITE_API_BASE_URL, or
 * same-origin /api/ws (used by Vite dev proxy and reverse-proxy ingress).
 */
export function getForecastWebSocketUrl() {
  const envWsUrl =
    typeof import.meta !== "undefined" && import.meta.env?.VITE_WS_URL;
  if (envWsUrl) {
    return envWsUrl;
  }

  const envApiBase =
    typeof import.meta !== "undefined" && import.meta.env?.VITE_API_BASE_URL;
  if (envApiBase && /^https?:\/\//i.test(envApiBase)) {
    const wsBase = envApiBase
      .replace(/^http:/i, "ws:")
      .replace(/^https:/i, "wss:")
      .replace(/\/+$/, "");
    return wsBase.endsWith("/api") ? `${wsBase}/ws` : `${wsBase}/api/ws`;
  }

  if (typeof window !== "undefined" && window.location?.host) {
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    return `${protocol}//${window.location.host}/api/ws`;
  }

  return "ws://localhost:8080/api/ws";
}

/**
 * Compute a [lat, lon] Leaflet center point from a GeoJSON Polygon geometry
 * whose coordinates use the standard [longitude, latitude] order.
 */
export function computePolygonCenter(geometry) {
  const ring = geometry?.coordinates?.[0];
  if (!Array.isArray(ring) || ring.length === 0) {
    return null;
  }

  // Exclude closing vertex when identical to first vertex so centroid isn't skewed
  const points =
    ring.length > 1 &&
    ring[0][0] === ring[ring.length - 1][0] &&
    ring[0][1] === ring[ring.length - 1][1]
      ? ring.slice(0, -1)
      : ring;

  let lonSum = 0;
  let latSum = 0;
  let validCount = 0;

  for (const pos of points) {
    if (Array.isArray(pos) && pos.length >= 2) {
      const [lon, lat] = pos;
      if (typeof lon === "number" && typeof lat === "number") {
        lonSum += lon;
        latSum += lat;
        validCount += 1;
      }
    }
  }

  if (validCount === 0) {
    return null;
  }

  return [
    Number((latSum / validCount).toFixed(5)),
    Number((lonSum / validCount).toFixed(5)),
  ];
}

/**
 * Normalise a Backend GeoJSON FeatureCollection so every Polygon feature has a
 * stable id, display name, and [lat, lon] center while preserving all Backend
 * contract fields (risk_factor, fire_probability, meta).
 */
export function normaliseForecastCollection(collection) {
  if (!collection || collection.type !== "FeatureCollection" || !Array.isArray(collection.features)) {
    throw new Error("Invalid forecast FeatureCollection payload");
  }

  const features = collection.features.map((feature, index) => {
    const props = feature?.properties;
    const rings = feature?.geometry?.coordinates;
    if (feature?.type !== 'Feature' || !props || !Number.isInteger(props.risk_factor) || props.risk_factor < 1 || props.risk_factor > 5 || (props.fire_probability != null && (!Number.isFinite(props.fire_probability) || props.fire_probability < 0 || props.fire_probability > 1)) || feature.geometry?.type !== 'Polygon' || !Array.isArray(rings) || !rings.length || !rings.every(r => Array.isArray(r) && r.length >= 4 && r.every(v => Array.isArray(v) && v.length === 2 && v.every(Number.isFinite) && Math.abs(v[0]) <= 180 && Math.abs(v[1]) <= 90) && r[0][0] === r[r.length-1][0] && r[0][1] === r[r.length-1][1])) throw new Error('Invalid forecast feature');
    const center =
      Array.isArray(props.center) && props.center.length === 2 && props.center.every(Number.isFinite) && Math.abs(props.center[0]) <= 90 && Math.abs(props.center[1]) <= 180
        ? props.center
        : computePolygonCenter(feature?.geometry);

    return {
      ...feature,
      properties: {
        ...props,
        id: props.id || `VIC-ZONE-${String(index + 1).padStart(2, "0")}`,
        name: props.name || `Victorian Forecast Sector #${index + 1}`,
        ...(center ? { center } : {}),
      },
    };
  });

  return {
    ...collection,
    features,
  };
}

export const forecastApi = {
  /**
   * Fetch current bushfire risk polygons (GET /api/bushfire-forecast).
   */
  getCurrent: () =>
    axiosClient.get(BASE_FORECAST_PATH, {
      baseURL: getForecastApiBaseUrl(),
    }),

  /**
   * Fetch the forecast that was active at or before a specific ISO timestamp
   * (GET /api/bushfire-forecast/at?timestamp=...).
   */
  getAt: (timestamp) =>
    axiosClient.get(`${BASE_FORECAST_PATH}/at`, {
      baseURL: getForecastApiBaseUrl(),
      params: {
        timestamp:
          timestamp instanceof Date ? timestamp.toISOString() : timestamp,
      },
    }),

  /**
   * Fetch recorded forecasts within a time window, newest first
   * (GET /api/bushfire-forecast/history?from=...&to=...&limit=...).
   */
  getHistory: ({ from, to, limit = 20 }) =>
    axiosClient.get(`${BASE_FORECAST_PATH}/history`, {
      baseURL: getForecastApiBaseUrl(),
      params: {
        from: from instanceof Date ? from.toISOString() : from,
        to: to instanceof Date ? to.toISOString() : to,
        limit,
      },
    }),
};

export default forecastApi;
