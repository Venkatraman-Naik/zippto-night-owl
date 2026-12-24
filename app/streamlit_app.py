from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from app.ai_bot import answer_question
from src.pipeline import load_and_clean

st.set_page_config(page_title="Zippto Night Owl", page_icon="🦉", layout="wide")

if "ai_drawer_open" not in st.session_state:
    st.session_state.ai_drawer_open = False
if "chat_history" not in st.session_state:
    st.session_state.chat_history = []
if "pending_ai_prompt" not in st.session_state:
    st.session_state.pending_ai_prompt = None

st.markdown(
    """
    <style>
      .block-container {
        padding-top: 1.1rem;
        padding-bottom: 2.2rem;
        max-width: 1440px;
      }
      .top-banner {
        background: linear-gradient(120deg, #2e1065 0%, #4c1d95 55%, #6d28d9 100%);
        color: #ffffff;
        border-radius: 18px;
        padding: 18px 22px;
        box-shadow: 0 10px 26px rgba(46, 16, 101, 0.16);
        margin-bottom: 14px;
      }
      .top-banner h1 {
        color: #ffffff !important;
        font-size: clamp(1.35rem, 2.1vw, 1.95rem);
        font-weight: 800;
        margin: 0;
        line-height: 1.15;
      }
      .top-banner p {
        color: #e9d5ff;
        font-size: 0.9rem;
        margin: 6px 0 0 0;
      }
      div[data-testid="stMetric"] {
        background: #ffffff;
        border: 1px solid rgba(109, 40, 217, 0.16);
        border-top: 4px solid #6d28d9;
        border-radius: 16px;
        padding: 14px 16px;
        box-shadow: 0 6px 18px rgba(30, 27, 75, 0.05);
      }
      div[data-testid="stMetricValue"] {
        font-size: clamp(1.1rem, 1.45vw, 1.5rem);
        font-weight: 800;
        color: #1e1b4b;
      }
      .insight-box {
        background: #ffffff;
        border-left: 5px solid #6d28d9;
        border-radius: 14px;
        padding: 14px 18px;
        margin-top: 14px;
        box-shadow: 0 6px 18px rgba(30, 27, 75, 0.05);
        color: #1e1b4b;
      }
    </style>
    """,
    unsafe_allow_html=True,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = REPO_ROOT / "1797833337810-zippto_night_owl_v1.1"
if not (DATA_DIR / "cost_sheet.json").exists():
    DATA_DIR = REPO_ROOT


def _downcast_df(df: pd.DataFrame, cat_cols: tuple[str, ...]) -> pd.DataFrame:
    for col in cat_cols:
        if col in df.columns:
            df[col] = df[col].astype("category")
    for col in df.select_dtypes(include=["float64"]).columns:
        df[col] = df[col].astype("float32")
    for col in df.select_dtypes(include=["int64"]).columns:
        df[col] = df[col].astype("int32")
    return df


@st.cache_data(show_spinner="Cleaning orders & allocating night store costs...", max_entries=1)
def get_data(data_dir_str: str):
    qa, _clean, deliv, refunds, _customers, exp_assign, _stores, cost_sheet = load_and_clean(data_dir_str)
    deliv = _downcast_df(deliv, ("city_clean", "hour_band", "week_ist", "experiment_group", "store_id"))
    refunds = _downcast_df(refunds, ("city_clean", "hour_band", "week_ist"))
    exp_assign = exp_assign[["customer_id", "experiment_group"]].drop_duplicates("customer_id")
    if "experiment_group" not in deliv.columns:
        deliv = deliv.merge(exp_assign, on="customer_id", how="left")
    deliv["experiment_group"] = deliv["experiment_group"].astype(str).fillna("unassigned").astype("category")
    return qa, deliv, refunds, exp_assign, cost_sheet


qa, deliv, refunds, exp_assign, cost_sheet = get_data(str(DATA_DIR))

launch_mask = deliv["since_launch"].fillna(False)
launch_deliv = deliv[launch_mask]
launch_refunds = refunds[refunds["since_launch"].fillna(False)] if "since_launch" in refunds.columns else refunds

# Sidebar filters (native Streamlit controls, always visible)
st.sidebar.title("🦉 Zippto Night Owl")
include_pre = st.sidebar.toggle("Include pre-launch (Weeks 1–8)", value=False)

pool_deliv = deliv if include_pre else launch_deliv

city_opts = sorted(pool_deliv["city_clean"].dropna().unique().tolist())
band_order = ["00-04 Night", "04-08 Early", "08-12 Morning", "12-16 Lunch", "16-20 Evening", "20-24 Dinner"]
band_opts = [b for b in band_order if b in set(pool_deliv["hour_band"].dropna().astype(str))]
week_opts = sorted(pool_deliv["week_ist"].dropna().unique().tolist())
grp_opts = sorted(pool_deliv["experiment_group"].dropna().unique().tolist())

cities = st.sidebar.multiselect("City", city_opts, default=city_opts)
bands = st.sidebar.multiselect("Hour Band", band_opts, default=band_opts)
weeks = st.sidebar.multiselect("Week", week_opts, default=week_opts)
groups = st.sidebar.multiselect("Experiment Group", grp_opts, default=grp_opts)

st.sidebar.divider()
st.sidebar.subheader("Night What-If Simulator")
night_cost_cut_pct = st.sidebar.slider("Night store overhead cut (%)", 0, 80, 0, step=10)
extra_fee_inr = st.sidebar.slider("Extra night delivery fee (₹)", 0, 60, 0, step=5)

if st.sidebar.button("Reset Filters", use_container_width=True):
    st.rerun()

filter_mask = (
    pool_deliv["city_clean"].isin(cities)
    & pool_deliv["hour_band"].isin(bands)
    & pool_deliv["week_ist"].isin(weeks)
    & pool_deliv["experiment_group"].isin(groups)
)
f = pool_deliv[filter_mask]

cm_series = f["cm"]
if "store_cost" in f.columns and (night_cost_cut_pct or extra_fee_inr):
    night_mask = f["is_night"].fillna(False)
    cm_series = cm_series.where(
        ~night_mask,
        f["cm"] + f["store_cost"] * (night_cost_cut_pct / 100.0) + extra_fee_inr,
    )
f_work = f.assign(cm_sim=cm_series)

scope_label = "Weeks 1–16 (Includes Pre-Launch)" if include_pre else "Weeks 9–16 (Post-Launch)"

# Header banner + always-visible Ask AI button
hdr_l, hdr_r = st.columns([4.8, 1.4], vertical_alignment="center")
with hdr_l:
    st.markdown(
        f"""
        <div class="top-banner">
          <h1>Zippto Night Owl — Unit Economics &amp; Experiment Readout</h1>
          <p>Midnight–4 AM IST delivery audit · Scope: <b>{scope_label}</b> · Cleaned, UTC-normalized, with zero-order store-night costs</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
with hdr_r:
    ai_count = len(st.session_state.chat_history)
    btn_label = f"✨ Ask Zippto AI ({ai_count})" if ai_count else "✨ Ask Zippto AI"
    if st.button(btn_label, type="primary", use_container_width=True, key="open_ai_btn"):
        st.session_state.ai_drawer_open = not st.session_state.ai_drawer_open


def render_ai_copilot():
    show_ai_graphs = st.toggle("Show graphs in AI replies", value=False, key="ai_show_graphs_toggle")

    presets = [
        "Which city has highest night sales",
        "What is the experiment lift and novelty decay?",
        "Show refund rate, UTC rows, and duplicates of mumbai",
        "forecast bengaluru",
    ]
    p_cols = st.columns(2)
    for i, label in enumerate(presets):
        if p_cols[i % 2].button(label, use_container_width=True, key=f"ai_preset_{i}"):
            st.session_state.pending_ai_prompt = label

    user_msg = st.chat_input("Ask about CM, lift, refunds, cities, or forecast...", key="ai_drawer_input")
    prompt_to_run = user_msg or st.session_state.pending_ai_prompt
    if prompt_to_run:
        st.session_state.pending_ai_prompt = None
        summary, fig, sql = answer_question(prompt_to_run, f_work, launch_deliv, launch_refunds, exp_assign, qa)
        st.session_state.chat_history.append({
            "q": prompt_to_run,
            "summary": summary,
            "fig": fig if show_ai_graphs else None,
            "has_fig": fig is not None,
            "sql": sql,
            "show_fig": False,
        })
        st.session_state.chat_history = st.session_state.chat_history[-4:]

    c1, c2 = st.columns(2)
    if c1.button("Clear chat", use_container_width=True, key="ai_clear_btn"):
        st.session_state.chat_history = []
        st.rerun()
    if c2.button("Close", use_container_width=True, key="ai_close_btn"):
        st.session_state.ai_drawer_open = False
        st.rerun()

    total_msgs = len(st.session_state.chat_history)
    for rev_idx, item in enumerate(reversed(st.session_state.chat_history)):
        orig_idx = total_msgs - 1 - rev_idx
        msg_id = orig_idx + 1
        with st.chat_message("user"):
            st.write(item["q"])
        with st.chat_message("assistant"):
            st.markdown(item["summary"])
            if item.get("has_fig"):
                if not show_ai_graphs:
                    lbl = "Hide graph" if item.get("show_fig") else "View graph"
                    if st.button(lbl, key=f"ai_toggle_fig_{msg_id}"):
                        next_show = not item.get("show_fig", False)
                        item["show_fig"] = next_show
                        if next_show and item.get("fig") is None:
                            _, built_fig, _ = answer_question(
                                item["q"], f_work, launch_deliv, launch_refunds, exp_assign, qa
                            )
                            item["fig"] = built_fig
                        st.rerun()
                if (show_ai_graphs or item.get("show_fig")) and item.get("fig") is not None:
                    st.plotly_chart(item["fig"], use_container_width=True, key=f"ai_fig_{msg_id}")
            with st.expander("View SQL"):
                st.code(item["sql"], language="sql")


if st.session_state.ai_drawer_open and hasattr(st, "dialog"):
    @st.dialog("Zippto AI Copilot", width="large")
    def ai_dialog():
        render_ai_copilot()
    ai_dialog()

# 6 Mandatory KPIs (native st.metric so nothing clips or detaches)
night_f = f_work[f_work["is_night"].fillna(False)]
repeat_rate = (
    night_f.groupby("customer_id", observed=False)["order_id"].count().ge(2).mean() * 100
    if not night_f.empty else 0.0
)
gmv_total = float(f_work["gmv"].sum()) if len(f_work) else 0.0
gmv_compact = (
    f"₹{gmv_total / 1e7:.2f} Cr" if abs(gmv_total) >= 1e7
    else (f"₹{gmv_total / 1e5:.2f} L" if abs(gmv_total) >= 1e5 else f"₹{gmv_total:,.0f}")
)
cm_base = float(f_work["cm"].mean()) if len(f_work) else 0.0
cm_sim_val = float(f_work["cm_sim"].mean()) if len(f_work) else 0.0
cm_delta = f"{cm_sim_val - cm_base:+.2f} sim" if (night_cost_cut_pct or extra_fee_inr) else None

k1, k2, k3, k4, k5, k6 = st.columns(6)
k1.metric("Orders", f"{len(f_work):,}")
k2.metric("GMV", gmv_compact, help=f"₹{gmv_total:,.2f}")
k3.metric("AOV", f"₹{f_work['gmv'].mean():.2f}" if len(f_work) else "₹0.00")
k4.metric("CM / Order", f"₹{cm_sim_val:.2f}" if len(f_work) else "₹0.00", delta=cm_delta)
k5.metric("Night Repeat %", f"{repeat_rate:.2f}%")
k6.metric("On-Time %", f"{f_work['on_time'].mean() * 100:.2f}%" if len(f_work) else "0.00%")

# Main tabs (native Streamlit tabs, always clickable)
tab_studio, tab_exp, tab_stores, tab_qa = st.tabs([
    "Analytics Studio",
    "Experiment & Novelty",
    "Store Drill-Down",
    "Data Quality & Audit",
])

with tab_studio:
    ctrl_l, ctrl_r = st.columns([3.5, 1], vertical_alignment="center")
    with ctrl_l:
        chart_mode = st.radio(
            "Graph view",
            ["Hour-Band CM", "City × Hour Heatmap", "Weekly Volume & GMV", "Night vs. Day Cost Bridge"],
            horizontal=True,
            key="chart_mode_radio",
        )
    with ctrl_r:
        csv_bytes = (
            f_work[["order_id", "city_clean", "store_id", "week_ist", "hour_band", "gmv", "cm", "on_time"]]
            .head(5000).to_csv(index=False).encode("utf-8")
        )
        st.download_button("Export Sample CSV", csv_bytes, file_name="zippto_filtered_sample.csv", use_container_width=True)

    if f_work.empty:
        st.info("No rows match current filters.")
    else:
        g_col, d_col = st.columns([1.25, 1])
        with g_col:
            if chart_mode == "Hour-Band CM":
                hb = (
                    f_work.groupby("hour_band", observed=False, as_index=False)
                    .agg(orders=("order_id", "count"), aov=("gmv", "mean"), cm_per_order=("cm_sim", "mean"))
                )
                hb["order_cat"] = pd.Categorical(hb["hour_band"], categories=band_order, ordered=True)
                hb = hb.sort_values("order_cat")
                fig = px.bar(
                    hb, x="hour_band", y="cm_per_order", color="cm_per_order",
                    color_continuous_scale=["#e11d48", "#e2e8f0", "#6d28d9"],
                    title="Contribution Margin / Order by Hour Band (₹)",
                    labels={"hour_band": "Hour Band", "cm_per_order": "CM / Order (₹)"},
                    hover_data={"orders": ":,", "aov": ":.2f", "cm_per_order": ":.2f"},
                )
                fig.update_coloraxes(cmid=0)
                fig.add_hline(y=0, line_dash="dash", line_color="#1e1b4b")
                st.plotly_chart(fig, use_container_width=True, key="g_hb")
                table_df = hb[["hour_band", "orders", "aov", "cm_per_order"]]

            elif chart_mode == "City × Hour Heatmap":
                piv = f_work.pivot_table(index="city_clean", columns="hour_band", values="cm_sim", aggfunc="mean", observed=False)
                cols = [b for b in band_order if b in piv.columns]
                piv = piv[cols]
                fig = px.imshow(
                    piv, text_auto=".1f", aspect="auto",
                    color_continuous_scale="RdBu", color_continuous_midpoint=0,
                    title="CM / Order Heatmap: City × Hour Band (₹)",
                )
                st.plotly_chart(fig, use_container_width=True, key="g_heat")
                table_df = piv.reset_index()

            elif chart_mode == "Weekly Volume & GMV":
                wk = (
                    f_work.groupby("week_ist", observed=False, as_index=False)
                    .agg(orders=("order_id", "count"), gmv=("gmv", "sum"))
                    .sort_values("week_ist")
                )
                fig = go.Figure()
                fig.add_bar(x=wk["week_ist"], y=wk["orders"], name="Orders", marker_color="#6d28d9")
                fig.add_trace(
                    go.Scatter(
                        x=wk["week_ist"], y=wk["gmv"] / 1e5,
                        name="GMV (₹ Lakhs)", mode="lines+markers", yaxis="y2",
                        line=dict(color="#0d9488", width=3),
                    )
                )
                fig.update_layout(
                    title="Weekly Delivered Orders & GMV",
                    xaxis_title="Week (IST)",
                    yaxis=dict(title="Orders"),
                    yaxis2=dict(title="GMV (₹ Lakhs)", overlaying="y", side="right"),
                )
                st.plotly_chart(fig, use_container_width=True, key="g_wk")
                table_df = wk

            else:
                night_s = f_work[f_work["is_night"].fillna(False)]
                day_s = f_work[~f_work["is_night"].fillna(False)]
                bridge = pd.DataFrame({
                    "Segment": ["Night (00–04)", "Day (04–24)", "Blended"],
                    "Net Rev": [night_s["net_rev"].mean() if len(night_s) else 0, day_s["net_rev"].mean() if len(day_s) else 0, f_work["net_rev"].mean() if len(f_work) else 0],
                    "Rider": [-(night_s["rider_cost"].mean() if len(night_s) else 0), -(day_s["rider_cost"].mean() if len(day_s) else 0), -(f_work["rider_cost"].mean() if len(f_work) else 0)],
                    "Store Overhead": [-(night_s["store_cost"].mean() if len(night_s) else 0), -(day_s["store_cost"].mean() if len(day_s) else 0), -(f_work["store_cost"].mean() if len(f_work) else 0)],
                    "CM / Order": [night_s["cm"].mean() if len(night_s) else 0, day_s["cm"].mean() if len(day_s) else 0, f_work["cm"].mean() if len(f_work) else 0],
                })
                fig = px.bar(
                    bridge.melt(id_vars="Segment", var_name="Component", value_name="INR"),
                    x="Segment", y="INR", color="Component", barmode="group",
                    title="Unit Economics Components per Order (₹)",
                )
                st.plotly_chart(fig, use_container_width=True, key="g_bridge")
                table_df = bridge

        with d_col:
            st.subheader("Breakdown Data")
            st.dataframe(table_df, use_container_width=True, height=420)

with tab_exp:
    night_exp = launch_deliv[launch_deliv["is_night"].fillna(False) & launch_deliv["experiment_group"].notna()]
    users = exp_assign.groupby("experiment_group")["customer_id"].nunique()
    wk = night_exp.groupby(["week_ist", "experiment_group"], observed=False)["order_id"].count().unstack(fill_value=0)
    for grp in ["free_delivery", "control"]:
        if grp not in wk.columns:
            wk[grp] = 0
    rate = wk.div(users, axis=1)
    rate["lift_pct"] = ((rate["free_delivery"] - rate["control"]) / rate["control"].replace(0, np.nan) * 100).fillna(0.0)

    c1, c2 = st.columns(2)
    with c1:
        rate_long = rate[["free_delivery", "control"]].reset_index().melt(id_vars="week_ist", var_name="group", value_name="orders_per_user")
        fig_u = px.line(rate_long, x="week_ist", y="orders_per_user", color="group", markers=True, title="Weekly Night Orders / User")
        st.plotly_chart(fig_u, use_container_width=True, key="exp_users")
    with c2:
        lift_df = rate[["lift_pct"]].reset_index()
        fig_l = px.bar(lift_df, x="week_ist", y="lift_pct", title="Weekly Novelty Decay: Free Delivery Lift (%)")
        fig_l.add_hline(y=0, line_dash="dash", line_color="#64748b")
        st.plotly_chart(fig_l, use_container_width=True, key="exp_lift")

with tab_stores:
    drill = (
        f_work.groupby(["city_clean", "store_id"], observed=False, as_index=False)
        .agg(
            orders=("order_id", "count"), gmv=("gmv", "sum"),
            cm_per_order=("cm_sim", "mean"), on_time_pct=("on_time", lambda s: s.mean() * 100),
        )
        .sort_values("cm_per_order")
    )
    st.dataframe(
        drill.style.format({"gmv": "₹{:,.0f}", "cm_per_order": "₹{:.2f}", "on_time_pct": "{:.1f}%"}),
        use_container_width=True, height=440,
    )

with tab_qa:
    q1, q2, q3 = st.columns(3)
    q1.metric("Raw Rows", f"{int(qa.get('raw_rows', 0)):,}")
    q2.metric("UTC Rows Normalized", f"{int(qa.get('utc_rows', 0)):,}")
    q3.metric("Duplicates Removed", f"{int(qa.get('dup_removed', 0)):,}")
    st.caption("Refunds are separate negative rows linked by order_id; zero-order store-nights are allocated in CM/order.")

night_cm_val = float(night_f["cm"].mean()) if not night_f.empty else 0.0
st.markdown(
    f"""
    <div class="insight-box">
      <b>Key Takeaway:</b> Daytime bands remain profitable, while <b>00–04 Night CM/order</b> is
      <b>₹{night_cm_val:.2f}</b> (baseline) with <b>{repeat_rate:.2f}%</b> night repeat rate and
      <b>{f_work['on_time'].mean() * 100 if len(f_work) else 0:.2f}%</b> on-time delivery.
    </div>
    """,
    unsafe_allow_html=True,
)