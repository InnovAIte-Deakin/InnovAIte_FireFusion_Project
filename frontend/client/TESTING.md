# Frontend testing

Automated tests for the Fire Risk Map. They check that forecasts are drawn, and that the
live, stale, unavailable, sample and loading states are shown correctly.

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
| Loading | The request is still running. |
| Sample data (not live) | The request failed (503, network, or not a forecast), so the page shows its own built-in example areas. |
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
- The built-in example areas on the page are never labelled live.

## Where the tests are

- src/utils/forecastStatus.test.ts: the status rules
- src/components/MapPage/ForecastStatusBadge.test.tsx: the badge text and Try again button
- src/pages/FireRiskMap.test.tsx: the whole page with a fake backend
- src/test/setup.ts: makes Leaflet work inside jsdom

## Latest result

75 tests passing (npm test).
