# Frontend testing

Automated tests for the Fire Risk Map. They check that forecasts are drawn, and that the
live, stale, unavailable, unverified and loading states are shown correctly.

## How to run

From the frontend/client folder:

    npm install
    npm test

Tools: vitest, jsdom and Testing Library. No real backend is needed, because the tests
fake the forecast request and the WebSocket.

## What the status badge follows

The backend decides freshness and sends it in the `meta` block of the forecast
(GET /api/bushfire-forecast and WS /api/ws). See backend/docs/fire-risk-map-graceful-degradation.md.

| meta.status | Badge | Notes |
| --- | --- | --- |
| live | Live | Shows the age. Turns Stale by itself if the page stays open past stale_after_seconds. |
| stale | Stale | Shows meta.message. The areas are still drawn. |
| unavailable | Forecast unavailable | Shows meta.message. No areas. |

Extra states that only the frontend knows about:

| State | When |
| --- | --- |
| Loading | The request is still running. The map is empty. |
| Forecast unavailable | The request failed (503, network, or not a forecast). The map is empty. |
| Freshness unverified | A forecast arrived with no usable `meta`. |

## Things to know

- The frontend has no stale limit of its own. It uses `stale_after_seconds` from the backend.
  The backend value (default 900 seconds) is a placeholder until the real forecast cadence
  is agreed, so nothing in the frontend or the tests depends on a particular number.
- Age is worked out from `age_seconds` plus the time since the forecast arrived. The
  frontend never compares `generated_at` with the browser clock.
- Missing `meta`: the backend doc says old responses without `meta` can be treated as live.
  We show "Freshness unverified" instead, because calling an unchecked forecast live is the
  worse mistake. This is one line in `getForecastStatus` if the team prefers the doc's rule.
- The page has no built-in example data. Before the forecast arrives, or if it fails, the map is
  empty and the badge says why. Nothing is drawn that did not come from the backend.
- Only forecast fields are shown: polygon, `risk_factor`, and `fire_probability` when the model
  sends it. Weather, wind, hotspots, shelters, road closures, burn area, containment and later-hour
  forecasts are not sent by the backend, so they are shown as "Not available" (layers menu, zone
  details, timeline and report). The tests search the whole page for the old made-up content
  (named parks, 45 km/h, 42 degrees, shelter names and so on) and fail if any comes back.
- The critical alert banner counts the real Level 1 zones, and is hidden when there are none or
  when there is no forecast.

## Where the tests are

- src/utils/forecastStatus.test.ts: the status rules
- src/components/MapPage/ForecastStatusBadge.test.tsx: the badge text and Try again button
- src/pages/FireRiskMap.test.tsx: the whole page with a fake backend, including the banner, zone details, report, layers menu and timeline
- src/test/setup.ts: makes Leaflet work inside jsdom

## Latest result

88 tests passing (npm test).
