# GPS_Live_Demo/evaluation/run_auth.py
# What does signing change?  9 attacker behaviours x (legacy GPS without authentication | authenticated GPS), many random trials.
#     python evaluation/run_auth.py                (40 trials per attack, ~1-2 minutes)
#     python evaluation/run_auth.py --trials 15    (quick check)
import os, sys, time, argparse
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from evaluation.scenarios import generate_scenarios
from evaluation.auth_sim import run_auth_trial, summarise_auth, default_detector
from evaluation.report import _md
from core.attack_packets import MODES

LABEL = {"normal": "no attack", "forged_jump": "forged jump (no key)", "forged_drift": "forged drift (no key)", "forged_speed": "forged speed (no key)",
         "jam": "jamming", "replay_old": "replay of old packets", "stolen_jump": "STOLEN KEY jump", "stolen_drift": "STOLEN KEY drift",
         "meaconing": "meaconing (jam + delayed replay)"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--trials", type=int, default=40)
    ap.add_argument("--duration", type=int, default=150)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--detector", choices=["auto", "rules+kalman"], default="auto", help="auto = include the ML arbiter when a model exists")
    ap.add_argument("--out", default=os.path.join(ROOT, "results", "auth"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    if a.detector == "rules+kalman":
        from core.detector_core import make_detector
        factory = lambda: make_detector(use_kalman=True)
        dname = "rules + Kalman"
    else:
        from ml.arbiter import model_available
        factory = default_detector
        dname = "rules + Kalman + ML" if model_available() else "rules + Kalman"
    print(f"detector layers: {dname}")
    rows, t0 = [], time.time()
    for mi, mode in enumerate(MODES.values()):
        scen = generate_scenarios(a.trials, a.duration, a.seed + mi, kinds=["jump"])     # only for random vehicle / noise / timing
        for auth in (False, True):
            for sc in scen:
                rows.append(summarise_auth(sc, mode, auth, run_auth_trial(sc, mode, auth, factory)))
        print(f"  {mode:14s} done ({time.time() - t0:.0f}s)", flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(a.out, "trials.csv"), index=False)

    out = []
    for (mode, auth), g in df.groupby(["mode", "auth"], sort=False):
        if mode == "normal":
            continue
        stopped = (g.rejected_seconds > 0) & (g.compromised_seconds == 0)
        out.append(dict(attack=LABEL[mode], authentication="ON" if auth else "off (legacy)", trials=len(g),
                        fix_compromised_pct=100 * (g.compromised_seconds > 0).mean(), compromised_seconds_mean=g.compromised_seconds.mean(),
                        stopped_by_signature_pct=100 * stopped.mean(), caught_by_layers_pct=100 * g.detected_by_layers.mean(),
                        detected_pct=100 * g.detected.mean(), delay_mean_s=g.delay.mean(), nav_err_mean_m=g.nav_err_mean.mean(), nav_err_max_m=g.nav_err_max.max()))
    summ = pd.DataFrame(out)
    summ.to_csv(os.path.join(a.out, "summary.csv"), index=False)
    fa = df[df["mode"] == "normal"].groupby("auth").agg(clean_seconds=("clean_seconds", "sum"), false_alarm_seconds=("false_alarm_seconds", "sum")).reset_index()
    fa["authentication"] = fa["auth"].map({False: "off (legacy)", True: "ON"})
    fa["false_alarms_per_1000s"] = 1000.0 * fa.false_alarm_seconds / fa.clean_seconds

    # ---- charts ----
    order = [LABEL[m] for m in MODES.values() if m != "normal"]
    fig, ax = plt.subplots(figsize=(10, 4.8))
    x = np.arange(len(order)); w = 0.38
    for i, (auth, col) in enumerate((("off (legacy)", "#C0392B"), ("ON", "#2E8B57"))):
        vals = [summ[(summ.attack == o) & (summ.authentication == auth)].compromised_seconds_mean.mean() for o in order]
        bars = ax.bar(x + (i - 0.5) * w, vals, w, label=f"authentication {auth}", color=col)
        for b, v in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, b.get_height(), f"{v:.0f}", ha="center", va="bottom", fontsize=8)
    ax.set_xticks(x); ax.set_xticklabels(order, rotation=25, ha="right", fontsize=8)
    ax.set_ylabel("seconds a false fix reached the detector (per attack)"); ax.set_title("How long did the attacker control the GPS fix?")
    ax.legend(); ax.grid(axis="y", alpha=0.3); fig.tight_layout(); fig.savefig(os.path.join(a.out, "fix_compromised.png"), dpi=150); plt.close(fig)

    fig, ax = plt.subplots(figsize=(10, 4.8))
    s_on = summ[summ.authentication == "ON"].set_index("attack").reindex(order)
    ax.bar(x - w / 2, s_on.stopped_by_signature_pct, w, label="stopped by the signature", color="#1B7F8C")
    ax.bar(x + w / 2, s_on.caught_by_layers_pct, w, label="caught by rules / Kalman / ML", color="#780373")
    ax.set_xticks(x); ax.set_xticklabels(order, rotation=25, ha="right", fontsize=8); ax.set_ylim(0, 110)
    ax.set_ylabel("% of trials"); ax.set_title("With authentication ON: which defence reacted?"); ax.legend(); ax.grid(axis="y", alpha=0.3)
    fig.tight_layout(); fig.savefig(os.path.join(a.out, "defence_layers.png"), dpi=150); plt.close(fig)

    with open(os.path.join(a.out, "report.md"), "w", encoding="utf-8") as f:
        f.write(f"# Signed GPS packets - evaluation\n\n- detector layers: **{dname}**; {a.trials} random trials per attack and setting; {a.duration} s each; seed {a.seed}\n"
                "- *fix compromised* = the fix handed to the detector was > 20 m from the truth (or > 20 m/s too fast)\n"
                "- *stopped by signature* = forged/stale/replayed packets were rejected and no false fix got through\n\n"
                "## Results\n" + _md(summ.round(1)) + "\n\n## False alarms without any attack\n" + _md(fa[["authentication", "clean_seconds", "false_alarm_seconds", "false_alarms_per_1000s"]].round(2), "{:.2f}")
                + "\n\n## What signing cannot do\n"
                "- **Jamming** is physical: nothing is authenticated if nothing arrives. The rules layer still detects it.\n"
                "- **Stolen key**: a validly signed fake passes the signature check; the Kalman / ML layers must catch it.\n"
                "- **Meaconing**: replaying the previous genuine packet stays inside the 2 s freshness window, so it is accepted; the damage is limited to about speed x 1 s.\n"
                "- Simulation caveat: civil GPS is not signed today (Galileo OSNMA authenticates the navigation message); this models that idea at the data level.\n")
    pd.set_option("display.width", 220, "display.max_columns", 30)
    print("\n" + summ[["attack", "authentication", "fix_compromised_pct", "compromised_seconds_mean", "stopped_by_signature_pct", "caught_by_layers_pct", "detected_pct", "delay_mean_s", "nav_err_mean_m"]].round(1).to_string(index=False))
    print("\nFALSE ALARMS (no attack)\n" + fa[["authentication", "clean_seconds", "false_alarm_seconds", "false_alarms_per_1000s"]].round(2).to_string(index=False))
    print(f"\nResults written to: {a.out}")


if __name__ == "__main__":
    main()