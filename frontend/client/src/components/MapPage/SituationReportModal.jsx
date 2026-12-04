import React from 'react';
import { X, Printer, Wind, Thermometer, Droplets, Eye } from 'lucide-react';

const SITREP_RISK_META = {
  1: {
    pillClass: 'extreme',
    label: 'Level 1: Extreme',
    defaultAreaHa: 4850,
    defaultContainment: 15,
    action: 'EVACUATE IMMEDIATELY',
    urgent: true,
  },
  2: {
    pillClass: 'high',
    label: 'Level 2: High',
    defaultAreaHa: 2100,
    defaultContainment: 42,
    action: 'Watch and Act - Prepare to leave',
    urgent: false,
  },
  3: {
    pillClass: 'medium',
    label: 'Level 3: Medium',
    defaultAreaHa: 650,
    defaultContainment: 78,
    action: 'Stay Informed & Monitor',
    urgent: false,
  },
  4: {
    pillClass: 'low',
    label: 'Level 4: Low',
    defaultAreaHa: 180,
    defaultContainment: 96,
    action: 'Under Control / Patrol',
    urgent: false,
  },
  5: {
    pillClass: 'very-low',
    label: 'Level 5: Very Low',
    defaultAreaHa: 0,
    defaultContainment: 100,
    action: 'Standard Seasonal Vigilance',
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
            <p className="sitrep-subtitle">State Emergency Service & CFA Operational Briefing</p>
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
              <small>TIMESTAMP (AEST):</small>
              <strong>{nowStr}</strong>
              {forecastMeta?.status && (
                <small>SOURCE STATUS: {forecastMeta.status.toUpperCase()}</small>
              )}
            </div>
          </div>

          <hr className="doc-divider" />

          {/* Meteorological summary */}
          <section className="doc-section">
            <h4 className="doc-section-title">1. METEOROLOGICAL THREAT INDEX</h4>
            <div className="doc-grid-4">
              <div className="doc-stat-box alert">
                <span className="stat-label"><Thermometer size={14} /> Ambient Temp</span>
                <span className="stat-val">{weatherData?.temp || '42°C'}</span>
                <small className="stat-tag">Heatwave Active</small>
              </div>
              <div className="doc-stat-box warning">
                <span className="stat-label"><Wind size={14} /> Wind Speed</span>
                <span className="stat-val">{weatherData?.wind || '45 km/h NW'}</span>
                <small className="stat-tag">High Gust Exposure</small>
              </div>
              <div className="doc-stat-box danger">
                <span className="stat-label"><Droplets size={14} /> Relative Humidity</span>
                <span className="stat-val">{weatherData?.humidity || '18%'}</span>
                <small className="stat-tag">Critical Fuel Dryness</small>
              </div>
              <div className="doc-stat-box">
                <span className="stat-label"><Eye size={14} /> Visibility</span>
                <span className="stat-val">{weatherData?.visibility || '3 km'}</span>
                <small className="stat-tag">Smoke Hazard</small>
              </div>
            </div>
          </section>

          {/* Incident Table driven dynamically by forecast GeoJSON */}
          <section className="doc-section">
            <h4 className="doc-section-title">2. ACTIVE INCIDENT SECTORS & PERIMETERS</h4>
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
                        : '—';
                    const areaVal = props.areaHa ?? meta.defaultAreaHa;
                    const containmentVal = props.containment ?? meta.defaultContainment;

                    return (
                      <tr key={props.id || idx}>
                        <td><strong>{sectorName}</strong></td>
                        <td>
                          <span className={`doc-pill ${meta.pillClass}`}>
                            {meta.label}
                          </span>
                        </td>
                        <td>{probStr}</td>
                        <td>{areaVal.toLocaleString()} ha</td>
                        <td>{containmentVal}%</td>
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
              <li><strong>Bairnsdale Community Relief Centre:</strong> OPEN - 65% Capacity. Medical support on site.</li>
              <li><strong>Ballarat Regional Safe Haven:</strong> OPEN - Ready for Grampians evacuees.</li>
              <li><strong>Road Closures:</strong> Great Alpine Road between Harrietville and Mount Hotham CLOSED to all civilian traffic.</li>
              <li><strong>Total Fire Ban:</strong> In effect statewide for 24 hours. No open fires or machinery operations permitted.</li>
            </ul>
          </section>

          <div className="doc-footer">
            <small>CONFIDENTIAL & AUTHORIZED FOR CFA / SES / EMERGENCY COMMAND OPERATIONS ONLY</small>
          </div>
        </div>
      </div>
    </div>
  );
}
