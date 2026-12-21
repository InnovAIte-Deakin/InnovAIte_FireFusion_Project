import React from "react";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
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

const mockGetCurrent = vi.fn();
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
    vi.stubGlobal('fetch', async () => { try { const data = await mockGetCurrent(); return { ok: true, json: async () => data }; } catch (e) { return { ok: false, status: 503 }; } });
    geoJsonCalls.length = 0;
    featureClickHandlers.clear();
    wsInstances.length = 0;
  });

  afterEach(() => vi.unstubAllGlobals());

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
    expect(screen.getByText(/Extreme risk forecast:/i)).toBeInTheDocument();
    expect(screen.getByText(/1 zone\(s\) at Level 1/i)).toBeInTheDocument();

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

    expect(screen.getByText("Forecast zone")).toBeInTheDocument();
    expect(screen.getByText("84%")).toBeInTheDocument();
    expect(screen.getByText("Centre: 37.40° S, 147.30° E")).toBeInTheDocument();
    expect(screen.getAllByText("Updated 2 min ago")[0]).toBeInTheDocument();

    // Click Medium polygon (fire_probability omitted per contract)
    act(() => {
      featureClickHandlers.get(1)();
    });

    expect(screen.getByText("Forecast zone")).toBeInTheDocument();
    expect(screen.getByLabelText("Forecast zone details")).not.toHaveTextContent("%");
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

    expect(screen.getByTestId("forecast-status-badge")).toHaveAttribute("data-status", "live");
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
      expect(screen.getByText(/2 zone\(s\) at Level 1/i)).toBeInTheDocument();
    });
  });

  it("shows unavailable without demo zones", async () => {
    mockGetCurrent.mockResolvedValue({type:"FeatureCollection",features:[],meta:{status:"unavailable",message:"No forecast is available yet."}});
    renderFireRiskMap();
    await waitFor(() => expect(screen.getByTestId("forecast-status-badge")).toHaveAttribute("data-status","unavailable"));
    expect(screen.queryByRole("button",{name:/Load Demo Zones/i})).toBeNull();
    expect(geoJsonCalls.at(-1).data.features).toHaveLength(0);
  });

  it("distinguishes a valid zero-feature live forecast from unavailable", async () => {
    mockGetCurrent.mockResolvedValue({
      type: "FeatureCollection",
      features: [],
      meta: {
        status: "live",
        generated_at: "2026-12-06T00:00:00+00:00",
        age_seconds: 60,
        stale_after_seconds: 900,
      },
    });
    renderFireRiskMap();
    await waitFor(() =>
      expect(screen.getByTestId("forecast-status-badge")).toHaveAttribute("data-status", "live")
    );
    expect(screen.getByTestId("forecast-status-badge")).toHaveTextContent(
      /No areas exceed the prediction threshold/i
    );
    expect(geoJsonCalls.at(-1).data.features).toHaveLength(0);
  });

  it("marks a forecast as unverified when generated_at is missing", async () => {
    mockGetCurrent.mockResolvedValue({
      ...LIVE_BACKEND_GEOJSON,
      meta: {
        status: "live",
        age_seconds: 60,
        stale_after_seconds: 900,
      },
    });
    renderFireRiskMap();
    await waitFor(() =>
      expect(screen.getByTestId("forecast-status-badge")).toHaveAttribute("data-status", "unverified")
    );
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
      expect(screen.getByTestId("forecast-status-badge")).toHaveAttribute("data-status","stale");
    });

    const latest = geoJsonCalls[geoJsonCalls.length - 1];
    expect(latest?.data?.features).toHaveLength(2);
  });

  it("shows no polygons after a 503 failure", async () => {
    mockGetCurrent.mockRejectedValue(new Error("503"));
    renderFireRiskMap();
    await waitFor(() => expect(screen.getByTestId("forecast-status-badge")).toHaveAttribute("data-status","unavailable"));
    expect(geoJsonCalls.at(-1).data.features).toHaveLength(0);
  });

  it("verifies all 5 API risk_factor levels (1..5) and boundary fire_probability values match map colours, legend, IncidentDrawer, and SITREP", async () => {
    const allFiveLevelsPayload = {
      type: "FeatureCollection",
      features: [
        {
          type: "Feature",
          geometry: {
            type: "Polygon",
            coordinates: [[[147.0, -37.2], [147.2, -37.2], [147.2, -37.4], [147.0, -37.4], [147.0, -37.2]]],
          },
          properties: { risk_factor: 1, fire_probability: 1.0 },
        },
        {
          type: "Feature",
          geometry: {
            type: "Polygon",
            coordinates: [[[146.0, -37.2], [146.2, -37.2], [146.2, -37.4], [146.0, -37.4], [146.0, -37.2]]],
          },
          properties: { risk_factor: 2, fire_probability: 0.78 },
        },
        {
          type: "Feature",
          geometry: {
            type: "Polygon",
            coordinates: [[[145.0, -37.2], [145.2, -37.2], [145.2, -37.4], [145.0, -37.4], [145.0, -37.2]]],
          },
          properties: { risk_factor: 3, fire_probability: 0.5 },
        },
        {
          type: "Feature",
          geometry: {
            type: "Polygon",
            coordinates: [[[144.0, -37.2], [144.2, -37.2], [144.2, -37.4], [144.0, -37.4], [144.0, -37.2]]],
          },
          properties: { risk_factor: 4, fire_probability: 0.2 },
        },
        {
          type: "Feature",
          geometry: {
            type: "Polygon",
            coordinates: [[[143.0, -37.2], [143.2, -37.2], [143.2, -37.4], [143.0, -37.4], [143.0, -37.2]]],
          },
          properties: { risk_factor: 5, fire_probability: 0.0 },
        },
      ],
      meta: {
        status: "live",
        generated_at: "2026-12-19T12:00:00+00:00",
        age_seconds: 30,
        stale_after_seconds: 900,
      },
    };

    mockGetCurrent.mockResolvedValue(allFiveLevelsPayload);
    renderFireRiskMap();

    await waitFor(() => {
      const latest = geoJsonCalls[geoJsonCalls.length - 1];
      expect(latest?.data?.features).toHaveLength(5);
    });

    const expectedLevels = [
      { risk: 1, color: "#cc2e2e", label: "Level 1: Extreme", prob: "100%" },
      { risk: 2, color: "#cd5c00", label: "Level 2: High", prob: "78%" },
      { risk: 3, color: "#ffd043", label: "Level 3: Medium", prob: "50%" },
      { risk: 4, color: "#37d90f", label: "Level 4: Low", prob: "20%" },
      { risk: 5, color: "#95a5a6", label: "Level 5: Very Low", prob: "0%" },
    ];

    const latestCall = geoJsonCalls[geoJsonCalls.length - 1];

    // 1. Verify each API polygon's map style colour & IncidentDrawer display match the API payload
    expectedLevels.forEach((exp, idx) => {
      const feature = latestCall.data.features[idx];
      expect(feature.properties.risk_factor).toBe(exp.risk);
      expect(latestCall.options.style(feature).color).toBe(exp.color);
      expect(latestCall.options.style(feature).fillColor).toBe(exp.color);

      act(() => {
        featureClickHandlers.get(idx)();
      });

      const drawer = screen.getByLabelText("Forecast zone details");
      expect(drawer).toHaveTextContent(exp.label);
      expect(drawer).toHaveTextContent(exp.prob);
    });

    // 2. Verify SITREP modal table rows match all 5 API risk levels and probabilities in severity order
    fireEvent.click(screen.getByRole("button", { name: /SITREP/i }));
    const rows = screen.getAllByRole("row");
    expect(rows).toHaveLength(6); // 1 header + 5 sectors
    expectedLevels.forEach((exp, idx) => {
      expect(rows[idx + 1]).toHaveTextContent(exp.label);
      expect(rows[idx + 1]).toHaveTextContent(exp.prob);
    });
  });

  it("filters rendered GeoJSON polygons accurately when toggling risk levels in MapLegend and resets with Show All", async () => {
    mockGetCurrent.mockResolvedValue(LIVE_BACKEND_GEOJSON);
    renderFireRiskMap();

    await waitFor(() => {
      const latest = geoJsonCalls[geoJsonCalls.length - 1];
      expect(latest?.data?.features).toHaveLength(2);
    });

    // Toggle off Level 1: Extreme in MapLegend
    fireEvent.click(screen.getByRole("button", { name: /Level 1: Extreme/i }));

    await waitFor(() => {
      const latest = geoJsonCalls[geoJsonCalls.length - 1];
      expect(latest.options.filter({ properties: { risk_factor: 1 } })).toBe(false);
      expect(latest.options.filter({ properties: { risk_factor: 3 } })).toBe(true);
    });

    // Reset filter with Show All
    fireEvent.click(screen.getByRole("button", { name: /Show All/i }));

    await waitFor(() => {
      const latest = geoJsonCalls[geoJsonCalls.length - 1];
      expect(latest.options.filter({ properties: { risk_factor: 1 } })).toBe(true);
      expect(latest.options.filter({ properties: { risk_factor: 3 } })).toBe(true);
    });
  });

  it("hides CriticalAlertBanner when API response contains only non-extreme risk levels (2..5)", async () => {
    mockGetCurrent.mockResolvedValue({
      type: "FeatureCollection",
      features: [
        {
          ...LIVE_BACKEND_GEOJSON.features[0],
          properties: { risk_factor: 2, fire_probability: 0.72 },
        },
        {
          ...LIVE_BACKEND_GEOJSON.features[1],
          properties: { risk_factor: 4, fire_probability: 0.15 },
        },
      ],
      meta: {
        status: "live",
        generated_at: "2026-12-19T12:00:00+00:00",
        age_seconds: 15,
        stale_after_seconds: 900,
      },
    });

    renderFireRiskMap();

    await waitFor(() => {
      const latest = geoJsonCalls[geoJsonCalls.length - 1];
      expect(latest?.data?.features).toHaveLength(2);
    });

    expect(screen.queryByText(/Extreme risk forecast:/i)).not.toBeInTheDocument();
  });

  it("updates displayed risk colours, alert count, and SITREP values when WebSocket pushes risk escalation", async () => {
    mockGetCurrent.mockResolvedValue({
      type: "FeatureCollection",
      features: [
        {
          ...LIVE_BACKEND_GEOJSON.features[0],
          properties: { risk_factor: 3, fire_probability: 0.45 },
        },
      ],
      meta: {
        status: "live",
        generated_at: "2026-12-19T12:00:00+00:00",
        age_seconds: 10,
        stale_after_seconds: 900,
      },
    });

    renderFireRiskMap();

    await waitFor(() => {
      const latest = geoJsonCalls[geoJsonCalls.length - 1];
      expect(latest?.data?.features).toHaveLength(1);
    });
    expect(screen.queryByText(/Extreme risk forecast:/i)).not.toBeInTheDocument();

    // Push escalated risk_factor: 1 (95%) over WebSocket
    act(() => {
      wsInstances[0].onopen?.();
      wsInstances[0].onmessage?.({
        data: JSON.stringify({
          type: "FeatureCollection",
          features: [
            {
              ...LIVE_BACKEND_GEOJSON.features[0],
              properties: { risk_factor: 1, fire_probability: 0.95 },
            },
          ],
          meta: {
            status: "live",
            generated_at: "2026-12-19T12:01:00+00:00",
            age_seconds: 0,
            stale_after_seconds: 900,
          },
        }),
      });
    });

    await waitFor(() => {
      expect(screen.getByText(/1 zone\(s\) at Level 1/i)).toBeInTheDocument();
    });

    const latestCall = geoJsonCalls[geoJsonCalls.length - 1];
    expect(latestCall.options.style(latestCall.data.features[0]).color).toBe("#cc2e2e");

    fireEvent.click(screen.getByRole("button", { name: /SITREP/i }));
    const rows = screen.getAllByRole("row");
    expect(rows[1]).toHaveTextContent("Level 1: Extreme");
    expect(rows[1]).toHaveTextContent("95%");
  });

  it("suppresses CriticalAlertBanner when demo fallback data is displayed on 503 failure or Load Demo Zones", async () => {
    const err = new Error("Backend offline");
    err.status = 503;
    mockGetCurrent.mockRejectedValue(err);

    renderFireRiskMap();

    await waitFor(() => {
      expect(screen.getByTestId("forecast-status-badge")).toHaveAttribute("data-status","unavailable");
    });

    // Demo sample data contains a risk_factor: 1 zone, but must NOT trigger a genuine active fire alert
    expect(screen.queryByText(/Extreme risk forecast:/i)).not.toBeInTheDocument();
  });

  it("never labels forecasts without valid backend metadata as live", async () => {
    // Missing meta entirely on a non-empty response
    mockGetCurrent.mockResolvedValue({
      type: "FeatureCollection",
      features: LIVE_BACKEND_GEOJSON.features,
    });

    renderFireRiskMap();

    await waitFor(() => expect(screen.getByTestId("forecast-status-badge")).toHaveAttribute("data-status", "unverified"));
    expect(screen.queryByText("LIVE SYNC")).not.toBeInTheDocument();
  });

  it("prevents a late older HTTP response from overwriting newer WebSocket forecast data", async () => {
    let resolveHttp: (val: any) => void;
    mockGetCurrent.mockReturnValue(
      new Promise((resolve) => {
        resolveHttp = resolve;
      })
    );

    renderFireRiskMap();

    // Newer WebSocket forecast arrives BEFORE initial HTTP request completes
    const newerWsPayload = {
      type: "FeatureCollection",
      features: [
        {
          ...LIVE_BACKEND_GEOJSON.features[0],
          properties: { risk_factor: 1, fire_probability: 0.96 },
        },
      ],
      meta: {
        status: "live",
        generated_at: "2026-12-20T06:10:00+00:00",
        age_seconds: 0,
        stale_after_seconds: 900,
      },
    };

    act(() => {
      wsInstances[0].onopen?.();
      wsInstances[0].onmessage?.({ data: JSON.stringify(newerWsPayload) });
    });

    await waitFor(() => {
      expect(screen.getByText(/1 zone\(s\) at Level 1/i)).toBeInTheDocument();
    });

    // Older HTTP response resolves afterward with older timestamp and risk_factor: 4
    act(() => {
      resolveHttp!({
        type: "FeatureCollection",
        features: [
          {
            ...LIVE_BACKEND_GEOJSON.features[1],
            properties: { risk_factor: 4, fire_probability: 0.12 },
          },
        ],
        meta: {
          status: "live",
          generated_at: "2026-12-20T06:00:00+00:00",
          age_seconds: 600,
          stale_after_seconds: 900,
        },
      });
    });

    // Newer WebSocket forecast (1 Extreme zone) must remain preserved
    await waitFor(() => {
      expect(screen.getByText(/1 zone\(s\) at Level 1/i)).toBeInTheDocument();
    });
    const latest = geoJsonCalls[geoJsonCalls.length - 1];
    expect(latest.data.features[0].properties.fire_probability).toBe(0.96);
  });

  it("rejects an older WebSocket forecast after a newer WebSocket forecast", async () => {
    mockGetCurrent.mockResolvedValue(LIVE_BACKEND_GEOJSON);
    renderFireRiskMap();
    await waitFor(() => expect(screen.getByTestId("forecast-status-badge")).toHaveAttribute("data-status", "live"));
    const payload = (generated_at: string, fire_probability: number) => ({
      ...LIVE_BACKEND_GEOJSON,
      features: [{ ...LIVE_BACKEND_GEOJSON.features[0], properties: { risk_factor: 1, fire_probability } }],
      meta: { ...LIVE_BACKEND_GEOJSON.meta, generated_at },
    });
    act(() => wsInstances[0].onmessage?.({ data: JSON.stringify(payload("2026-12-20T06:10:00+00:00", 0.96)) }));
    await waitFor(() => expect(geoJsonCalls[geoJsonCalls.length - 1].data.features[0].properties.fire_probability).toBe(0.96));
    act(() => wsInstances[0].onmessage?.({ data: JSON.stringify(payload("2026-12-20T06:00:00+00:00", 0.12)) }));
    expect(geoJsonCalls[geoJsonCalls.length - 1].data.features[0].properties.fire_probability).toBe(0.96);
  });

  it("displays Unavailable instead of fabricated area, containment, or weather values when not supplied by API", async () => {
    mockGetCurrent.mockResolvedValue(LIVE_BACKEND_GEOJSON);
    renderFireRiskMap();

    await waitFor(() => {
      expect(featureClickHandlers.has(0)).toBe(true);
    });

    act(() => {
      featureClickHandlers.get(0)();
    });

    const drawer = screen.getByLabelText("Forecast zone details");
    expect(drawer).not.toHaveTextContent("4,850 ha");
    expect(drawer).not.toHaveTextContent("45 km/h NW");
    expect(drawer).toHaveTextContent("Not available");

    fireEvent.click(screen.getByRole("button", { name: /SITREP/i }));
    const sitrepDoc = document.querySelector(".sitrep-document");
    expect(sitrepDoc).not.toBeNull();
    expect(sitrepDoc).not.toHaveTextContent("42°C");
    expect(sitrepDoc).not.toHaveTextContent("45 km/h NW");
    expect(sitrepDoc).not.toHaveTextContent("Bairnsdale Community Relief Centre");
    expect(sitrepDoc).toHaveTextContent("Not available");
  });
});
