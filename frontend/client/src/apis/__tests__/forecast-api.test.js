import { describe, it, expect, vi, beforeEach } from "vitest";
import axiosClient from "../axios-client";
import forecastApi, {
  computePolygonCenter,
  getForecastApiBaseUrl,
  getForecastWebSocketUrl,
  normaliseForecastCollection,
} from "../forecast-api";

vi.mock("../axios-client", () => ({
  default: {
    get: vi.fn(),
  },
}));

describe("forecast-api helpers", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("computes [lat, lon] centroid from a closed GeoJSON [lon, lat] polygon ring", () => {
    const geometry = {
      type: "Polygon",
      coordinates: [
        [
          [142.0, -37.0],
          [142.0, -38.0],
          [144.0, -38.0],
          [144.0, -37.0],
          [142.0, -37.0],
        ],
      ],
    };

    expect(computePolygonCenter(geometry)).toEqual([-37.5, 143]);
  });

  it("returns null for empty or invalid polygon geometry", () => {
    expect(computePolygonCenter(null)).toBeNull();
    expect(computePolygonCenter({ type: "Polygon", coordinates: [[]] })).toBeNull();
  });

  it("normalises backend GeoJSON FeatureCollection while preserving contract fields", () => {
    const backendPayload = {
      type: "FeatureCollection",
      features: [
        {
          type: "Feature",
          geometry: {
            type: "Polygon",
            coordinates: [
              [
                [145.0, -37.0],
                [145.4, -37.0],
                [145.4, -37.4],
                [145.0, -37.4],
                [145.0, -37.0],
              ],
            ],
          },
          properties: {
            risk_factor: 1,
            fire_probability: 0.84,
          },
        },
      ],
      meta: {
        status: "live",
        generated_at: "2026-12-06T00:00:00+00:00",
        age_seconds: 12,
        stale_after_seconds: 900,
      },
    };

    const normalised = normaliseForecastCollection(backendPayload);

    expect(normalised.type).toBe("FeatureCollection");
    expect(normalised.meta).toEqual(backendPayload.meta);
    expect(normalised.features).toHaveLength(1);
    expect(normalised.features[0].properties).toMatchObject({
      id: "VIC-ZONE-01",
      name: "Victorian Forecast Sector #1",
      risk_factor: 1,
      fire_probability: 0.84,
      center: [-37.2, 145.2],
    });
  });

  it("throws on malformed forecast payload", () => {
    expect(() => normaliseForecastCollection({ type: "Invalid" })).toThrow(
      "Invalid forecast FeatureCollection payload"
    );
  });

  it("defaults forecast REST base URL to same-origin /api", () => {
    expect(getForecastApiBaseUrl()).toBe("/api");
  });

  it("resolves WebSocket URL using ws:// or wss:// protocol", () => {
    const wsUrl = getForecastWebSocketUrl();
    expect(wsUrl).toMatch(/^wss?:\/\/.+\/api\/ws$/);
  });

  it("calls axiosClient with same-origin /api baseURL for forecast endpoints", async () => {
    axiosClient.get.mockResolvedValue({ type: "FeatureCollection", features: [] });

    await forecastApi.getCurrent();
    expect(axiosClient.get).toHaveBeenCalledWith("/bushfire-forecast", {
      baseURL: "/api",
    });

    await forecastApi.getAt("2026-12-06T00:00:00Z");
    expect(axiosClient.get).toHaveBeenCalledWith("/bushfire-forecast/at", {
      baseURL: "/api",
      params: { timestamp: "2026-12-06T00:00:00Z" },
    });

    await forecastApi.getHistory({
      from: "2026-12-05T00:00:00Z",
      to: "2026-12-06T00:00:00Z",
      limit: 10,
    });
    expect(axiosClient.get).toHaveBeenCalledWith("/bushfire-forecast/history", {
      baseURL: "/api",
      params: {
        from: "2026-12-05T00:00:00Z",
        to: "2026-12-06T00:00:00Z",
        limit: 10,
      },
    });
  });
});
