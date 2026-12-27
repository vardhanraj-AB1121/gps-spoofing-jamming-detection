# GPS_Live_Demo/replay/geolife.py
# GeoLife: real GPS-logger trajectories (walk / bike / bus / car ...).  Used for REAL MOTION (stops, turns, speed changes).
import os, glob
import numpy as np
import pandas as pd
from replay.tracks import build_track, split_on_gaps


def read_plt(path):
    """GeoLife .plt -> (t unix seconds, lat, lon).  First 6 lines are a header."""
    df = pd.read_csv(path, skiprows=6, header=None, usecols=[0, 1, 5, 6], names=["lat", "lon", "d", "tm"])
    if df.empty:
        return np.array([]), np.array([]), np.array([])
    ts = pd.to_datetime(df["d"].astype(str) + " " + df["tm"].astype(str), errors="coerce", utc=True)
    ok = ts.notna().to_numpy()
    t = (ts[ok] - pd.Timestamp("1970-01-01", tz="UTC")).dt.total_seconds().to_numpy()
    return t, df["lat"].to_numpy()[ok], df["lon"].to_numpy()[ok]


def read_labels(user_dir):
    p = os.path.join(user_dir, "labels.txt")
    if not os.path.exists(p):
        return None
    df = pd.read_csv(p, sep="\t")
    df.columns = ["start", "end", "mode"]
    epoch = pd.Timestamp("1970-01-01", tz="UTC")
    df["start"] = (pd.to_datetime(df["start"], utc=True) - epoch).dt.total_seconds()
    df["end"] = (pd.to_datetime(df["end"], utc=True) - epoch).dt.total_seconds()
    return df


def label_for(labels, t0, t1):
    if labels is None:
        return ""
    m = labels[(labels.start <= t0 + 60) & (labels.end >= t1 - 60)]
    return m["mode"].iloc[0] if len(m) else ""


def load_geolife_tracks(ds_dir, min_len=180, max_gap=10.0, max_median_dt=3.0, users=None, max_files=None, log=print):
    root = os.path.join(ds_dir, "geolife", "Data")
    tracks, n_files, skipped = [], 0, 0
    for udir in sorted(glob.glob(os.path.join(root, "*"))):
        user = os.path.basename(udir)
        if users and user not in users:
            continue
        labels = read_labels(udir)
        for p in sorted(glob.glob(os.path.join(udir, "Trajectory", "*.plt"))):
            if max_files and n_files >= max_files:
                return tracks
            n_files += 1
            try:
                t, lat, lon = read_plt(p)
            except Exception:
                skipped += 1
                continue
            if len(t) < 30:
                skipped += 1
                continue
            order = np.argsort(t)
            t, lat, lon = t[order], lat[order], lon[order]
            for si, idx in enumerate(split_on_gaps(t, max_gap)):
                if len(idx) < 30 or (t[idx[-1]] - t[idx[0]]) < min_len or np.median(np.diff(t[idx])) > max_median_dt:
                    continue
                tid = f"{user}/{os.path.splitext(os.path.basename(p))[0]}#{si}"
                tr = build_track("geolife", tid, t[idx], lat[idx], lon[idx], "synthetic",
                                 meta=dict(user=user, mode=label_for(labels, t[idx[0]], t[idx[-1]])))
                if tr is not None and len(tr) >= min_len:
                    tracks.append(tr)
        log(f"  geolife user {user}: {len(tracks)} usable tracks so far ({n_files} files read)")
    return tracks