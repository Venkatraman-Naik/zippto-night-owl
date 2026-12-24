from __future__ import annotations

import pandas as pd
import plotly.express as px


HOUR_BAND_ORDER = [
    "00-04 Night",
    "04-08 Early",
    "08-12 Morning",
    "12-16 Lunch",
    "16-20 Evening",
    "20-24 Dinner",
]


def make_cm_bar_chart(df: pd.DataFrame, title: str, y_col: str = "cm_per_order"):
    """Render an hour-band CM/order bar chart anchored around 0."""
    plot_df = df.copy()
    if "hour_band" in plot_df.columns:
        plot_df["hour_band"] = pd.Categorical(
            plot_df["hour_band"],
            categories=HOUR_BAND_ORDER,
            ordered=True,
        )
        plot_df = plot_df.sort_values("hour_band")

    vals = pd.to_numeric(plot_df[y_col], errors="coerce").dropna()
    min_val = float(vals.min()) if not vals.empty else 0.0
    max_val = float(vals.max()) if not vals.empty else 0.0
    span = max(abs(min_val), abs(max_val), 10.0)
    pad = max(8.0, 0.14 * span)

    y_min = min(0.0, min_val) - pad if min_val < 0 else 0.0
    y_max = max(0.0, max_val) + pad

    fig = px.bar(
        plot_df,
        x="hour_band",
        y=y_col,
        color=y_col,
        color_continuous_scale="RdBu",
        color_continuous_midpoint=0,
        text_auto=".2f",
        title=title,
    )
    fig.add_hline(y=0, line_width=1.5, line_dash="solid", line_color="#1E1148")
    fig.update_traces(textposition="outside", cliponaxis=False)
    fig.update_yaxes(range=[y_min, y_max], title_text="CM / Order (₹)")
    fig.update_xaxes(title_text="Hour Band")
    fig.update_layout(
        plot_bgcolor="white",
        paper_bgcolor="white",
        margin=dict(t=56, r=24, b=48, l=56),
    )
    return fig