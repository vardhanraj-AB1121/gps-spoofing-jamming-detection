# GPS_Live_Demo/replay/inspect_datasets.py
# What do the real datasets contain, and how noisy is the real GPS?   Run from the project folder:
#     python replay/inspect_datasets.py
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from replay.build_cache import load_cached
from replay.paths import ROOT
from replay.tracks import to_enu


def residuals(tr):
    """Real GPS error relative to the smoothed reference path (metres, east/north)."""
    lat0, lon0 = tr.lat_ref[0], tr.lon_ref[0]
    er, nr = to_enu(tr.lat_ref, tr.lon_ref, lat0, lon0)
    eg, ng = to_enu(tr.lat_raw, tr.lon_raw, lat0, lon0)
    return eg - er, ng - nr


def raw_speed_gap(tr):
    lat0, lon0 = tr.lat_raw[0], tr.lon_raw[0]
    e, n = to_enu(tr.lat_raw, tr.lon_raw, lat0, lon0)
    return np.abs(np.hypot(np.diff(e), np.diff(n)) - tr.speed[1:])


def circ_diff(a, b):
    return (a - b + 180) % 360 - 180


def main():
    geo = load_cached("geolife_tracks.pkl") or []
    ph = load_cached("phone_tracks.pkl") or []
    if not geo and not ph:
        sys.exit("No cache found - run:  python replay/build_cache.py")
    L = ["# Dataset report", ""]

    L += ["## GeoLife (real motion)", f"- usable 1 Hz tracks: **{len(geo)}**, total **{sum(len(t) for t in geo) / 3600:.1f} h**, users: {len({t.meta['user'] for t in geo})}"]
    if geo:
        cls = pd.Series([t.speed_class for t in geo]).value_counts()
        L.append("- speed classes (by median speed): " + ", ".join(f"{k}: {v}" for k, v in cls.items()))
        modes = pd.Series([t.meta.get('mode', '') for t in geo]); modes = modes[modes != ""].value_counts()
        if len(modes):
            L.append("- transport labels available (user 010 only): " + ", ".join(f"{k}: {v}" for k, v in modes.items()))
        sp = np.concatenate([t.speed for t in geo])
        L.append(f"- speed: median {np.median(sp):.1f} m/s, p95 {np.percentile(sp, 95):.1f} m/s, max {sp.max():.1f} m/s; stopped (<0.5 m/s) {100 * np.mean(sp < 0.5):.0f}% of the time")
    L.append("")

    L += ["## Smartphone Decimeter (real GPS noise + real sensors)",
          f"- 1 Hz tracks: **{len(ph)}**, total **{sum(len(t) for t in ph) / 3600:.1f} h**; collections: {len({t.meta['collection'] for t in ph})}; phones: {sorted({t.meta['phone'] for t in ph})}",
          f"- tracks with real IMU / C/N0 / AGC / satellite counts: **{sum(1 for t in ph if t.meta.get('has_imu'))}**"]
    rows = []
    if ph:
        rs = [residuals(t) for t in ph]
        e = np.concatenate([r[0] for r in rs]); n = np.concatenate([r[1] for r in rs])
        err = np.hypot(e, n)
        L.append(f"- real GPS error vs smoothed reference (what the detector must live with): std per axis **{np.std(e):.2f} / {np.std(n):.2f} m**, "
                 f"median {np.median(err):.2f} m, p95 {np.percentile(err, 95):.1f} m, p99 {np.percentile(err, 99):.1f} m, max {err.max():.0f} m")
        sg = np.concatenate([raw_speed_gap(t) for t in ph])
        L.append(f"- seconds where position-differenced speed differs from the reference speed by more than 5 / 10 / 20 m/s: "
                 f"{100 * np.mean(sg > 5):.2f}% / {100 * np.mean(sg > 10):.2f}% / {100 * np.mean(sg > 20):.3f}%")
        L.append("- real GPS glitches (error above 10 / 20 / 50 / 100 m): " +
                 " / ".join(f"{100 * np.mean(err > th):.2f}%" for th in (10, 20, 50, 100)) +
                 f" of seconds; tracks with at least one error above 20 m: {sum(1 for r in rs if (np.hypot(*r) > 20).any())} of {len(rs)}")
        ac = np.mean([np.corrcoef(r[0][:-1], r[0][1:])[0, 1] for r in rs if len(r[0]) > 20])
        L.append(f"- lag-1 autocorrelation of the GPS error: {ac:.2f} (simulation assumed 0 - real errors drift slowly)")
        imu = [t for t in ph if t.meta.get("has_imu") and t.extras]
        if imu:
            offs, cn0, agc, nsat, gz = [], [], [], [], []
            for t in imu:
                mv = (t.speed > 3) & ~np.isnan(t.extras["yaw_deg"])
                if mv.sum() > 30:
                    d = circ_diff(t.extras["yaw_deg"][mv], t.heading[mv])
                    off = np.degrees(np.arctan2(np.mean(np.sin(np.radians(d))), np.mean(np.cos(np.radians(d)))))
                    offs.append(np.std(circ_diff(d, off)))
                cn0.append(np.nanmean(t.extras["cn0_mean"])); agc.append(np.nanmean(t.extras["agc_db_mean"]))
                if "n_sats" in t.extras: nsat.append(np.nanmean(t.extras["n_sats"]))
                gz.append(np.nanstd(t.extras["gyro_z_mean"]))
            L += [f"- real sensors ({len(imu)} phone logs): mean C/N0 {np.mean(cn0):.1f} dB-Hz, mean AGC {np.mean(agc):.1f} dB, "
                  f"mean satellites in view {np.mean(nsat) if nsat else float('nan'):.1f}",
                  (f"- phone yaw vs track heading: after removing the constant mounting offset the spread is **{np.mean(offs):.0f} deg** "
                   "(too noisy to use directly as INS heading - the replay builds INS from the reference path plus noise)") if offs else
                  "- phone yaw: not available in these logs (OrientationDeg records exist only in the 2021 logs)"]
        for t in ph:
            rows.append(dict(collection=t.meta["collection"], phone=t.meta["phone"], hours=len(t) / 3600, median_speed=float(np.median(t.speed)),
                             imu=t.meta.get("has_imu")))
    L += ["", "## What each file type is used for",
          "| Data | Used for |", "|---|---|",
          "| GeoLife `.plt` (1,824 files) | real vehicle/pedestrian motion: stops, turns, speed changes |",
          "| GeoLife `labels.txt` | transport mode (only user 010 has it in this subset) |",
          "| `baseline_locations_test/train.csv` | **real GPS positions with real noise** (~45+ trips, 1 Hz) |",
          "| `*_GnssLog.txt` | real IMU (gyro, accel, orientation), C/N0 and AGC per second (for the ML step) |",
          "| `*_derived.csv` | satellite count per second |",
          "| `*.20o / .21o` RINEX | not used: same signals as the GnssLog, and we do not recompute positions |",
          "| `sample_submission.csv`, `metadata/*` | not used (competition files) |"]
    out = os.path.join(ROOT, "results", "datasets"); os.makedirs(out, exist_ok=True)
    open(os.path.join(out, "dataset_report.md"), "w", encoding="utf-8").write("\n".join(L))
    if rows:
        pd.DataFrame(rows).groupby(["collection", "phone"]).agg(tracks=("hours", "size"), hours=("hours", "sum"), median_speed=("median_speed", "median"),
                                                                  imu=("imu", "max")).round(2).to_csv(os.path.join(out, "phone_tracks.csv"))

    fig, ax = plt.subplots(1, 2 if ph else 1, figsize=(11, 4), squeeze=False); ax = ax[0]
    if geo:
        ax[0].hist(np.clip(np.concatenate([t.speed for t in geo]), 0, 40), bins=80, color="#1B7F8C"); ax[0].set_yscale("log")
        ax[0].set_xlabel("speed (m/s)"); ax[0].set_title("GeoLife: real speeds (log count)")
    if ph:
        ax[1].hist(np.clip(err, 0, 30), bins=80, color="#780373"); ax[1].set_yscale("log")
        ax[1].set_xlabel("GPS error vs reference (m)"); ax[1].set_title("Smartphone baseline: real GPS error (log count)")
    fig.tight_layout(); fig.savefig(os.path.join(out, "dataset_overview.png"), dpi=150); plt.close(fig)
    print("\n".join(L)); print("\nwritten to", out)


if __name__ == "__main__":
    main()