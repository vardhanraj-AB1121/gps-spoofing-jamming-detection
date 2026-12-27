# GPS_Live_Demo/tests/test_kalman_layer.py
# Run from the project folder:   python tests/test_kalman_layer.py
import os, sys, random, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.sim import Vehicle, INS, GPSReceiver
from core.detector_core import Detector, DetectorConfig, RuleLayer, make_detector, dist_m
from core.kalman_layer import KalmanLayer

JUMP = lambda k: {"north_m": 700, "east_m": 700}
DRIFT = lambda k: {"north_m": 1.5 * k, "east_m": 3.0 * k}
SPEED = lambda k: {"speed_add": 50}
JAM = lambda k: {"jam": True}


def run(n, start=None, end=None, fn=None, seed=1, mode="both", want_truth=False):
    """mode: 'rules' | 'kalman' | 'both'.  Returns StepResults (and true positions if asked)."""
    rng = random.Random(seed)
    veh, ins, gps = Vehicle(), INS(rng=rng), GPSReceiver(rng=rng)
    c = DetectorConfig()
    layers = {"rules": [RuleLayer(c)], "kalman": [KalmanLayer()], "both": [RuleLayer(c), KalmanLayer()]}[mode]
    det = Detector(c, layers)
    out, truth = [], []
    for k in range(1, n + 1):
        veh.step()
        ins.step(veh)
        a = fn(k - start + 1) if start and start <= k <= (end or n) else {}
        fix = gps.get_fix(veh, a)
        r = det.step(fix, ins.lat, ins.lon, ins.speed, ins.heading)
        if r.correct_ins:
            ins.correct(fix["lat"], fix["lon"])
        out.append(r)
        truth.append((veh.lat, veh.lon))
    return (out, truth) if want_truth else out


def delay(results, start):
    for r in results:
        if r.t >= start and r.flags:
            return r.t - start
    return None


class TestKalmanLayer(unittest.TestCase):
    def test_no_false_alarms(self):
        for seed in range(40):
            res = run(300, seed=seed, mode="kalman")
            self.assertEqual([r.t for r in res if r.flags], [], f"false alarm, seed {seed}")

    def test_jump_detected_by_kalman(self):
        res = run(60, 20, 30, JUMP, mode="kalman")
        self.assertEqual(delay(res, 20), 0)
        self.assertEqual(res[19].layers, {"kalman": ["SPOOFING"]})

    def test_slow_drift_caught_faster_than_rules(self):
        kf, rl = [], []
        for seed in range(20):                      # attack starts after the 20 s warm-up of the window tests
            kf.append(delay(run(110, 40, 90, DRIFT, seed, "kalman"), 40))
            rl.append(delay(run(110, 40, 90, DRIFT, seed, "rules"), 40))
        self.assertTrue(all(d is not None and d <= 9 for d in kf), f"kalman delays {kf}")
        self.assertLess(sum(kf) / len(kf), sum(rl) / len(rl) - 3)

    def test_gating_keeps_filter_on_the_truth_during_attack(self):
        res, truth = run(140, 40, 130, DRIFT, mode="kalman", want_truth=True)
        for r, t in zip(res[60:130], truth[60:130]):        # deep inside the attack (attack offset is already > 60 m)
            err = dist_m((r.metrics["kf_lat"], r.metrics["kf_lon"]), t)
            self.assertLess(err, 25.0, f"filter followed the spoofer at t={r.t} (err {err:.1f} m)")

    def test_jamming_is_left_to_the_rules_layer(self):
        res = run(60, 20, 30, JAM, mode="both")
        self.assertTrue(all("kalman" not in r.layers for r in res))
        self.assertEqual(res[20].status, "JAMMING")

    def test_speed_only_spoof_is_caught_by_rules(self):
        res = run(60, 20, 30, SPEED, mode="both")
        self.assertEqual(delay(res, 20), 0)
        self.assertIn("rules", res[19].layers)

    def test_recovery_with_both_layers(self):
        res = run(70, 20, 25, JUMP, mode="both")
        self.assertEqual(res[-1].source, "GPS+INS")
        self.assertEqual(res[-1].status, "NORMAL")

    def test_make_detector_has_two_layers(self):
        self.assertEqual([l.name for l in make_detector().layers], ["rules", "kalman"])
        self.assertEqual([l.name for l in make_detector(use_kalman=False).layers], ["rules"])


class TestKalmanImprovements(unittest.TestCase):
    """Behaviours added after the evaluation harness (Order 3) exposed false alarms and slow recovery."""

    def _run_kalman_only(self, n, glitch_steps=(), glitch_m=12.0, gps_noise=1.5, seed=3):
        rng = random.Random(seed)
        veh, ins, gps = Vehicle(), INS(rng=rng), GPSReceiver(rng=rng, noise_m=gps_noise)
        det = Detector(DetectorConfig(), [KalmanLayer()])
        out = []
        for k in range(1, n + 1):
            veh.step(); ins.step(veh)
            a = {"north_m": glitch_m} if k in glitch_steps else {}
            fix = gps.get_fix(veh, a)
            r = det.step(fix, ins.lat, ins.lon, ins.speed, ins.heading)
            if r.correct_ins:
                ins.correct(fix["lat"], fix["lon"])
            out.append(r)
        return out

    def test_single_outlier_does_not_raise_alarm(self):
        res = self._run_kalman_only(60, glitch_steps=(30,))
        self.assertEqual([r.t for r in res if r.flags], [])

    def test_two_outliers_in_a_row_raise_alarm(self):
        res = self._run_kalman_only(60, glitch_steps=(30, 31))
        self.assertTrue(any(r.flags for r in res[29:33]))

    def test_noisier_gps_than_assumed_gives_no_false_alarm(self):
        for seed in range(10):
            res = self._run_kalman_only(300, gps_noise=2.0, seed=seed)
            self.assertEqual([r.t for r in res if r.flags], [], f"seed {seed}")

    def test_recovery_after_jump_is_fast(self):
        res = run(60, 20, 30, JUMP, mode="both")
        back = next(r.t for r in res if r.t > 30 and r.source == "GPS+INS")
        self.assertLessEqual(back - 30, 8)

    def test_very_slow_drift_is_often_caught(self):
        slow = lambda k: {"north_m": 0.0, "east_m": 0.8 * k}
        caught = sum(delay(run(140, 40, 120, slow, s, "kalman"), 40) is not None for s in range(10))
        self.assertGreaterEqual(caught, 7)


if __name__ == "__main__":
    unittest.main(verbosity=2)