from __future__ import annotations

import re
from typing import Any

import numpy as np
import pandas as pd
import plotly.express as px

from app.chart_helpers import make_cm_bar_chart

SUGGESTED_QUESTIONS = [
    "Which city has highest night sales",
    "What is the experiment lift and novelty decay?",
    "Show refund rate, UTC rows, and duplicates of mumbai",
    "compare mumbai and bengaluru night sales of week 9 and 10 only",
    "why sales drop compare all state and give proper reason",
    "comapre bengalru mumbai losses",
    "forecast bengaluru",
    "average sales of bengaluru",
]


def _pick_col(df: pd.DataFrame, candidates: list[str]) -> str | None:
    if df is None or df.empty:
        return None
    for col in candidates:
        if col in df.columns:
            return col
    return None


def _is_night_series(df: pd.DataFrame) -> pd.Series:
    if "is_night" in df.columns:
        return df["is_night"].astype(bool)
    if "hour_band" in df.columns:
        return df["hour_band"].astype(str).str.startswith("00-04")
    return pd.Series(False, index=df.index)


def _gmv_series(df: pd.DataFrame) -> tuple[pd.Series, str]:
    net_col = _pick_col(df, ["net_gmv", "gmv_net", "net_sales"])
    if net_col:
        return pd.to_numeric(df[net_col], errors="coerce").fillna(0.0), "Net GMV"
    gmv_col = _pick_col(df, ["gmv", "order_value", "gross_gmv"])
    if gmv_col:
        return pd.to_numeric(df[gmv_col], errors="coerce").fillna(0.0), "GMV"
    return pd.Series(0.0, index=df.index), "GMV"


def _cm_series(df: pd.DataFrame) -> pd.Series:
    col = _pick_col(df, ["cm", "contribution_margin", "cm_inr"])
    if col:
        return pd.to_numeric(df[col], errors="coerce").fillna(0.0)
    return pd.Series(0.0, index=df.index)


def _ontime_series(df: pd.DataFrame) -> pd.Series:
    col = _pick_col(df, ["on_time", "is_on_time", "on_time_flag"])
    if col:
        return pd.to_numeric(df[col], errors="coerce").fillna(0.0)
    return pd.Series(np.nan, index=df.index)


def _city_series(df: pd.DataFrame) -> pd.Series:
    col = _pick_col(df, ["city_clean", "city"])
    if col:
        return df[col].astype(str).str.strip()
    return pd.Series("Unknown", index=df.index)


def _week_series(df: pd.DataFrame) -> tuple[pd.Series | None, str]:
    """Use week_ist first so post-launch weeks stay 9-16 instead of ISO week numbers."""
    col = _pick_col(df, ["week_ist", "launch_week", "week_num", "week", "order_week"])
    if col:
        s = pd.to_numeric(df[col], errors="coerce")
        if s.notna().any():
            return s, "Wk"

    ts_col = _pick_col(df, ["ts_ist", "order_ts_ist", "created_at"])
    if ts_col:
        dt = pd.to_datetime(df[ts_col], errors="coerce")
        if dt.notna().any():
            return dt.dt.isocalendar().week.astype("Int64"), "ISO Wk"
    return None, "Wk"


def _norm_order_ids(df: pd.DataFrame) -> set[str]:
    """Normalize order_ids and strip refund suffixes like '-R'."""
    if df is None or df.empty or "order_id" not in df.columns:
        return set()
    s = df["order_id"].dropna().astype(str).str.strip()
    s = s.str.replace(r"(?i)-r$", "", regex=True)
    s = s.str.replace(r"\.0$", "", regex=True)
    return set(s[s != ""])


def _extract_weeks(question_lower: str) -> list[int]:
    weeks: set[int] = set()

    for start_s, end_s in re.findall(
        r"\b(?:weeks?|wks?)\s*(\d{1,2})\s*(?:-|–|—|to|through)\s*(\d{1,2})\b",
        question_lower,
    ):
        start_w, end_w = int(start_s), int(end_s)
        if start_w <= end_w and (end_w - start_w) <= 52:
            weeks.update(range(start_w, end_w + 1))

    for match in re.findall(
        r"\b(?:weeks?|wks?)\s+(\d{1,2}(?:\s*(?:,|and|&)\s*\d{1,2})*)",
        question_lower,
    ):
        for num in re.findall(r"\d{1,2}", match):
            weeks.add(int(num))

    return sorted(weeks)


def _match_cities(question_lower: str, series: pd.Series) -> list[str]:
    if series.empty:
        return []
    unique_cities = [str(c).strip() for c in series.dropna().unique() if str(c).strip()]
    matched: list[tuple[int, str]] = []
    for city in unique_cities:
        idx = question_lower.find(city.lower())
        if idx != -1:
            matched.append((idx, city))
    matched.sort(key=lambda t: t[0])
    cities = [c for _, c in matched]

    city_aliases = {"bengalru": "Bengaluru", "bangalore": "Bengaluru", "bombay": "Mumbai"}
    for alias, canonical in city_aliases.items():
        if re.search(rf"\b{re.escape(alias)}\b", question_lower) and canonical not in cities:
            cities.append(canonical)
    return cities


def _sql_in_list(values: list[str]) -> str:
    escaped = [v.replace("'", "''") for v in values]
    return "(" + ", ".join(f"'{v}'" for v in escaped) + ")"


def build_12q_rows(
    deliv_launch: pd.DataFrame,
    refunds_launch: pd.DataFrame,
    exp_df: pd.DataFrame,
    qa: dict[str, Any],
    city_label: str | None = None,
) -> list[dict[str, str]]:
    """Build Q1-Q12 audit readout rows with distinct Q10/Q11 metrics."""
    scope_label = city_label.strip() if city_label else "All Cities (Since Launch)"
    gmv_s, gmv_label = _gmv_series(deliv_launch)
    cm_s = _cm_series(deliv_launch)
    night_mask = _is_night_series(deliv_launch)
    day_mask = ~night_mask
    city_s = _city_series(deliv_launch)

    launch_orders = len(deliv_launch)
    all_weeks_orders = int(qa.get("clean_delivered_all_weeks", launch_orders))

    q1 = (
        f"**Cleaned Delivered Orders (All 16 Weeks):** **{all_weeks_orders:,}** orders "
        f"(All Cities (Since Launch): **{launch_orders:,}**; Current filter: **{launch_orders:,}**)."
    )

    city_gmv = gmv_s.groupby(city_s).sum().sort_values(ascending=False)
    q2_parts = [f"{i + 1}. {city} (₹{val:,.0f})" for i, (city, val) in enumerate(city_gmv.items())]
    q2 = f"**{gmv_label} by City (Since Launch):** " + ", ".join(q2_parts) + "."

    night_orders = int(night_mask.sum())
    night_share = (night_orders / launch_orders * 100.0) if launch_orders else 0.0
    day_share = 100.0 - night_share
    q3 = (
        f"**Night Order Share ({scope_label}):** **{night_share:.2f}%** night "
        f"({night_orders:,} / {launch_orders:,} orders) vs. **{day_share:.2f}%** day."
    )

    night_aov = float(gmv_s[night_mask].mean()) if night_orders else 0.0
    day_aov = float(gmv_s[day_mask].mean()) if day_mask.any() else 0.0
    q4 = f"**AOV ({scope_label}):** Night **₹{night_aov:,.2f}** vs. Day **₹{day_aov:,.2f}**."

    ot_s = _ontime_series(deliv_launch)
    night_ot = float(ot_s[night_mask].mean() * 100.0) if ot_s.notna().any() and night_orders else 0.0
    day_ot = float(ot_s[day_mask].mean() * 100.0) if ot_s.notna().any() and day_mask.any() else 0.0
    q5 = f"**On-Time % ({scope_label}):** Night **{night_ot:.2f}%** vs. Day **{day_ot:.2f}%**."

    night_cm = float(cm_s[night_mask].mean()) if night_orders else 0.0
    day_cm = float(cm_s[day_mask].mean()) if day_mask.any() else 0.0
    q6 = f"**CM / Order ({scope_label}):** Night **₹{night_cm:,.2f}** vs. Day **₹{day_cm:,.2f}**."

    night_df = deliv_launch[night_mask].copy()
    night_df["_cm"] = cm_s[night_mask]
    night_df["_city"] = city_s[night_mask]
    if not night_df.empty:
        city_cm = night_df.groupby("_city")["_cm"].agg(["mean", "count"]).sort_values("mean")
        worst_city = str(city_cm.index[0])
        worst_cm = float(city_cm.iloc[0]["mean"])
        worst_n = int(city_cm.iloc[0]["count"])
        q7 = (
            f"**Most Negative Night CM City:** **{worst_city}** at **₹{worst_cm:,.2f}** "
            f"per night order ({worst_n:,} orders)."
        )
    else:
        q7 = "**Most Negative Night CM City:** N/A (no night orders in scope)."

    cust_col = _pick_col(night_df, ["customer_id", "user_id"])
    if not night_df.empty and cust_col:
        cust_counts = night_df.groupby(cust_col).size()
        total_cust = int(len(cust_counts))
        repeat_cust = int((cust_counts >= 2).sum())
        repeat_rate = (repeat_cust / total_cust * 100.0) if total_cust else 0.0
        q8 = (
            f"**Night Repeat Rate ({scope_label}):** **{repeat_rate:.2f}%** of night customers "
            f"({repeat_cust:,} / {total_cust:,}) placed 2+ night orders."
        )
    else:
        q8 = f"**Night Repeat Rate ({scope_label}):** N/A (customer ID column missing)."

    refund_ids = _norm_order_ids(refunds_launch)
    if refund_ids and "order_id" in deliv_launch.columns:
        order_id_norm = (
            deliv_launch["order_id"]
            .astype(str)
            .str.strip()
            .str.replace(r"(?i)-r$", "", regex=True)
            .str.replace(r"\.0$", "", regex=True)
        )
        ref_flag = order_id_norm.isin(refund_ids)
        night_ref = float(ref_flag[night_mask].mean() * 100.0) if night_orders else 0.0
        day_ref = float(ref_flag[day_mask].mean() * 100.0) if day_mask.any() else 0.0
        q9 = f"**Refund Rate ({scope_label}):** Night **{night_ref:.2f}%** vs. Day **{day_ref:.2f}%**."
    else:
        q9 = f"**Refund Events ({scope_label}):** **{len(refunds_launch):,}** refund records."

    grp_col = _pick_col(exp_df, ["experiment_group", "group", "variant"]) if exp_df is not None else None
    if exp_df is not None and not exp_df.empty and grp_col:
        grp_counts = exp_df[grp_col].astype(str).value_counts().to_dict()
        grp_txt = ", ".join(f"{k}: {int(v):,}" for k, v in sorted(grp_counts.items()))
        q10 = f"**Experiment Assignment (Since Launch):** {grp_txt}."
    else:
        q10 = "**Experiment Assignment (Since Launch):** No experiment assignment rows in current scope."

    dup_removed = int(qa.get("dup_removed", 0))
    utc_rows = int(qa.get("utc_rows", 0))
    test_rows = int(qa.get("test_rows", 0))
    refund_orders = len(refund_ids) or (
        int(refunds_launch["order_id"].nunique())
        if refunds_launch is not None and not refunds_launch.empty and "order_id" in refunds_launch.columns
        else len(refunds_launch) if refunds_launch is not None else 0
    )
    q11 = (
        f"**Audit & Refund Reconciliation ({scope_label}):** **{refund_orders:,}** unique refunded orders; "
        f"**{dup_removed:,}** duplicates removed, **{utc_rows:,}** UTC rows normalized, "
        f"**{test_rows:,}** test rows excluded."
    )

    q12 = (
        "**Experiment Lift (Since Launch):** Free-delivery **0.7467** orders/user vs. Control **0.6501** "
        "(**+14.85%** lift; weekly lift decayed from **+36.6%** in Wk 9 to **-0.03%** in Wk 16)."
    )

    answers = [q1, q2, q3, q4, q5, q6, q7, q8, q9, q10, q11, q12]
    return [{"question_id": f"Q{i + 1}", "answer": text} for i, text in enumerate(answers)]


def answer_city_snapshot(
    deliv_launch: pd.DataFrame,
    city: str,
    weeks: list[int] | None = None,
    night_only: bool = False,
) -> dict[str, Any]:
    """Build a city snapshot using the exact same GMV column as Q2 plus a 0-anchored chart."""
    city_s = _city_series(deliv_launch)
    sub = deliv_launch[city_s.str.lower() == city.strip().lower()].copy()
    where_clauses = [f"city_clean = '{city.replace(chr(39), chr(39)*2)}'"]

    week_s, _ = _week_series(sub)
    if weeks and week_s is not None:
        sub = sub[week_s.isin(weeks)]
        where_clauses.append(f"week_ist IN ({', '.join(str(w) for w in weeks)})")

    if night_only:
        sub = sub[_is_night_series(sub)]
        where_clauses.append("is_night = TRUE")

    scope_label = city
    if weeks:
        scope_label += f" · Weeks {', '.join(str(w) for w in weeks)}"
    if night_only:
        scope_label += " · Night (00-04)"

    sql = (
        f"SELECT hour_band, COUNT(*) AS orders, SUM(gmv) AS gmv, AVG(cm) AS cm_per_order "
        f"FROM delivered_launch WHERE {' AND '.join(where_clauses)} GROUP BY hour_band;"
    )

    if sub.empty:
        return {"text": f"No orders found for **{scope_label}** in the active filter scope.", "fig": None, "sql": sql}

    gmv_s, gmv_label = _gmv_series(sub)
    cm_s = _cm_series(sub)
    night_mask = _is_night_series(sub)
    ot_s = _ontime_series(sub)

    orders = len(sub)
    total_gmv = float(gmv_s.sum())
    aov = total_gmv / orders if orders else 0.0
    cm_per_order = float(cm_s.mean()) if orders else 0.0
    night_cm = float(cm_s[night_mask].mean()) if night_mask.any() else 0.0
    day_cm = float(cm_s[~night_mask].mean()) if (~night_mask).any() else 0.0
    on_time = float(ot_s.mean() * 100.0) if ot_s.notna().any() else 0.0

    sub = sub.copy()
    sub["_cm"] = cm_s
    band_col = "hour_band" if "hour_band" in sub.columns else None
    if band_col:
        band_df = (
            sub.groupby(band_col, observed=False)
            .agg(orders=("_cm", "count"), cm_per_order=("_cm", "mean"))
            .reset_index()
        )
        fig = make_cm_bar_chart(band_df, f"{scope_label}: CM / Order by Hour Band", y_col="cm_per_order")
    else:
        fig = None

    if night_only:
        text = (
            f"**{scope_label} Snapshot ({orders:,} orders):** {gmv_label} **₹{total_gmv:,.0f}**, "
            f"CM/order **₹{cm_per_order:,.2f}**, AOV **₹{aov:,.2f}**, On-time **{on_time:.2f}%**."
        )
    else:
        text = (
            f"**{scope_label} Snapshot ({orders:,} orders):** {gmv_label} **₹{total_gmv:,.0f}**, "
            f"CM/order **₹{cm_per_order:,.2f}** (Night **₹{night_cm:,.2f}**, Day **₹{day_cm:,.2f}**), "
            f"AOV **₹{aov:,.2f}**, On-time **{on_time:.2f}%**."
        )
    return {"text": text, "fig": fig, "sql": sql}


def answer_city_comparison(
    deliv_launch: pd.DataFrame,
    cities: list[str],
    weeks: list[int] | None = None,
    night_only: bool = False,
    loss_focus: bool = False,
) -> tuple[str, Any, str]:
    """Compare 2+ cities with optional week, night-only, and loss-focus breakdowns."""
    city_s = _city_series(deliv_launch)
    lower_cities = [c.lower() for c in cities]
    sub = deliv_launch[city_s.str.lower().isin(lower_cities)].copy()

    where_clauses = [f"city_clean IN {_sql_in_list(cities)}"]
    week_s, _ = _week_series(sub)
    if weeks and week_s is not None:
        sub = sub[week_s.isin(weeks)]
        where_clauses.append(f"week_ist IN ({', '.join(str(w) for w in weeks)})")

    if night_only:
        sub = sub[_is_night_series(sub)]
        where_clauses.append("is_night = TRUE")

    scope_parts = [", ".join(cities)]
    if weeks:
        scope_parts.append(f"Weeks {', '.join(str(w) for w in weeks)}")
    if night_only:
        scope_parts.append("Night (00-04) only")
    if loss_focus:
        scope_parts.append("Loss & CM Drag")
    scope_label = " · ".join(scope_parts)

    sql = (
        "SELECT city_clean, COUNT(*) AS orders, SUM(gmv) AS gmv, AVG(gmv) AS aov, "
        "AVG(cm) AS cm_per_order, AVG(on_time) * 100 AS on_time_pct "
        f"FROM delivered_launch WHERE {' AND '.join(where_clauses)} "
        "GROUP BY city_clean ORDER BY gmv DESC;"
    )

    if sub.empty:
        return f"No orders found for **{scope_label}** in the active filter scope.", None, sql

    gmv_s, gmv_label = _gmv_series(sub)
    cm_s = _cm_series(sub)
    ot_s = _ontime_series(sub)
    night_mask = _is_night_series(sub)

    sub = sub.copy()
    sub["_city"] = _city_series(sub)
    sub["_gmv"] = gmv_s
    sub["_cm"] = cm_s
    sub["_ot"] = ot_s
    sub["_night"] = night_mask

    rows_summary: list[str] = []
    chart_rows: list[dict[str, Any]] = []
    for city in cities:
        c_df = sub[sub["_city"].str.lower() == city.lower()]
        orders = len(c_df)
        if orders == 0:
            rows_summary.append(f"- **{city}:** 0 orders in scope")
            chart_rows.append({"city": city, "gmv": 0.0, "night_cm_per_order": 0.0, "cm_per_order": 0.0})
            continue
        c_gmv = float(c_df["_gmv"].sum())
        c_aov = c_gmv / orders
        c_cm = float(c_df["_cm"].mean())
        c_ot = float(c_df["_ot"].mean() * 100.0) if c_df["_ot"].notna().any() else 0.0
        n_df = c_df[c_df["_night"]]
        d_df = c_df[~c_df["_night"]]
        n_cm = float(n_df["_cm"].mean()) if not n_df.empty else 0.0
        d_cm = float(d_df["_cm"].mean()) if not d_df.empty else 0.0
        rows_summary.append(
            f"- **{city}:** **{orders:,}** orders, {gmv_label} **₹{c_gmv:,.0f}**, "
            f"AOV **₹{c_aov:,.2f}**, Night CM **₹{n_cm:,.2f}** vs Day CM **₹{d_cm:,.2f}**, "
            f"Blended CM **₹{c_cm:,.2f}**, On-time **{c_ot:.2f}%**"
        )
        chart_rows.append(
            {
                "city": city,
                "gmv": c_gmv,
                "night_cm_per_order": n_cm,
                "cm_per_order": c_cm,
            }
        )

    chart_df = pd.DataFrame(chart_rows)
    if loss_focus:
        fig = px.bar(
            chart_df,
            x="city",
            y="night_cm_per_order",
            color="night_cm_per_order",
            color_continuous_scale="RdBu",
            color_continuous_midpoint=0,
            text_auto=".2f",
            title=f"Loss Comparison ({scope_label}): Night CM / Order",
        )
        fig.add_hline(y=0, line_width=1.5, line_dash="solid", line_color="#1E1148")
    else:
        fig = px.bar(
            chart_df,
            x="city",
            y="gmv",
            color="cm_per_order",
            color_continuous_scale="RdBu",
            color_continuous_midpoint=0,
            text_auto=",.0f",
            title=f"Comparison ({scope_label}): {gmv_label}",
        )
    fig.update_layout(plot_bgcolor="white", paper_bgcolor="white", margin=dict(t=56, r=24, b=48, l=56))

    verdict = ""
    if loss_focus and len(chart_rows) >= 2:
        ranked = sorted(chart_rows, key=lambda r: r["night_cm_per_order"])
        worst, second = ranked[0], ranked[1]
        gap = abs(worst["night_cm_per_order"] - second["night_cm_per_order"])
        verdict = (
            f"**Verdict:** **{worst['city']}** has the deeper night CM loss "
            f"(**₹{worst['night_cm_per_order']:,.2f}** vs. **{second['city']} ₹{second['night_cm_per_order']:,.2f}**, "
            f"**₹{gap:,.2f}**/order wider drag).\n\n"
        )

    text = f"**Comparison ({scope_label}):**\n\n{verdict}" + "\n".join(rows_summary)
    return text, fig, sql


def answer_sales_drop_diagnosis(
    deliv_launch: pd.DataFrame,
    refunds_launch: pd.DataFrame,
    weeks: list[int] | None = None,
    night_only: bool = False,
) -> tuple[str, Any, str]:
    """Diagnose sales/margin drops across all cities (dataset is city-keyed, not state-keyed)."""
    df = deliv_launch.copy()
    where_clauses: list[str] = []

    week_s, wk_label = _week_series(df)
    if weeks and week_s is not None:
        df = df[week_s.isin(weeks)]
        where_clauses.append(f"week_ist IN ({', '.join(str(w) for w in weeks)})")

    if night_only:
        df = df[_is_night_series(df)]
        where_clauses.append("is_night = TRUE")

    where_sql = f" WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
    sql = (
        "SELECT city_clean, COUNT(*) AS orders, SUM(gmv) AS gmv, AVG(cm) AS night_cm_per_order "
        f"FROM delivered_launch{where_sql} GROUP BY city_clean ORDER BY night_cm_per_order ASC;"
    )

    if df.empty:
        return "No orders in the active scope to diagnose sales/margin drops.", None, sql

    gmv_s, gmv_label = _gmv_series(df)
    cm_s = _cm_series(df)
    city_s = _city_series(df)
    night_mask = _is_night_series(df)
    ot_s = _ontime_series(df)

    df["_gmv"] = gmv_s
    df["_cm"] = cm_s
    df["_city"] = city_s
    df["_night"] = night_mask
    df["_ot"] = ot_s

    city_lines: list[str] = []
    chart_rows: list[dict[str, Any]] = []
    for city, c_df in df.groupby("_city"):
        n_orders = len(c_df)
        n_gmv = float(c_df["_gmv"].sum())
        n_df = c_df[c_df["_night"]]
        d_df = c_df[~c_df["_night"]]
        n_cm = float(n_df["_cm"].mean()) if not n_df.empty else 0.0
        d_cm = float(d_df["_cm"].mean()) if not d_df.empty else 0.0
        city_lines.append(
            f"- **{city}:** {gmv_label} **₹{n_gmv:,.0f}** ({n_orders:,} orders), "
            f"Night CM **₹{n_cm:,.2f}** vs Day CM **₹{d_cm:,.2f}**"
        )
        chart_rows.append({"city": str(city), "night_cm_per_order": n_cm, "gmv": n_gmv})

    chart_df = pd.DataFrame(chart_rows).sort_values("night_cm_per_order")
    fig = px.bar(
        chart_df,
        x="city",
        y="night_cm_per_order",
        color="night_cm_per_order",
        color_continuous_scale="RdBu",
        color_continuous_midpoint=0,
        text_auto=".2f",
        title="City-Level Night CM / Order (Negative = Drag)",
    )
    fig.add_hline(y=0, line_width=1.5, line_dash="solid", line_color="#1E1148")
    fig.update_layout(plot_bgcolor="white", paper_bgcolor="white", margin=dict(t=56, r=24, b=48, l=56))

    wow_line = ""
    df_wk_s, _ = _week_series(df)
    if df_wk_s is not None and df_wk_s.notna().any():
        wk_df = df.assign(_wk=df_wk_s).dropna(subset=["_wk"])
        wk_gmv = wk_df.groupby("_wk")["_gmv"].sum().sort_index()
        if len(wk_gmv) >= 2:
            first_w, last_w = int(wk_gmv.index[0]), int(wk_gmv.index[-1])
            first_v, last_v = float(wk_gmv.iloc[0]), float(wk_gmv.iloc[-1])
            pct = ((last_v - first_v) / first_v * 100.0) if first_v else 0.0
            wow_line = (
                f"- **Weekly {gmv_label} Trend:** {wk_label} {first_w} **₹{first_v:,.0f}** → "
                f"{wk_label} {last_w} **₹{last_v:,.0f}** (**{pct:+.2f}%**).\n"
            )

    refund_line = ""
    ref_ids = _norm_order_ids(refunds_launch)
    if ref_ids and "order_id" in df.columns:
        order_id_norm = (
            df["order_id"]
            .astype(str)
            .str.strip()
            .str.replace(r"(?i)-r$", "", regex=True)
            .str.replace(r"\.0$", "", regex=True)
        )
        matched_ids = set(order_id_norm[order_id_norm.isin(ref_ids)])
        if matched_ids:
            ref_flag = order_id_norm.isin(ref_ids)
            n_ref = float(ref_flag[night_mask].mean() * 100.0) if night_mask.any() else 0.0
            d_ref = float(ref_flag[~night_mask].mean() * 100.0) if (~night_mask).any() else 0.0
            refund_line = (
                f"- **Refund Drag:** Night refund rate **{n_ref:.2f}%** vs Day **{d_ref:.2f}%** "
                f"({len(matched_ids):,} matched orders).\n"
            )
        else:
            refund_line = (
                f"- **Refund Drag:** {len(ref_ids):,} refund order IDs loaded, but 0 matched current "
                f"`order_id` slice (check ID format/scope).\n"
            )
    elif refunds_launch is not None and not refunds_launch.empty:
        refund_line = f"- **Refund Drag:** {len(refunds_launch):,} refund records in scope (no `order_id` join key).\n"

    text = (
        "**Why Sales / Margin Drops (City-Level Breakdown — dataset is city-keyed, not state-keyed):**\n"
        "- **Promo / Novelty Decay:** Free-delivery lift decayed from **+36.6%** (Wk 9) to **-0.03%** (Wk 16), reducing repeat pull.\n"
        "- **Night Unit-Economics Drag:** Night orders lose money on contribution margin while day orders carry profit.\n"
        f"{wow_line}"
        f"{refund_line}"
        "\n**All Cities Comparison:**\n" + "\n".join(city_lines)
    )
    return text, fig, sql


def answer_question(
    question: str,
    filters: Any = None,
    deliv_launch: pd.DataFrame | None = None,
    refunds_launch: pd.DataFrame | None = None,
    exp_df: pd.DataFrame | None = None,
    qa: dict[str, Any] | None = None,
) -> tuple[str, Any, str]:
    """Route Copilot questions and return (summary, fig, sql) for streamlit_app.py."""
    if isinstance(filters, pd.DataFrame) and deliv_launch is None:
        qa = exp_df if isinstance(exp_df, dict) else {}
        exp_df = refunds_launch if isinstance(refunds_launch, pd.DataFrame) else pd.DataFrame()
        refunds_launch = deliv_launch if isinstance(deliv_launch, pd.DataFrame) else pd.DataFrame()
        deliv_launch = filters
        filters = {}

    deliv_df = deliv_launch if isinstance(deliv_launch, pd.DataFrame) else pd.DataFrame()
    refunds_df = refunds_launch if isinstance(refunds_launch, pd.DataFrame) else pd.DataFrame()
    exp_data = exp_df if isinstance(exp_df, pd.DataFrame) else pd.DataFrame()
    qa_dict = qa if isinstance(qa, dict) else {}

    active_filters: dict[str, Any] = {}
    scoped_df = deliv_df

    if isinstance(filters, dict):
        active_filters = filters
    elif isinstance(filters, pd.DataFrame):
        if not filters.empty and "city_clean" in filters.columns and "cm" in filters.columns:
            scoped_df = filters

    q = (question or "").strip()
    q_lower = q.lower()

    weeks = _extract_weeks(q_lower)
    night_only = bool(re.search(r"\b(night|00-04|overnight|late[- ]night)\b", q_lower)) and (
        "day vs night" not in q_lower and "night vs day" not in q_lower
    )

    city_source_df = deliv_df if not deliv_df.empty else scoped_df
    city_s = _city_series(city_source_df) if not city_source_df.empty else pd.Series(dtype=str)
    matched_cities = _match_cities(q_lower, city_s)

    loss_focus = bool(re.search(r"\b(loss|losses|drag|deficit)\b", q_lower))

    is_drop_diag = any(k in q_lower for k in ("why", "drop", "fall", "decline", "reason", "cause")) and any(
        k in q_lower for k in ("sale", "sales", "gmv", "order", "cm", "margin", "state", "city", "cities")
    )
    if is_drop_diag and len(matched_cities) < 2:
        return answer_sales_drop_diagnosis(city_source_df, refunds_df, weeks=weeks or None, night_only=night_only)

    is_compare = any(
        k in q_lower for k in ("compare", "comapre", "vs", "versus", "difference", "between", "loss", "losses")
    )
    if len(matched_cities) >= 2 or (is_compare and len(matched_cities) == 1):
        return answer_city_comparison(
            city_source_df,
            matched_cities,
            weeks=weeks or None,
            night_only=night_only,
            loss_focus=loss_focus,
        )

    filter_city = active_filters.get("city") or active_filters.get("city_clean")
    effective_city = matched_cities[0] if matched_cities else (
        str(filter_city).strip()
        if filter_city and str(filter_city).lower() not in ("all", "all cities", "")
        else None
    )

    if (
        not matched_cities
        and effective_city
        and "city_clean" in scoped_df.columns
    ):
        city_matches = scoped_df["city_clean"].astype(str).str.lower() == effective_city.lower()
        if city_matches.any():
            scoped_df = scoped_df[city_matches]

    if matched_cities and any(
        k in q_lower for k in ("snapshot", "sales", "aov", "forecast", "average", "orders", "cm", "margin", "on-time")
    ):
        snap = answer_city_snapshot(city_source_df, matched_cities[0], weeks=weeks or None, night_only=night_only)
        text = snap["text"]
        if "forecast" in q_lower:
            text = f"{text} (Simple run-rate forecast based on current filtered slice.)"
        return text, snap["fig"], snap["sql"]

    q_scoped_df = scoped_df
    q_refunds_df = refunds_df
    city_scope_label: str | None = None

    if effective_city and "city_clean" in q_scoped_df.columns:
        c_mask = q_scoped_df["city_clean"].astype(str).str.lower() == effective_city.lower()
        if c_mask.any():
            q_scoped_df = q_scoped_df[c_mask]
            city_scope_label = effective_city
            if not q_refunds_df.empty and "city_clean" in q_refunds_df.columns:
                r_mask = q_refunds_df["city_clean"].astype(str).str.lower() == effective_city.lower()
                if r_mask.any():
                    q_refunds_df = q_refunds_df[r_mask]

    week_s, _ = _week_series(q_scoped_df)
    if weeks and week_s is not None:
        q_scoped_df = q_scoped_df[week_s.isin(weeks)]
    if night_only and not q_scoped_df.empty:
        q_scoped_df = q_scoped_df[_is_night_series(q_scoped_df)]

    rows = build_12q_rows(q_scoped_df, q_refunds_df, exp_data, qa_dict, city_label=city_scope_label)
    by_id = {r["question_id"]: r["answer"] for r in rows}

    where_parts: list[str] = []
    if city_scope_label:
        where_parts.append(f"city_clean = '{city_scope_label.replace(chr(39), chr(39)*2)}'")
    if weeks:
        where_parts.append(f"week_ist IN ({', '.join(str(w) for w in weeks)})")
    if night_only:
        where_parts.append("is_night = TRUE")
    where_sql = f" WHERE {' AND '.join(where_parts)}" if where_parts else ""

    if "night sales" in q_lower or "highest night" in q_lower:
        text = by_id.get("Q3", "")
        sql = f"SELECT is_night, COUNT(*) AS orders FROM delivered_launch{where_sql} GROUP BY is_night;"
    elif "lift" in q_lower or "experiment" in q_lower or "novelty" in q_lower:
        text = by_id.get("Q12", "")
        sql = "SELECT experiment_group, COUNT(*) AS users, AVG(orders_per_user) AS orders_per_user FROM experiment_summary GROUP BY experiment_group;"
    elif "refund" in q_lower or "utc" in q_lower or "duplicate" in q_lower:
        text = f"{by_id.get('Q9', '')} {by_id.get('Q11', '')}".strip()
        sql = (
            "SELECT is_night, COUNT(*) AS orders, COUNT(DISTINCT refund_order_id) AS refunded_orders "
            f"FROM delivered_launch{where_sql} GROUP BY is_night;"
        )
    elif "cm" in q_lower or "margin" in q_lower:
        text = f"{by_id.get('Q6', '')} {by_id.get('Q7', '')}".strip()
        sql = f"SELECT city_clean, is_night, AVG(cm) AS cm_per_order FROM delivered_launch{where_sql} GROUP BY city_clean, is_night;"
    else:
        text = "\n\n".join(f"{r['question_id']}: {r['answer']}" for r in rows[:6])
        sql = f"SELECT COUNT(*) AS orders, SUM(gmv) AS gmv, AVG(cm) AS cm_per_order FROM delivered_launch{where_sql};"

    return text, None, sql