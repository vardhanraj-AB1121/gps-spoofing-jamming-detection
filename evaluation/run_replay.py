# GPS_Live_Demo/evaluation/run_replay.py
# Test the detectors on REAL data.  Run from the project folder (after:  python replay/build_cache.py):
#     python evaluation/run_replay.py                         (100 trials per attack type and data source)
#     python evaluation/run_replay.py --trials 30             (quick check)
#     python evaluation/run_replay.py --windows all           (include windows with real GPS glitches)
import os, sys, time, argparse
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import pandas as pd
from evaluation.runner import MODES, summarise, confusion_counts
from evaluation.replay_scenarios import generate_replay_scenarios, GLITCH_M
from evaluation.replay_runner import run_replay_trial, fault_split
from evaluation import metrics, report
from replay.build_cache import load_cached

SOURCES = {"geolife": ("geolife_tracks.pkl", "GeoLife: real motion, simulated GPS noise"),
           "phone": ("phone_tracks.pkl", "Smartphone Decimeter: real motion AND real GPS noise")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--trials", type=int, default=100, help="trials per scenario type, per data source")
    ap.add_argument("--duration", type=int, default=150)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--modes", default=",".join(MODES))
    ap.add_argument("--sources", default="geolife,phone")
    ap.add_argument("--windows", choices=["clean", "all"], default="clean",
                    help="clean: skip windows containing real GPS faults (>20 m); all: keep them")
    ap.add_argument("--holdout", choices=["auto", "yes", "no"], default="auto",
                    help="yes: only tracks the ML model never saw in training (auto = yes when the ML mode is included)")
    ap.add_argument("--out", default=os.path.join(ROOT, "results", "replay"))
    args = ap.parse_args()
    modes = [m.strip() for m in args.modes.split(",")]
    use_holdout = args.holdout == "yes" or (args.holdout == "auto" and "rules+kalman+ml" in modes)
    split = {}
    if use_holdout:
        sp = os.path.join(ROOT, "models", "split.json")
        if os.path.exists(sp):
            import json
            split = json.load(open(sp, encoding="utf-8"))
            print(f"holdout: evaluating only on tracks the ML model never saw ({len(split.get('test_users', []))} GeoLife users, {len(split.get('test_collections', []))} phone collections)")
        else:
            print("!! models/split.json not found - evaluating on all tracks")
    overall = []
    t0 = time.time()
    for src in [s.strip() for s in args.sources.split(",")]:
        fname, title = SOURCES[src]
        tracks = load_cached(fname)
        if not tracks:
            print(f"!! no cache for {src}: run  python replay/build_cache.py  first"); continue
        if split:
            if src == "geolife":
                tracks = [t for t in tracks if t.meta.get("user") in split.get("test_users", [])]
            else:
                tracks = [t for t in tracks if t.meta.get("collection") in split.get("test_collections", [])]
            if not tracks:
                print(f"!! no held-out tracks for {src}"); continue
        out = os.path.join(args.out, src); os.makedirs(out, exist_ok=True)
        scen = generate_replay_scenarios(tracks, args.trials, args.duration, args.seed, windows=args.windows)
        tmap = {t.track_id: t for t in tracks}
        print(f"\n[{src}] {title}\n  {len(tracks)} tracks, {len(scen)} scenarios x {len(modes)} detectors")
        rows, conf = [], {m: {} for m in modes}
        for mode in modes:
            for i, sc in enumerate(scen, 1):
                steps = run_replay_trial(sc, tmap[sc.track_id], MODES[mode])
                r = summarise(sc, steps); r.update(fault_split(sc, steps)); r["mode"] = mode; rows.append(r)
                for key, n in confusion_counts(steps).items():
                    conf[mode][key] = conf[mode].get(key, 0) + n
            print(f"  {mode:24s} done ({time.time() - t0:.0f}s)")
        trials = pd.DataFrame(rows)
        trials.to_csv(os.path.join(out, "trials.csv"), index=False)
        attack_sum = metrics.attack_summary(trials)
        fa_sum = metrics.false_alarm_summary(trials)
        grp = trials.groupby("mode", sort=False).agg(free=("clean_steps", "sum"), glitch=("glitch_seconds", "sum"),
                                                     good=("alarms_with_good_gps", "sum"), fault=("alarms_on_gps_fault", "sum"))
        fa_sum["alarm_seconds_with_good_gps"] = grp["good"].reindex(fa_sum["mode"]).to_numpy()
        fa_sum["alarm_seconds_on_real_gps_fault"] = grp["fault"].reindex(fa_sum["mode"]).to_numpy()
        fa_sum["real_gps_fault_seconds"] = grp["glitch"].reindex(fa_sum["mode"]).to_numpy()
        fa_sum["false_alarms_per_1000s_good_gps"] = 1000.0 * fa_sum["alarm_seconds_with_good_gps"] / (grp["free"] - grp["glitch"]).reindex(fa_sum["mode"]).to_numpy()
        drift_tab = metrics.drift_by_rate(trials)
        by_group = trials[trials.kind != "normal"].groupby(["mode", "speed_class", "kind"], sort=False).agg(
            trials=("detected", "size"), detection_rate_pct=("detected", lambda s: 100.0 * s.mean()), delay_mean_s=("delay", "mean")).reset_index()
        confusions = {m: metrics.confusion_matrix(conf[m]) for m in modes}
        rp = {m: metrics.recall_precision(confusions[m]) for m in modes}
        for name, df in (("summary_attacks", attack_sum), ("summary_false_alarms", fa_sum), ("summary_drift", drift_tab), ("summary_by_speed_class", by_group)):
            df.to_csv(os.path.join(out, name + ".csv"), index=False)
        report.make_charts(out, trials, attack_sum, drift_tab, confusions, modes)
        report.write_report(os.path.join(out, "report.md"), args, attack_sum, fa_sum, drift_tab, confusions, rp)
        with open(os.path.join(out, "report.md"), "a", encoding="utf-8") as f:
            f.write(f"\n\n## Data source\n{title}. Windows: **{args.windows}** (a recorded GPS fix more than {GLITCH_M:.0f} m from the reference path counts as a real GPS fault).\n\n"
                    "## Results by speed class\n" + report._md(by_group.round(1)) + "\n")
        sa = attack_sum.assign(source=src); overall.append(sa)
        pd.set_option("display.width", 220, "display.max_columns", 40)
        print("\n  ATTACK DETECTION\n" + attack_sum[["mode", "attack", "trials", "detection_rate_pct", "delay_mean_s", "our_nav_err_mean_m", "gps_only_err_mean_m"]].round(1).to_string(index=False))
        print("\n  FALSE ALARMS (attack-free time)\n" + fa_sum[["mode", "clean_seconds", "false_alarm_seconds", "false_alarms_per_1000s", "alarm_seconds_with_good_gps",
              "alarm_seconds_on_real_gps_fault", "real_gps_fault_seconds", "normal_runs_with_alarm_pct"]].round(2).to_string(index=False))
    if overall:
        pd.concat(overall).to_csv(os.path.join(args.out, "summary_all_sources.csv"), index=False)
    print(f"\nResults written to: {args.out}")


if __name__ == "__main__":
    main()