"""Data cleaning pipeline for Zippto Night Owl.

Reads original files from `data/` strictly in read-only mode, applies all
verified business cleaning rules, runs integrity assertions, saves cleaned
outputs to `data/processed/` and `outputs/cleaned_data/`, and writes a JSON
audit log to `outputs/results/cleaning_audit.json`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Any, Tuple

import numpy as np
import pandas as pd

from . import (
    CITY_MAP,
    CANONICAL_CITIES,
    CLEANED_OUTPUT_DIR,
    DATA_DIR,
    LAUNCH_TS_IST,
    NIGHT_HOURS,
    PROCESSED_DIR,
    RESULTS_DIR,
)


def load_raw_data(data_dir: Path = DATA_DIR) -> Dict[str, Any]:
    """Load all original dataset files without modifying them."""
    with open(data_dir / "cost_sheet.json", "r", encoding="utf-8") as f:
        cost_sheet = json.load(f)

    return {
        "orders_raw": pd.read_csv(data_dir / "orders.csv", low_memory=False),
        "customers": pd.read_csv(data_dir / "customers.csv"),
        "stores": pd.read_csv(data_dir / "stores.csv"),
        "riders": pd.read_csv(data_dir / "riders.csv"),
        "experiment_assignment": pd.read_csv(data_dir / "experiment_assignment.csv"),
        "cost_rider_by_hour": pd.read_csv(data_dir / "cost_rider_by_hour.csv"),
        "cost_sheet": cost_sheet,
    }


def normalize_city(series: pd.Series) -> pd.Series:
    """Strip whitespace, lowercase, and map messy city spellings to 4 canonical names."""
    mapped = series.astype(str).str.strip().str.lower().map(CITY_MAP)
    if mapped.isna().any():
        bad = series[mapped.isna()].unique().tolist()
        raise ValueError(f"Unmapped city values detected: {bad}")
    return mapped


def convert_timestamps_to_ist(created_at: pd.Series, source_system: pd.Series) -> pd.Series:
    """Parse app timestamps as IST and legacy_pos ISO-8601 'Z' timestamps as UTC (+05:30)."""
    is_utc = source_system == "legacy_pos"
    out = pd.Series(pd.NaT, index=created_at.index, dtype="datetime64[ns]")
    if (~is_utc).any():
        out.loc[~is_utc] = pd.to_datetime(
            created_at.loc[~is_utc], format="%Y-%m-%d %H:%M:%S"
        )
    if is_utc.any():
        out.loc[is_utc] = (
            pd.to_datetime(created_at.loc[is_utc], format="%Y-%m-%dT%H:%M:%SZ")
            + pd.Timedelta(hours=5, minutes=30)
        )
    if out.isna().any():
        raise ValueError("Some timestamps could not be parsed cleanly.")
    return out


def clean_orders_pipeline(
    raw: Dict[str, Any] | None = None,
    save_outputs: bool = True,
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, Dict[str, Any]]:
    """Run full cleaning pipeline and return (orders_clean, refunds_clean, store_nights_calendar, audit)."""
    if raw is None:
        raw = load_raw_data()

    orders_raw: pd.DataFrame = raw["orders_raw"]
    customers: pd.DataFrame = raw["customers"]
    stores: pd.DataFrame = raw["stores"]
    riders: pd.DataFrame = raw["riders"]
    experiment_assignment: pd.DataFrame = raw["experiment_assignment"]
    cost_rider_by_hour: pd.DataFrame = raw["cost_rider_by_hour"]
    cost_sheet: Dict[str, Any] = raw["cost_sheet"]

    gm_rate = float(cost_sheet["gross_margin_on_goods"])
    pkg_cost = float(cost_sheet["packaging_cost_per_order"])
    night_store_cost = float(cost_sheet["night_store_cost_per_store_per_night_inr"])

    # --- Raw audit metrics ---
    total_raw_rows = int(len(orders_raw))
    exact_dups = int(orders_raw.duplicated().sum())
    raw_city_counts = {
        repr(k): int(v) for k, v in orders_raw["city"].value_counts().items()
    }
    utc_rows_by_source = int((orders_raw["source_system"] == "legacy_pos").sum())
    utc_rows_by_z = int(orders_raw["created_at"].astype(str).str.endswith("Z").sum())
    if utc_rows_by_source != utc_rows_by_z:
        raise ValueError(
            f"Mismatch between legacy_pos ({utc_rows_by_source}) and 'Z' suffix ({utc_rows_by_z})"
        )
    missing_by_col_raw = {k: int(v) for k, v in orders_raw.isna().sum().items()}
    raw_status_counts = {k: int(v) for k, v in orders_raw["status"].value_counts().items()}

    # --- Step 1: Normalize cities & convert UTC -> IST ---
    df = orders_raw.copy()
    df["city"] = normalize_city(df["city"])
    assert set(df["city"].unique()) == set(CANONICAL_CITIES)

    df["created_at_ist"] = convert_timestamps_to_ist(df["created_at"], df["source_system"])
    df["was_utc"] = (df["source_system"] == "legacy_pos").astype(int)

    # --- Step 2: Verify 0 conflicts across duplicate order_ids, then deduplicate ---
    norm_cols = [
        "order_id", "customer_id", "store_id", "rider_id", "city", "created_at_ist",
        "status", "gmv", "discount", "delivery_fee", "promo_code",
        "promised_minutes", "delivered_minutes", "is_test",
    ]
    n_unique_oid = int(df["order_id"].nunique())
    n_unique_norm = int(len(df.drop_duplicates(subset=norm_cols)))
    assert n_unique_oid == n_unique_norm, (
        f"Conflicting duplicate order_id found: {n_unique_oid} vs {n_unique_norm}"
    )

    df["_source_priority"] = np.where(df["source_system"] == "app", 0, 1)
    df_dedup = (
        df.sort_values(["order_id", "_source_priority"])
        .drop_duplicates(subset=["order_id"], keep="first")
        .drop(columns=["_source_priority"])
        .copy()
    )
    dups_removed_total = int(len(df) - len(df_dedup))
    dups_by_status = {
        k: int(v)
        for k, v in (
            df.groupby("status")["order_id"].count()
            - df_dedup.groupby("status")["order_id"].count()
        ).to_dict().items()
    }

    # --- Step 3: Exclude test orders ---
    test_rows_raw = int(orders_raw["is_test"].sum())
    test_rows_removed_dedup = int(df_dedup["is_test"].sum())
    df_real = df_dedup[~df_dedup["is_test"]].copy()
    assert (df_real["customer_id"] == "C_TEST_QA").sum() == 0

    # --- Step 4: Separate & link refunds to original delivered orders ---
    refunds_clean = df_real[df_real["status"] == "REFUNDED"].copy()
    refunds_clean["base_order_id"] = refunds_clean["order_id"].str.replace(r"-R$", "", regex=True)
    refunds_clean["refund_amount"] = -refunds_clean["gmv"]
    assert (refunds_clean["refund_amount"] > 0).all()
    assert refunds_clean["base_order_id"].is_unique

    cancelled_clean = df_real[df_real["status"] == "CANCELLED"].copy()
    orders_clean = df_real[df_real["status"] == "DELIVERED"].copy()

    refund_link_check = refunds_clean.merge(
        orders_clean[["order_id", "created_at_ist", "city", "store_id", "gmv"]],
        left_on="base_order_id",
        right_on="order_id",
        suffixes=("_ref", "_orig"),
        how="left",
    )
    unlinked_refunds = int(refund_link_check["order_id_orig"].isna().sum())
    assert unlinked_refunds == 0, f"Found {unlinked_refunds} unlinked refund rows!"

    shift_hours = (
        refund_link_check["created_at_ist_ref"] - refund_link_check["created_at_ist_orig"]
    ).dt.total_seconds() / 3600.0
    cross_night_refunds = int(
        (
            refund_link_check["created_at_ist_orig"].dt.hour.isin(NIGHT_HOURS)
            != refund_link_check["created_at_ist_ref"].dt.hour.isin(NIGHT_HOURS)
        ).sum()
    )
    cross_launch_refunds = int(
        (
            (refund_link_check["created_at_ist_orig"] >= LAUNCH_TS_IST)
            != (refund_link_check["created_at_ist_ref"] >= LAUNCH_TS_IST)
        ).sum()
    )
    full_refunds = int(
        ((refund_link_check["gmv_ref"] + refund_link_check["gmv_orig"]).abs() < 0.02).sum()
    )

    orders_clean = orders_clean.merge(
        refunds_clean[["base_order_id", "refund_amount"]],
        left_on="order_id",
        right_on="base_order_id",
        how="left",
    ).drop(columns=["base_order_id"])
    orders_clean["refund_amount"] = orders_clean["refund_amount"].fillna(0.0)
    orders_clean["is_refunded"] = (orders_clean["refund_amount"] > 0).astype(int)

    # --- Step 5: Relational integrity checks ---
    missing_cust = int((~orders_clean["customer_id"].isin(customers["customer_id"])).sum())
    missing_store = int((~orders_clean["store_id"].isin(stores["store_id"])).sum())
    missing_rider = int((~orders_clean["rider_id"].isin(riders["rider_id"])).sum())
    missing_exp = int(
        (~orders_clean["customer_id"].isin(experiment_assignment["customer_id"])).sum()
    )
    cust_missing_exp = int(
        (~customers["customer_id"].isin(experiment_assignment["customer_id"])).sum()
    )
    assert missing_cust == 0 and missing_store == 0 and missing_rider == 0 and missing_exp == 0
    assert cust_missing_exp == 0

    orders_clean = orders_clean.merge(
        stores[["store_id", "city", "night_enabled"]].rename(columns={"city": "store_city"}),
        on="store_id",
        how="left",
    )
    orders_clean = orders_clean.merge(
        riders[["rider_id", "city"]].rename(columns={"city": "rider_city"}),
        on="rider_id",
        how="left",
    )
    store_city_mismatches = int((orders_clean["city"] != orders_clean["store_city"]).sum())
    rider_city_mismatches = int((orders_clean["city"] != orders_clean["rider_city"]).sum())
    assert store_city_mismatches == 0 and rider_city_mismatches == 0
    orders_clean = orders_clean.drop(columns=["store_city", "rider_city"])

    # --- Step 6: Business flags & order-level cost columns ---
    orders_clean["order_date_ist"] = orders_clean["created_at_ist"].dt.strftime("%Y-%m-%d")
    orders_clean["order_hour_ist"] = orders_clean["created_at_ist"].dt.hour.astype(int)
    orders_clean["week_start_ist"] = (
        orders_clean["created_at_ist"]
        - pd.to_timedelta(orders_clean["created_at_ist"].dt.weekday, unit="D")
    ).dt.strftime("%Y-%m-%d")
    # Weeks 1-16 starting Monday 2026-08-03
    orders_clean["week_number"] = (
        ((orders_clean["created_at_ist"].dt.normalize() - pd.Timestamp("2026-08-03")).dt.days // 7)
        + 1
    ).astype(int)
    orders_clean["is_since_launch"] = (orders_clean["created_at_ist"] >= LAUNCH_TS_IST).astype(int)
    orders_clean["is_night"] = orders_clean["order_hour_ist"].isin(NIGHT_HOURS).astype(int)
    orders_clean["daypart"] = np.where(orders_clean["is_night"] == 1, "Night", "Day")
    orders_clean["is_on_time"] = (
        orders_clean["delivered_minutes"] <= orders_clean["promised_minutes"]
    ).astype(int)
    orders_clean["night_enabled"] = orders_clean["night_enabled"].astype(int)
    orders_clean["promo_code_clean"] = orders_clean["promo_code"].fillna("NONE")

    orders_clean = orders_clean.merge(
        cost_rider_by_hour.rename(
            columns={"hour": "order_hour_ist", "rider_cost_per_order": "rider_cost"}
        ),
        on="order_hour_ist",
        how="left",
    )
    assert orders_clean["rider_cost"].isna().sum() == 0
    assert orders_clean["delivered_minutes"].isna().sum() == 0

    orders_clean["net_revenue"] = (
        gm_rate * (orders_clean["gmv"] - orders_clean["discount"]) + orders_clean["delivery_fee"]
    )
    orders_clean["packaging_cost"] = pkg_cost
    orders_clean["cm_before_store_cost"] = (
        orders_clean["net_revenue"] - orders_clean["rider_cost"] - orders_clean["packaging_cost"]
    )

    # --- Step 7: Build complete store-nights calendar (16 stores x 56 nights = 896) ---
    min_ist = orders_clean["created_at_ist"].min()
    max_ist = orders_clean["created_at_ist"].max()
    launch_dates = pd.date_range(
        LAUNCH_TS_IST.normalize(), max_ist.normalize(), freq="D"
    ).strftime("%Y-%m-%d")
    night_stores = stores[stores["night_enabled"]].copy()
    store_nights_calendar = (
        night_stores[["store_id", "city"]]
        .assign(_k=1)
        .merge(pd.DataFrame({"night_date_ist": launch_dates, "_k": 1}), on="_k")
        .drop(columns=["_k"])
    )
    sn_counts = (
        orders_clean[(orders_clean["is_since_launch"] == 1) & (orders_clean["is_night"] == 1)]
        .groupby(["store_id", "order_date_ist"])
        .size()
        .reset_index(name="night_orders")
    )
    store_nights_calendar = store_nights_calendar.merge(
        sn_counts,
        left_on=["store_id", "night_date_ist"],
        right_on=["store_id", "order_date_ist"],
        how="left",
    ).drop(columns=["order_date_ist"])
    store_nights_calendar["night_orders"] = (
        store_nights_calendar["night_orders"].fillna(0).astype(int)
    )
    store_nights_calendar["store_night_cost"] = night_store_cost
    store_nights_calendar["is_zero_order"] = (store_nights_calendar["night_orders"] == 0).astype(int)

    # Verify post-launch night orders only occur at night-enabled stores
    non_enabled_night = int(
        ((orders_clean["is_night"] == 1) & (orders_clean["night_enabled"] == 0)).sum()
    )
    pre_launch_night = int(
        ((orders_clean["is_night"] == 1) & (orders_clean["is_since_launch"] == 0)).sum()
    )

    # Format timestamps cleanly as strings for CSV/SQLite portability
    orders_clean["created_at_ist"] = orders_clean["created_at_ist"].dt.strftime("%Y-%m-%d %H:%M:%S")
    refunds_clean["created_at_ist"] = refunds_clean["created_at_ist"].dt.strftime("%Y-%m-%d %H:%M:%S")

    audit: Dict[str, Any] = {
        "total_raw_rows": total_raw_rows,
        "unique_order_ids_raw": n_unique_oid,
        "exact_duplicate_rows_all_cols": exact_dups,
        "duplicate_order_id_rows_removed": dups_removed_total,
        "cross_system_or_spelling_duplicates": dups_removed_total - exact_dups,
        "duplicates_removed_by_status": dups_by_status,
        "utc_rows_by_source_system": utc_rows_by_source,
        "utc_rows_by_z_suffix": utc_rows_by_z,
        "utc_share_pct": round(100.0 * utc_rows_by_source / total_raw_rows, 4),
        "raw_status_counts": raw_status_counts,
        "raw_city_variant_count": len(raw_city_counts),
        "raw_city_counts": raw_city_counts,
        "canonical_cities": list(CANONICAL_CITIES),
        "missing_by_col_raw": missing_by_col_raw,
        "test_rows_raw": test_rows_raw,
        "test_rows_removed_dedup": test_rows_removed_dedup,
        "refunds_clean_count": int(len(refunds_clean)),
        "cancelled_clean_count": int(len(cancelled_clean)),
        "cleaned_delivered_orders": int(len(orders_clean)),
        "unlinked_refunds": unlinked_refunds,
        "refund_shift_hours_min": float(shift_hours.min()),
        "refund_shift_hours_max": float(shift_hours.max()),
        "refunds_crossing_night_day": cross_night_refunds,
        "refunds_crossing_launch": cross_launch_refunds,
        "full_refunds": full_refunds,
        "partial_refunds": int(len(refunds_clean) - full_refunds),
        "missing_customer_fk": missing_cust,
        "missing_store_fk": missing_store,
        "missing_rider_fk": missing_rider,
        "missing_experiment_fk": missing_exp,
        "customers_missing_experiment": cust_missing_exp,
        "store_city_mismatches": store_city_mismatches,
        "rider_city_mismatches": rider_city_mismatches,
        "pre_launch_night_delivered": pre_launch_night,
        "non_night_enabled_night_orders": non_enabled_night,
        "delivered_min_ist": str(min_ist),
        "delivered_max_ist": str(max_ist),
        "launch_ts_ist": str(LAUNCH_TS_IST),
        "num_launch_nights": int(len(launch_dates)),
        "num_night_enabled_stores": int(len(night_stores)),
        "total_store_nights": int(len(store_nights_calendar)),
        "zero_order_store_nights": int(store_nights_calendar["is_zero_order"].sum()),
        "min_orders_per_store_night": int(store_nights_calendar["night_orders"].min()),
        "max_orders_per_store_night": int(store_nights_calendar["night_orders"].max()),
        "cleaning_funnel": [
            {"step": "1. Raw rows (orders.csv)", "rows": total_raw_rows, "delta": 0},
            {"step": "2. Deduplicate by order_id", "rows": len(df_dedup), "delta": -dups_removed_total},
            {"step": "3. Remove test orders (is_test=True)", "rows": len(df_real), "delta": -test_rows_removed_dedup},
            {"step": "4. Separate REFUNDED rows (linked by order_id)", "rows": len(df_real) - len(refunds_clean), "delta": -len(refunds_clean)},
            {"step": "5. Exclude CANCELLED rows", "rows": len(orders_clean), "delta": -len(cancelled_clean)},
            {"step": "6. Final cleaned DELIVERED orders", "rows": len(orders_clean), "delta": 0},
        ],
    }

    if save_outputs:
        for out_dir in (PROCESSED_DIR, CLEANED_OUTPUT_DIR):
            out_dir.mkdir(parents=True, exist_ok=True)
            orders_clean.to_csv(out_dir / "orders_clean.csv", index=False)
            refunds_clean.to_csv(out_dir / "refunds_clean.csv", index=False)
            store_nights_calendar.to_csv(out_dir / "store_nights_calendar.csv", index=False)

        RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        with open(RESULTS_DIR / "cleaning_audit.json", "w", encoding="utf-8") as f:
            json.dump(audit, f, indent=2)

    return orders_clean, refunds_clean, store_nights_calendar, audit


if __name__ == "__main__":
    orders_c, refunds_c, sn_cal, aud = clean_orders_pipeline(save_outputs=True)
    print(f"Cleaning complete: {aud['total_raw_rows']:,} raw -> {len(orders_c):,} cleaned delivered orders.")
    print(f"Duplicates removed: {aud['duplicate_order_id_rows_removed']:,} | UTC rows: {aud['utc_rows_by_source_system']:,}")
    print(f"Saved to {PROCESSED_DIR} and {CLEANED_OUTPUT_DIR}")
