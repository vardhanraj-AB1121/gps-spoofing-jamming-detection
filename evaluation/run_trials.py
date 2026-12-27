# GPS_Live_Demo/evaluation/run_trials.py
# Run from the project folder:
#     python evaluation/run_trials.py                      (100 trials per type, ~1 minute)
#     python evaluation/run_trials.py --trials 30          (quick check)
#     python evaluation/run_trials.py --seed 7 --duration 200
import os, sys, time, argparse
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import pandas as pd
from evaluation.scenarios import generate_scenarios
from evaluation.runner import MODES, run_trial, summarise, confusion_counts
from evaluation import metrics, report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--trials", type=int, default=100, help="trials per scenario type")
    ap.add_argument("--duration", type=int, default=150, help="seconds per trial")
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--modes", default=",".join(MODES), help="comma list, e.g. rules,rules+kalman")
    ap.add_argument("--out", default=os.path.join(ROOT, "results", "latest"))
    args = ap.parse_args()

    modes = [m.strip() for m in args.modes.split(",")]
    os.makedirs(args.out, exist_ok=True)
    scenarios = generate_scenarios(args.trials, args.duration, args.seed)
    print(f"{len(scenarios)} scenarios x {len(modes)} detectors  ({args.duration} s each)")

    rows, conf = [], {m: {} for m in modes}
    t0 = time.time()
    for mode in modes:
        for i, sc in enumerate(scenarios, 1):
            steps = run_trial(sc, MODES[mode])
            r = summarise(sc, steps); r["mode"] = mode; rows.append(r)
            for key, n in confusion_counts(steps).items():
                conf[mode][key] = conf[mode].get(key, 0) + n
            if i % 100 == 0:
                print(f"  {mode:14s} {i}/{len(scenarios)}  ({time.time() - t0:.0f}s)")
    trials = pd.DataFrame(rows)
    trials.to_csv(os.path.join(args.out, "trials.csv"), index=False)

    attack_sum = metrics.attack_summary(trials)
    fa_sum = metrics.false_alarm_summary(trials)
    drift_tab = metrics.drift_by_rate(trials)
    confusions = {m: metrics.confusion_matrix(conf[m]) for m in modes}
    rp = {m: metrics.recall_precision(confusions[m]) for m in modes}
    attack_sum.to_csv(os.path.join(args.out, "summary_attacks.csv"), index=False)
    fa_sum.to_csv(os.path.join(args.out, "summary_false_alarms.csv"), index=False)
    drift_tab.to_csv(os.path.join(args.out, "summary_drift.csv"), index=False)
    for m in modes:
        confusions[m].to_csv(os.path.join(args.out, f"confusion_{m.replace('+', '_')}.csv"))
    report.make_charts(args.out, trials, attack_sum, drift_tab, confusions, modes)
    report.write_report(os.path.join(args.out, "report.md"), args, attack_sum, fa_sum, drift_tab, confusions, rp)

    pd.set_option("display.width", 200, "display.max_columns", 30)
    show = attack_sum[["mode", "attack", "trials", "detection_rate_pct", "delay_mean_s", "delay_p95_s",
                       "gps_only_err_mean_m", "our_nav_err_mean_m", "recovery_mean_s"]].round(1)
    print("\n=== ATTACK DETECTION ===\n" + show.to_string(index=False))
    print("\n=== FALSE ALARMS ===\n" + fa_sum.round(2).to_string(index=False))
    print("\n=== SLOW DRIFT BY RATE ===\n" + drift_tab.round(1).to_string(index=False))
    print(f"\nResults written to: {args.out}")


if __name__ == "__main__":
    main()