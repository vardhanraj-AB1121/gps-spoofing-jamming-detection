# GPS_Live_Demo/ml/train.py
# Trains the ML arbiter (XGBoost on the GPU when available, plus a RandomForest for comparison) and calibrates its thresholds.
#     python ml/train.py                     (after python ml/generate_data.py)
#     python ml/train.py --model xgb         (xgb | rf | auto)
import os, sys, json, time, argparse, datetime
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.metrics import average_precision_score, roc_auc_score, precision_recall_curve
from ml.device import pick_device
from evaluation.report import _md


def split_groups(group, source, seed, test_frac=0.25, cal_frac=0.2):
    """Whole groups (a phone collection, a GeoLife user, a simulated trial) go to ONE side only - no leakage."""
    rng = np.random.default_rng(seed)
    test, cal = set(), set()
    for src in np.unique(source):
        gs = np.unique(group[source == src]); rng.shuffle(gs)
        n_test = max(1, int(round(len(gs) * test_frac))) if len(gs) > 1 else 0
        test |= set(gs[:n_test])
        rest = gs[n_test:]
        n_cal = max(1, int(round(len(rest) * cal_frac))) if len(rest) > 2 else 0
        cal |= set(rest[:n_cal])
    is_test = np.array([g in test for g in group]); is_cal = np.array([g in cal for g in group])
    return ~is_test & ~is_cal, is_cal, is_test, sorted(test)


def policy(rules, kal, p, p_low, p_high):
    """Per-second alarm decisions: baseline (rules or Kalman) vs the ML arbiter."""
    base = (rules | kal).astype(bool)
    veto = kal.astype(bool) & ~rules.astype(bool) & (p < p_low)
    arb = (base & ~veto) | (p >= p_high)
    return base, arb, veto


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=os.path.join(ROOT, "data_ml", "train_data.npz"))
    ap.add_argument("--model", choices=["auto", "xgb", "rf"], default="auto")
    ap.add_argument("--fa-target", type=float, default=0.5, help="ML-alone false alarms per 1000 s (calibration set)")
    ap.add_argument("--veto-recall", type=float, default=0.95, help="share of real attack seconds the veto must leave alone")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default=os.path.join(ROOT, "models", "ml_arbiter"))
    ap.add_argument("--results", default=os.path.join(ROOT, "results", "ml"))
    ap.add_argument("--split-out", default=os.path.join(ROOT, "models", "split.json"))
    a = ap.parse_args()
    t0 = time.time()
    d = np.load(a.data, allow_pickle=False)
    X, y = d["X"], d["y"]; names = [str(n) for n in d["features"]]
    keep = (y != 2) & (d["nofix"] == 0)                      # jamming is the rules' job; no GPS fix = no features
    X, y = X[keep], (y[keep] == 1).astype(np.int8)
    rules, kal = d["rules"][keep], d["kalman"][keep]
    group, source, kind, glitch = d["group"][keep], d["source"][keep], d["kind"][keep], d["glitch"][keep]
    fit, cal, test, test_groups = split_groups(group, source, a.seed)
    print(f"rows: {len(y):,}  fit {fit.sum():,} | calibration {cal.sum():,} | test {test.sum():,}  (split by whole groups)")
    print("test groups:", len(test_groups), "-", ", ".join(g for g in test_groups if not g.startswith("sim:"))[:200])

    models = {}
    if a.model in ("auto", "xgb"):
        import xgboost as xgb
        dev = pick_device()
        clf = xgb.XGBClassifier(n_estimators=600, max_depth=6, learning_rate=0.06, subsample=0.8, colsample_bytree=0.8,
                                min_child_weight=5, tree_method="hist", device=dev, eval_metric="aucpr",
                                early_stopping_rounds=40, n_jobs=-1)
        clf.fit(X[fit], y[fit], eval_set=[(X[cal], y[cal])], verbose=False)
        models["xgb"] = clf
        print(f"xgboost trained on {dev}: {clf.best_iteration + 1} trees ({time.time() - t0:.0f}s)")
    if a.model in ("auto", "rf"):
        from sklearn.ensemble import RandomForestClassifier
        rf = RandomForestClassifier(n_estimators=150, max_depth=12, min_samples_leaf=5, class_weight="balanced_subsample",
                                    n_jobs=-1, random_state=a.seed).fit(X[fit], y[fit])
        models["rf"] = rf
        print(f"random forest trained ({time.time() - t0:.0f}s)")

    rows, probs = [], {}
    for k, m in models.items():
        pc, pt = m.predict_proba(X[cal])[:, 1], m.predict_proba(X[test])[:, 1]
        probs[k] = (pc, pt)
        rows.append(dict(model=k, calibration_AUC_PR=average_precision_score(y[cal], pc), calibration_AUC_ROC=roc_auc_score(y[cal], pc),
                         test_AUC_PR=average_precision_score(y[test], pt), test_AUC_ROC=roc_auc_score(y[test], pt)))
    cmp_df = pd.DataFrame(rows)
    print(cmp_df.round(3).to_string(index=False))
    # the arbiter runs one second at a time, so it must be fast: a forest is ~20x slower than XGBoost per call
    best = a.model if a.model != "auto" else ("xgb" if "xgb" in models else "rf")
    model = models[best]
    pc, pt = probs[best]

    # ---- threshold calibration (on the calibration groups only) ----
    normal_c = (y[cal] == 0)
    p_high = float(max(0.5, np.quantile(pc[normal_c], 1 - a.fa_target / 1000.0)))
    kal_only = (kal[cal] == 1) & (rules[cal] == 0) & (y[cal] == 1)
    p_low = float(min(0.5, np.quantile(pc[kal_only], 1 - a.veto_recall))) if kal_only.sum() >= 50 else 0.05
    print(f"thresholds: p_high={p_high:.3f} (ML-alone alarm), p_low={p_low:.3f} (veto Kalman-only alarms below this)")

    # ---- per-second evaluation on unseen groups ----
    base, arb, veto = policy(rules[test], kal[test], pt, p_low, p_high)
    yt, srct = y[test], source[test]
    out_rows = []
    for name, mask in [("all", np.ones(len(yt), bool))] + [(s, srct == s) for s in np.unique(srct)]:
        for label, f in (("baseline (rules+Kalman)", base), ("with ML arbiter", arb)):
            n_norm, n_att = int(((yt == 0) & mask).sum()), int(((yt == 1) & mask).sum())
            out_rows.append(dict(source=name, detector=label, normal_seconds=n_norm,
                                 false_alarms_per_1000s=1000.0 * int((f & (yt == 0) & mask).sum()) / max(1, n_norm),
                                 attack_seconds=n_att, attack_seconds_flagged_pct=100.0 * int((f & (yt == 1) & mask).sum()) / max(1, n_att)))
    ev = pd.DataFrame(out_rows)
    print("\nPER-SECOND RESULTS ON UNSEEN GROUPS\n" + ev.round(2).to_string(index=False))
    kfa = int(((kal[test] == 1) & (rules[test] == 0) & (yt == 0)).sum())
    print(f"\nKalman-only false-alarm seconds: {kfa}; vetoed by ML: {int((veto & (yt == 0)).sum())}  | "
          f"true attack seconds wrongly vetoed: {int((veto & (yt == 1)).sum())}")

    # ---- save ----
    os.makedirs(a.out, exist_ok=True)
    if best == "xgb":
        model.get_booster().save_model(os.path.join(a.out, "model.ubj"))
    else:
        import joblib
        joblib.dump(model, os.path.join(a.out, "model.joblib"))
    import sklearn
    meta = dict(kind=best, feature_names=names, p_high=p_high, p_low=p_low, fa_target_per_1000s=a.fa_target, veto_recall=a.veto_recall,
                trained=datetime.datetime.now().isoformat(timespec="seconds"), rows=int(len(y)), sklearn=sklearn.__version__,
                device=pick_device(verbose=False) if best == "xgb" else "cpu",
                test_AUC_PR=float(cmp_df[cmp_df.model == best].test_AUC_PR.iloc[0]))
    with open(os.path.join(a.out, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)
    with open(a.split_out, "w", encoding="utf-8") as f:     # used by run_replay.py --holdout-only
        json.dump(dict(test_groups=test_groups,
                       test_users=[g.split(":", 1)[1] for g in test_groups if g.startswith("geolife:")],
                       test_collections=[g.split(":", 1)[1] for g in test_groups if g.startswith("phone:")]), f, indent=2)
    res_dir = a.results; os.makedirs(res_dir, exist_ok=True)
    imp = None
    if best == "xgb":
        sc = model.get_booster().get_score(importance_type="gain")
        imp = pd.Series({n: sc.get(f"f{i}", 0.0) for i, n in enumerate(names)})
    else:
        imp = pd.Series(model.feature_importances_, index=names)
    imp = (imp / imp.sum()).sort_values(ascending=False)
    imp.to_csv(os.path.join(res_dir, "feature_importance.csv"), header=["importance"])
    fig, ax = plt.subplots(figsize=(7, 6)); imp[:15][::-1].plot.barh(ax=ax, color="#780373"); ax.set_title(f"Top features ({best})"); fig.tight_layout()
    fig.savefig(os.path.join(res_dir, "feature_importance.png"), dpi=150); plt.close(fig)
    fig, ax = plt.subplots(figsize=(6, 4.5))
    for k, (_, ptk) in probs.items():
        pr, rc, _ = precision_recall_curve(y[test], ptk); ax.plot(rc, pr, label=f"{k} (AP {average_precision_score(y[test], ptk):.3f})")
    ax.set_xlabel("recall"); ax.set_ylabel("precision"); ax.set_title("Per-second spoofing detection, unseen groups"); ax.legend(); ax.grid(alpha=0.3)
    fig.tight_layout(); fig.savefig(os.path.join(res_dir, "pr_curve.png"), dpi=150); plt.close(fig)
    with open(os.path.join(res_dir, "report.md"), "w", encoding="utf-8") as f:
        f.write("# ML arbiter - training report\n\n" + f"- rows: {len(y):,}; split by whole groups (fit / calibration / test); model used: **{best}**\n"
                f"- thresholds: p_high = {p_high:.3f}, p_low = {p_low:.3f}\n\n## Model comparison (unseen groups)\n" + _md(cmp_df.round(3), "{:.3f}")
                + "\n\n## Per-second results on unseen groups\n" + _md(ev.round(2), "{:.2f}")
                + "\n\n## Top features\n" + _md(imp[:12].round(3).rename("importance").rename_axis("feature").reset_index(), "{:.3f}") + "\n")
    print(f"\nsaved model to {a.out}\nreport: {res_dir}\ndone in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()