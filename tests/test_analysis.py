"""Automated test suite for Zippto Night Owl analysis pipeline & dashboard.

Run from the project root:
    pytest -v
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src import (  # noqa: E402
    CANONICAL_CITIES,
    CHARTS_DIR,
    DATA_DIR,
    DB_PATH,
    LAUNCH_TS_IST,
    NIGHT_HOURS,
    PROCESSED_DIR,
    RESULTS_DIR,
    SQL_PATH,
)
from src.data_cleaning import convert_timestamps_to_ist, normalize_city  # noqa: E402
from src.analysis import execute_sql_queries  # noqa: E402


# ---------------------------------------------------------------------------
# Unit tests for core transformation helpers
# ---------------------------------------------------------------------------
def test_city_normalization_variants():
    raw_vals = pd.Series([
        "Bengaluru", "bengaluru ", "Bangalore", "BLR",
        "Mumbai", "mumbai", "Bombay",
        "Gurugram", "gurugram", "Gurgaon",
        "Hyderabad", "hyderabad ", "Hyd",
    ])
    cleaned = normalize_city(raw_vals)
    assert set(cleaned.unique()) == set(CANONICAL_CITIES)
    assert cleaned.isna().sum() == 0


def test_city_normalization_rejects_unknown():
    with pytest.raises(ValueError):
        normalize_city(pd.Series(["Bengaluru", "UnknownCity"]))


def test_utc_to_ist_conversion():
    ts = pd.Series(["2026-09-27T18:30:00Z", "2026-09-28 00:00:00"])
    src = pd.Series(["legacy_pos", "app"])
    ist = convert_timestamps_to_ist(ts, src)
    assert ist.iloc[0] == pd.Timestamp("2026-09-28 00:00:00")
    assert ist.iloc[1] == pd.Timestamp("2026-09-28 00:00:00")


# ---------------------------------------------------------------------------
# Integration tests on actual cleaned datasets & audit outputs
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def orders_clean() -> pd.DataFrame:
    return pd.read_csv(PROCESSED_DIR / "orders_clean.csv", low_memory=False)


@pytest.fixture(scope="module")
def refunds_clean() -> pd.DataFrame:
    return pd.read_csv(PROCESSED_DIR / "refunds_clean.csv", low_memory=False)


@pytest.fixture(scope="module")
def store_nights() -> pd.DataFrame:
    return pd.read_csv(PROCESSED_DIR / "store_nights_calendar.csv")


@pytest.fixture(scope="module")
def summary() -> dict:
    with open(RESULTS_DIR / "analysis_summary.json", "r", encoding="utf-8") as f:
        return json.load(f)


def test_original_files_preserved():
    expected = [
        "orders.csv", "customers.csv", "stores.csv", "riders.csv",
        "experiment_assignment.csv", "cost_rider_by_hour.csv",
        "cost_sheet.json", "questions.md", "README.md",
    ]
    for fname in expected:
        assert (DATA_DIR / fname).exists(), f"Missing original file: {fname}"


def test_duplicate_removal_and_no_test_orders(orders_clean, refunds_clean, summary):
    assert orders_clean["order_id"].is_unique
    assert refunds_clean["order_id"].is_unique
    assert (orders_clean["is_test"] == False).all()  # noqa: E712
    assert (orders_clean["customer_id"] != "C_TEST_QA").all()
    assert (orders_clean["status"] == "DELIVERED").all()
    assert summary["audit"]["duplicate_order_id_rows_removed"] == 3702
    assert summary["audit"]["utc_rows_by_source_system"] == 102224


def test_canonical_cities_only(orders_clean, refunds_clean):
    assert set(orders_clean["city"].unique()) == set(CANONICAL_CITIES)
    assert set(refunds_clean["city"].unique()) == set(CANONICAL_CITIES)


def test_refund_linkage_and_amounts(orders_clean, refunds_clean):
    assert refunds_clean["base_order_id"].is_unique
    assert (refunds_clean["refund_amount"] > 0).all()
    delivered_ids = set(orders_clean["order_id"])
    assert set(refunds_clean["base_order_id"]).issubset(delivered_ids)
    assert np.isclose(orders_clean["refund_amount"].sum(), refunds_clean["refund_amount"].sum(), atol=0.05)


def test_night_and_launch_classification(orders_clean):
    ts = pd.to_datetime(orders_clean["created_at_ist"])
    expected_night = ts.dt.hour.isin(NIGHT_HOURS).astype(int)
    expected_launch = (ts >= LAUNCH_TS_IST).astype(int)
    assert (orders_clean["is_night"] == expected_night).all()
    assert (orders_clean["is_since_launch"] == expected_launch).all()
    assert ((orders_clean["is_night"] == 1) & (orders_clean["is_since_launch"] == 0)).sum() == 0


def test_contribution_margin_formula_and_store_nights(orders_clean, store_nights):
    # Recompute formula from scratch on orders_clean
    expected_net_rev = 0.22 * (orders_clean["gmv"] - orders_clean["discount"]) + orders_clean["delivery_fee"]
    assert np.allclose(orders_clean["net_revenue"], expected_net_rev, atol=1e-6)
    assert np.allclose(orders_clean["packaging_cost"], 7.0, atol=1e-6)
    expected_cm_pre = expected_net_rev - orders_clean["rider_cost"] - 7.0
    assert np.allclose(orders_clean["cm_before_store_cost"], expected_cm_pre, atol=1e-6)

    # Store-night calendar completeness: 16 night-enabled stores x 56 nights = 896
    assert len(store_nights) == 896
    assert np.isclose(store_nights["store_night_cost"].sum(), 896 * 2300.0, atol=1e-6)


def test_python_and_sql_parity(summary):
    parity = pd.read_csv(RESULTS_DIR / "sql_python_parity.csv")
    assert len(parity) >= 24
    assert (parity["status"] == "PASS").all()
    assert summary["parity_checks_passed"] == summary["parity_checks_total"]

    # Re-run SQLite directly to verify DB and SQL file stay healthy
    assert DB_PATH.exists() and SQL_PATH.exists()
    sql_res = execute_sql_queries(DB_PATH, SQL_PATH)
    assert int(sql_res["Q1"].loc[0, "cleaned_delivered_orders"]) == summary["headline"]["cleaned_delivered_orders_all_16_weeks"]


def test_charts_and_outputs_exist():
    expected_charts = [
        "01_net_gmv_by_city.png",
        "02_orders_by_hour_ist.png",
        "03_day_vs_night_kpis.png",
        "04_cm_waterfall_and_cities.png",
        "05_refund_sensitivity.png",
        "06_experiment_lift.png",
        "07_weekly_night_trend_and_repeat.png",
    ]
    for name in expected_charts:
        p = CHARTS_DIR / name
        assert p.exists() and p.stat().st_size > 10_000, f"Chart missing or empty: {p}"


def test_dashboard_data_contract():
    """Verify every file required by dashboard/app.py exists and is non-empty."""
    required = [
        RESULTS_DIR / "analysis_summary.json",
        RESULTS_DIR / "q2_net_gmv_by_city.csv",
        RESULTS_DIR / "q4_aov_day_vs_night.csv",
        RESULTS_DIR / "q5_ontime_day_vs_night.csv",
        RESULTS_DIR / "q6_contribution_margin_day_vs_night.csv",
        RESULTS_DIR / "q7_night_city_profitability.csv",
        RESULTS_DIR / "q9_refund_rate_day_vs_night.csv",
        RESULTS_DIR / "q12_experiment_summary.csv",
        RESULTS_DIR / "experiment_unit_economics.csv",
        RESULTS_DIR / "refund_sensitivity.csv",
        RESULTS_DIR / "store_night_profitability.csv",
        RESULTS_DIR / "weekly_trend.csv",
        RESULTS_DIR / "repeat_distribution.csv",
        RESULTS_DIR / "refund_patterns_by_city_daypart.csv",
        RESULTS_DIR / "promo_breakdown.csv",
        RESULTS_DIR / "hourly_profile.csv",
        RESULTS_DIR / "city_daypart_summary.csv",
        RESULTS_DIR / "customer_segments.csv",
        RESULTS_DIR / "city_normalization_map.csv",
        RESULTS_DIR / "daily_city_daypart.csv",
        RESULTS_DIR / "daily_store_nights.csv",
        RESULTS_DIR / "city_hour_daypart.csv",
        RESULTS_DIR / "hypothetical_fee_scenario_by_city.csv",
        RESULTS_DIR / "sql_python_parity.csv",
        RESULTS_DIR / "final_answers_q1_q12.csv",
    ]
    for p in required:
        assert p.exists() and p.stat().st_size > 0, f"Missing dashboard artifact: {p}"
    # Verify new experiment CI fields and dashboard syntax
    with open(RESULTS_DIR / "analysis_summary.json", "r", encoding="utf-8") as f:
        h = json.load(f)["headline"]
    assert h["exp_lift_ci95_low_pct"] < h["exp_pct_lift"] < h["exp_lift_ci95_high_pct"]
    assert h["total_unique_customers_since_launch"] == (
        h["night_only_customers"] + h["day_only_customers"] + h["both_day_and_night_customers"]
    )
    app_path = ROOT_DIR / "dashboard" / "app.py"
    source = app_path.read_text(encoding="utf-8")
    compile(source, str(app_path), "exec")


def test_dashboard_cloud_mode_uses_public_aggregates_only():
    """Ensure dashboard never opens gitignored raw/customer-level CSVs on Streamlit Cloud."""
    app_source = (ROOT_DIR / "dashboard" / "app.py").read_text(encoding="utf-8")
    for forbidden in (
        "orders_clean.csv",
        "store_nights_calendar.csv",
        "customers.csv",
        "experiment_assignment.csv",
        "PROCESSED_DIR",
    ):
        assert forbidden not in app_source, f"Dashboard still references excluded path: {forbidden}"

    # Verify zero PII columns & exact aggregated totals in cloud CSVs
    daily = pd.read_csv(RESULTS_DIR / "daily_city_daypart.csv")
    dsn = pd.read_csv(RESULTS_DIR / "daily_store_nights.csv")
    chd = pd.read_csv(RESULTS_DIR / "city_hour_daypart.csv")
    hyp = pd.read_csv(RESULTS_DIR / "hypothetical_fee_scenario_by_city.csv")
    for df in (daily, dsn, chd, hyp):
        for pii_col in ("customer_id", "order_id", "rider_id"):
            assert pii_col not in df.columns, f"Unexpected PII column {pii_col}"

    assert int(daily["orders"].sum()) == 316981
    assert int(daily.loc[daily["is_since_launch"] == 1, "orders"].sum()) == 173726
    assert int(dsn["store_nights"].sum()) == 896
    assert np.isclose(dsn["store_night_cost"].sum(), 896 * 2300.0, atol=1e-6)
    assert int(chd["orders"].sum()) == 173726
    assert len(hyp) == 4
