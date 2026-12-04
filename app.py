import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(page_title="CP & CRM Funnel Dashboard", layout="wide")


@st.cache_data
def load_data():
    visits = pd.read_csv(
        "processed/visits_clean.csv",
        parse_dates=["lead_created_on", "visit_scheduled_on", "booking_date", "registry_date"],
    )
    cps = pd.read_csv("processed/cp_scorecard.csv")
    return visits, cps


visits, cps = load_data()

st.title("Delhi NCR Resale Brokerage: CP & CRM Dashboard")
st.caption("Clean dataset: 2,710 visits (Jun to Nov 2026), 240 Channel Partners, 180 Properties")

# Sidebar filters
st.sidebar.header("Filters")
cities = ["All"] + sorted(visits["prop_city"].dropna().unique().tolist())
sel_city = st.sidebar.selectbox("City", cities)

loc_pool = visits if sel_city == "All" else visits[visits["prop_city"] == sel_city]
localities = ["All"] + sorted(loc_pool["locality"].dropna().unique().tolist())
sel_loc = st.sidebar.selectbox("Locality", localities)

rms = ["All"] + sorted(visits["rm"].fillna("Unassigned").unique().tolist())
sel_rm = st.sidebar.selectbox("Relationship Manager (RM)", rms)

segments = ["All"] + sorted(cps["segment"].dropna().unique().tolist())
sel_seg = st.sidebar.selectbox("CP Segment", segments)

# Apply filters
fv = visits.copy()
fv["rm_clean"] = fv["rm"].fillna("Unassigned")
if sel_city != "All":
    fv = fv[fv["prop_city"] == sel_city]
if sel_loc != "All":
    fv = fv[fv["locality"] == sel_loc]
if sel_rm != "All":
    fv = fv[fv["rm_clean"] == sel_rm]
if sel_seg != "All":
    seg_ids = cps.loc[cps["segment"] == sel_seg, "cp_id"]
    fv = fv[fv["cp_id"].isin(seg_ids)]

# Top KPIs
n_sched = len(fv)
n_done = int((fv["visit_status"] == "Done").sum())
n_rev = int((fv["revisit_count"] > 0).sum())
n_offer = int(fv["offer_price_lakh"].notna().sum())
n_booked = int(fv["booking_status"].notna().sum())
n_reg = int((fv["booking_status"] == "Registered").sum())
n_forf = int((fv["booking_status"] == "Forfeited").sum())
n_noshow = int((fv["visit_status"] == "No-show").sum())

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Scheduled Visits", f"{n_sched:,}")
k2.metric("Visit Done %", f"{(n_done / n_sched * 100):.1f}%" if n_sched else "0.0%", f"No-show: {(n_noshow / n_sched * 100):.1f}%" if n_sched else None)
k3.metric("Booked", f"{n_booked:,}", f"Conv: {(n_booked / n_sched * 100):.1f}%" if n_sched else None)
k4.metric("Registered", f"{n_reg:,}", f"Reg %: {(n_reg / n_sched * 100):.2f}%" if n_sched else None)
k5.metric("Forfeited", f"{n_forf:,}", f"Forf %: {(n_forf / n_booked * 100):.1f}%" if n_booked else "0.0%")

tab1, tab2, tab3, tab4 = st.tabs(["Funnel & Drop-offs", "CP Leaderboard & Segments", "Locality View", "RM View"])

with tab1:
    c1, c2 = st.columns(2)
    with c1:
        fig_funnel = go.Figure(
            go.Funnel(
                y=["Scheduled", "Done", "Revisited", "Offer Made", "Booked", "Registered"],
                x=[n_sched, n_done, n_rev, n_offer, n_booked, n_reg],
                textinfo="value+percent initial",
                marker={"color": ["#2c3e50", "#2980b9", "#3498db", "#16a085", "#27ae60", "#1e8449"]},
            )
        )
        fig_funnel.update_layout(title="CRM Conversion Funnel", height=420)
        st.plotly_chart(fig_funnel, use_container_width=True)

    with c2:
        booked_sub = fv[fv["booking_status"].notna()]
        if len(booked_sub) > 0:
            tok = (
                booked_sub.groupby("token_amount")
                .agg(
                    booked=("visit_id", "count"),
                    forfeited=("booking_status", lambda s: (s == "Forfeited").sum()),
                )
                .reset_index()
            )
            tok["forf_pct"] = tok["forfeited"] / tok["booked"] * 100
            tok["token_label"] = tok["token_amount"].apply(lambda x: f"Rs {int(x):,}")
            fig_tok = px.bar(
                tok,
                x="token_label",
                y="forf_pct",
                text=tok.apply(lambda r: f"{r['forf_pct']:.1f}% ({int(r['forfeited'])}/{int(r['booked'])})", axis=1),
                title="Forfeiture Rate by Token Size",
                labels={"token_label": "Token Amount", "forf_pct": "Forfeiture %"},
            )
            fig_tok.update_traces(textposition="outside", marker_color="#c0392b")
            fig_tok.update_layout(height=420, yaxis_range=[0, max(45, tok["forf_pct"].max() + 8)])
            st.plotly_chart(fig_tok, use_container_width=True)
        else:
            st.info("No booked deals in current filter selection.")

with tab2:
    f_cps = cps if sel_seg == "All" else cps[cps["segment"] == sel_seg]
    active_cps = f_cps[f_cps["visits"] > 0]
    fig_cp = px.scatter(
        active_cps,
        x="visits",
        y="conv_pct",
        size=np.maximum(active_cps["booked"], 1),
        color="segment",
        hover_name="cp_id",
        hover_data=["cp_name", "cp_type", "city", "visits", "booked", "registered", "forfeited", "avg_v2r"],
        title="CP Segmentation: Scheduled Visits vs Booking Conversion %",
        labels={"visits": "Scheduled Visits", "conv_pct": "Booking Conversion %"},
        height=460,
    )
    st.plotly_chart(fig_cp, use_container_width=True)

    st.subheader("CP Leaderboard")
    show_cols = ["cp_id", "cp_name", "cp_type", "city", "segment", "visits", "done", "noshow_pct", "booked", "registered", "forfeited", "conv_pct", "forf_pct", "avg_v2r", "days_idle"]
    st.dataframe(
        f_cps[show_cols].sort_values(["booked", "conv_pct", "visits"], ascending=[False, False, False]).round(1),
        use_container_width=True,
        height=380,
    )

with tab3:
    loc_df = (
        fv.groupby(["prop_city", "locality"])
        .agg(
            Visits=("visit_id", "count"),
            Done_Pct=("visit_status", lambda s: (s == "Done").mean() * 100),
            NoShow_Pct=("visit_status", lambda s: (s == "No-show").mean() * 100),
            Booked=("booking_status", lambda s: s.notna().sum()),
            Registered=("booking_status", lambda s: (s == "Registered").sum()),
            Forfeited=("booking_status", lambda s: (s == "Forfeited").sum()),
            Book_Conv_Pct=("booking_status", lambda s: s.notna().mean() * 100),
            Forf_Rate_Pct=("booking_status", lambda s: (s == "Forfeited").sum() / max(1, s.notna().sum()) * 100),
            Avg_Days_To_Close=("v2r_days", "mean"),
        )
        .round(1)
        .reset_index()
        .sort_values("Book_Conv_Pct", ascending=False)
    )
    fig_loc = px.bar(
        loc_df,
        x="locality",
        y="Book_Conv_Pct",
        color="Forf_Rate_Pct",
        color_continuous_scale="RdYlGn_r",
        text="Booked",
        title="Locality Booking Conversion % (colored by Forfeiture %)",
        height=420,
    )
    st.plotly_chart(fig_loc, use_container_width=True)
    st.dataframe(loc_df, use_container_width=True)

with tab4:
    rm_df = (
        fv.groupby("rm_clean")
        .agg(
            Visits=("visit_id", "count"),
            Done_Pct=("visit_status", lambda s: (s == "Done").mean() * 100),
            NoShow_Pct=("visit_status", lambda s: (s == "No-show").mean() * 100),
            Booked=("booking_status", lambda s: s.notna().sum()),
            Registered=("booking_status", lambda s: (s == "Registered").sum()),
            Pending=("booking_status", lambda s: (s == "Agreement pending").sum()),
            Forfeited=("booking_status", lambda s: (s == "Forfeited").sum()),
            Forf_Rate_Pct=("booking_status", lambda s: (s == "Forfeited").sum() / max(1, s.notna().sum()) * 100),
            Avg_Days_To_Close=("v2r_days", "mean"),
        )
        .round(1)
        .reset_index()
        .sort_values("Registered", ascending=False)
    )
    fig_rm = px.bar(
        rm_df,
        x="rm_clean",
        y=["Registered", "Pending", "Forfeited"],
        title="RM Deal Outcomes",
        labels={"rm_clean": "RM", "value": "Bookings"},
        height=420,
    )
    st.plotly_chart(fig_rm, use_container_width=True)
    st.dataframe(rm_df, use_container_width=True)
