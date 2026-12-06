import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor, act } from "@testing-library/react";
import { SidebarCollapseProvider } from "../../components/SidebarCollapseContext.jsx";

// Track all L.geoJSON calls and simulated polygon click handlers
const geoJsonCalls = [];
const featureClickHandlers = new Map();

const mockMapInstance = {
  setView: vi.fn().mockReturnThis(),
  flyTo: vi.fn(),
  flyToBounds: vi.fn(),
  panTo: vi.fn(),
  zoomIn: vi.fn(),
  zoomOut: vi.fn(),
  addLayer: vi.fn(),
  removeLayer: vi.fn(),
  remove: vi.fn(),
};

vi.mock("leaflet", () => {
  const createLayerMock = () => ({
    addTo: vi.fn().mockReturnThis(),
    remove: vi.fn(),
    resetStyle: vi.fn(),
    getBounds: vi.fn(() => ({
      isValid: () => true,
      getCenter: () => [-37.5, 145.0],
    })),
  });

  const geoJSON = vi.fn((data, options) => {
    geoJsonCalls.push({ data, options });
    if (data?.features && options?.onEachFeature) {
      data.features.forEach((feature, idx) => {
        const layerStub = {
          on: vi.fn((eventName, cb) => {
            if (eventName === "click") {
              featureClickHandlers.set(idx, cb);
            }
          }),
          setStyle: vi.fn(),
          getBounds: () => ({ getCenter: () => [-37.5, 145.0] }),
        };
        if (!options.filter || options.filter(feature)) {
          options.onEachFeature(feature, layerStub);
        }
      });
    }
    return createLayerMock();
  });

  return {
    default: {
      map: vi.fn(() => mockMapInstance),
      tileLayer: vi.fn(() => createLayerMock()),
      layerGroup: vi.fn(() => createLayerMock()),
      marker: vi.fn(() => ({
        bindPopup: vi.fn().mockReturnThis(),
        addTo: vi.fn().mockReturnThis(),
      })),
      divIcon: vi.fn(() => ({})),
      geoJSON,
    },
  };
});

// Controllable ReconnectingWebSocket mock
const wsInstances = [];
vi.mock("reconnecting-websocket", () => {
  class MockReconnectingWebSocket {
    constructor(url) {
      this.url = url;
      this.close = vi.fn();
      wsInstances.push(this);
    }
  }
  return { default: MockReconnectingWebSocket };
});

// Mock only getCurrent while keeping real normaliseForecastCollection & URL helpers
const mockGetCurrent = vi.fn();
vi.mock("../../apis/forecast-api", async () => {
  const actual = await vi.importActual("../../apis/forecast-api");
  return {
    ...actual,
    default: {
      ...actual.default,
      getCurrent: (...args) => mockGetCurrent(...args),
    },
    forecastApi: {
      ...actual.forecastApi,
      getCurrent: (...args) => mockGetCurrent(...args),
    },
  };
});

import MapPage from "../FireRiskMap.tsx";

const LIVE_BACKEND_GEOJSON = {
  type: "FeatureCollection",
  features: [
    {
      type: "Feature",
      geometry: {
        type: "Polygon",
        coordinates: [
          [
            [147.0, -37.2],
            [147.6, -37.2],
            [147.6, -37.6],
            [147.0, -37.6],
            [147.0, -37.2],
          ],
        ],
      },
      properties: {
        risk_factor: 1,
        fire_probability: 0.84,
      },
    },
    {
      type: "Feature",
      geometry: {
        type: "Polygon",
        coordinates: [
          [
            [142.1, -37.1],
            [142.5, -37.1],
            [142.5, -37.5],
            [142.1, -37.5],
            [142.1, -37.1],
          ],
        ],
      },
      properties: {
        risk_factor: 3,
      },
    },
  ],
  meta: {
    status: "live",
    generated_at: "2026-12-06T00:00:00+00:00",
    age_seconds: 120,
    stale_after_seconds: 900,
  },
};

function renderFireRiskMap() {
  return render(
    <SidebarCollapseProvider>
      <MapPage />
    </SidebarCollapseProvider>
  );
}

describe("FireRiskMap rendering with backend-supplied GeoJSON", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    geoJsonCalls.length = 0;
    featureClickHandlers.clear();
    wsInstances.length = 0;
  });

  it("renders live backend GeoJSON polygons with inverse 1..5 risk colour scale and dynamic alert count", async () => {
    mockGetCurrent.mockResolvedValue(LIVE_BACKEND_GEOJSON);

    renderFireRiskMap();

    await waitFor(() => {
      const latest = geoJsonCalls[geoJsonCalls.length - 1];
      expect(latest?.data?.features).toHaveLength(2);
    });

    const latestCall = geoJsonCalls[geoJsonCalls.length - 1];
    // Verify inverse risk_factor colour ramp per Backend-Frontend contract
    expect(latestCall.options.style({ properties: { risk_factor: 1 } }).color).toBe("#cc2e2e");
    expect(latestCall.options.style({ properties: { risk_factor: 2 } }).color).toBe("#cd5c00");
    expect(latestCall.options.style({ properties: { risk_factor: 3 } }).color).toBe("#ffd043");
    expect(latestCall.options.style({ properties: { risk_factor: 4 } }).color).toBe("#37d90f");
    expect(latestCall.options.style({ properties: { risk_factor: 5 } }).color).toBe("#95a5a6");

    // Critical alert banner dynamically reflects 1 extreme zone from backend payload
    expect(screen.getByText(/Extreme Risk Active:/i)).toBeInTheDocument();
    expect(screen.getByText(/1 zone\(s\) under Catastrophic conditions/i)).toBeInTheDocument();

    // Simulate WebSocket handshake opening -> badge switches to LIVE SYNC
    act(() => {
      wsInstances[0].onopen?.();
    });
    expect(screen.getByText("LIVE SYNC")).toBeInTheDocument();
  });

  it("opens IncidentDrawer with AI fire_probability, computed centroid, and freshness age when clicking a backend polygon", async () => {
    mockGetCurrent.mockResolvedValue(LIVE_BACKEND_GEOJSON);

    renderFireRiskMap();

    await waitFor(() => {
      expect(featureClickHandlers.has(0)).toBe(true);
    });

    // Click Extreme polygon (has fire_probability: 0.84)
    act(() => {
      featureClickHandlers.get(0)();
    });

    expect(screen.getByText("Victorian Forecast Sector #1")).toBeInTheDocument();
    expect(screen.getByText("84%")).toBeInTheDocument();
    expect(screen.getByText("37.400° S, 147.300° E")).toBeInTheDocument();
    expect(screen.getByText("Updated 2m ago")).toBeInTheDocument();

    // Click Medium polygon (fire_probability omitted per contract)
    act(() => {
      featureClickHandlers.get(1)();
    });

    expect(screen.getByText("Victorian Forecast Sector #2")).toBeInTheDocument();
    expect(screen.getByText("Not supplied")).toBeInTheDocument();
  });

  it("renders backend forecast sectors dynamically in SituationReportModal sorted by severity", async () => {
    mockGetCurrent.mockResolvedValue({
      ...LIVE_BACKEND_GEOJSON,
      features: [LIVE_BACKEND_GEOJSON.features[1], LIVE_BACKEND_GEOJSON.features[0]],
    });

    renderFireRiskMap();

    await waitFor(() => {
      const latest = geoJsonCalls[geoJsonCalls.length - 1];
      expect(latest?.data?.features).toHaveLength(2);
    });

    fireEvent.click(screen.getByRole("button", { name: /SITREP/i }));

    expect(screen.getByText(/SOURCE STATUS: LIVE/i)).toBeInTheDocument();
    const rows = screen.getAllByRole("row");
    // Row 0 is thead; Row 1 must be Level 1 Extreme (sorted first), Row 2 Level 3 Medium
    expect(rows[1]).toHaveTextContent("Level 1: Extreme");
    expect(rows[1]).toHaveTextContent("84%");
    expect(rows[2]).toHaveTextContent("Level 3: Medium");
  });

  it("applies live WebSocket forecast push updates without losing active risk filters", async () => {
    mockGetCurrent.mockResolvedValue(LIVE_BACKEND_GEOJSON);

    renderFireRiskMap();

    await waitFor(() => {
      const latest = geoJsonCalls[geoJsonCalls.length - 1];
      expect(latest?.data?.features).toHaveLength(2);
    });

    // Push a new WebSocket forecast with 2 Extreme (risk_factor: 1) zones
    const wsPayload = {
      type: "FeatureCollection",
      features: [
        LIVE_BACKEND_GEOJSON.features[0],
        {
          ...LIVE_BACKEND_GEOJSON.features[1],
          properties: { risk_factor: 1, fire_probability: 0.92 },
        },
      ],
      meta: {
        status: "live",
        generated_at: "2026-12-06T00:05:00+00:00",
        age_seconds: 0,
        stale_after_seconds: 900,
      },
    };

    act(() => {
      wsInstances[0].onopen?.();
      wsInstances[0].onmessage?.({ data: JSON.stringify(wsPayload) });
    });

    await waitFor(() => {
      expect(screen.getByText(/2 zone\(s\) under Catastrophic conditions/i)).toBeInTheDocument();
    });
  });

  it("shows No Live Forecast banner on empty unavailable response and supports Load Demo Zones", async () => {
    mockGetCurrent.mockResolvedValue({
      type: "FeatureCollection",
      features: [],
      meta: {
        status: "unavailable",
        stale_after_seconds: 900,
        message: "No forecast is available yet.",
      },
    });

    renderFireRiskMap();

    await waitFor(() => {
      expect(screen.getByText(/No Live Forecast:/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/No forecast is available yet\./i)).toBeInTheDocument();
    expect(screen.queryByText(/Extreme Risk Active:/i)).not.toBeInTheDocument();

    // User clicks Load Demo Zones
    fireEvent.click(screen.getByRole("button", { name: /Load Demo Zones/i }));

    await waitFor(() => {
      expect(screen.getByText("DEMO MODE")).toBeInTheDocument();
      const latest = geoJsonCalls[geoJsonCalls.length - 1];
      expect(latest?.data?.features).toHaveLength(4);
    });
  });

  it("keeps rendering polygons and displays STALE DATA warning when meta.status is stale", async () => {
    mockGetCurrent.mockResolvedValue({
      ...LIVE_BACKEND_GEOJSON,
      meta: {
        status: "stale",
        generated_at: "2026-12-05T23:00:00+00:00",
        age_seconds: 1834,
        stale_after_seconds: 900,
        message: "This forecast is 1834s old and the prediction source has stopped updating.",
      },
    });

    renderFireRiskMap();

    await waitFor(() => {
      expect(screen.getByText("STALE DATA")).toBeInTheDocument();
      expect(screen.getByText(/Stale Forecast:/i)).toBeInTheDocument();
    });

    const latest = geoJsonCalls[geoJsonCalls.length - 1];
    expect(latest?.data?.features).toHaveLength(2);
  });

  it("falls back to demo zones with explicit DEMO MODE warning on 503 backend failure", async () => {
    const err = new Error("Forecast data temporarily unavailable");
    err.status = 503;
    mockGetCurrent.mockRejectedValue(err);

    renderFireRiskMap();

    await waitFor(() => {
      expect(screen.getByText("DEMO MODE")).toBeInTheDocument();
      expect(screen.getByText(/Demo Fallback Mode:/i)).toBeInTheDocument();
      expect(screen.getByText(/503/i)).toBeInTheDocument();
    });

    const latest = geoJsonCalls[geoJsonCalls.length - 1];
    expect(latest?.data?.features).toHaveLength(4);
  });
});
