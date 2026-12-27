# GPS_Live_Demo/tests/test_evaluation.py
# Run from the project folder:   python tests/test_evaluation.py
import os, sys, subprocess, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import pandas as pd
from evaluation.scenarios import generate_scenarios, KINDS
from evaluation.runner import MODES, run_trial, summarise


class TestEvaluation(unittest.TestCase):
    def test_scenarios_are_reproducible(self):
        a = [s.to_dict() for s in generate_scenarios(5, 100, seed=11)]
        b = [s.to_dict() for s in generate_scenarios(5, 100, seed=11)]
        c = [s.to_dict() for s in generate_scenarios(5, 100, seed=12)]
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)
        self.assertEqual(len(a), 5 * len(KINDS))

    def test_every_attack_scenario_has_a_valid_window(self):
        for s in generate_scenarios(20, 150, seed=1):
            if s.kind != "normal":
                self.assertTrue(1 <= s.start < s.end <= s.duration, s)

    def test_a_trial_is_deterministic(self):
        sc = generate_scenarios(1, 100, seed=5, kinds=["jump"])[0]
        r1 = summarise(sc, run_trial(sc, MODES["rules+kalman"]))
        r2 = summarise(sc, run_trial(sc, MODES["rules+kalman"]))
        self.assertEqual(r1, r2)

    def test_jump_is_detected_in_summary(self):
        sc = generate_scenarios(1, 120, seed=9, kinds=["jump"])[0]
        row = summarise(sc, run_trial(sc, MODES["rules+kalman"]))
        self.assertTrue(row["detected"])
        self.assertEqual(row["delay"], 0)
        self.assertGreater(row["gps_err_mean"], 50)           # GPS alone would be badly wrong
        self.assertLess(row["nav_err_mean"], 10)              # our navigation is not

    def test_cli_writes_all_outputs(self):
        with tempfile.TemporaryDirectory() as out:
            subprocess.run([sys.executable, os.path.join(ROOT, "evaluation", "run_trials.py"),
                            "--trials", "3", "--duration", "90", "--out", out], check=True, capture_output=True)
            for f in ["trials.csv", "summary_attacks.csv", "summary_false_alarms.csv", "report.md",
                      "detection_rate.png", "detection_delay.png", "drift_rate_vs_delay.png",
                      "navigation_error.png", "confusion_matrices.png"]:
                self.assertTrue(os.path.exists(os.path.join(out, f)), f)
            self.assertEqual(len(pd.read_csv(os.path.join(out, "trials.csv"))), 3 * len(KINDS) * len(MODES))


if __name__ == "__main__":
    unittest.main(verbosity=2)