# GPS_Live_Demo/tests/test_ml.py
# Run from the project folder:   python tests/test_ml.py      (uses tiny temporary data; your trained model is not touched)
import os, sys, math, subprocess, tempfile, json, unittest
from types import SimpleNamespace
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import numpy as np
from ml.features import FeatureBuilder, FEATURE_NAMES
from ml.arbiter import MLArbiter
from ml.device import pick_device


def ctx(fix=True, speed=10.0):
    return SimpleNamespace(fix={"lat": 1.0, "lon": 1.0, "speed": speed} if fix else None, prev_fix=None,
                           ins_heading=None, ins_speed=speed, context=None)


def stub(p, p_low=0.3, p_high=0.8):
    a = MLArbiter.__new__(MLArbiter)
    a.p_low, a.p_high, a.use_veto, a.use_boost, a.fb = p_low, p_high, True, True, FeatureBuilder()
    a.predict = lambda x: p
    return a


class TestFeatures(unittest.TestCase):
    def test_vector_shape_and_nan_when_no_fix(self):
        fb = FeatureBuilder()
        x = fb.update(ctx(fix=False), {}, None)
        self.assertEqual(x.shape, (len(FEATURE_NAMES),))
        self.assertEqual(x.dtype, np.float32)
        self.assertEqual(x[FEATURE_NAMES.index("nofix_run")], 1.0)
        self.assertTrue(np.isnan(x[FEATURE_NAMES.index("pos_gap_log")]))

    def test_consistent_innovation_direction_is_the_drift_signature(self):
        def run(vectors):
            fb = FeatureBuilder()
            for ye, yn in vectors:
                x = fb.update(ctx(), {"pos_gap": 5.0, "kf_ye": ye, "kf_yn": yn}, None)
            return x[FEATURE_NAMES.index("innov_dir_ratio15")]
        drift = run([(3.0, 1.0)] * 15)
        noise = run([((-1) ** i * 3.0, (-1) ** (i // 2) * 2.0) for i in range(15)])
        self.assertGreater(drift, 0.95)
        self.assertLess(noise, 0.5)

    def test_signal_quality_context_is_used_when_given(self):
        fb = FeatureBuilder()
        x = fb.update(ctx(), {}, {"cn0_mean": 31.0, "n_sats": 22.0, "n_signals": 40.0, "agc_db_mean": -50.0})
        self.assertEqual(x[FEATURE_NAMES.index("cn0_mean")], 31.0)
        self.assertEqual(x[FEATURE_NAMES.index("n_sats")], 22.0)
        x2 = fb.update(ctx(), {}, None)
        self.assertTrue(np.isnan(x2[FEATURE_NAMES.index("cn0_mean")]))


class TestArbiterPolicy(unittest.TestCase):
    def test_veto_removes_a_kalman_only_alarm_when_model_says_normal(self):
        flags, by = stub(0.05).decide(ctx(), {"kalman": ["SPOOFING"]}, {"SPOOFING"}, {})
        self.assertEqual(flags, set()); self.assertNotIn("kalman", by)

    def test_kalman_alarm_stands_when_model_agrees(self):
        flags, by = stub(0.6).decide(ctx(), {"kalman": ["SPOOFING"]}, {"SPOOFING"}, {})
        self.assertEqual(flags, {"SPOOFING"}); self.assertIn("kalman", by)

    def test_rules_alarm_is_never_vetoed(self):
        flags, by = stub(0.0).decide(ctx(), {"rules": ["SPOOFING"], "kalman": ["SPOOFING"]}, {"SPOOFING"}, {})
        self.assertEqual(flags, {"SPOOFING"}); self.assertIn("rules", by)

    def test_confident_model_can_raise_an_alarm_alone(self):
        flags, by = stub(0.95).decide(ctx(), {}, set(), {})
        self.assertEqual(flags, {"SPOOFING"}); self.assertEqual(by, {"ml": ["SPOOFING"]})

    def test_no_gps_fix_means_no_ml_opinion(self):
        m = {}
        flags, by = stub(0.99).decide(ctx(fix=False), {"rules": ["JAMMING"]}, {"JAMMING"}, m)
        self.assertEqual(flags, {"JAMMING"}); self.assertIsNone(m["ml_p"])


class TestPipeline(unittest.TestCase):
    def test_device_picker(self):
        self.assertIn(pick_device(verbose=False), ("cpu", "cuda"))

    def test_generate_train_load_and_detect(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = os.path.join(tmp, "d.npz"); mdl = os.path.join(tmp, "model")
            run = lambda *a: subprocess.run([sys.executable, *a], check=True, capture_output=True, text=True, cwd=ROOT)
            run("ml/generate_data.py", "--sources", "sim", "--trials", "14", "--duration", "100", "--out", data)
            run("ml/train.py", "--data", data, "--model", "xgb", "--out", mdl, "--results", os.path.join(tmp, "res"),
                "--split-out", os.path.join(tmp, "split.json"))
            meta = json.load(open(os.path.join(mdl, "meta.json")))
            self.assertEqual(meta["feature_names"], FEATURE_NAMES)
            self.assertTrue(0.0 < meta["p_low"] <= 0.5 and 0.5 <= meta["p_high"] <= 1.0)
            self.assertIn("test_groups", json.load(open(os.path.join(tmp, "split.json"))))
            from core.detector_core import make_detector
            from core.sim import Vehicle, INS, GPSReceiver
            import random
            rng = random.Random(3)
            veh, ins, gps = Vehicle(), INS(rng=rng), GPSReceiver(rng=rng)
            det = make_detector(use_kalman=True, use_ml=True, ml_dir=mdl)
            hit, ps = None, []
            for k in range(1, 60):
                veh.step(); ins.step(veh)
                fix = gps.get_fix(veh, {"north_m": 700, "east_m": 700} if k >= 40 else {})
                r = det.step(fix, ins.lat, ins.lon, ins.speed, ins.heading)
                if r.correct_ins:
                    ins.correct(fix["lat"], fix["lon"])
                ps.append(r.metrics.get("ml_p"))
                if r.flags and hit is None:
                    hit = k
            self.assertEqual(hit, 40)
            self.assertTrue(all(0.0 <= p <= 1.0 for p in ps if p is not None))


if __name__ == "__main__":
    unittest.main(verbosity=2)