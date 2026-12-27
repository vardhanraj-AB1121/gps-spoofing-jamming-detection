# GPS_Live_Demo/evaluation/metrics.py
# Turns the per-trial rows into the numbers used in the report.
import numpy as np
import pandas as pd

LABELS = ["NORMAL", "SPOOFING", "JAMMING"]
ATTACKS = ["jump", "drift", "speed", "jam"]
DRIFT_BINS = [0.0, 0.6, 1.2, 2.5, 100.0]
DRIFT_LABELS = ["0.3-0.6", "0.6-1.2", "1.2-2.5", "2.5-5"]


def _p95(s):
    s = s.dropna()
    return float(np.percentile(s, 95)) if len(s) else np.nan


def attack_summary(trials):
    rows = []
    for (mode, kind), g in trials[trials.kind != "normal"].groupby(["mode", "kind"], sort=False):
        det = g[g.detected == True]
        rows.append(dict(
            mode=mode, attack=kind, trials=len(g), detected=len(det),
            detection_rate_pct=100.0 * len(det) / len(g),
            delay_mean_s=det.delay.mean(), delay_median_s=det.delay.median(), delay_p95_s=_p95(det.delay),
            gps_only_err_mean_m=g.gps_err_mean.mean(),            # error if the vehicle trusted GPS
            our_nav_err_mean_m=g.nav_err_mean.mean(), our_nav_err_max_m=g.nav_err_max.max(),
            recovery_mean_s=g.recovery_s.mean(), post_attack_flag_s=g.post_attack_flag_steps.mean()))
    df = pd.DataFrame(rows)
    df["attack"] = pd.Categorical(df["attack"], ATTACKS, ordered=True)
    return df.sort_values(["attack", "mode"]).reset_index(drop=True)


def false_alarm_summary(trials):
    rows = []
    for mode, g in trials.groupby("mode", sort=False):
        normal = g[g.kind == "normal"]
        rows.append(dict(
            mode=mode,
            clean_seconds=int(g.clean_steps.sum()),
            false_alarm_seconds=int(g.false_alarm_steps.sum()),
            false_alarms_per_1000s=1000.0 * g.false_alarm_steps.sum() / max(1, g.clean_steps.sum()),
            normal_runs=len(normal),
            normal_runs_with_alarm_pct=100.0 * (normal.false_alarm_steps > 0).mean() if len(normal) else np.nan,
            normal_nav_err_mean_m=normal.nav_err_mean.mean(), normal_nav_err_max_m=normal.nav_err_max.max()))
    return pd.DataFrame(rows)


def drift_by_rate(trials):
    d = trials[trials.kind == "drift"].copy()
    d["rate_bin"] = pd.cut(d.magnitude, DRIFT_BINS, labels=DRIFT_LABELS, right=False)
    rows = []
    for (mode, b), g in d.groupby(["mode", "rate_bin"], sort=False, observed=True):
        det = g[g.detected == True]
        rows.append(dict(mode=mode, drift_rate_m_per_s=b, trials=len(g),
                         detection_rate_pct=100.0 * len(det) / len(g), delay_mean_s=det.delay.mean()))
    return pd.DataFrame(rows)


def confusion_matrix(counts):
    """counts: dict {(truth, pred): n}  ->  DataFrame rows=truth, cols=predicted."""
    return pd.DataFrame([[counts[(t, p)] for p in LABELS] for t in LABELS],
                        index=[f"true {l}" for l in LABELS], columns=[f"pred {l}" for l in LABELS])


def recall_precision(cm):
    out = {}
    for i, l in enumerate(LABELS):
        tp = cm.iloc[i, i]
        out[l] = dict(recall=tp / max(1, cm.iloc[i].sum()), precision=tp / max(1, cm.iloc[:, i].sum()))
    return out