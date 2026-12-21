import pandas as pd
import pytest

from enrich_fire_climate import enrich_with_enso


def test_report_source_month_and_reject_stale_values_without_losing_the_fire():
    fires = pd.DataFrame({"record_year_month": ["2027-01", "2026-05", "2026-07", "2026-04"]})
    enso = pd.DataFrame({
        "record_year_month": ["2026-08", "2026-05"],
        "oni_anomaly": [-0.8, 0.8], "enso_phase": ["La Nina", "El Nino"],
        "oni_lag6m": [0.1, None],
    })
    output = enrich_with_enso(fires, enso).set_index("record_year_month")
    assert output.index.tolist() == ["2026-04", "2026-05", "2026-07", "2027-01"]
    assert output.enso_match_date.dt.strftime("%Y-%m").tolist() == output.index.tolist()
    assert output.enso_match_status.tolist() == ["unmatched", "exact", "prior", "unmatched"]
    assert output.enso_source_month.iloc[1:].tolist() == ["2026-05", "2026-05", "2026-08"]
    assert output.enso_age_months.iloc[1:].tolist() == [0, 2, 5]
    assert output.oni_anomaly.iloc[1:3].tolist() == [0.8, 0.8]
    assert output.loc["2027-01", ["oni_anomaly", "enso_phase", "oni_lag6m"]].isna().all()
    assert pd.isna(output.loc["2026-05", "oni_lag6m"])
    assert list(fires) == ["record_year_month"]
    assert "enso_source_month" not in enso


@pytest.mark.parametrize("months", [[], ["2026-08"]], ids=["empty", "future_only"])
def test_no_eligible_month_preserves_the_fire(months):
    fires = pd.DataFrame({"record_year_month": ["2026-07"]})
    enso = pd.DataFrame({"record_year_month": pd.Series(months, dtype="string"),
                         "oni_anomaly": [-0.8] * len(months), "enso_phase": ["La Nina"] * len(months),
                         "oni_lag6m": [0.1] * len(months)})
    output = enrich_with_enso(fires, enso)
    assert output.enso_match_status.tolist() == ["unmatched"]
    assert output[["oni_anomaly", "enso_phase", "oni_lag6m", "enso_source_month", "enso_age_months"]].isna().all().all()


def test_preprocessed_missing_anomaly_cannot_supply_a_neutral_phase():
    fires = pd.DataFrame({"record_year_month": ["2026-07", "2026-08"]})
    enso = pd.DataFrame({"record_year_month": ["2026-07"], "oni_anomaly": [float("nan")],
                         "enso_phase": ["Neutral"], "oni_lag6m": [0.1]})
    result = enrich_with_enso(fires, enso)
    assert result.enso_match_status.tolist() == ["unmatched", "unmatched"]
    assert result[["oni_anomaly", "enso_phase", "oni_lag6m", "enso_source_month", "enso_age_months"]].isna().all().all()


def test_two_calendar_months_across_year_end_and_one_warning_for_stale_month(caplog):
    fires = pd.DataFrame({"record_year_month": ["2027-01", "2027-02", "2027-02"]})
    enso = pd.DataFrame({
        "record_year_month": ["2026-11", "2027-03"],
        "oni_anomaly": [0.0, 0.7], "enso_phase": ["Neutral", "El Nino"],
        "oni_lag6m": [-0.5, 0.2],
    })
    result = enrich_with_enso(fires, enso)
    assert result.enso_match_status.tolist() == ["prior", "unmatched", "unmatched"]
    assert result.enso_source_month.tolist() == ["2026-11"] * 3
    assert result.enso_age_months.tolist() == [2, 3, 3]
    fields = ["oni_anomaly", "enso_phase", "oni_lag6m"]
    assert result.loc[0, fields].tolist() == [0.0, "Neutral", -0.5]
    assert result.loc[1:, fields].isna().all().all()
    warnings = [r.getMessage() for r in caplog.records if r.levelname == "WARNING"]
    assert len(warnings) == 1
    assert "2027-02" in warnings[0] and "2026-11" in warnings[0] and "2 fire rows" in warnings[0]


@pytest.mark.parametrize("missing", [None, "unknown", float("inf")])
def test_invalid_current_anomaly_uses_latest_valid_month_and_its_own_lag(missing):
    fires = pd.DataFrame({"record_year_month": ["2026-07"]})
    enso = pd.DataFrame({
        "record_year_month": ["2026-05", "2026-06", "2026-07"],
        "oni_anomaly": [-0.7, 0.6, missing],
        "enso_phase": ["La Nina", "El Nino", "Neutral"],
        "oni_lag6m": [0.2, 0.3, 0.4],
    })
    row = enrich_with_enso(fires, enso).iloc[0]
    assert (row.enso_match_status, row.enso_source_month, row.enso_age_months) == ("prior", "2026-06", 1)
    assert (row.oni_anomaly, row.enso_phase, row.oni_lag6m) == (0.6, "El Nino", 0.3)
