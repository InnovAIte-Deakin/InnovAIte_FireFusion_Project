import React from 'react';
import {
  X,
  AlertTriangle,
  Flame,
  Wind,
  ShieldCheck,
  MapPin,
  Clock,
  PhoneCall,
  Crosshair,
  ExternalLink
} from 'lucide-react';

const RISK_MAP = {
  1: {
    label: 'Level 1: Extreme',
    color: '#cc2e2e',
    bg: '#fee2e2',
    threat: 'Modelled forecast risk, not a confirmed incident',
    evacuationAdvice: 'Check VicEmergency for official warnings and instructions.',
    containment: 15,
    areaHa: 4850
  },
  2: {
    label: 'Level 2: High',
    color: '#cd5c00',
    bg: '#ffedd5',
    threat: 'Modelled forecast risk, not a confirmed incident',
    evacuationAdvice: 'Check VicEmergency for official warnings and instructions.',
    containment: 42,
    areaHa: 2100
  },
  3: {
    label: 'Level 3: Medium',
    color: '#eab308',
    bg: '#fef9c3',
    threat: 'Modelled forecast risk, not a confirmed incident',
    evacuationAdvice: 'Check VicEmergency for official warnings and instructions.',
    containment: 78,
    areaHa: 650
  },
  4: {
    label: 'Level 4: Low',
    color: '#22c55e',
    bg: '#dcfce7',
    threat: 'Modelled forecast risk, not a confirmed incident',
    evacuationAdvice: 'Check VicEmergency for official warnings and instructions.',
    containment: 96,
    areaHa: 180
  },
  5: {
    label: 'Level 5: Very Low',
    color: '#64748b',
    bg: '#f1f5f9',
    threat: 'Modelled forecast risk, not a confirmed incident',
    evacuationAdvice: 'Check VicEmergency for official warnings and instructions.',
    containment: 100,
    areaHa: 0
  }
};

function formatUpdatedLabel(forecastMeta) {
  if (!forecastMeta) return 'Freshness unavailable';
  if (forecastMeta.status === 'fallback') return 'Demo / Simulated';
  if (typeof forecastMeta.age_seconds === 'number') {
    if (forecastMeta.age_seconds < 60) return 'Updated just now';
    const mins = Math.floor(forecastMeta.age_seconds / 60);
    if (mins < 60) return `Updated ${mins}m ago`;
    const hrs = Math.floor(mins / 60);
    return `Updated ${hrs}h ${mins % 60}m ago`;
  }
  if (forecastMeta.status === 'stale') return 'Stale forecast';
  if (forecastMeta.status === 'live') return 'Live forecast';
  return 'Freshness unavailable';
}

export default function IncidentDrawer({ zone, forecastMeta, onClose, onFocusZone }) {
  if (!zone) return null;

  const riskNum = zone.properties?.risk_factor || 3;
  const meta = RISK_MAP[riskNum] || RISK_MAP[3];

  const zoneName = zone.properties?.name || `Victorian Fire Sector ${zone.properties?.id || '#' + riskNum}`;
  const coordinatesStr = zone.properties?.center
    ? `${Math.abs(zone.properties.center[0]).toFixed(3)}° S, ${Math.abs(zone.properties.center[1]).toFixed(3)}° E`
    : 'Victoria, Australia';

  const hasAreaHa = typeof zone.properties?.areaHa === 'number';
  const hasContainment = typeof zone.properties?.containment === 'number';
  const areaHaText = hasAreaHa
    ? `${zone.properties.areaHa.toLocaleString()} ha`
    : 'Unavailable';
  const containmentText = hasContainment
    ? `${zone.properties.containment}%`
    : 'Unavailable';
  const hasFireProbability = typeof zone.properties?.fire_probability === 'number';
  const fireProbabilityText = hasFireProbability
    ? `${Math.round(zone.properties.fire_probability * 100)}%`
    : 'Not supplied';
  const updatedLabel = formatUpdatedLabel(forecastMeta);

  return (
    <aside className="incident-drawer-wrap" aria-label="Incident Detail Panel">
      {/* Header */}
      <div className="incident-drawer-header">
        <div className="header-badge-row">
          <span
            className="incident-risk-pill"
            style={{ backgroundColor: meta.color, color: '#fff' }}
          >
            <AlertTriangle size={14} />
            {meta.label}
          </span>
          <span className="incident-updated-tag">
            <Clock size={12} />
            {updatedLabel}
          </span>
        </div>

        <button
          className="incident-close-btn"
          onClick={onClose}
          aria-label="Close Incident Panel"
          title="Close details"
        >
          <X size={18} />
        </button>
      </div>

      <div className="incident-drawer-body">
        {/* Title and location */}
        <h2 className="incident-zone-title">{zoneName}</h2>
        <div className="incident-location-row">
          <MapPin size={14} className="text-orange" />
          <span>{coordinatesStr}</span>
        </div>

        {/* Warning Banner */}
        <div
          className="incident-advice-box"
          style={{ borderColor: meta.color, backgroundColor: meta.bg }}
        >
          <div className="advice-headline" style={{ color: meta.color }}>
            <Flame size={16} />
            <strong>{meta.threat}</strong>
          </div>
          <p className="advice-text">{meta.evacuationAdvice}</p>
        </div>

        {/* Metrics Grid */}
        <div className="incident-metrics-grid">
          <div className="metric-card">
            <span className="metric-label">AI Fire Probability</span>
            <strong className="metric-value">{fireProbabilityText}</strong>
          </div>
          <div className="metric-card">
            <span className="metric-label">Estimated Burn Area</span>
            <strong className="metric-value">{areaHaText}</strong>
          </div>
          <div className="metric-card">
            <span className="metric-label">Containment Line</span>
            <strong className="metric-value">{containmentText}</strong>
          </div>
          <div className="metric-card">
            <span className="metric-label">Wind Gust Exposure</span>
            <strong className="metric-value">Unavailable</strong>
          </div>
        </div>

        {/* Containment progress (only rendered when supplied by Backend) */}
        {hasContainment && (
          <div className="containment-bar-section">
            <div className="containment-labels">
              <span>Containment Progress</span>
              <span>{zone.properties.containment}%</span>
            </div>
            <div className="containment-track">
              <div
                className="containment-fill"
                style={{
                  width: `${zone.properties.containment}%`,
                  backgroundColor: meta.color
                }}
              />
            </div>
          </div>
        )}

        {/* Action Checklist */}
        <div className="incident-checklist-section">
          <h3 className="section-title">Official emergency information</h3>
          <ul className="directives-list">
            <li>
              <ShieldCheck size={14} className="text-green" />
              <span>Check official evacuation routes via VicEmergency</span>
            </li>
            <li>
              <ShieldCheck size={14} className="text-green" />
              <span>Verify relief centre availability with authorities</span>
            </li>
            <li>
              <ShieldCheck size={14} className="text-green" />
              <span>Check official road closure information</span>
            </li>
          </ul>
        </div>

        {/* Footer actions */}
        <div className="incident-actions-row">
          <button
            className="incident-primary-btn"
            onClick={() => onFocusZone(zone)}
            title="Recenter and zoom directly into this zone"
          >
            <Crosshair size={15} />
            <span>Focus Zone</span>
          </button>
          
          <a
            href="tel:000"
            className="incident-emergency-call-btn"
            title="Emergency Services (000)"
          >
            <PhoneCall size={15} />
            <span>Call 000</span>
          </a>
        </div>
      </div>
    </aside>
  );
}
