# GPS_Live_Demo/laptop_a/dash_logic.py
# All the numbers behind the dashboard (no Streamlit here, so it can be tested).
import io, math, wave
import numpy as np
import pandas as pd

ATTACK_STATUS = ("SPOOFING", "JAMMING")
NUMERIC = ["t", "true_lat", "true_lon", "gps_lat", "gps_lon", "gps_speed_calc", "gps_speed_reported", "ins_speed", "speed_gap",
           "pos_gap_m", "nav_lat", "nav_lon", "gps_error_m", "nav_error_m", "blocked", "kf_nis", "kf_lat", "kf_lon", "ml_p", "ml_vetoed",
           "pk_ok", "pk_bad_sig", "pk_stale", "pk_replay", "pk_malformed", "pk_unverified"]
TEXT = {"clock": "", "nav_source": "", "status": "NORMAL", "attacker_mode": "normal", "layers": "", "auth_mode": "", "fix_source": ""}
REJECT_COLS = ["pk_bad_sig", "pk_stale", "pk_replay", "pk_malformed"]


def load_log(path):
    """Reads live_log.csv (written by detector.py or detector_signed.py).  Missing columns are filled, so the page works with both."""
    try:
        df = pd.read_csv(path)
    except Exception:                       # file not there yet, or caught while being written
        return pd.DataFrame()
    if df.empty or "status" not in df.columns:
        return pd.DataFrame()
    for c in NUMERIC:
        df[c] = pd.to_numeric(df[c], errors="coerce") if c in df.columns else np.nan
    for c, default in TEXT.items():
        df[c] = df[c].fillna(default).astype(str) if c in df.columns else default
    df["layers"] = df["layers"].replace("nan", "")
    df["rejected"] = df[REJECT_COLS].fillna(0).sum(axis=1)
    df["attack"] = df["status"].isin(ATTACK_STATUS)
    return df.reset_index(drop=True)


# ---------------------------------------------------------------- risk score
def risk_series(df):
    """Risk 0-100 per second = the strongest of several signals (shown in the dashboard so it is not a black box)."""
    status = df["status"].map({"NORMAL": 0.0, "RECOVERING": 35.0, "SPOOFING": 100.0, "JAMMING": 90.0}).fillna(0.0)
    ml = 100.0 * df["ml_p"].fillna(0.0).clip(0, 1)
    nis = df["kf_nis"].fillna(1.0).clip(lower=1.0)
    kal = ((np.log(nis) - math.log(10)) / (math.log(100) - math.log(10))).clip(0, 1) * 100.0
    gap = ((df["pos_gap_m"].fillna(0.0) - 10.0) / 20.0).clip(0, 1) * 100.0
    auth = np.where(df["rejected"] > 0, 100.0, 0.0)
    return pd.concat([status, ml, 0.8 * kal, 0.8 * gap, pd.Series(auth, index=df.index)], axis=1).max(axis=1).clip(0, 100)


def risk_level(score):
    return ("LOW", "#2E8B57") if score < 25 else ("ELEVATED", "#E9C46A") if score < 60 else ("HIGH", "#D97706") if score < 85 else ("CRITICAL", "#D62828")


# ---------------------------------------------------------------- layer lights
def layer_states(df, lookback=3):
    """Traffic lights for each defence layer.  state: ok | alert | warn | off."""
    recent = df.tail(lookback)
    last = df.iloc[-1]
    has = lambda name: recent["layers"].str.contains(name, regex=False).any()
    out = []
    # signature
    if (df["auth_mode"] == "signed").any():
        rej = int(recent["rejected"].sum())
        total = int(df["rejected"].sum())
        out.append(dict(name="Signature (HMAC)", state="alert" if rej else "ok",
                        detail=f"{rej} forged/stale/replayed packet(s) rejected just now" if rej else f"all packets valid  (rejected so far: {total})"))
    elif (df["auth_mode"] == "legacy").any():
        out.append(dict(name="Signature (HMAC)", state="off", detail="legacy GPS: every packet is trusted"))
    else:
        out.append(dict(name="Signature (HMAC)", state="off", detail="not used by this detector"))
    out.append(dict(name="Rules (20 m/s, 30 m)", state="alert" if has("rules") else "ok",
                    detail="speed / position gap rule triggered" if has("rules") else "GPS and INS agree"))
    nis = last["kf_nis"]
    out.append(dict(name="Kalman + chi-square", state="alert" if has("kalman") else "ok",
                    detail="innovation test failed" if has("kalman") else (f"NIS {nis:.1f}" if nis == nis else "waiting for data")))
    if df["ml_p"].notna().any():
        p = last["ml_p"]
        veto = bool((recent["ml_vetoed"].fillna(0) > 0).any())
        if has("ml"):
            st_, d = "alert", f"ML raised the alarm  (p = {p:.2f})"
        elif veto:
            st_, d = "warn", "ML dismissed a Kalman alarm (looks like normal GPS error)"
        elif p == p and p >= 0.5:
            st_, d = "warn", f"suspicious  (p = {p:.2f})"
        else:
            st_, d = "ok", f"p(spoofing) = {p:.2f}" if p == p else "no fix to score"
        out.append(dict(name="ML arbiter", state=st_, detail=d))
    else:
        out.append(dict(name="ML arbiter", state="off", detail="no trained model in use"))
    jam = last["status"] == "JAMMING"
    out.append(dict(name="Jamming / no fix", state="alert" if jam else "ok", detail="no GPS fix - navigating on INS" if jam else "GPS fix available"))
    return out


# ---------------------------------------------------------------- attack history
def attack_episodes(df, gap_s=4):
    """Groups consecutive alarm seconds into episodes (an episode ends after gap_s quiet seconds)."""
    flag = (df["attack"] | (df["rejected"] > 0)).to_numpy()
    episodes, cur, quiet = [], None, 0
    for i, f in enumerate(flag):
        if f:
            if cur is None:
                cur = [i, i]
            else:
                cur[1] = i
            quiet = 0
        elif cur is not None:
            quiet += 1
            if quiet >= gap_s:
                episodes.append(tuple(cur)); cur, quiet = None, 0
    ongoing = cur is not None
    if cur is not None:
        episodes.append(tuple(cur))
    rows = []
    for n, (a, b) in enumerate(episodes, 1):
        seg = df.iloc[a:b + 1]
        kinds = [k for k in ("SPOOFING", "JAMMING") if (seg["status"] == k).any()]
        kind = " + ".join(kinds) if kinds else "FORGED PACKETS (rejected)"
        by = set()
        for s in seg["layers"]:
            by |= {x for x in s.split("+") if x}
        if (seg["rejected"] > 0).any():
            by.add("signature")
        labels = list(dict.fromkeys(seg.loc[seg["attacker_mode"] != "normal", "attacker_mode"]))     # in order of appearance
        rows.append({"#": n, "start": seg["clock"].iloc[0], "end": seg["clock"].iloc[-1], "seconds": len(seg), "type": kind,
                     "caught by": " + ".join(sorted(by)) if by else "-", "attacker mode": ", ".join(labels) if labels else "-",
                     "max GPS error (m)": round(float(seg["gps_error_m"].max()), 1) if seg["gps_error_m"].notna().any() else None,
                     "max navigation error (m)": round(float(seg["nav_error_m"].max()), 1),
                     "packets rejected": int(seg["rejected"].sum()), "ongoing": bool(ongoing and n == len(episodes))})
    return pd.DataFrame(rows, columns=["#", "start", "end", "seconds", "type", "caught by", "attacker mode", "max GPS error (m)",
                                       "max navigation error (m)", "packets rejected", "ongoing"])


def summary_text(df, episodes, source=""):
    risk = risk_series(df)
    lines = ["# GPS defence - session summary", "", f"- log: {source}" if source else "", f"- duration: {len(df)} s  ({df['clock'].iloc[0]} - {df['clock'].iloc[-1]})",
             f"- attack episodes: {len(episodes)}   (peak risk score {risk.max():.0f}/100)",
             f"- seconds on INS only: {int((df['nav_source'] == 'INS ONLY').sum())}",
             f"- forged / stale / replayed packets rejected: {int(df['rejected'].sum())}",
             f"- worst GPS error seen by the detector: {df['gps_error_m'].max():.0f} m;  worst navigation error: {df['nav_error_m'].max():.1f} m", ""]
    if len(episodes):
        lines += ["## Episodes", "", episodes.to_csv(index=False)]
    return "\n".join(l for l in lines if l is not None)


# ---------------------------------------------------------------- map helpers
def map_view(lats, lons):
    """Centre and zoom that fit all points (Web-Mercator maths for a ~900 px wide map)."""
    la, lo = np.asarray(lats, float), np.asarray(lons, float)
    la, lo = la[~np.isnan(la)], lo[~np.isnan(lo)]
    if len(la) == 0:
        return 17.385, 78.4867, 14
    clat, clon = float((la.max() + la.min()) / 2), float((lo.max() + lo.min()) / 2)
    span = max(float(lo.max() - lo.min()), float(la.max() - la.min()) / max(math.cos(math.radians(clat)), 0.2), 1e-4)
    return clat, clon, float(min(18, max(2, math.log2(900.0 / span) - 0.4)))


def beep_wav(freq=1500, ms=250, rate=22050):
    t = np.arange(int(rate * ms / 1000)) / rate
    data = (np.sin(2 * np.pi * freq * t) * 0.6 * 32767).astype("<i2").tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(data)
    return buf.getvalue()