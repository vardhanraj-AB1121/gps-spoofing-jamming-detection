# GPS_Live_Demo/laptop_a/dashboard.py   -  run:  streamlit run laptop_a/dashboard.py
# Live view of data/live_log.csv (written by detector.py or detector_signed.py).
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from dash_logic import (load_log, risk_series, risk_level, layer_states, attack_episodes, summary_text, map_view, beep_wav)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_FILE = os.environ.get("GPS_LOG_FILE", os.path.join(ROOT, "data", "live_log.csv"))
NO_REFRESH = bool(os.environ.get("GPS_DASH_NO_REFRESH"))          # used by the tests
COLORS = {"NORMAL": "#1e9e4a", "SPOOFING": "#d62828", "JAMMING": "#f77f00", "RECOVERING": "#c9a227"}
MESSAGES = {"NORMAL": "NORMAL - navigating on GPS + INS", "SPOOFING": "GPS SPOOFING DETECTED - navigating on INS only",
            "JAMMING": "GPS JAMMING DETECTED - navigating on INS only", "RECOVERING": "RECOVERING - checking that GPS is clean again"}
LIGHT = {"ok": "#2E8B57", "alert": "#D62828", "warn": "#E9C46A", "off": "#9CA3AF"}

st.set_page_config(page_title="GPS Spoofing & Jamming Defence", layout="wide")


def show_plot(fig, key):
    try:
        st.plotly_chart(fig, width="stretch", key=key)
    except TypeError:                                              # older Streamlit
        st.plotly_chart(fig, use_container_width=True, key=key)


def show_table(df):
    try:
        st.dataframe(df, hide_index=True, width="stretch")
    except TypeError:
        st.dataframe(df, hide_index=True, use_container_width=True)


# ------------------------------------------------------------------ sidebar
st.sidebar.header("Dashboard settings")
refresh = st.sidebar.checkbox("Auto-refresh", value=True)
interval = st.sidebar.slider("Refresh every (s)", 1, 5, 1)
n_rows = st.sidebar.slider("History shown (seconds)", 60, 1200, 240, 30)
gap_s = st.sidebar.slider("Merge alarms closer than (s)", 1, 10, 4, help="Alarms separated by fewer quiet seconds count as one attack episode.")
tiles = st.sidebar.radio("Map background", ["Street map (needs internet)", "Plain (works offline)"])
follow = st.sidebar.radio("Map view", ["Fit everything", "Follow the vehicle"])
browser_beep = st.sidebar.checkbox("Also beep in this browser on a new alarm", value=False,
                                   help="Laptop A's detector already beeps. Tick this only if you want the sound from the browser too.")
st.sidebar.caption(f"Log file: {LOG_FILE}")

st.title("GPS Spoofing & Jamming Defence - live vehicle")
df = load_log(LOG_FILE)
if df.empty:
    st.warning("Waiting for data... start laptop_a/detector.py (or detector_signed.py) first.")
    if refresh and not NO_REFRESH:
        time.sleep(interval)
        st.rerun()
    st.stop()

view = df.tail(n_rows)
last = df.iloc[-1]
risk = risk_series(df)
score = float(risk.iloc[-1])
level, level_color = risk_level(score)
episodes = attack_episodes(df, gap_s)
status = str(last["status"])

# ------------------------------------------------------------------ banner (+ browser beep)
pulse = "animation: pulse 1s infinite;" if status in ("SPOOFING", "JAMMING") else ""
st.markdown(f"<style>@keyframes pulse {{0%{{opacity:1}}50%{{opacity:.55}}100%{{opacity:1}}}}</style>"
            f"<div style='background:{COLORS.get(status, '#555')};padding:16px;border-radius:10px;color:white;font-size:27px;"
            f"font-weight:bold;text-align:center;{pulse}'>{MESSAGES.get(status, status)}</div>", unsafe_allow_html=True)
now_alarm = bool(last["attack"] or last["rejected"] > 0)
if browser_beep and now_alarm and not st.session_state.get("prev_alarm", False):
    try:
        st.audio(beep_wav(), format="audio/wav", autoplay=True)
    except TypeError:
        st.audio(beep_wav(), format="audio/wav")
st.session_state["prev_alarm"] = now_alarm
if last["rejected"] > 0:
    st.error(f"Forged / stale / replayed GPS packets rejected this second: {int(last['rejected'])}  (the vehicle kept using the genuine signed fix)")
if int(last["blocked"] or 0) == 1:
    st.info("The sender of the bad packets is BLOCKED by the defence.")

# ------------------------------------------------------------------ risk gauge + layer lights
g, l = st.columns([1, 2])
with g:
    fig = go.Figure(go.Indicator(mode="gauge+number", value=score, number={"suffix": " / 100"}, title={"text": f"Risk score - {level}"},
                                 gauge={"axis": {"range": [0, 100]}, "bar": {"color": level_color},
                                        "steps": [{"range": [0, 25], "color": "#DDF3E4"}, {"range": [25, 60], "color": "#FBF1CC"},
                                                  {"range": [60, 85], "color": "#FCE0B8"}, {"range": [85, 100], "color": "#F8C9C9"}]}))
    fig.update_layout(height=270, margin=dict(l=20, r=20, t=60, b=10))
    show_plot(fig, "risk_gauge")
with l:
    st.markdown("**Defence layers**")
    cells = ""
    for s in layer_states(df):
        cells += (f"<div style='display:flex;align-items:center;gap:12px;margin:6px 0;padding:8px 12px;border:1px solid #e5e7eb;border-radius:8px'>"
                  f"<div style='width:18px;height:18px;border-radius:50%;background:{LIGHT[s['state']]};flex:none'></div>"
                  f"<div><b>{s['name']}</b><br><span style='font-size:13px;color:#555'>{s['detail']}</span></div></div>")
    st.markdown(cells, unsafe_allow_html=True)
with st.expander("How is the risk score calculated?"):
    st.markdown("Each second the score is the **strongest** of: the detector status (spoofing 100, jamming 90, recovering 35); the ML probability x 100; "
                "the Kalman test statistic (0 below NIS 10, 100 at NIS 100, weighted 0.8); the GPS-vs-INS position gap (0 below 10 m, 100 at 30 m, weighted 0.8); "
                "and 100 if forged / stale / replayed packets were rejected.")

# ------------------------------------------------------------------ headline numbers
c = st.columns(6)
c[0].metric("Navigation source", str(last["nav_source"]))
c[1].metric("INS speed (m/s)", f"{last['ins_speed']:.1f}" if last["ins_speed"] == last["ins_speed"] else "-")
c[2].metric("GPS speed (m/s)", f"{last['gps_speed_calc']:.1f}" if last["gps_speed_calc"] == last["gps_speed_calc"] else "no fix")
c[3].metric("GPS error (m)", f"{last['gps_error_m']:.0f}" if last["gps_error_m"] == last["gps_error_m"] else "no fix")
c[4].metric("Our navigation error (m)", f"{last['nav_error_m']:.1f}")
c[5].metric("Fix used from", {"genuine": "genuine (signed)", "remote": "REMOTE sender", "none": "none (no fix)"}.get(str(last["fix_source"]), "-"))

# ------------------------------------------------------------------ map + speed
m, s_ = st.columns(2)
with m:
    Scatter = go.Scattermap if hasattr(go, "Scattermap") else go.Scattermapbox
    gps = view.dropna(subset=["gps_lat", "gps_lon"])
    ok, bad = gps[~gps["attack"]], gps[gps["attack"]]
    fig = go.Figure()
    fig.add_trace(Scatter(lat=view["true_lat"], lon=view["true_lon"], mode="lines", name="True path", line=dict(width=5, color="#2E8B57")))
    fig.add_trace(Scatter(lat=ok["gps_lat"], lon=ok["gps_lon"], mode="markers", name="GPS (trusted)", marker=dict(size=6, color="#6B7280")))
    fig.add_trace(Scatter(lat=bad["gps_lat"], lon=bad["gps_lon"], mode="markers", name="GPS during alarm", marker=dict(size=10, color="#D62828")))
    fig.add_trace(Scatter(lat=view["nav_lat"], lon=view["nav_lon"], mode="lines", name="Our navigation", line=dict(width=3, color="#1D4ED8")))
    fig.add_trace(Scatter(lat=[last["nav_lat"]], lon=[last["nav_lon"]], mode="markers", name="Vehicle now", marker=dict(size=14, color="#1D4ED8")))
    if follow.startswith("Follow"):
        clat, clon, zoom = float(last["nav_lat"]), float(last["nav_lon"]), 16.0
    else:
        clat, clon, zoom = map_view(np.concatenate([view["true_lat"], gps["gps_lat"], view["nav_lat"]]),
                                    np.concatenate([view["true_lon"], gps["gps_lon"], view["nav_lon"]]))
    style = "open-street-map" if tiles.startswith("Street") else "white-bg"
    key = "map" if hasattr(go, "Scattermap") else "mapbox"
    fig.update_layout(**{key: dict(style=style, center=dict(lat=clat, lon=clon), zoom=zoom)}, height=430, margin=dict(l=0, r=0, t=30, b=0),
                      title="Where is the vehicle? (green = truth, red = GPS during an alarm, blue = our navigation)",
                      legend=dict(orientation="h", y=-0.02, font=dict(size=10)))
    show_plot(fig, "map")
with s_:
    fig = go.Figure()
    for col, name, color in (("ins_speed", "INS speed", "#1D4ED8"), ("gps_speed_calc", "GPS speed (from positions)", "#D62828"), ("gps_speed_reported", "GPS speed (reported)", "#9CA3AF")):
        fig.add_trace(go.Scatter(x=view["t"], y=view[col], name=name, line=dict(color=color)))
    fig.update_layout(title="GPS speed vs INS speed", xaxis_title="time (s)", yaxis_title="m/s", height=430, margin=dict(l=10, r=10, t=40, b=10))
    show_plot(fig, "speed")

# ------------------------------------------------------------------ error + evidence
e1, e2 = st.columns(2)
with e1:
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=view["t"], y=view["gps_error_m"], name="GPS error", line=dict(color="#D62828")))
    fig.add_trace(go.Scatter(x=view["t"], y=view["nav_error_m"], name="Our navigation error", line=dict(color="#1D4ED8")))
    fig.update_layout(title="Position error: GPS vs our system (log scale)", xaxis_title="time (s)", yaxis_title="metres", yaxis_type="log", height=330, margin=dict(l=10, r=10, t=40, b=10))
    show_plot(fig, "errors")
with e2:
    fig = go.Figure()
    v = view.assign(risk=risk.loc[view.index])
    flag = (v["attack"] | (v["rejected"] > 0)).to_numpy()
    start = None
    for i, f in enumerate(list(flag) + [False]):                     # shade every alarm period
        if f and start is None:
            start = v["t"].iloc[i]
        elif not f and start is not None:
            fig.add_vrect(x0=start, x1=v["t"].iloc[i - 1], fillcolor="#D62828", opacity=0.13, line_width=0)
            start = None
    fig.add_trace(go.Scatter(x=v["t"], y=v["risk"], name="Risk score", line=dict(color="#780373", width=3)))
    if v["ml_p"].notna().any():
        fig.add_trace(go.Scatter(x=v["t"], y=v["ml_p"] * 100, name="ML probability (%)", line=dict(color="#1B7F8C", dash="dot")))
    fig.update_layout(title="Risk score over time (red = alarm)", xaxis_title="time (s)", yaxis=dict(title="0 - 100", range=[0, 105]), height=330, margin=dict(l=10, r=10, t=40, b=10))
    show_plot(fig, "risk")

# ------------------------------------------------------------------ signed-GPS panel
if (df["auth_mode"] == "signed").any():
    st.subheader("Signed GPS packets")
    p = st.columns(6)
    p[0].metric("Accepted", int(df["pk_ok"].fillna(0).sum()))
    p[1].metric("Bad signature", int(df["pk_bad_sig"].fillna(0).sum()))
    p[2].metric("Stale", int(df["pk_stale"].fillna(0).sum()))
    p[3].metric("Replayed", int(df["pk_replay"].fillna(0).sum()))
    p[4].metric("Malformed", int(df["pk_malformed"].fillna(0).sum()))
    p[5].metric("Seconds with a remote fix", int((df["fix_source"] == "remote").sum()))

# ------------------------------------------------------------------ attack history
st.subheader("Attack history")
a = st.columns(4)
a[0].metric("Episodes", len(episodes))
a[1].metric("Seconds on INS only", int((df["nav_source"] == "INS ONLY").sum()))
a[2].metric("Peak risk score", f"{risk.max():.0f}")
a[3].metric("Worst navigation error (m)", f"{df['nav_error_m'].max():.1f}")
if len(episodes):
    show_table(episodes.iloc[::-1])
else:
    st.success("No attack so far.")

# ------------------------------------------------------------------ downloads
st.subheader("Download")
d = st.columns(3)
try:
    with open(LOG_FILE, "rb") as f:
        raw = f.read()
except OSError:
    raw = df.to_csv(index=False).encode("utf-8")
d[0].download_button("Full log (CSV)", raw, file_name="gps_live_log.csv", mime="text/csv", key="dl_log")
d[1].download_button("Attack history (CSV)", episodes.to_csv(index=False).encode("utf-8"), file_name="attack_history.csv", mime="text/csv", key="dl_hist")
d[2].download_button("Session summary (Markdown)", summary_text(df, episodes, LOG_FILE).encode("utf-8"), file_name="session_summary.md", mime="text/markdown", key="dl_sum")
st.caption(f"Last update {time.strftime('%H:%M:%S')}  |  {len(df)} seconds logged  |  auto-refresh {'on' if refresh and not NO_REFRESH else 'off'}")

if refresh and not NO_REFRESH:
    time.sleep(interval)
    st.rerun()