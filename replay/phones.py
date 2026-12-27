# GPS_Live_Demo/replay/phones.py
# Google Smartphone Decimeter: real phone GNSS data.
#   baseline_locations_*.csv  -> real GPS positions (WLS solution, REAL noise) for ~45+ trips
#   <phone>_GnssLog.txt       -> real IMU (gyro, accel, orientation) + per-signal C/N0 and AGC   (5 test collections)
#   <phone>_derived.csv       -> per-signal satellite data (used here only for the satellite count)
import os
import numpy as np
import pandas as pd
from replay.tracks import build_track, split_on_gaps

GPS_TO_UNIX_MS = 315964800000 - 18000        # GPS epoch -> Unix epoch, minus 18 leap seconds (valid 2017-2021 data)


def gps_ms_to_unix_s(ms):
    return (np.asarray(ms, float) + GPS_TO_UNIX_MS) / 1000.0


def load_baselines(ds_dir):
    base = os.path.join(ds_dir, "smartphone_decimeter")
    frames = []
    for split in ("test", "train"):
        p = os.path.join(base, f"baseline_locations_{split}.csv")
        if os.path.exists(p):
            d = pd.read_csv(p, usecols=["collectionName", "phoneName", "millisSinceGpsEpoch", "latDeg", "lngDeg"])
            d["split"] = split
            frames.append(d)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def log_path(ds_dir, split, collection, phone):
    return os.path.join(ds_dir, "smartphone_decimeter", split, collection, phone, f"{phone}_GnssLog.txt")


def parse_gnsslog(path):
    """Fast single pass over the (large) text log.  Returns dict of numpy arrays (time in unix ms)."""
    o_t, o_yaw, g_t, g_z, a_t, a_n = [], [], [], [], [], []
    r_t, r_cn0, r_agc = [], [], []
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            c = line[:1]
            try:                                            # a truncated / corrupt line must never stop the build
                if c == "O":
                    if line.startswith("OrientationDeg,"):
                        p = line.split(",", 5)
                        t_, y_ = float(p[1]), float(p[3])
                        o_t.append(t_); o_yaw.append(y_)
                elif c == "U":
                    if line.startswith("UncalGyro,"):
                        p = line.split(",", 6)
                        t_, z_ = float(p[1]), float(p[5])
                        g_t.append(t_); g_z.append(z_)
                    elif line.startswith("UncalAccel,"):
                        p = line.split(",", 6)
                        x, y, z = float(p[3]), float(p[4]), float(p[5])
                        t_ = float(p[1])
                        a_t.append(t_); a_n.append((x * x + y * y + z * z) ** 0.5)
                elif c == "R":
                    if line.startswith("Raw,"):
                        p = line.split(",")
                        cn0 = float(p[16]); agc = float(p[29]) if p[29] != "" else np.nan
                        t_ = float(p[1])
                        r_t.append(t_); r_cn0.append(cn0); r_agc.append(agc)
            except (ValueError, IndexError):
                continue
    A = np.asarray
    return dict(orient_t=A(o_t), yaw=A(o_yaw), gyro_t=A(g_t), gyro_z=A(g_z), acc_t=A(a_t), acc_n=A(a_n),
                raw_t=A(r_t), cn0=A(r_cn0), agc=A(r_agc))


def _bin(grid_s, t_ms, vals):
    """Assign samples to the nearest grid second.  Returns (index array, valid mask)."""
    idx = np.floor(np.asarray(t_ms) / 1000.0 - (grid_s[0] - 0.5)).astype(int)
    ok = (idx >= 0) & (idx < len(grid_s))
    return idx[ok], np.asarray(vals)[ok]


def _mean_std(n, idx, v):
    cnt = np.bincount(idx, minlength=n).astype(float)
    s1 = np.bincount(idx, weights=v, minlength=n)
    s2 = np.bincount(idx, weights=v * v, minlength=n)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = s1 / cnt
        std = np.sqrt(np.maximum(s2 / cnt - mean ** 2, 0))
    mean[cnt == 0] = np.nan; std[cnt == 0] = np.nan
    return mean, std, cnt


def imu_features(grid_s, log):
    """Per-second real sensor features aligned to the track's 1 Hz grid."""
    n = len(grid_s)
    out = {}
    i, v = _bin(grid_s, log["orient_t"], np.radians(log["yaw"]))
    sin = np.bincount(i, weights=np.sin(v), minlength=n); cos = np.bincount(i, weights=np.cos(v), minlength=n)
    yaw = np.degrees(np.arctan2(sin, cos)) % 360
    yaw[(sin == 0) & (cos == 0)] = np.nan
    out["yaw_deg"] = yaw
    i, v = _bin(grid_s, log["gyro_t"], log["gyro_z"])
    out["gyro_z_mean"], out["gyro_z_std"], _ = _mean_std(n, i, v)
    i, v = _bin(grid_s, log["acc_t"], log["acc_n"])
    out["accel_mean"], out["accel_std"], _ = _mean_std(n, i, v)
    i, v = _bin(grid_s, log["raw_t"], log["cn0"])
    out["cn0_mean"], _, out["n_signals"] = _mean_std(n, i, v)
    ok = ~np.isnan(log["agc"])
    i, v = _bin(grid_s, log["raw_t"][ok], log["agc"][ok])
    out["agc_db_mean"], _, _ = _mean_std(n, i, v)
    return out


def satellite_counts(grid_s, derived_csv):
    """Number of distinct satellites per second from <phone>_derived.csv."""
    d = pd.read_csv(derived_csv, usecols=["millisSinceGpsEpoch", "constellationType", "svid"])
    t_ms = d["millisSinceGpsEpoch"].to_numpy(float) + GPS_TO_UNIX_MS
    key = (d["constellationType"].astype(int) * 1000 + d["svid"].astype(int)).to_numpy()
    idx = np.floor(t_ms / 1000.0 - (grid_s[0] - 0.5)).astype(int)
    ok = (idx >= 0) & (idx < len(grid_s))
    df = pd.DataFrame({"i": idx[ok], "k": key[ok]}).drop_duplicates()
    cnt = np.bincount(df["i"].to_numpy(), minlength=len(grid_s)).astype(float)
    cnt[cnt == 0] = np.nan
    return cnt


def load_phone_tracks(ds_dir, with_imu=True, max_phones=None, splits=("test", "train"), min_len=180, log=print):
    base = load_baselines(ds_dir)
    if base.empty:
        return []
    tracks, n_imu = [], 0
    for (split, coll, phone), g in base.groupby(["split", "collectionName", "phoneName"], sort=True):
        if split not in splits:
            continue
        g = g.sort_values("millisSinceGpsEpoch").drop_duplicates("millisSinceGpsEpoch")
        t = gps_ms_to_unix_s(g["millisSinceGpsEpoch"])
        lat, lon = g["latDeg"].to_numpy(), g["lngDeg"].to_numpy()
        lp = log_path(ds_dir, split, coll, phone)
        has_log = os.path.exists(lp)
        parsed = None
        for si, idx in enumerate(split_on_gaps(t, 5.0)):
            if len(idx) < 30 or (t[idx[-1]] - t[idx[0]]) < min_len:
                continue
            tr = build_track("phone", f"{coll}/{phone}#{si}", t[idx], lat[idx], lon[idx], "real", clean_raw=False,
                             meta=dict(collection=coll, phone=phone, split=split, has_imu=bool(has_log and with_imu)))
            if tr is None or len(tr) < min_len:
                continue
            if with_imu and has_log and (max_phones is None or n_imu < max_phones):
                try:
                    if parsed is None:
                        log(f"  parsing {coll}/{phone} GnssLog ({os.path.getsize(lp) / 1e6:.0f} MB) ...")
                        parsed = parse_gnsslog(lp)
                        n_imu += 1
                    tr.extras = imu_features(tr.t, parsed)
                    dp = lp.replace("_GnssLog.txt", "_derived.csv")
                    if os.path.exists(dp):
                        tr.extras["n_sats"] = satellite_counts(tr.t, dp)
                    tr.meta["has_imu"] = True
                except Exception as e:                      # keep the position track, skip only this phone's sensor data
                    log(f"  !! could not use sensors of {coll}/{phone}: {type(e).__name__}: {e}")
                    tr.extras = {}
                    tr.meta["has_imu"] = False
            else:
                tr.meta["has_imu"] = False
            tracks.append(tr)
    log(f"  phones: {len(tracks)} tracks ({n_imu} phone logs parsed)")
    return tracks