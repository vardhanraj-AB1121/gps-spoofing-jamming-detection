# Run from the project folder:   python tests/test_detector_core.py
import os, sys, random, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.sim import Vehicle, INS, GPSReceiver
from core.detector_core import Detector


def run_scenario(n, attack_start=None, attack_end=None, attack_fn=None, seed=1):
    """Headless run: returns the list of StepResult (no network, no sleeping)."""
    rng = random.Random(seed)
    veh, ins, gps, det = Vehicle(), INS(rng=rng), GPSReceiver(rng=rng), Detector()
    out = []
    for k in range(1, n + 1):
        veh.step()
        ins.step(veh)
        attack = {}
        if attack_start and attack_start <= k <= (attack_end or n):
            attack = attack_fn(k - attack_start + 1)
        fix = gps.get_fix(veh, attack)
        res = det.step(fix, ins.lat, ins.lon, ins.speed)
        if res.correct_ins:
            ins.correct(fix["lat"], fix["lon"])
        out.append(res)
    return out


def first_flag(results, start):
    for r in results:
        if r.t >= start and r.flags:
            return r.t - start          # detection delay in seconds
    return None


JUMP = lambda k: {"north_m": 700, "east_m": 700}
DRIFT = lambda k: {"north_m": 1.5 * k, "east_m": 3.0 * k}
SPEED = lambda k: {"speed_add": 50}
JAM = lambda k: {"jam": True}


class TestDetector(unittest.TestCase):
    def test_no_false_alarms(self):
        for seed in range(5):
            res = run_scenario(300, seed=seed)
            self.assertEqual([r.t for r in res if r.flags], [], f"false alarm with seed {seed}")
            self.assertTrue(all(r.status == "NORMAL" and r.source == "GPS+INS" for r in res))

    def test_position_jump_detected_immediately(self):
        res = run_scenario(60, 20, 30, JUMP)
        self.assertEqual(first_flag(res, 20), 0)
        self.assertEqual(res[19].status, "SPOOFING")
        self.assertEqual(res[19].source, "INS ONLY")

    def test_speed_spoof_detected_immediately(self):
        res = run_scenario(60, 20, 30, SPEED)
        self.assertEqual(first_flag(res, 20), 0)

    def test_slow_drift_detected(self):
        res = run_scenario(80, 20, 60, DRIFT)
        d = first_flag(res, 20)
        self.assertIsNotNone(d)
        self.assertTrue(5 <= d <= 20, f"drift delay was {d}")

    def test_jamming_detected_after_no_fix_limit(self):
        res = run_scenario(60, 20, 30, JAM)
        self.assertEqual(first_flag(res, 20), 1)          # second missing fix
        self.assertEqual(res[20].status, "JAMMING")

    def test_recovery_after_clean_seconds(self):
        res = run_scenario(60, 20, 25, JUMP)              # attack 20..25, clean afterwards
        self.assertEqual(res[-1].source, "GPS+INS")
        self.assertEqual(res[-1].status, "NORMAL")
        self.assertIn("RECOVERING", [r.status for r in res])

    def test_layer_name_reported(self):
        res = run_scenario(30, 10, 20, JUMP)
        self.assertEqual(res[9].layers, {"rules": ["SPOOFING"]})


if __name__ == "__main__":
    unittest.main(verbosity=2)