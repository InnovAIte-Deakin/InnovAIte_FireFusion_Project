
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from math import isfinite


DEFAULT_INPUT_STEPS = 30
BURNING_FEATURE = "is_burning"


class AIRequestBuilder:

    def build(
        self,
        source_records: list[dict],
        feature_names: list[str],
        feature_mapping: dict[str, str],
        input_steps: int = DEFAULT_INPUT_STEPS
    ) -> dict:

        if not source_records:
            raise ValueError(
                "No Data Engineering source records were supplied"
            )

        if BURNING_FEATURE in feature_names:
            raise ValueError(
                "Pass the seven weather features in feature_names. "
                "is_burning is appended as the eighth channel."
            )

        if len(feature_names) != 7:
            raise ValueError(
                f"Expected 7 weather features, received {len(feature_names)}"
            )

        grouped: dict[int, list[dict]] = defaultdict(list)

        for record in source_records:
            grouped[record["location_id"]].append(record)

        features = []

        for location_id, records in grouped.items():
            records.sort(key=lambda item: self._utc_timestamp(item["datetime_record"]))
            records = records[-input_steps:]

            if len(records) < input_steps:
                continue

            observations = []
            timestamps = []
            aligned_times = [self._utc_timestamp(record["datetime_record"]) for record in records]
            if any(
                value.hour not in (0, 12) or value.minute or value.second or value.microsecond
                for value in aligned_times
            ) or any(
                right - left != timedelta(hours=12)
                for left, right in zip(aligned_times, aligned_times[1:])
            ):
                raise ValueError(f"Expected consecutive 12-hour UTC observations for location_id {location_id}")

            for record in records:
                row = []

                for ai_feature in feature_names:
                    de_field = feature_mapping.get(ai_feature)

                    if de_field is None:
                        raise ValueError(
                            f"No DE mapping for AI feature '{ai_feature}'"
                        )

                    value = record.get(de_field)

                    if value is None:
                        raise ValueError(
                            f"Missing DE value '{de_field}' for "
                            f"AI feature '{ai_feature}'"
                        )

                    numeric_value = float(value)
                    if not isfinite(numeric_value):
                        raise ValueError(f"Non-finite DE value {de_field}")
                    row.append(numeric_value)

                # Eighth ConvLSTM channel: previous burning state.
                burning = record.get(BURNING_FEATURE)

                if burning is None:
                    raise ValueError(
                        f"Missing '{BURNING_FEATURE}' for location_id "
                        f"{location_id}. The Aggregator must supply the "
                        "historical burning state for every timestep."
                    )

                if isinstance(burning, bool) or burning not in (0, 1):
                    raise ValueError(
                        f"Invalid is_burning value {burning} for "
                        f"location_id {location_id}; expected 0 or 1."
                    )

                row.append(float(burning))
                observations.append(row)

                timestamps.append(self._utc_timestamp(record["datetime_record"]).isoformat())

            latest = records[-1]

            grid_row = latest.get("grid_row")
            grid_col = latest.get("grid_col")

            if grid_row is None or grid_col is None:
                raise ValueError(
                    f"Missing grid_row/grid_col for location_id "
                    f"{location_id}"
                )

            geometry = self._build_grid_polygon(
                latitude=float(latest["grid_latitude"]),
                longitude=float(latest["grid_longitude"])
            )

            features.append({
                "type": "Feature",
                "geometry": geometry,
                "properties": {
                    "id": str(location_id),
                    "observations": observations,
                    "timestamps": timestamps,
                    "grid_row": int(grid_row),
                    "grid_col": int(grid_col)
                }
            })

        if not features:
            raise ValueError(
                f"No locations contained the required "
                f"{input_steps}-step history"
            )

        return {
            "type": "FeatureCollection",
            "features": features,
            "feature_names": feature_names + [BURNING_FEATURE],
            "schema_version": "1.0"
        }

    @staticmethod
    def _utc_timestamp(value) -> datetime:
        if isinstance(value, str):
            value = datetime.fromisoformat(value)
        if not isinstance(value, datetime):
            raise ValueError("Missing or invalid datetime_record")
        # The DE timestamp column is timestamp without time zone and documented as UTC.
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    @staticmethod
    def _build_grid_polygon(
        latitude: float,
        longitude: float
    ) -> dict:

        half = 0.025

        return {
            "type": "Polygon",
            "coordinates": [[
                [longitude - half, latitude - half],
                [longitude + half, latitude - half],
                [longitude + half, latitude + half],
                [longitude - half, latitude + half],
                [longitude - half, latitude - half]
            ]]
        }
