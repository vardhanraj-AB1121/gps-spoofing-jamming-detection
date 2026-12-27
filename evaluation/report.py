# GPS_Live_Demo/evaluation/report.py
# Charts (PNG) and a Markdown report from the evaluation results.
import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from evaluation.metrics import ATTACKS, LABELS, DRIFT_LABELS

COL = ["#9aa5b1", "#780373", "#1B7F8C", "#D97706", "#2E8B57"]
NAMES = {"jump": "Position jump", "drift": "Slow drift", "speed": "Speed spoof", "jam": "Jamming"}


def _md(df, floatfmt="{:.1f}"):
    cols = list(df.columns)
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join(["---"] * len(cols)) + "|"]
    for _, r in df.iterrows():
        cells = []
        for c in cols:
            v = r[c]
            cells.append("-" if (isinstance(v, float) and np.isnan(v)) else (floatfmt.format(v) if isinstance(v, (float, np.floating)) else str(v)))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def _grouped(ax, summ, modes, col, ylabel, title, fmt="{:.1f}", log=False):
    x = np.arange(len(ATTACKS)); w = 0.8 / len(modes)
    for i, m in enumerate(modes):
        vals = [summ[(summ["mode"] == m) & (summ["attack"] == a)][col].mean() for a in ATTACKS]
        bars = ax.bar(x + i * w - 0.4 + w / 2, vals, w, label=m, color=COL[(i + 1) % len(COL)])
        for b, v in zip(bars, vals):
            if not np.isnan(v):
                ax.text(b.get_x() + b.get_width() / 2, b.get_height(), fmt.format(v), ha="center", va="bottom", fontsize=8)
    ax.set_xticks(x); ax.set_xticklabels([NAMES[a] for a in ATTACKS]); ax.set_ylabel(ylabel); ax.set_title(title)
    if log:
        ax.set_yscale("log")
    ax.legend(); ax.grid(axis="y", alpha=0.3)


def make_charts(out_dir, trials, attack_sum, drift_tab, confusions, modes):
    paths = []
    fig, ax = plt.subplots(figsize=(8, 4.5))
    _grouped(ax, attack_sum, modes, "detection_rate_pct", "detection rate (%)", "Detection rate by attack type", "{:.0f}%")
    ax.set_ylim(0, 110); p = os.path.join(out_dir, "detection_rate.png"); fig.tight_layout(); fig.savefig(p, dpi=150); plt.close(fig); paths.append(p)

    fig, ax = plt.subplots(figsize=(8, 4.5))
    _grouped(ax, attack_sum, modes, "delay_mean_s", "mean detection delay (s)", "Detection delay by attack type (lower is better)")
    p = os.path.join(out_dir, "detection_delay.png"); fig.tight_layout(); fig.savefig(p, dpi=150); plt.close(fig); paths.append(p)

    fig, ax = plt.subplots(figsize=(8, 4.5))
    d = trials[trials.kind == "drift"]
    cap = float(d.duration.max() * 0 + (d.end - d.start).max() + 2)
    for i, m in enumerate(modes):
        g = d[d["mode"] == m]
        ok = g[g.detected == True]
        ax.scatter(ok.magnitude, ok.delay, s=18, alpha=0.6, color=COL[(i + 1) % len(COL)], label=m)
        miss = g[g.detected != True]
        ax.scatter(miss.magnitude, [cap] * len(miss), marker="x", color=COL[(i + 1) % len(COL)])
    ax.set_xscale("log"); ax.set_xlabel("drift rate (m/s, log scale)"); ax.set_ylabel("detection delay (s)   [x = missed]")
    ax.set_title("Slow drift: how fast each detector reacts"); ax.legend(); ax.grid(alpha=0.3)
    p = os.path.join(out_dir, "drift_rate_vs_delay.png"); fig.tight_layout(); fig.savefig(p, dpi=150); plt.close(fig); paths.append(p)

    fig, ax = plt.subplots(figsize=(8, 4.5))
    kinds = [a for a in ATTACKS if a != "jam"]
    x = np.arange(len(kinds)); w = 0.8 / (len(modes) + 1)
    base = [attack_sum[attack_sum.attack == a].gps_only_err_mean_m.mean() for a in kinds]
    ax.bar(x - 0.4 + w / 2, base, w, label="without defence (trust GPS)", color=COL[0])
    for i, m in enumerate(modes):
        vals = [attack_sum[(attack_sum["mode"] == m) & (attack_sum.attack == a)].our_nav_err_mean_m.mean() for a in kinds]
        ax.bar(x - 0.4 + w * (i + 1.5), vals, w, label=f"with defence: {m}", color=COL[(i + 1) % len(COL)])
    ax.set_xticks(x); ax.set_xticklabels([NAMES[a] for a in kinds]); ax.set_yscale("log")
    ax.set_ylabel("mean position error during attack (m, log)"); ax.set_title("Position error: with vs without the defence")
    ax.legend(fontsize=8); ax.grid(axis="y", alpha=0.3)
    p = os.path.join(out_dir, "navigation_error.png"); fig.tight_layout(); fig.savefig(p, dpi=150); plt.close(fig); paths.append(p)

    fig, axes = plt.subplots(1, len(modes), figsize=(5.2 * len(modes), 4.4))
    axes = np.atleast_1d(axes)
    for ax, m in zip(axes, modes):
        cm = confusions[m].values
        ax.imshow(np.log10(cm + 1), cmap="Purples")
        for i in range(3):
            for j in range(3):
                ax.text(j, i, f"{cm[i, j]:,}", ha="center", va="center", fontsize=10)
        ax.set_xticks(range(3)); ax.set_xticklabels(LABELS, fontsize=8); ax.set_yticks(range(3)); ax.set_yticklabels(LABELS, fontsize=8)
        ax.set_xlabel("predicted"); ax.set_ylabel("true"); ax.set_title(f"Confusion matrix (per second)\n{m}")
    p = os.path.join(out_dir, "confusion_matrices.png"); fig.tight_layout(); fig.savefig(p, dpi=150); plt.close(fig); paths.append(p)
    return paths


def write_report(path, args, attack_sum, fa_sum, drift_tab, confusions, rp):
    L = ["# Evaluation report", "",
         f"- Trials per scenario type: **{args.trials}** (types: normal, jump, drift, speed, jam)",
         f"- Duration per trial: **{args.duration} s**, seed **{args.seed}**",
         "- Every trial randomises: vehicle speed/turn, GPS and INS noise, attack start, length, size and direction.", "",
         "## Attack detection", _md(attack_sum.round(2)), "",
         "`gps_only_err_mean_m` = average position error if the vehicle simply trusted GPS (no defence). "
         "`our_nav_err_*` = error of our navigation solution (INS corrected by trusted GPS).", "",
         "## False alarms", _md(fa_sum.round(2)), "",
         "`false_alarms_per_1000s` counts flagged seconds in attack-free time (normal runs + the time before each attack).", "",
         "## Slow drift by drift rate", _md(drift_tab.round(2)), ""]
    for m, cm in confusions.items():
        L += [f"## Confusion matrix (per second) - {m}", _md(cm.reset_index().rename(columns={"index": ""}), "{:.0f}"), ""]
        L.append("Recall / precision: " + ", ".join(f"{k}: {v['recall']:.3f} / {v['precision']:.3f}" for k, v in rp[m].items()) + "\n")
    L += ["## Charts", "detection_rate.png, detection_delay.png, drift_rate_vs_delay.png, navigation_error.png, confusion_matrices.png", "",
          "## Honest notes",
          "- All data is simulated with Gaussian noise; real recorded data (Order 4) can behave differently.",
          "- Per-second confusion matrices count the few seconds after an attack ends while a detector's window clears.",
          "- Very slow drifts (below ~0.6 m/s) are the hardest case; the table above shows how each detector copes."]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(L))