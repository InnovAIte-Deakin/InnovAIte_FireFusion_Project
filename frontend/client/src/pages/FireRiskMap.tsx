// Import the style sheet
import '../components/MapPage/MapPage.layout.css'

// Import UI components
import MapLegend from '../components/MapPage/MapLegend'
import SearchLocation from '../components/MapPage/SearchLocation'
import MapControls from '../components/MapPage/MapControls'
import IncidentDrawer from '../components/MapPage/IncidentDrawer'
import CriticalAlertBanner from '../components/MapPage/CriticalAlertBanner'
import ForecastTimeline from '../components/MapPage/ForecastTimeline'
import SituationReportModal from '../components/MapPage/SituationReportModal'
import ForecastStatusBadge from '../components/MapPage/ForecastStatusBadge'
import { ageSecondsNow, formatAge, getForecastStatus } from '../utils/forecastStatus'
import { getFeatures, getRisk, getZoneCenter, isForecastCollection } from '../utils/zones'
import type { ForecastZone } from '../utils/zones'
import type { ForecastMeta } from '../utils/forecastStatus'

// Import Layout
import Layout from "../components/Layout"

// Import WebSocket connection dependency 
import ReconnectingWebSocket from 'reconnecting-websocket'
import { getForecastApiBaseUrl, getForecastWebSocketUrl } from '../apis/forecast-api'

// Import Leaflet
import { useEffect, useRef, useState, useCallback } from 'react'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'

// An empty forecast. The page never shows made-up areas: until the server answers there is nothing to draw.
const EMPTY_FORECAST = { type: 'FeatureCollection', features: [] as ForecastZone[] };

// Basemap Tile Providers
const BASEMAP_TILES = {
  street: {
    url: 'https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',
    options: { attribution: '&copy; OpenStreetMap contributors' }
  },
  dark: {
    url: 'https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png',
    options: { attribution: '&copy; CARTO & OpenStreetMap' }
  },
  satellite: {
    url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
    options: { attribution: 'Tiles &copy; Esri, Maxar, Earthstar Geographics' }
  }
};

// Map risk level to colour
const getRiskColor = (risk: number) => {
  switch (risk) {
    case 1: return '#cc2e2e'; // Extreme
    case 2: return '#cd5c00'; // High
    case 3: return '#ffd043'; // Medium
    case 4: return '#37d90f'; // Low
    case 5: return '#95a5a6'; // Very Low
    default: return '#09a2ad'; // Unknown
  }
};

const STATUS_LABELS: Record<string, string> = {
  loading: 'Loading forecast',
  live: 'Live',
  stale: 'Stale (the forecast may be out of date)',
  unavailable: 'Forecast unavailable',
  unverified: 'Freshness unverified',
};

export default function MapPage() {
  const mapRef = useRef<L.Map | null>(null);
  const baseTileRef = useRef<L.TileLayer | null>(null);
  const geoJsonLayerRef = useRef<L.GeoJSON | null>(null);

  // State Management
  const [currentBasemap, setCurrentBasemap] = useState<'street' | 'dark' | 'satellite'>('street');
  const [selectedZone, setSelectedZone] = useState<ForecastZone | null>(null);
  const [selectedRisks, setSelectedRisks] = useState<number[]>([1, 2, 3, 4, 5]);
  const [isWsConnected, setIsWsConnected] = useState<boolean>(false);
  const [isSitrepOpen, setIsSitrepOpen] = useState<boolean>(false);
  const [isFullscreen, setIsFullscreen] = useState<boolean>(false);
  const [geoData, setGeoData] = useState<any>(EMPTY_FORECAST);

  // Forecast freshness (the backend sends it in the `meta` block)
  const [forecastLoading, setForecastLoading] = useState<boolean>(true);
  const [forecastFailed, setForecastFailed] = useState<boolean>(false);
  const [forecastEmpty, setForecastEmpty] = useState<boolean>(false);
  const [forecastMeta, setForecastMeta] = useState<ForecastMeta | null>(null);
  const [receivedAt, setReceivedAt] = useState<number | null>(null);
  const [now, setNow] = useState<number>(() => Date.now());
  const reloadRef = useRef<() => void>(() => {});
  // Counts the forecasts accepted so far. A slower request must not overwrite a newer forecast.
  const acceptedCountRef = useRef<number>(0);

  // Centre map from search bar
  const centerMap = useCallback((lat: number, lon: number) => {
    if (!mapRef.current) return;
    mapRef.current.flyTo([lat, lon], 11, { duration: 1.2 });
  }, []);

  // Reset to full Victoria view
  const resetToVictoria = useCallback(() => {
    if (!mapRef.current) return;
    mapRef.current.flyTo([-37.0, 144.5], 7, { duration: 1.0 });
  }, []);

  // Zoom controls
  const handleZoomIn = () => mapRef.current?.zoomIn();
  const handleZoomOut = () => mapRef.current?.zoomOut();

  // Switch basemap tile layer
  const handleSelectBasemap = useCallback((type: 'street' | 'dark' | 'satellite') => {
    setCurrentBasemap(type);
    if (!mapRef.current) return;

    if (baseTileRef.current) {
      baseTileRef.current.remove();
    }

    const config = BASEMAP_TILES[type];
    const newTile = L.tileLayer(config.url, config.options).addTo(mapRef.current);
    baseTileRef.current = newTile;
  }, []);

  // Toggle risk level in legend
  const handleToggleRisk = useCallback((level: number) => {
    setSelectedRisks(prev => {
      if (prev.includes(level)) {
        // Don't allow deselecting all
        if (prev.length === 1) return prev;
        return prev.filter(r => r !== level);
      } else {
        return [...prev, level].sort();
      }
    });
  }, []);

  // Reset risk filter
  const handleResetRiskFilter = useCallback(() => {
    setSelectedRisks([1, 2, 3, 4, 5]);
  }, []);

  // Toggle Fullscreen
  const handleToggleFullscreen = () => {
    if (!document.fullscreenElement) {
      document.documentElement.requestFullscreen().then(() => setIsFullscreen(true)).catch(() => {});
    } else {
      document.exitFullscreen().then(() => setIsFullscreen(false)).catch(() => {});
    }
  };

  // Focus a specific zone (centre worked out from its real polygon)
  const handleFocusZone = useCallback((zone: any) => {
    if (!mapRef.current || !zone) return;
    const center = getZoneCenter(zone);
    if (center) {
      mapRef.current.flyTo(center, 10, { duration: 1.0 });
    }
  }, []);

  // Render GeoJSON risk polygons
  const renderGeoJSON = useCallback((data: any, filterRisks: number[]) => {
    if (!mapRef.current) return;

    if (geoJsonLayerRef.current) {
      geoJsonLayerRef.current.remove();
    }

    geoJsonLayerRef.current = L.geoJSON(data, {
      filter: (feature: any) => {
        const risk = feature.properties?.risk_factor;
        return filterRisks.includes(risk);
      },
      style: (feature: any) => {
        const color = getRiskColor(feature.properties?.risk_factor);
        return {
          color: color,
          fillColor: color,
          fillOpacity: 0.45,
          weight: 2.5,
        };
      },
      onEachFeature: (feature: any, layer: any) => {
        layer.on('click', () => {
          setSelectedZone(feature);
          const center = getZoneCenter(feature);
          if (center) {
            mapRef.current?.panTo(center);
          }
        });

        // Hover effect
        layer.on('mouseover', function (this: any) {
          this.setStyle({ weight: 4, fillOpacity: 0.65 });
        });
        layer.on('mouseout', function (this: any) {
          geoJsonLayerRef.current?.resetStyle(this);
        });
      }
    }).addTo(mapRef.current);
  }, []);

  // Initialize Map
  useEffect(() => {
    const map = L.map('map', {
      zoomControl: false,
    }).setView([-37.0, 144.5], 7);

    mapRef.current = map;

    // Create Initial Tile Layer
    const baseTile = L.tileLayer(BASEMAP_TILES.street.url, BASEMAP_TILES.street.options).addTo(map);
    baseTileRef.current = baseTile;

    // Compare backend generation timestamps, not arrival order or the browser clock.
    let latestGeneratedAt: number | null = null;
    let active = true;

    // Accepts a forecast from the backend (REST or WebSocket) and records its freshness.
    const acceptForecast = (data: any) => {
      if (!isForecastCollection(data)) {
        throw new Error('Forecast is not a FeatureCollection');
      }
      const meta: ForecastMeta | null =
        data.meta && typeof data.meta === 'object' ? data.meta : null;
      const generatedAt = typeof meta?.generated_at === 'string' ? Date.parse(meta.generated_at) : NaN;
      if (Number.isFinite(generatedAt)) {
        if (latestGeneratedAt !== null && generatedAt < latestGeneratedAt) return;
        latestGeneratedAt = generatedAt;
      }
      acceptedCountRef.current += 1;
      setGeoData(data);
      setSelectedZone(null);
      setForecastMeta(meta);
      setForecastEmpty(data.features.length === 0);
      setForecastFailed(false);
      setReceivedAt(Date.now());
      setForecastLoading(false);
    };

    const loadGeoJSON = async () => {
      const acceptedAtStart = acceptedCountRef.current;
      setForecastLoading(true);
      try {
        const response = await fetch(`${getForecastApiBaseUrl()}/bushfire-forecast`);
        if (!response.ok) throw new Error(`HTTP error ${response.status}`);
        const data = await response.json();
        // A live update arrived while this request was running. It is newer, so keep it.
        if (!active || acceptedCountRef.current !== acceptedAtStart) return;
        acceptForecast(data);
      } catch (error) {
        // Same rule for failures: an older failed request must not wipe a newer forecast.
        if (!active || acceptedCountRef.current !== acceptedAtStart) return;
        console.warn('Forecast request failed:', error);
        // No example areas are drawn. The map is empty and the badge says it is unavailable.
        setGeoData(EMPTY_FORECAST);
        setForecastMeta(null);
        setForecastEmpty(false);
        setForecastFailed(true);
        setReceivedAt(null);
        setSelectedZone(null);
      } finally {
        if (active) setForecastLoading(false);
      }
    };

    reloadRef.current = loadGeoJSON;
    loadGeoJSON();

    // WebSocket set up for live updates
    const ws = new ReconnectingWebSocket(getForecastWebSocketUrl());

    ws.onopen = () => {
      if (active) setIsWsConnected(true);
    };

    ws.onmessage = (event) => {
      try {
        if (!active) return;
        const data = JSON.parse(event.data);
        acceptForecast(data);
      } catch (error) {
        console.error('WebSocket data error:', error);
      }
    };

    ws.onerror = (err) => {
      console.warn('WebSocket reconnecting:', err);
      if (active) setIsWsConnected(false);
    };

    ws.onclose = () => {
      if (active) setIsWsConnected(false);
    };

    return () => {
      active = false;
      ws.close();
      map.remove();
    };
  }, []);

  // Refresh "now" every 30 seconds so the age text and live/stale check stay up to date
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 30000);
    return () => clearInterval(timer);
  }, []);

  // Update polygon layers whenever the risk filter or the forecast changes
  useEffect(() => {
    if (mapRef.current && geoData) {
      renderGeoJSON(geoData, selectedRisks);
    }
  }, [selectedRisks, geoData, renderGeoJSON]);

  // Level 1 (Extreme) zones in the real forecast. None when there is no forecast.
  const extremeZones = getFeatures(geoData).filter((f) => getRisk(f) === 1);
  const primaryExtremeZone = extremeZones[0];

  const forecastStatus = getForecastStatus({
    loading: forecastLoading,
    failed: forecastFailed,
    empty: forecastEmpty,
    meta: forecastMeta,
    receivedAt,
    now,
  });

  const forecastAgeText = (() => {
    const age = ageSecondsNow(forecastMeta, receivedAt, now);
    const text = formatAge(age);
    return text ? `Updated ${text}` : undefined;
  })();

  return (
    <Layout title="Fire Map" showTopbar={false}>
      <div className="map-page">

        {/* 1. Search Bar */}
        <SearchLocation
          onSelect={(location) => {
            if (location?.lat && location?.lon) {
              centerMap(location.lat, location.lon);
            }
          }}
        />

        {/* 2. Critical Alert Banner */}
        <CriticalAlertBanner
          extremeZonesCount={forecastStatus === 'live' ? extremeZones.length : 0}
          onFocusCritical={() => {
            if (primaryExtremeZone) {
              setSelectedZone(primaryExtremeZone);
              handleFocusZone(primaryExtremeZone);
            }
          }}
        />

        {/* 2b. Forecast freshness badge (live / stale / unavailable) */}
        <ForecastStatusBadge
          status={forecastStatus}
          meta={forecastMeta}
          receivedAt={receivedAt}
          now={now}
          empty={forecastEmpty}
          onRetry={() => reloadRef.current()}
        />

        {/* 3. Floating Map Controls (Top Right) */}
        <MapControls
          onZoomIn={handleZoomIn}
          onZoomOut={handleZoomOut}
          onResetView={resetToVictoria}
          currentBasemap={currentBasemap}
          onSelectBasemap={handleSelectBasemap}
          onOpenSitrep={() => setIsSitrepOpen(true)}
          isFullscreen={isFullscreen}
          onToggleFullscreen={handleToggleFullscreen}
          isConnected={isWsConnected}
        />

        {/* 4. Interactive Incident Detail Drawer */}
        {selectedZone && (
          <IncidentDrawer
            zone={selectedZone}
            onClose={() => setSelectedZone(null)}
            onFocusZone={handleFocusZone}
            updatedText={forecastAgeText}
          />
        )}

        {/* 5. Forecast Progression Timeline Scrubber */}
        <ForecastTimeline />

        {/* 6. Interactive Risk Filter Legend */}
        <MapLegend
          selectedRisks={selectedRisks}
          onToggleRisk={handleToggleRisk}
          onResetRiskFilter={handleResetRiskFilter}
        />

        {/* 7. Fullscreen Map Leaflet Canvas */}
        <div className="map-main">
          <div id="map"></div>
        </div>

        {/* 8. Emergency Situation Report (SITREP) Printable Modal */}
        <SituationReportModal
          isOpen={isSitrepOpen}
          onClose={() => setIsSitrepOpen(false)}
          meta={forecastMeta}
          statusLabel={STATUS_LABELS[forecastStatus]}
          zonesData={geoData}
        />

      </div>
    </Layout>
  );
}