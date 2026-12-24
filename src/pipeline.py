import json
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats

LAUNCH_TS = pd.Timestamp("2026-09-28 00:00:00+05:30")
EPOCH_START = pd.Timestamp("2026-08-03 00:00:00+05:30")

CITY_MAP = {
    "bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru",
    "mumbai": "Mumbai", "bombay": "Mumbai",
    "gurugram": "Gurugram", "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad", "hyd": "Hyderabad",
}

def hour_band(h: int) -> str:
    if 0 <= h < 4: return "00-04 Night"
    if 4 <= h < 8: return "04-08 Early"
    if 8 <= h < 12: return "08-12 Morning"
    if 12 <= h < 16: return "12-16 Lunch"
    if 16 <= h < 20: return "16-20 Evening"
    return "20-24 Dinner"

def load_and_clean(data_dir: str = "."):
    p = Path(data_dir)
    cost_sheet = json.loads((p / "cost_sheet.json").read_text())
    rider_cost = pd.read_csv(p / "cost_rider_by_hour.csv")
    customers = pd.read_csv(p / "customers.csv")
    exp_assign = pd.read_csv(p / "experiment_assignment.csv")
    orders_raw = pd.read_csv(p / "orders.csv")
    stores = pd.read_csv(p / "stores.csv")

    has_z = orders_raw["created_at"].astype(str).str.endswith("Z")
    ts_ist = pd.Series(index=orders_raw.index, dtype="datetime64[ns, Asia/Kolkata]")
    ts_ist.loc[has_z] = pd.to_datetime(orders_raw.loc[has_z, "created_at"], utc=True).dt.tz_convert("Asia/Kolkata")
    ts_ist.loc[~has_z] = pd.to_datetime(orders_raw.loc[~has_z, "created_at"]).dt.tz_localize("Asia/Kolkata")

    raw_count = len(orders_raw)
    test_count = int(orders_raw["is_test"].sum())
    utc_count = int(has_z.sum())

    orders_raw["ts_ist"] = ts_ist
    orders_raw["date_ist"] = ts_ist.dt.date
    orders_raw["hour_ist"] = ts_ist.dt.hour
    orders_raw["hour_band"] = orders_raw["hour_ist"].apply(hour_band)
    orders_raw["is_night"] = (orders_raw["hour_ist"] >= 0) & (orders_raw["hour_ist"] < 4)
    orders_raw["since_launch"] = orders_raw["ts_ist"] >= LAUNCH_TS
    orders_raw["week_ist"] = ((ts_ist - EPOCH_START).dt.days // 7) + 1
    orders_raw["city_clean"] = orders_raw["city"].astype(str).str.strip().str.lower().map(CITY_MAP)

    no_test = orders_raw[~orders_raw["is_test"]].copy()
    dup_removed = int(len(no_test) - no_test["order_id"].nunique())
    clean = (
        no_test.sort_values(["order_id", "source_system"])
        .drop_duplicates(subset=["order_id"], keep="first")
        .copy()
    )

    rider_map = dict(zip(rider_cost["hour"], rider_cost["rider_cost_per_order"]))
    night_stores = set(stores[stores["night_enabled"]]["store_id"])

    deliv = clean[clean["status"] == "DELIVERED"].copy()
    deliv["net_rev"] = (
        cost_sheet["gross_margin_on_goods"] * (deliv["gmv"] - deliv["discount"])
        + deliv["delivery_fee"]
    )
    deliv["rider_cost"] = deliv["hour_ist"].map(rider_map)
    deliv["pkg_cost"] = cost_sheet["packaging_cost_per_order"]

    night_launch = deliv[deliv["since_launch"] & deliv["is_night"]]
    sn_counts = night_launch.groupby(["store_id", "date_ist"])["order_id"].count().rename("sn_orders")
    deliv = deliv.merge(sn_counts, on=["store_id", "date_ist"], how="left")
    deliv["store_cost"] = np.where(
        deliv["since_launch"] & deliv["is_night"] & deliv["store_id"].isin(night_stores),
        cost_sheet["night_store_cost_per_store_per_night_inr"] / deliv["sn_orders"],
        0.0,
    )
    deliv["cm"] = deliv["net_rev"] - deliv["rider_cost"] - deliv["pkg_cost"] - deliv["store_cost"]
    deliv["on_time"] = deliv["delivered_minutes"] <= deliv["promised_minutes"]

    refunds = clean[clean["status"] == "REFUNDED"].copy()
    qa = {
        "raw_rows": raw_count,
        "test_rows": test_count,
        "utc_rows": utc_count,
        "dup_removed": dup_removed,
        "clean_delivered_all_weeks": int(len(deliv)),
    }
    return qa, clean, deliv, refunds, customers, exp_assign, stores, cost_sheet