# GPS_Live_Demo/tests/demo_compare_layers.py
# Quick before/after comparison: rules only (old model) vs rules + Kalman (new model).
# Run from the project folder:   python tests/demo_compare_layers.py
import os, sys, statistics
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from test_kalman_layer import run, delay, JUMP, DRIFT, SPEED, JAM

ATTACKS = [("Position jump", JUMP), ("Slow drift", DRIFT), ("Speed spoof", SPEED), ("Jamming", JAM)]
SEEDS = range(50)

print(f"{'Attack':15s} | {'Rules only (old)':>20s} | {'Rules + Kalman (new)':>22s}")
print("-" * 64)
for name, fn in ATTACKS:
    row = []
    for mode in ("rules", "both"):
        d = [delay(run(110, 40, 80, fn, s, mode), 40) for s in SEEDS]
        det = [x for x in d if x is not None]
        row.append(f"{statistics.mean(det):5.1f} s  ({len(det)}/{len(d)} caught)")
    print(f"{name:15s} | {row[0]:>20s} | {row[1]:>22s}")

fa = {}
for mode in ("rules", "both"):
    fa[mode] = sum(1 for s in range(50) for r in run(300, seed=s, mode=mode) if r.flags)
print("-" * 64)
print(f"False alarms in 50 attack-free runs of 300 s:  old = {fa['rules']},  new = {fa['both']}")