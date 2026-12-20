import React from 'react';
import { X, AlertTriangle, MapPin, Clock, PhoneCall, Crosshair, ExternalLink } from 'lucide-react';
import { formatCoordinates, formatProbability, getRisk, getZoneCenter, RISK_LABELS } from '../../utils/zones';

const RISK_COLOURS = {
  1: '#cc2e2e',
  2: '#cd5c00',
  3: '#ffd043',
  4: '#37d90f',
  5: '#95a5a6',
};

// Shows only what the forecast really contains: the risk level, the model's fire
// probability (when it sends one), and where the zone is. Anything else is "Not available".
export default function IncidentDrawer({ zone, onClose, onFocusZone, updatedText }) {
  if (!zone) return null;

  const risk = getRisk(zone);
  const colour = RISK_COLOURS[risk] || '#475569';
  const label = risk ? RISK_LABELS[risk] : 'Risk level not available';
  const probability = formatProbability(zone);
  const coordinates = formatCoordinates(getZoneCenter(zone));

  return (
    <aside className="incident-drawer-wrap" aria-label="Forecast zone details">
      <div className="incident-drawer-header">
        <div className="header-badge-row">
          <span className="incident-risk-pill" style={{ backgroundColor: colour, color: risk === 3 ? '#1f2937' : '#fff' }}>
            <AlertTriangle size={14} />
            {label}
          </span>
          {updatedText && (
            <span className="incident-updated-tag">
              <Clock size={12} />
              {updatedText}
            </span>
          )}
        </div>

        <button className="incident-close-btn" onClick={onClose} aria-label="Close zone details" title="Close details">
          <X size={18} />
        </button>
      </div>

      <div className="incident-drawer-body">
        <h2 className="incident-zone-title">Forecast zone</h2>
        <div className="incident-location-row">
          <MapPin size={14} className="text-orange" />
          <span>{coordinates ? `Centre: ${coordinates}` : 'Location not available'}</span>
        </div>

        <div className="incident-advice-box" style={{ borderColor: colour, backgroundColor: '#f8fafc' }}>
          <p className="advice-text">
            This is the model's predicted fire risk for this area. It is not an official warning.
            For warnings and evacuation advice, follow VicEmergency and local emergency services.
          </p>
        </div>

        <div className="incident-metrics-grid">
          <div className="metric-card">
            <span className="metric-label">Predicted risk level</span>
            <strong className="metric-value">{risk ? `${risk} of 5 (1 is most severe)` : 'Not available'}</strong>
          </div>
          <div className="metric-card">
            <span className="metric-label">Fire probability</span>
            <strong className="metric-value">{probability ?? 'Not available'}</strong>
          </div>
          <div className="metric-card">
            <span className="metric-label">Burn area</span>
            <strong className="metric-value">Not available</strong>
          </div>
          <div className="metric-card">
            <span className="metric-label">Containment</span>
            <strong className="metric-value">Not available</strong>
          </div>
        </div>

        <div className="incident-actions-row">
          <button
            className="incident-primary-btn"
            onClick={() => onFocusZone(zone)}
            disabled={!coordinates}
            title="Recenter and zoom directly into this zone"
          >
            <Crosshair size={15} />
            <span>Focus Zone</span>
          </button>

          <a href="https://emergency.vic.gov.au" target="_blank" rel="noreferrer" className="incident-primary-btn" title="Official warnings">
            <ExternalLink size={15} />
            <span>VicEmergency</span>
          </a>

          <a href="tel:000" className="incident-emergency-call-btn" title="Emergency Services (000)">
            <PhoneCall size={15} />
            <span>Call 000</span>
          </a>
        </div>
      </div>
    </aside>
  );
}
