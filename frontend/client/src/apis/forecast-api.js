import axiosClient from "./axios-client";

const BASE_FORECAST_PATH = "/bushfire-forecast";

export const forecastApi = {
  /**
   * Fetch current bushfire risk polygons (GET /api/bushfire-forecast).
   */
  getCurrent: () => axiosClient.get(BASE_FORECAST_PATH),

  /**
   * Fetch the forecast that was active at or before a specific ISO timestamp
   * (GET /api/bushfire-forecast/at?timestamp=...).
   */
  getAt: (timestamp) =>
    axiosClient.get(`${BASE_FORECAST_PATH}/at`, {
      params: {
        timestamp:
          timestamp instanceof Date ? timestamp.toISOString() : timestamp,
      },
    }),

  /**
   * Fetch recorded forecasts within a time window, newest first
   * (GET /api/bushfire-forecast/history?from=...&to=...&limit=...).
   */
  getHistory: ({ from, to, limit = 20 }) =>
    axiosClient.get(`${BASE_FORECAST_PATH}/history`, {
      params: {
        from: from instanceof Date ? from.toISOString() : from,
        to: to instanceof Date ? to.toISOString() : to,
        limit,
      },
    }),
};

export default forecastApi;
