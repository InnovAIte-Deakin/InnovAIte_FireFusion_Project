import React from 'react';
import { X, Printer, Wind, Thermometer, Droplets, Eye } from 'lucide-react';

const SITREP_RISK_META = {
  1: {
    pillClass: 'extreme',
    label: 'Level 1: Extreme',
    defaultAreaHa: 4850,
    defaultContainment: 15,
    action: 'Check official VicEmergency advice',
    urgent: true,
  },
  2: {
    pillClass: 'high',
    label: 'Level 2: High',
    defaultAreaHa: 2100,
    defaultContainment: 42,
    action: 'Check official VicEmergency advice',
    urgent: false,
  },
  3: {
    pillClass: 'medium',
    label: 'Level 3: Medium',
    defaultAreaHa: 650,
    defaultContainment: 78,
    action: 'Check official VicEmergency advice',
    urgent: false,
  },
  4: {
    pillClass: 'low',
    label: 'Level 4: Low',
    defaultAreaHa: 180,
    defaultContainment: 96,
    action: 'Check official VicEmergency advice',
    urgent: false,
  },
  5: {
    pillClass: 'very-low',
    label: 'Level 5: Very Low',
    defaultAreaHa: 0,
    defaultContainment: 100,
    action: 'Check official VicEmergency advice',
    urgent: false,
  },
};

export default function SituationReportModal({
  isOpen,
  onClose,
  weatherData,
  zonesData,
  forecastMeta,
}) {
  if (!isOpen) return null;

  const nowStr = new Date().toLocaleString('en-AU', {
    dateStyle: 'full',
    timeStyle: 'medium',
    timeZone: 'Australia/Melbourne'
  });

  const handlePrint = () => {
    window.print();
  };

  const features = Array.isArray(zonesData?.features)
    ? [...zonesData.features].sort(
        (a, b) => (a?.properties?.risk_factor || 5) - (b?.properties?.risk_factor || 5)
      )
    : [];

  return (
    <div className="sitrep-modal-backdrop" onClick={onClose}>
      <div className="sitrep-modal-content" onClick={(e) => e.stopPropagation()}>
        {/* Modal Header */}
        <div className="sitrep-modal-header no-print">
          <div>
            <h2 className="sitrep-title">Emergency Situation Report (SITREP)</h2>
            <p className="sitrep-subtitle">FireFusion prototype forecast summary</p>
          </div>

          <div className="sitrep-header-actions">
            <button className="sitrep-action-btn primary" onClick={handlePrint} title="Print or Save as PDF">
              <Printer size={16} />
              <span>Print / Save PDF</span>
            </button>
            <button className="sitrep-close-btn" onClick={onClose} title="Close">
              <X size={20} />
            </button>
          </div>
        </div>

        {/* Printable Report Body */}
        <div className="sitrep-document">
          <div className="doc-header">
            <div className="doc-branding">
              <span className="doc-badge">FIREFUSION OPS</span>
              <h3>VICTORIAN BUSHFIRE EMERGENCY SITREP</h3>
            </div>
            <div className="doc-timestamp">
              <small>TIMESTAMP (MELBOURNE):</small>
              <strong>{nowStr}</strong>
              {forecastMeta?.status && (
                <small>
                  SOURCE STATUS:{' '}
                  {forecastMeta.status === 'fallback'
                    ? 'DEMO / SIMULATED (NOT LIVE)'
                    : forecastMeta.status.toUpperCase()}
                </small>
              )}
            </div>
          </div>

          <hr className="doc-divider" />

          {/* Meteorological summary */}
          <section className="doc-section">
            <h4 className="doc-section-title">1. METEOROLOGICAL THREAT INDEX</h4>
            <div className="doc-grid-4">
              <div className="doc-stat-box">
                <span className="stat-label"><Thermometer size={14} /> Ambient Temp</span>
                <span className="stat-val">{weatherData?.temp || 'Unavailable'}</span>
                <small className="stat-tag">{weatherData?.temp ? 'Live telemetry' : 'Not supplied by API'}</small>
              </div>
              <div className="doc-stat-box">
                <span className="stat-label"><Wind size={14} /> Wind Speed</span>
                <span className="stat-val">{weatherData?.wind || 'Unavailable'}</span>
                <small className="stat-tag">{weatherData?.wind ? 'Live telemetry' : 'Not supplied by API'}</small>
              </div>
              <div className="doc-stat-box">
                <span className="stat-label"><Droplets size={14} /> Relative Humidity</span>
                <span className="stat-val">{weatherData?.humidity || 'Unavailable'}</span>
                <small className="stat-tag">{weatherData?.humidity ? 'Live telemetry' : 'Not supplied by API'}</small>
              </div>
              <div className="doc-stat-box">
                <span className="stat-label"><Eye size={14} /> Visibility</span>
                <span className="stat-val">{weatherData?.visibility || 'Unavailable'}</span>
                <small className="stat-tag">{weatherData?.visibility ? 'Live telemetry' : 'Not supplied by API'}</small>
              </div>
            </div>
          </section>

          {/* Incident Table driven dynamically by forecast GeoJSON */}
          <section className="doc-section">
            <h4 className="doc-section-title">2. MODELLED FORECAST SECTORS</h4>
            <table className="doc-table">
              <thead>
                <tr>
                  <th>Sector / Area</th>
                  <th>Risk Rating</th>
                  <th>Fire Prob.</th>
                  <th>Est. Area</th>
                  <th>Containment</th>
                  <th>Public Action</th>
                </tr>
              </thead>
              <tbody>
                {features.length === 0 ? (
                  <tr>
                    <td colSpan={6}>
                      {forecastMeta?.message || 'No active forecast risk zones reported by the prediction service.'}
                    </td>
                  </tr>
                ) : (
                  features.map((feature, idx) => {
                    const props = feature?.properties || {};
                    const risk = props.risk_factor || 3;
                    const meta = SITREP_RISK_META[risk] || SITREP_RISK_META[3];
                    const sectorName = props.name || `Victorian Forecast Sector #${idx + 1}`;
                    const probStr =
                      typeof props.fire_probability === 'number'
                        ? `${Math.round(props.fire_probability * 100)}%`
                        : 'Unavailable';
                    const areaStr =
                      typeof props.areaHa === 'number'
                        ? `${props.areaHa.toLocaleString()} ha`
                        : 'Unavailable';
                    const containmentStr =
                      typeof props.containment === 'number'
                        ? `${props.containment}%`
                        : 'Unavailable';

                    return (
                      <tr key={props.id || idx}>
                        <td><strong>{sectorName}</strong></td>
                        <td>
                          <span className={`doc-pill ${meta.pillClass}`}>
                            {meta.label}
                          </span>
                        </td>
                        <td>{probStr}</td>
                        <td>{areaStr}</td>
                        <td>{containmentStr}</td>
                        <td>
                          {meta.urgent ? (
                            <strong className="text-red">{meta.action}</strong>
                          ) : (
                            meta.action
                          )}
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </section>

          {/* Strategic actions */}
          <section className="doc-section">
            <h4 className="doc-section-title">3. EVACUATION CENTERS & INFRASTRUCTURE</h4>
            <ul className="doc-bullet-list">
              <li><strong>Evacuation Shelters:</strong> Live relief centre capacity feed is currently unavailable from the backend API.</li>
              <li><strong>Road Closures:</strong> Live road-closure telemetry is currently unavailable; verify via VicEmergency before dispatch.</li>
            </ul>
          </section>

          <div className="doc-footer">
            <small>PROTOTYPE FORECAST ONLY. NOT AN OFFICIAL EMERGENCY WARNING.</small>
          </div>
        </div>
      </div>
    </div>
  );
}
