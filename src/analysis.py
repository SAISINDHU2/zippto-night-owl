"""Core analytical engine & SQLite cross-validation for Zippto Night Owl.

Runs all 12 official business questions in Python (Pandas/NumPy), loads tables
into SQLite, executes every query in `sql/analysis_queries.sql`, asserts exact
Python-vs-SQL parity, computes advanced profitability/repeat/experiment metrics
and refund sensitivity, and saves structured outputs to `outputs/results/`.
"""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Dict, Any

import numpy as np
import pandas as pd
from scipy import stats

from . import (
    DB_PATH,
    PROCESSED_DIR,
    RESULTS_DIR,
    SQL_PATH,
)
from .data_cleaning import clean_orders_pipeline, load_raw_data


def build_sqlite_db(
    raw: Dict[str, Any],
    orders_clean: pd.DataFrame,
    refunds_clean: pd.DataFrame,
    store_nights_calendar: pd.DataFrame,
    db_path: Path = DB_PATH,
) -> None:
    """Create a fresh SQLite database containing raw, cleaned, and reference tables."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()

    conn = sqlite3.connect(db_path)
    try:
        raw["orders_raw"].to_sql("orders_raw", conn, index=False)
        orders_clean.to_sql("orders_clean", conn, index=False)
        refunds_clean.to_sql("refunds_clean", conn, index=False)
        raw["customers"].to_sql("customers", conn, index=False)
        raw["stores"].to_sql("stores", conn, index=False)
        raw["riders"].to_sql("riders", conn, index=False)
        raw["experiment_assignment"].to_sql("experiment_assignment", conn, index=False)
        raw["cost_rider_by_hour"].to_sql("cost_rider_by_hour", conn, index=False)
        store_nights_calendar.to_sql("store_nights_calendar", conn, index=False)
    finally:
        conn.close()


def parse_sql_queries(sql_path: Path = SQL_PATH) -> Dict[str, str]:
    """Extract named queries marked with `-- >>> QUERY: NAME <<<` from SQL file."""
    sql_text = sql_path.read_text(encoding="utf-8")
    parts = re.split(r"--\s*>>>\s*QUERY:\s*([A-Z0-9_]+)\s*<<<", sql_text)
    return {parts[i].strip(): parts[i + 1].strip() for i in range(1, len(parts), 2)}


def execute_sql_queries(db_path: Path = DB_PATH, sql_path: Path = SQL_PATH) -> Dict[str, pd.DataFrame]:
    """Run all queries from `sql/analysis_queries.sql` against SQLite."""
    queries = parse_sql_queries(sql_path)
    conn = sqlite3.connect(db_path)
    try:
        return {name: pd.read_sql_query(q, conn) for name, q in queries.items()}
    finally:
        conn.close()


def run_full_analysis(save_outputs: bool = True) -> Dict[str, Any]:
    """Execute cleaning (if needed), Python Q1–Q12, SQLite parity, and advanced analysis."""
    raw = load_raw_data()
    orders_clean, refunds_clean, store_nights_calendar, audit = clean_orders_pipeline(
        raw=raw, save_outputs=save_outputs
    )
    cost_sheet = raw["cost_sheet"]
    gm_rate = float(cost_sheet["gross_margin_on_goods"])
    night_store_cost_rate = float(cost_sheet["night_store_cost_per_store_per_night_inr"])
    experiment_assignment = raw["experiment_assignment"]

    build_sqlite_db(raw, orders_clean, refunds_clean, store_nights_calendar, DB_PATH)
    sql_results = execute_sql_queries(DB_PATH, SQL_PATH)

    since_launch = orders_clean[orders_clean["is_since_launch"] == 1].copy()
    night_launch = since_launch[since_launch["is_night"] == 1].copy()
    day_launch = since_launch[since_launch["is_night"] == 0].copy()

    total_store_nights = int(len(store_nights_calendar))
    total_night_store_cost = float(store_nights_calendar["store_night_cost"].sum())

    # --- Q1 ---
    q1_delivered = int(len(orders_clean))

    # --- Q2 ---
    q2_city = (
        since_launch.groupby("city", as_index=False)
        .agg(
            delivered_orders=("order_id", "count"),
            gross_gmv=("gmv", "sum"),
            refunded_gmv=("refund_amount", "sum"),
        )
    )
    q2_city["net_gmv"] = q2_city["gross_gmv"] - q2_city["refunded_gmv"]
    q2_city = q2_city.sort_values("net_gmv", ascending=False).reset_index(drop=True)
    q2_city.insert(0, "city_rank", np.arange(1, len(q2_city) + 1))

    # --- Q3 ---
    q3_total = int(len(since_launch))
    q3_night = int(len(night_launch))
    q3_day = int(len(day_launch))
    q3_share_pct = float(100.0 * q3_night / q3_total)

    # --- Q4 ---
    q4_aov = (
        since_launch.groupby("daypart", as_index=False)
        .agg(orders=("order_id", "count"), total_gmv=("gmv", "sum"), avg_order_value_gmv=("gmv", "mean"))
        .sort_values("daypart", ascending=False)
        .reset_index(drop=True)
    )

    # --- Q5 ---
    q5_ontime = (
        since_launch.groupby("daypart", as_index=False)
        .agg(
            orders=("order_id", "count"),
            on_time_orders=("is_on_time", "sum"),
            on_time_pct=("is_on_time", lambda s: 100.0 * s.mean()),
            avg_delivered_minutes=("delivered_minutes", "mean"),
            avg_promised_minutes=("promised_minutes", "mean"),
        )
        .sort_values("daypart", ascending=False)
        .reset_index(drop=True)
    )

    # --- Q6 ---
    q6_cm = (
        since_launch.groupby("daypart", as_index=False)
        .agg(
            orders=("order_id", "count"),
            total_gmv=("gmv", "sum"),
            total_discount=("discount", "sum"),
            total_delivery_fee=("delivery_fee", "sum"),
            total_net_revenue=("net_revenue", "sum"),
            total_rider_cost=("rider_cost", "sum"),
            total_packaging_cost=("packaging_cost", "sum"),
            cm_before_store=("cm_before_store_cost", "sum"),
            total_refunded_gmv=("refund_amount", "sum"),
        )
        .sort_values("daypart", ascending=False)
        .reset_index(drop=True)
    )
    q6_cm["total_night_store_cost"] = np.where(q6_cm["daypart"] == "Night", total_night_store_cost, 0.0)
    q6_cm["total_operating_costs"] = (
        q6_cm["total_rider_cost"] + q6_cm["total_packaging_cost"] + q6_cm["total_night_store_cost"]
    )
    q6_cm["total_contribution_margin"] = q6_cm["total_net_revenue"] - q6_cm["total_operating_costs"]
    q6_cm["contribution_margin_per_order"] = q6_cm["total_contribution_margin"] / q6_cm["orders"]

    # --- Q7 ---
    city_sn = (
        store_nights_calendar.groupby("city", as_index=False)
        .agg(
            store_nights=("store_id", "count"),
            zero_order_store_nights=("is_zero_order", "sum"),
            avg_orders_per_store_night=("night_orders", "mean"),
            min_orders_per_store_night=("night_orders", "min"),
            max_orders_per_store_night=("night_orders", "max"),
            total_night_store_cost=("store_night_cost", "sum"),
        )
    )
    q7_city = (
        night_launch.groupby("city", as_index=False)
        .agg(
            night_orders=("order_id", "count"),
            gross_gmv=("gmv", "sum"),
            refunded_gmv=("refund_amount", "sum"),
            total_net_revenue=("net_revenue", "sum"),
            total_rider_cost=("rider_cost", "sum"),
            total_packaging_cost=("packaging_cost", "sum"),
            cm_before_store=("cm_before_store_cost", "sum"),
            on_time_pct=("is_on_time", lambda s: 100.0 * s.mean()),
            avg_gmv=("gmv", "mean"),
        )
        .merge(city_sn, on="city", how="inner")
    )
    q7_city["net_gmv"] = q7_city["gross_gmv"] - q7_city["refunded_gmv"]
    q7_city["refund_rate_pct"] = 100.0 * q7_city["refunded_gmv"] / q7_city["gross_gmv"]
    q7_city["total_operating_costs"] = (
        q7_city["total_rider_cost"] + q7_city["total_packaging_cost"] + q7_city["total_night_store_cost"]
    )
    q7_city["total_contribution_margin"] = q7_city["total_net_revenue"] - q7_city["total_operating_costs"]
    q7_city["cm_per_night_order"] = q7_city["total_contribution_margin"] / q7_city["night_orders"]
    q7_city["pre_store_cm_per_order"] = q7_city["cm_before_store"] / q7_city["night_orders"]
    q7_city["breakeven_orders_per_store_night"] = (
        night_store_cost_rate / q7_city["pre_store_cm_per_order"]
    )
    q7_city = q7_city.sort_values("cm_per_night_order", ascending=True).reset_index(drop=True)

    # --- Q8 ---
    night_cust_counts = night_launch.groupby("customer_id").size()
    q8_night_customers = int(len(night_cust_counts))
    q8_repeat_customers = int((night_cust_counts >= 2).sum())
    q8_repeat_rate_pct = float(100.0 * q8_repeat_customers / q8_night_customers)

    # --- Q9 ---
    q9_refund = (
        since_launch.groupby("daypart", as_index=False)
        .agg(
            orders=("order_id", "count"),
            refunded_orders=("is_refunded", "sum"),
            total_gmv=("gmv", "sum"),
            total_refunded_gmv=("refund_amount", "sum"),
        )
        .sort_values("daypart", ascending=False)
        .reset_index(drop=True)
    )
    q9_refund["refund_rate_pct"] = 100.0 * q9_refund["total_refunded_gmv"] / q9_refund["total_gmv"]

    # --- Q10 & Q11 ---
    q10_dups_removed = int(audit["duplicate_order_id_rows_removed"])
    q11_utc_rows = int(audit["utc_rows_by_source_system"])

    # --- Q12 ---
    user_night_counts = night_launch.groupby("customer_id").size().rename("night_orders")
    exp_users = experiment_assignment.merge(user_night_counts, on="customer_id", how="left")
    exp_users["night_orders"] = exp_users["night_orders"].fillna(0).astype(int)

    q12_exp = (
        exp_users.groupby("experiment_group", as_index=False)
        .agg(
            assigned_users=("customer_id", "count"),
            total_night_orders=("night_orders", "sum"),
            users_with_night_order=("night_orders", lambda s: int((s > 0).sum())),
            night_orders_per_user=("night_orders", "mean"),
        )
        .sort_values("experiment_group", ascending=False)
        .reset_index(drop=True)
    )
    ctrl_rate = float(
        q12_exp.loc[q12_exp["experiment_group"] == "control", "night_orders_per_user"].iloc[0]
    )
    fd_rate = float(
        q12_exp.loc[q12_exp["experiment_group"] == "free_delivery", "night_orders_per_user"].iloc[0]
    )
    q12_lift_pct = float(100.0 * (fd_rate - ctrl_rate) / ctrl_rate)
    q12_exp["pct_lift_vs_control"] = 100.0 * (q12_exp["night_orders_per_user"] - ctrl_rate) / ctrl_rate
    q12_exp["conversion_rate_pct"] = 100.0 * q12_exp["users_with_night_order"] / q12_exp["assigned_users"]

    fd_vals = exp_users.loc[exp_users["experiment_group"] == "free_delivery", "night_orders"].to_numpy(dtype=float)
    ct_vals = exp_users.loc[exp_users["experiment_group"] == "control", "night_orders"].to_numpy(dtype=float)
    t_stat, p_val = stats.ttest_ind(fd_vals, ct_vals, equal_var=False)

    # 95% confidence intervals (Welch SE + delta method for relative % lift)
    fd_se = float(fd_vals.std(ddof=1) / np.sqrt(len(fd_vals)))
    ct_se = float(ct_vals.std(ddof=1) / np.sqrt(len(ct_vals)))
    z95 = float(stats.norm.ppf(0.975))
    diff_mean = float(fd_rate - ctrl_rate)
    diff_se = float(np.sqrt(fd_se ** 2 + ct_se ** 2))
    diff_ci_low = diff_mean - z95 * diff_se
    diff_ci_high = diff_mean + z95 * diff_se
    # Delta method for variance of (mu_fd / mu_ct - 1)
    rel_se = float(
        np.sqrt(
            (fd_se ** 2) / (ctrl_rate ** 2)
            + ((fd_rate ** 2) * (ct_se ** 2)) / (ctrl_rate ** 4)
        )
    )
    lift_ci_low_pct = 100.0 * (fd_rate / ctrl_rate - 1.0 - z95 * rel_se)
    lift_ci_high_pct = 100.0 * (fd_rate / ctrl_rate - 1.0 + z95 * rel_se)

    q12_exp["se_orders_per_user"] = q12_exp["experiment_group"].map({
        "free_delivery": fd_se,
        "control": ct_se,
    })
    q12_exp["ci95_low"] = q12_exp["night_orders_per_user"] - z95 * q12_exp["se_orders_per_user"]
    q12_exp["ci95_high"] = q12_exp["night_orders_per_user"] + z95 * q12_exp["se_orders_per_user"]

    # --- Experiment Unit Economics (does free delivery help or hurt margin?) ---
    night_with_exp = night_launch.merge(
        experiment_assignment[["customer_id", "experiment_group"]],
        on="customer_id",
        how="left",
    )
    exp_unit_econ = (
        night_with_exp.groupby("experiment_group", as_index=False)
        .agg(
            night_orders=("order_id", "count"),
            avg_gmv=("gmv", "mean"),
            avg_discount=("discount", "mean"),
            avg_delivery_fee=("delivery_fee", "mean"),
            avg_net_revenue=("net_revenue", "mean"),
            avg_rider_cost=("rider_cost", "mean"),
            avg_cm_before_store=("cm_before_store_cost", "mean"),
            total_cm_before_store=("cm_before_store_cost", "sum"),
            refund_rate_pct=("refund_amount", lambda s: 0.0),
        )
        .sort_values("experiment_group", ascending=False)
        .reset_index(drop=True)
    )
    # compute exact refund rate per experiment group
    ref_rates = (
        night_with_exp.groupby("experiment_group")
        .apply(lambda g: 100.0 * g["refund_amount"].sum() / g["gmv"].sum(), include_groups=False)
        .to_dict()
    )
    exp_unit_econ["refund_rate_pct"] = exp_unit_econ["experiment_group"].map(ref_rates)

    # --- Refund Sensitivity Analysis ---
    sensitivity_rows = []
    for _, row in q6_cm.iterrows():
        n = row["orders"]
        base_cm = row["total_contribution_margin"]
        ref_amt = row["total_refunded_gmv"]
        sensitivity_rows.append({
            "daypart": row["daypart"],
            "orders": int(n),
            "refunded_gmv": float(ref_amt),
            "headline_cm_per_order": float(base_cm / n),
            "cm_less_22pct_refund_per_order": float((base_cm - gm_rate * ref_amt) / n),
            "cm_less_100pct_refund_per_order": float((base_cm - ref_amt) / n),
            "headline_total_cm": float(base_cm),
            "total_cm_less_22pct_refund": float(base_cm - gm_rate * ref_amt),
            "total_cm_less_100pct_refund": float(base_cm - ref_amt),
        })
    sensitivity_df = pd.DataFrame(sensitivity_rows)

    # --- Store-level night profitability (16 night-enabled stores) ---
    store_sn = (
        store_nights_calendar.groupby(["store_id", "city"], as_index=False)
        .agg(
            store_nights=("night_date_ist", "count"),
            zero_order_store_nights=("is_zero_order", "sum"),
            total_night_store_cost=("store_night_cost", "sum"),
        )
    )
    store_profit = (
        night_launch.groupby(["store_id", "city"], as_index=False)
        .agg(
            night_orders=("order_id", "count"),
            gross_gmv=("gmv", "sum"),
            total_net_revenue=("net_revenue", "sum"),
            total_rider_cost=("rider_cost", "sum"),
            total_packaging_cost=("packaging_cost", "sum"),
            cm_before_store=("cm_before_store_cost", "sum"),
            on_time_pct=("is_on_time", lambda s: 100.0 * s.mean()),
        )
        .merge(store_sn, on=["store_id", "city"], how="right")
    )
    store_profit["total_contribution_margin"] = (
        store_profit["cm_before_store"] - store_profit["total_night_store_cost"]
    )
    store_profit["cm_per_night_order"] = (
        store_profit["total_contribution_margin"] / store_profit["night_orders"]
    )
    store_profit["avg_orders_per_night"] = store_profit["night_orders"] / store_profit["store_nights"]
    store_profit = store_profit.sort_values("cm_per_night_order", ascending=True).reset_index(drop=True)

    # --- Weekly trend (Weeks 1-16) ---
    weekly_trend = (
        orders_clean.groupby(["week_number", "week_start_ist", "daypart"], as_index=False)
        .agg(
            orders=("order_id", "count"),
            gross_gmv=("gmv", "sum"),
            refunded_gmv=("refund_amount", "sum"),
            net_revenue=("net_revenue", "sum"),
            rider_cost=("rider_cost", "sum"),
            packaging_cost=("packaging_cost", "sum"),
            on_time_pct=("is_on_time", lambda s: 100.0 * s.mean()),
        )
    )
    weekly_trend["net_gmv"] = weekly_trend["gross_gmv"] - weekly_trend["refunded_gmv"]
    weekly_trend["store_cost"] = np.where(
        weekly_trend["daypart"] == "Night",
        7 * audit["num_night_enabled_stores"] * night_store_cost_rate,
        0.0,
    )
    weekly_trend["contribution_margin"] = (
        weekly_trend["net_revenue"]
        - weekly_trend["rider_cost"]
        - weekly_trend["packaging_cost"]
        - weekly_trend["store_cost"]
    )
    weekly_trend["cm_per_order"] = weekly_trend["contribution_margin"] / weekly_trend["orders"]

    # --- Customer repeat distribution (night orders since launch) ---
    freq_dist = night_cust_counts.value_counts().sort_index()
    repeat_buckets = []
    for k in (1, 2, 3, 4):
        repeat_buckets.append({"bucket": str(k), "customers": int(freq_dist.get(k, 0))})
    for lo, hi, lbl in ((5, 9, "5–9"), (10, 999, "10+")):
        c_cnt = int(freq_dist[(freq_dist.index >= lo) & (freq_dist.index <= hi)].sum())
        repeat_buckets.append({"bucket": lbl, "customers": c_cnt})
    repeat_dist_df = pd.DataFrame(repeat_buckets)
    repeat_dist_df["pct_of_night_customers"] = 100.0 * repeat_dist_df["customers"] / q8_night_customers

    # --- Refund patterns by city & daypart ---
    refund_patterns = (
        since_launch.groupby(["city", "daypart"], as_index=False)
        .agg(
            orders=("order_id", "count"),
            refunded_orders=("is_refunded", "sum"),
            gross_gmv=("gmv", "sum"),
            refunded_gmv=("refund_amount", "sum"),
        )
    )
    refund_patterns["refund_rate_pct"] = 100.0 * refund_patterns["refunded_gmv"] / refund_patterns["gross_gmv"]

    # --- Promo breakdown ---
    promo_df = (
        since_launch.groupby(["daypart", "promo_code_clean"], as_index=False)
        .agg(
            orders=("order_id", "count"),
            avg_gmv=("gmv", "mean"),
            avg_discount=("discount", "mean"),
            avg_delivery_fee=("delivery_fee", "mean"),
            avg_cm_before_store=("cm_before_store_cost", "mean"),
        )
    )

    # --- Hourly profile (since launch, incl. hourly CM) ---
    hourly_profile = (
        since_launch.groupby(["order_hour_ist", "daypart"], as_index=False)
        .agg(
            orders=("order_id", "count"),
            avg_gmv=("gmv", "mean"),
            gross_gmv=("gmv", "sum"),
            refunded_gmv=("refund_amount", "sum"),
            avg_rider_cost=("rider_cost", "mean"),
            net_revenue=("net_revenue", "sum"),
            rider_cost=("rider_cost", "sum"),
            packaging_cost=("packaging_cost", "sum"),
            cm_before_store_cost=("cm_before_store_cost", "sum"),
            on_time_pct=("is_on_time", lambda s: 100.0 * s.mean()),
        )
        .sort_values("order_hour_ist")
        .reset_index(drop=True)
    )
    hourly_profile["allocated_night_store_cost"] = np.where(
        hourly_profile["daypart"] == "Night",
        total_night_store_cost * (hourly_profile["orders"] / q3_night),
        0.0,
    )
    hourly_profile["contribution_margin"] = (
        hourly_profile["cm_before_store_cost"] - hourly_profile["allocated_night_store_cost"]
    )
    hourly_profile["cm_per_order"] = hourly_profile["contribution_margin"] / hourly_profile["orders"]
    hourly_profile["pre_store_cm_per_order"] = hourly_profile["cm_before_store_cost"] / hourly_profile["orders"]

    # --- City x Daypart full summary (for Page 3 heatmap & comparisons) ---
    city_dp_sn = city_sn[["city", "total_night_store_cost"]].assign(daypart="Night")
    city_daypart_summary = (
        since_launch.groupby(["city", "daypart"], as_index=False)
        .agg(
            orders=("order_id", "count"),
            gross_gmv=("gmv", "sum"),
            refunded_gmv=("refund_amount", "sum"),
            avg_gmv=("gmv", "mean"),
            on_time_pct=("is_on_time", lambda s: 100.0 * s.mean()),
            net_revenue=("net_revenue", "sum"),
            rider_cost=("rider_cost", "sum"),
            packaging_cost=("packaging_cost", "sum"),
            cm_before_store=("cm_before_store_cost", "sum"),
        )
        .merge(city_dp_sn, on=["city", "daypart"], how="left")
    )
    city_daypart_summary["total_night_store_cost"] = city_daypart_summary["total_night_store_cost"].fillna(0.0)
    city_daypart_summary["net_gmv"] = city_daypart_summary["gross_gmv"] - city_daypart_summary["refunded_gmv"]
    city_daypart_summary["refund_rate_pct"] = 100.0 * city_daypart_summary["refunded_gmv"] / city_daypart_summary["gross_gmv"]
    city_daypart_summary["total_cm"] = city_daypart_summary["cm_before_store"] - city_daypart_summary["total_night_store_cost"]
    city_daypart_summary["cm_per_order"] = city_daypart_summary["total_cm"] / city_daypart_summary["orders"]
    city_totals = city_daypart_summary.groupby("city")["orders"].transform("sum")
    city_daypart_summary["order_share_within_city_pct"] = 100.0 * city_daypart_summary["orders"] / city_totals

    # --- Customer segments & Day vs Night customer comparison ---
    total_unique_cust_16w = int(orders_clean["customer_id"].nunique())
    total_unique_cust_launch = int(since_launch["customer_id"].nunique())
    day_cust_counts = day_launch.groupby("customer_id").size()
    day_customers = int(len(day_cust_counts))
    day_repeat_customers = int((day_cust_counts >= 2).sum())
    day_repeat_rate_pct = float(100.0 * day_repeat_customers / day_customers)

    night_set = set(night_cust_counts.index)
    day_set = set(day_cust_counts.index)
    cust_seg = (
        since_launch.groupby("customer_id", as_index=False)
        .agg(
            total_orders=("order_id", "count"),
            total_gmv=("gmv", "sum"),
            night_orders=("is_night", "sum"),
            day_orders=("is_night", lambda s: int((s == 0).sum())),
        )
    )
    cust_seg["segment"] = np.where(
        (cust_seg["night_orders"] > 0) & (cust_seg["day_orders"] > 0),
        "Both Day & Night",
        np.where(cust_seg["night_orders"] > 0, "Night Only", "Day Only"),
    )
    customer_segments = (
        cust_seg.groupby("segment", as_index=False)
        .agg(
            customers=("customer_id", "count"),
            avg_total_orders=("total_orders", "mean"),
            avg_night_orders=("night_orders", "mean"),
            avg_day_orders=("day_orders", "mean"),
            avg_gmv_per_customer=("total_gmv", "mean"),
            total_gmv=("total_gmv", "sum"),
        )
    )
    customer_segments["pct_of_active_customers"] = 100.0 * customer_segments["customers"] / total_unique_cust_launch

    # --- City normalization audit mapping (all 13 raw spellings -> 4 canonical) ---
    from . import CITY_MAP
    raw_city_vc = raw["orders_raw"]["city"].value_counts().reset_index()
    raw_city_vc.columns = ["raw_spelling", "raw_rows"]
    raw_city_vc["canonical_city"] = raw_city_vc["raw_spelling"].astype(str).str.strip().str.lower().map(CITY_MAP)
    raw_city_vc["had_whitespace"] = (raw_city_vc["raw_spelling"] != raw_city_vc["raw_spelling"].str.strip()).astype(int)
    raw_city_vc["was_non_canonical"] = (raw_city_vc["raw_spelling"] != raw_city_vc["canonical_city"]).astype(int)
    city_norm_map = raw_city_vc.sort_values(["canonical_city", "raw_rows"], ascending=[True, False]).reset_index(drop=True)

    # --- Cloud-safe aggregated tables (zero customer/order PII) ---
    # 1. Daily x City x Daypart metrics (enables exact City + Date + Daypart filtering on Streamlit Cloud)
    daily_city_daypart = (
        orders_clean.groupby(["order_date_ist", "week_number", "city", "daypart", "is_night", "is_since_launch"], as_index=False)
        .agg(
            orders=("order_id", "count"),
            gmv=("gmv", "sum"),
            discount=("discount", "sum"),
            delivery_fee=("delivery_fee", "sum"),
            refund_amount=("refund_amount", "sum"),
            on_time_orders=("is_on_time", "sum"),
            rider_cost=("rider_cost", "sum"),
            packaging_cost=("packaging_cost", "sum"),
            net_revenue=("net_revenue", "sum"),
            cm_before_store_cost=("cm_before_store_cost", "sum"),
        )
        .sort_values(["order_date_ist", "city", "daypart"])
        .reset_index(drop=True)
    )

    # 2. Daily x City store-nights (represents ALL 896 store-nights incl. zero-order nights)
    daily_store_nights = (
        store_nights_calendar.groupby(["night_date_ist", "city"], as_index=False)
        .agg(
            store_nights=("store_id", "count"),
            zero_order_store_nights=("is_zero_order", "sum"),
            store_night_cost=("store_night_cost", "sum"),
            night_orders=("night_orders", "sum"),
        )
        .sort_values(["night_date_ist", "city"])
        .reset_index(drop=True)
    )
    assert int(daily_store_nights["store_nights"].sum()) == total_store_nights
    assert np.isclose(daily_store_nights["store_night_cost"].sum(), total_night_store_cost)

    # 3. City x Hour x Daypart (post-launch, powers city-filtered hourly charts on Page 2)
    city_hour_daypart = (
        since_launch.groupby(["city", "order_hour_ist", "daypart"], as_index=False)
        .agg(
            orders=("order_id", "count"),
            gmv=("gmv", "sum"),
            rider_cost=("rider_cost", "sum"),
            packaging_cost=("packaging_cost", "sum"),
            net_revenue=("net_revenue", "sum"),
            cm_before_store_cost=("cm_before_store_cost", "sum"),
            on_time_orders=("is_on_time", "sum"),
        )
        .sort_values(["city", "order_hour_ist"])
        .reset_index(drop=True)
    )

    # 4. Hypothetical ₹25 delivery-fee scenario by city (constant volume + volume-adjusted control rate)
    exp_city_df = experiment_assignment[["customer_id", "experiment_group"]].merge(
        raw["customers"][["customer_id", "city"]], on="customer_id", how="inner"
    )
    night_hyp_df = night_with_exp.copy()
    night_hyp_df["cm_pre_25"] = (
        gm_rate * (night_hyp_df["gmv"] - night_hyp_df["discount"]) + 25.0
        - night_hyp_df["rider_cost"] - float(cost_sheet["packaging_cost_per_order"])
    )
    hyp_rows = []
    for city_name in sorted(night_hyp_df["city"].unique().tolist()):
        sub_h = night_hyp_df[night_hyp_df["city"] == city_name]
        c_sn = store_nights_calendar[store_nights_calendar["city"] == city_name]
        sn_cnt = int(len(c_sn))
        city_sc = float(c_sn["store_night_cost"].sum())
        tot_const = float(sub_h["cm_pre_25"].sum() - city_sc)

        c_ctrl_ord = sub_h[sub_h["experiment_group"] == "control"]
        c_tot_u = int((exp_city_df["city"] == city_name).sum())
        c_ctrl_u = int(((exp_city_df["city"] == city_name) & (exp_city_df["experiment_group"] == "control")).sum())
        c_exp_vol = (len(c_ctrl_ord) / c_ctrl_u) * c_tot_u
        c_exp_sn = c_exp_vol / sn_cnt
        c_ctrl_pre = float(c_ctrl_ord["cm_before_store_cost"].mean())
        tot_adj = float(c_exp_vol * c_ctrl_pre - city_sc)

        hyp_rows.append({
            "city": city_name,
            "actual_orders": int(len(sub_h)),
            "store_nights": sn_cnt,
            "store_night_cost": city_sc,
            "actual_orders_per_store_night": round(len(sub_h) / sn_cnt, 2),
            "hyp_25_cm_pre_per_order": round(float(sub_h["cm_pre_25"].mean()), 2),
            "hyp_25_cm_const_vol": round(tot_const, 2),
            "viable_const_vol": "Yes" if tot_const > 0 else "No",
            "ctrl_rate_orders_per_store_night": round(c_exp_sn, 2),
            "ctrl_cm_pre_per_order": round(c_ctrl_pre, 2),
            "hyp_25_cm_vol_adj": round(tot_adj, 2),
            "viable_vol_adj": "Yes" if tot_adj > 0 else ("No (borderline)" if tot_adj > -15000 else "No"),
        })
    hypothetical_fee_df = pd.DataFrame(hyp_rows)

    # --- Automated Python vs SQLite Parity Checks ---
    parity_rows = []

    def check(metric: str, py_val: float, sql_val: float, tol: float = 1e-2) -> None:
        diff = abs(float(py_val) - float(sql_val))
        passed = diff <= tol
        parity_rows.append({
            "metric": metric,
            "python_value": round(float(py_val), 6),
            "sqlite_value": round(float(sql_val), 6),
            "abs_diff": round(diff, 6),
            "status": "PASS" if passed else "FAIL",
        })
        if not passed:
            raise AssertionError(f"Parity FAIL on {metric}: Python={py_val}, SQL={sql_val}")

    check("Q1: Cleaned delivered orders", q1_delivered, sql_results["Q1"].loc[0, "cleaned_delivered_orders"], tol=0)
    for _, r in q2_city.iterrows():
        sr = sql_results["Q2"].loc[sql_results["Q2"]["city"] == r["city"]].iloc[0]
        check(f"Q2: Net GMV ({r['city']})", r["net_gmv"], sr["net_gmv"], tol=0.05)
    check("Q3: Night order share (%)", q3_share_pct, sql_results["Q3"].loc[0, "night_order_share_pct"], tol=0.001)
    for dp in ("Night", "Day"):
        check(
            f"Q4: AOV ({dp})",
            q4_aov.loc[q4_aov["daypart"] == dp, "avg_order_value_gmv"].iloc[0],
            sql_results["Q4"].loc[sql_results["Q4"]["daypart"] == dp, "avg_order_value_gmv"].iloc[0],
            tol=0.02,
        )
        check(
            f"Q5: On-time % ({dp})",
            q5_ontime.loc[q5_ontime["daypart"] == dp, "on_time_pct"].iloc[0],
            sql_results["Q5"].loc[sql_results["Q5"]["daypart"] == dp, "on_time_pct"].iloc[0],
            tol=0.001,
        )
        check(
            f"Q6: CM/order ({dp})",
            q6_cm.loc[q6_cm["daypart"] == dp, "contribution_margin_per_order"].iloc[0],
            sql_results["Q6"].loc[sql_results["Q6"]["daypart"] == dp, "contribution_margin_per_order"].iloc[0],
            tol=0.02,
        )
        check(
            f"Q9: Refund rate % ({dp})",
            q9_refund.loc[q9_refund["daypart"] == dp, "refund_rate_pct"].iloc[0],
            sql_results["Q9"].loc[sql_results["Q9"]["daypart"] == dp, "refund_rate_pct"].iloc[0],
            tol=0.001,
        )
    for _, r in q7_city.iterrows():
        sr = sql_results["Q7"].loc[sql_results["Q7"]["city"] == r["city"]].iloc[0]
        check(f"Q7: Night CM/order ({r['city']})", r["cm_per_night_order"], sr["cm_per_night_order"], tol=0.02)
    check("Q8: Night repeat rate (%)", q8_repeat_rate_pct, sql_results["Q8"].loc[0, "night_repeat_rate_pct"], tol=0.001)
    check("Q10: Duplicate rows removed", q10_dups_removed, sql_results["Q10"].loc[0, "duplicate_rows_removed"], tol=0)
    check("Q11: Raw UTC rows", q11_utc_rows, sql_results["Q11"].loc[0, "utc_rows_by_source_system"], tol=0)
    for grp in ("free_delivery", "control"):
        check(
            f"Q12: Orders/user ({grp})",
            q12_exp.loc[q12_exp["experiment_group"] == grp, "night_orders_per_user"].iloc[0],
            sql_results["Q12"].loc[sql_results["Q12"]["experiment_group"] == grp, "night_orders_per_user"].iloc[0],
            tol=1e-5,
        )
    check(
        "Q12: % Lift vs control",
        q12_lift_pct,
        sql_results["Q12"].loc[sql_results["Q12"]["experiment_group"] == "free_delivery", "pct_lift_vs_control"].iloc[0],
        tol=0.001,
    )
    for _, r in sensitivity_df.iterrows():
        sr = sql_results["SENSITIVITY_REFUNDS"].loc[sql_results["SENSITIVITY_REFUNDS"]["daypart"] == r["daypart"]].iloc[0]
        check(f"SENS: CM-22% refund ({r['daypart']})", r["cm_less_22pct_refund_per_order"], sr["cm_less_22pct_refund_per_order"], tol=0.02)
        check(f"SENS: CM-100% refund ({r['daypart']})", r["cm_less_100pct_refund_per_order"], sr["cm_less_full_refund_per_order"], tol=0.02)

    parity_df = pd.DataFrame(parity_rows)

    # --- Overall KPI summary ---
    night_row = q6_cm.loc[q6_cm["daypart"] == "Night"].iloc[0]
    day_row = q6_cm.loc[q6_cm["daypart"] == "Day"].iloc[0]
    overall_gmv = float(since_launch["gmv"].sum())
    overall_refunds = float(since_launch["refund_amount"].sum())
    overall_net_gmv = overall_gmv - overall_refunds
    overall_cm = float(q6_cm["total_contribution_margin"].sum())
    night_pre_store_cm_per_order = float(night_row["cm_before_store"] / night_row["orders"])
    breakeven_orders_sn = float(night_store_cost_rate / night_pre_store_cm_per_order)

    final_answers = pd.DataFrame([
        ("Q1", "Cleaned delivered orders (all 16 weeks)", f"{q1_delivered:,}", "Q1"),
        ("Q2", "Net GMV by city since launch (ranked)",
         " | ".join([f"#{r.city_rank} {r.city}: ₹{r.net_gmv:,.2f}" for r in q2_city.itertuples()]), "Q2"),
        ("Q3", "Share of orders since launch that are night (%)", f"{q3_share_pct:.2f}% ({q3_night:,} / {q3_total:,})", "Q3"),
        ("Q4", "Average order value (GMV) — Night vs Day",
         f"Night: ₹{q4_aov.loc[q4_aov['daypart']=='Night','avg_order_value_gmv'].iloc[0]:,.2f} | "
         f"Day: ₹{q4_aov.loc[q4_aov['daypart']=='Day','avg_order_value_gmv'].iloc[0]:,.2f}", "Q4"),
        ("Q5", "On-time % — Night vs Day",
         f"Night: {q5_ontime.loc[q5_ontime['daypart']=='Night','on_time_pct'].iloc[0]:.2f}% | "
         f"Day: {q5_ontime.loc[q5_ontime['daypart']=='Day','on_time_pct'].iloc[0]:.2f}%", "Q5"),
        ("Q6", "Contribution margin / order — Night vs Day (896 store-nights)",
         f"Night: ₹{night_row['contribution_margin_per_order']:,.2f} | Day: ₹{day_row['contribution_margin_per_order']:,.2f}", "Q6"),
        ("Q7", "City with most negative CM per night order",
         f"{q7_city.iloc[0]['city']} (₹{q7_city.iloc[0]['cm_per_night_order']:,.2f} / night order)", "Q7"),
        ("Q8", "Night repeat rate (% with 2+ night orders)",
         f"{q8_repeat_rate_pct:.2f}% ({q8_repeat_customers:,} / {q8_night_customers:,} customers)", "Q8"),
        ("Q9", "Refund rate (% of GMV) — Night vs Day",
         f"Night: {q9_refund.loc[q9_refund['daypart']=='Night','refund_rate_pct'].iloc[0]:.2f}% | "
         f"Day: {q9_refund.loc[q9_refund['daypart']=='Day','refund_rate_pct'].iloc[0]:.2f}%", "Q9"),
        ("Q10", "Duplicate order rows removed (by order_id)", f"{q10_dups_removed:,}", "Q10"),
        ("Q11", "Raw rows stamped in UTC", f"{q11_utc_rows:,}", "Q11"),
        ("Q12", "Experiment: night orders/user & % lift",
         f"Free delivery: {fd_rate:.4f} | Control: {ctrl_rate:.4f} | Lift: +{q12_lift_pct:.2f}%", "Q12"),
    ], columns=["question_id", "question", "verified_answer", "sql_query"])

    summary_json: Dict[str, Any] = {
        "headline": {
            "cleaned_delivered_orders_all_16_weeks": q1_delivered,
            "delivered_orders_since_launch": q3_total,
            "night_orders_since_launch": q3_night,
            "day_orders_since_launch": q3_day,
            "night_order_share_pct": round(q3_share_pct, 4),
            "gross_gmv_since_launch": round(overall_gmv, 2),
            "refunded_gmv_since_launch": round(overall_refunds, 2),
            "net_gmv_since_launch": round(overall_net_gmv, 2),
            "overall_contribution_margin_since_launch": round(overall_cm, 2),
            "total_night_net_revenue": round(float(night_row["total_net_revenue"]), 2),
            "total_night_operating_costs": round(float(night_row["total_operating_costs"]), 2),
            "total_night_rider_cost": round(float(night_row["total_rider_cost"]), 2),
            "total_night_packaging_cost": round(float(night_row["total_packaging_cost"]), 2),
            "total_night_store_cost": round(float(night_row["total_night_store_cost"]), 2),
            "total_night_contribution_margin": round(float(night_row["total_contribution_margin"]), 2),
            "night_cm_per_order": round(float(night_row["contribution_margin_per_order"]), 2),
            "day_cm_per_order": round(float(day_row["contribution_margin_per_order"]), 2),
            "night_pre_store_cm_per_order": round(night_pre_store_cm_per_order, 2),
            "avg_orders_per_store_night": round(float(store_nights_calendar["night_orders"].mean()), 2),
            "breakeven_orders_per_store_night": round(breakeven_orders_sn, 2),
            "worst_city_night_cm": str(q7_city.iloc[0]["city"]),
            "worst_city_night_cm_per_order": round(float(q7_city.iloc[0]["cm_per_night_order"]), 2),
            "night_customers": q8_night_customers,
            "repeat_night_customers": q8_repeat_customers,
            "night_repeat_rate_pct": round(q8_repeat_rate_pct, 4),
            "day_customers": day_customers,
            "day_repeat_customers": day_repeat_customers,
            "day_repeat_rate_pct": round(day_repeat_rate_pct, 4),
            "total_unique_customers_all_16_weeks": total_unique_cust_16w,
            "total_unique_customers_since_launch": total_unique_cust_launch,
            "night_only_customers": int(len(night_set - day_set)),
            "day_only_customers": int(len(day_set - night_set)),
            "both_day_and_night_customers": int(len(night_set & day_set)),
            "night_refund_rate_pct": round(float(q9_refund.loc[q9_refund["daypart"] == "Night", "refund_rate_pct"].iloc[0]), 4),
            "day_refund_rate_pct": round(float(q9_refund.loc[q9_refund["daypart"] == "Day", "refund_rate_pct"].iloc[0]), 4),
            "duplicates_removed": q10_dups_removed,
            "utc_raw_rows": q11_utc_rows,
            "exp_free_delivery_rate": round(fd_rate, 6),
            "exp_control_rate": round(ctrl_rate, 6),
            "exp_diff_mean": round(diff_mean, 6),
            "exp_diff_ci95_low": round(diff_ci_low, 6),
            "exp_diff_ci95_high": round(diff_ci_high, 6),
            "exp_pct_lift": round(q12_lift_pct, 4),
            "exp_lift_ci95_low_pct": round(lift_ci_low_pct, 4),
            "exp_lift_ci95_high_pct": round(lift_ci_high_pct, 4),
            "exp_welch_t": round(float(t_stat), 4),
            "exp_p_value": float(p_val),
        },
        "parity_checks_passed": int((parity_df["status"] == "PASS").sum()),
        "parity_checks_total": int(len(parity_df)),
        "audit": audit,
    }

    if save_outputs:
        RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

        q2_city.to_csv(RESULTS_DIR / "q2_net_gmv_by_city.csv", index=False)
        q4_aov.to_csv(RESULTS_DIR / "q4_aov_day_vs_night.csv", index=False)
        q5_ontime.to_csv(RESULTS_DIR / "q5_ontime_day_vs_night.csv", index=False)
        q6_cm.to_csv(RESULTS_DIR / "q6_contribution_margin_day_vs_night.csv", index=False)
        q7_city.to_csv(RESULTS_DIR / "q7_night_city_profitability.csv", index=False)
        q9_refund.to_csv(RESULTS_DIR / "q9_refund_rate_day_vs_night.csv", index=False)
        q12_exp.to_csv(RESULTS_DIR / "q12_experiment_summary.csv", index=False)
        exp_unit_econ.to_csv(RESULTS_DIR / "experiment_unit_economics.csv", index=False)
        sensitivity_df.to_csv(RESULTS_DIR / "refund_sensitivity.csv", index=False)
        store_profit.to_csv(RESULTS_DIR / "store_night_profitability.csv", index=False)
        weekly_trend.to_csv(RESULTS_DIR / "weekly_trend.csv", index=False)
        repeat_dist_df.to_csv(RESULTS_DIR / "repeat_distribution.csv", index=False)
        refund_patterns.to_csv(RESULTS_DIR / "refund_patterns_by_city_daypart.csv", index=False)
        promo_df.to_csv(RESULTS_DIR / "promo_breakdown.csv", index=False)
        hourly_profile.to_csv(RESULTS_DIR / "hourly_profile.csv", index=False)
        city_daypart_summary.to_csv(RESULTS_DIR / "city_daypart_summary.csv", index=False)
        customer_segments.to_csv(RESULTS_DIR / "customer_segments.csv", index=False)
        city_norm_map.to_csv(RESULTS_DIR / "city_normalization_map.csv", index=False)
        daily_city_daypart.to_csv(RESULTS_DIR / "daily_city_daypart.csv", index=False)
        daily_store_nights.to_csv(RESULTS_DIR / "daily_store_nights.csv", index=False)
        city_hour_daypart.to_csv(RESULTS_DIR / "city_hour_daypart.csv", index=False)
        hypothetical_fee_df.to_csv(RESULTS_DIR / "hypothetical_fee_scenario_by_city.csv", index=False)
        parity_df.to_csv(RESULTS_DIR / "sql_python_parity.csv", index=False)
        final_answers.to_csv(RESULTS_DIR / "final_answers_q1_q12.csv", index=False)
        final_answers.to_csv(PROCESSED_DIR / "final_answers_q1_q12.csv", index=False)

        with open(RESULTS_DIR / "analysis_summary.json", "w", encoding="utf-8") as f:
            json.dump(summary_json, f, indent=2)

    return {
        "summary": summary_json,
        "q2_city": q2_city,
        "q4_aov": q4_aov,
        "q5_ontime": q5_ontime,
        "q6_cm": q6_cm,
        "q7_city": q7_city,
        "q9_refund": q9_refund,
        "q12_exp": q12_exp,
        "exp_unit_econ": exp_unit_econ,
        "sensitivity": sensitivity_df,
        "store_profit": store_profit,
        "weekly_trend": weekly_trend,
        "repeat_dist": repeat_dist_df,
        "refund_patterns": refund_patterns,
        "promo_df": promo_df,
        "hourly_profile": hourly_profile,
        "parity": parity_df,
        "final_answers": final_answers,
        "sql_results": sql_results,
    }


if __name__ == "__main__":
    res = run_full_analysis(save_outputs=True)
    h = res["summary"]["headline"]
    print(f"Analysis & SQLite parity complete: {res['summary']['parity_checks_passed']}/{res['summary']['parity_checks_total']} checks PASSED.")
    print(f"Q1  Cleaned delivered orders : {h['cleaned_delivered_orders_all_16_weeks']:,}")
    print(f"Q6  Night CM/order           : ₹{h['night_cm_per_order']:,.2f} | Day CM/order: ₹{h['day_cm_per_order']:,.2f}")
    print(f"Q7  Worst city               : {h['worst_city_night_cm']} (₹{h['worst_city_night_cm_per_order']:,.2f}/order)")
    print(f"Q12 Experiment lift          : +{h['exp_pct_lift']:.2f}% (p={h['exp_p_value']:.2e})")
    print(f"All results saved to {RESULTS_DIR}")
