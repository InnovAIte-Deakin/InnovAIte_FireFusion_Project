import React, { useState } from 'react';
import { Clock, ChevronDown, ChevronUp } from 'lucide-react';

// The server sends one forecast snapshot. It does not send forecasts for later hours,
// so the later steps are shown as not available instead of being made up.
const TIMELINE_STEPS = [
  { id: 0, label: 'Latest forecast', desc: 'From the model', available: true },
  { id: 2, label: '+2 hrs', desc: 'Not available', available: false },
  { id: 4, label: '+4 hrs', desc: 'Not available', available: false },
  { id: 8, label: '+8 hrs', desc: 'Not available', available: false },
  { id: 12, label: '+12 hrs', desc: 'Not available', available: false },
];

export default function ForecastTimeline() {
  const [collapsed, setCollapsed] = useState(false);

  return (
    <div className={`forecast-timeline-container ${collapsed ? 'collapsed' : ''}`} aria-label="Forecast time horizon">
      <div className="timeline-header">
        <div className="timeline-title-wrap">
          <Clock size={13} className="text-orange" />
          <span className="timeline-title">Forecast Horizon</span>
          {collapsed && <span className="timeline-collapsed-badge">Latest forecast</span>}
        </div>

        <div className="timeline-controls-row">
          <button
            type="button"
            className="timeline-toggle-btn"
            onClick={() => setCollapsed(!collapsed)}
            title={collapsed ? 'Expand timeline' : 'Minimize timeline'}
          >
            {collapsed ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
          </button>
        </div>
      </div>

      {!collapsed && (
        <div className="timeline-track-bar">
          {TIMELINE_STEPS.map((step) => (
            <button
              type="button"
              key={step.id}
              className={`timeline-step-btn ${step.available ? 'active' : 'is-unavailable'}`}
              disabled={!step.available}
              aria-disabled={!step.available}
            >
              <div className="step-node" />
              <span className="step-label">{step.label}</span>
              <span className="step-sublabel">{step.desc}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
