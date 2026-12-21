import React from 'react';
import { X, Printer } from 'lucide-react';
import { formatCoordinates, formatProbability, getFeatures, getRisk, getZoneCenter, RISK_LABELS } from '../../utils/zones';

const NOT_AVAILABLE = 'Not available';

function formatTime(iso) {
  if (!iso) return null;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return null;
  return d.toLocaleString('en-AU', { dateStyle: 'full', timeStyle: 'medium', timeZone: 'Australia/Melbourne' });
}

// Printable summary of the latest forecast. It contains only what the forecast
// provides. Weather, shelters, road closures and fire bans are not sent by the
// server, so they are listed as not available instead of being filled in.
export default function SituationReportModal({ isOpen, onClose, zonesData, meta, statusLabel }) {
  if (!isOpen) return null;

  const zones = getFeatures(zonesData);
  const generated = formatTime(meta?.generated_at);
  const printedAt = formatTime(new Date().toISOString());

  const counts = [1, 2, 3, 4, 5].map((level) => ({
    level,
    count: zones.filter((z) => getRisk(z) === level).length,
  }));

  const sorted = zones
    .map((z) => ({ zone: z, risk: getRisk(z) }))
    .sort((a, b) => (a.risk ?? 9) - (b.risk ?? 9));

  return (
    <div className="sitrep-modal-backdrop" onClick={onClose}>
      <div className="sitrep-modal-content" onClick={(e) => e.stopPropagation()}>
        <div className="sitrep-modal-header no-print">
          <div>
            <h2 className="sitrep-title">Forecast Summary Report</h2>
            <p className="sitrep-subtitle">Built only from the latest model forecast</p>
          </div>

          <div className="sitrep-header-actions">
            <button className="sitrep-action-btn primary" onClick={() => window.print()} title="Print or Save as PDF">
              <Printer size={16} />
              <span>Print / Save PDF</span>
            </button>
            <button className="sitrep-close-btn" onClick={onClose} title="Close">
              <X size={20} />
            </button>
          </div>
        </div>

        <div className="sitrep-document">
          <div className="doc-header">
            <div className="doc-branding">
              <span className="doc-badge">FIREFUSION</span>
              <h3>FIRE RISK FORECAST SUMMARY</h3>
            </div>
            <div className="doc-timestamp">
              <small>FORECAST GENERATED (AEST):</small>
              <strong>{generated ?? NOT_AVAILABLE}</strong>
              <small>Printed: {printedAt}</small>
            </div>
          </div>

          <hr className="doc-divider" />

          <section className="doc-section">
            <h4 className="doc-section-title">1. FORECAST STATUS</h4>
            <p>{statusLabel ?? NOT_AVAILABLE}{meta?.message ? `. ${meta.message}` : ''}</p>
            <p>This summary is a model prediction. It is not an official warning. For warnings and
              evacuation advice, follow VicEmergency (emergency.vic.gov.au) and local emergency services.</p>
          </section>

          <section className="doc-section">
            <h4 className="doc-section-title">2. FORECAST ZONES BY RISK LEVEL</h4>
            {zones.length === 0 ? (
              <p>No forecast zones are available.</p>
            ) : (
              <>
                <p>{zones.length} forecast zone(s):</p>
                <ul className="doc-bullet-list">
                  {counts.filter((c) => c.count > 0).map((c) => (
                    <li key={c.level}><strong>{RISK_LABELS[c.level]}:</strong> {c.count}</li>
                  ))}
                </ul>
                <table className="doc-table">
                  <thead>
                    <tr>
                      <th>Zone centre</th>
                      <th>Risk Rating</th>
                      <th>Fire probability</th>
                    </tr>
                  </thead>
                  <tbody>
                    {sorted.map(({ zone, risk }, i) => (
                      <tr key={i}>
                        <td>{formatCoordinates(getZoneCenter(zone)) ?? NOT_AVAILABLE}</td>
                        <td>{risk ? RISK_LABELS[risk] : NOT_AVAILABLE}</td>
                        <td>{formatProbability(zone) ?? NOT_AVAILABLE}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </>
            )}
          </section>

          <section className="doc-section">
            <h4 className="doc-section-title">3. INFORMATION NOT AVAILABLE</h4>
            <ul className="doc-bullet-list">
              <li>Weather conditions: {NOT_AVAILABLE}</li>
              <li>Active fire perimeters, burn area and containment: {NOT_AVAILABLE}</li>
              <li>Evacuation centres and road closures: {NOT_AVAILABLE}</li>
              <li>Total fire ban status: {NOT_AVAILABLE}</li>
            </ul>
          </section>
        </div>
      </div>
    </div>
  );
}
