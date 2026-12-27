# GPS_Live_Demo/tests/test_dashboard.py
# Run from the project folder:   python tests/test_dashboard.py     (builds small logs in a temp folder)
import os, sys, io, wave, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, "laptop_a"))
import numpy as np
import pandas as pd
from laptop_a.dash_logic import load_log, risk_series, risk_level, layer_states, attack_episodes, summary_text, map_view, beep_wav

BASE_COLS = ["t", "clock", "true_lat", "true_lon", "gps_lat", "gps_lon", "gps_speed_calc", "gps_speed_reported", "ins_speed", "speed_gap",
             "pos_gap_m", "nav_lat", "nav_lon", "nav_source", "status", "gps_error_m", "nav_error_m", "attacker_mode", "blocked"]


def make_log(path, n=120, signed=False, legacy_format=False):
    """Normal driving, a spoofing episode (40-55), jamming (80-86) and, if signed, forged packets (100-103)."""
    rows = []
    for t in range(1, n + 1):
        spoof, jam, forged = 40 <= t <= 55, 80 <= t <= 86, signed and 100 <= t <= 103
        gps_err = 990.0 if spoof else (None if jam else 1.5)
        row = dict(t=t, clock=f"12:{t // 60:02d}:{t % 60:02d}", true_lat=17.385 + t * 1e-4, true_lon=78.4867 + t * 1e-4,
                   gps_lat=None if jam else 17.385 + t * 1e-4 + (0.009 if spoof else 0), gps_lon=None if jam else 78.4867 + t * 1e-4,
                   gps_speed_calc=None if jam else (990.0 if (spoof and t == 40) else 15.0), gps_speed_reported=None if jam else 15.0, ins_speed=15.0,
                   speed_gap=None if jam else 1.0, pos_gap_m=None if jam else (990.0 if spoof else 2.0), nav_lat=17.385 + t * 1e-4, nav_lon=78.4867 + t * 1e-4,
                   nav_source="INS ONLY" if (spoof or jam) else "GPS+INS", status="SPOOFING" if spoof else ("JAMMING" if jam else "NORMAL"),
                   gps_error_m=gps_err, nav_error_m=1.2, attacker_mode="forged_jump" if spoof else ("jam" if jam else "normal"), blocked=0)
        if not legacy_format:
            row.update(layers="rules+kalman+ml" if spoof else ("rules" if jam else ""), kf_nis=500.0 if spoof else (None if jam else 2.0),
                       kf_lat=17.385 + t * 1e-4, kf_lon=78.4867 + t * 1e-4, ml_p=0.99 if spoof else (None if jam else 0.02),
                       ml_vetoed=1.0 if t == 20 else None)
        if signed:
            row.update(auth_mode="signed", fix_source="none" if jam else ("remote" if spoof else "genuine"), pk_ok=0 if jam else 1,
                       pk_bad_sig=1 if forged else 0, pk_stale=0, pk_replay=0, pk_malformed=0, pk_unverified=0)
        rows.append(row)
    pd.DataFrame(rows).to_csv(path, index=False)


class TestLogic(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = os.path.join(self.tmp.name, "log.csv")

    def tearDown(self):
        self.tmp.cleanup()

    def test_legacy_format_is_filled_in(self):
        make_log(self.p, legacy_format=True)
        df = load_log(self.p)
        for c in ("layers", "ml_p", "kf_nis", "pk_bad_sig", "auth_mode", "rejected", "attack"):
            self.assertIn(c, df.columns)
        self.assertEqual(df["layers"].eq("").all(), True)
        self.assertEqual(int(df["attack"].sum()), 23)             # 16 s spoofing + 7 s jamming

    def test_missing_or_broken_file_gives_empty_frame(self):
        self.assertTrue(load_log(os.path.join(self.tmp.name, "nope.csv")).empty)
        open(self.p, "w").write("garbage,only\n")
        self.assertTrue(load_log(self.p).empty)

    def test_risk_is_low_when_normal_and_high_during_attacks(self):
        make_log(self.p, signed=True); df = load_log(self.p); r = risk_series(df)
        self.assertLess(r[df.t.between(5, 30)].max(), 25)
        self.assertGreaterEqual(r[df.t.between(40, 55)].min(), 99)
        self.assertGreaterEqual(r[df.t.between(80, 86)].min(), 90)
        self.assertGreaterEqual(r[df.t.between(100, 103)].min(), 100)               # rejected forged packets count
        self.assertEqual(risk_level(10)[0], "LOW"); self.assertEqual(risk_level(95)[0], "CRITICAL")

    def test_episodes_find_spoofing_jamming_and_forged_packets(self):
        make_log(self.p, signed=True); ep = attack_episodes(load_log(self.p))
        self.assertEqual(list(ep["type"]), ["SPOOFING", "JAMMING", "FORGED PACKETS (rejected)"])
        self.assertEqual(list(ep["seconds"]), [16, 7, 4])
        self.assertIn("rules", ep.loc[0, "caught by"]); self.assertIn("signature", ep.loc[2, "caught by"])
        self.assertEqual(ep.loc[0, "max GPS error (m)"], 990.0)
        self.assertEqual(ep.loc[0, "attacker mode"], "forged_jump")

    def test_short_quiet_gaps_do_not_split_an_episode(self):
        make_log(self.p); df = load_log(self.p)
        df.loc[df.t.isin([45, 46]), "status"] = "NORMAL"                              # a 2 s flicker inside the attack
        self.assertEqual(len(attack_episodes(df)), 2)

    def test_close_attacks_merge_into_one_mixed_episode(self):
        make_log(self.p); df = load_log(self.p)
        df.loc[df.t.between(56, 79), ["status", "attacker_mode"]] = ["NORMAL", "normal"]
        ep = attack_episodes(df, gap_s=30)                                           # spoofing at 40-55 and jamming at 80-86 are 24 s apart
        self.assertEqual(list(ep["type"]), ["SPOOFING + JAMMING"])
        self.assertEqual(ep.loc[0, "attacker mode"], "forged_jump, jam")

    def test_ongoing_episode_is_marked(self):
        make_log(self.p, n=50); ep = attack_episodes(load_log(self.p))
        self.assertTrue(ep.loc[len(ep) - 1, "ongoing"])

    def test_layer_lights(self):
        make_log(self.p, signed=True)
        df = load_log(self.p)
        states = {s["name"]: s for s in layer_states(df.iloc[:30])}
        self.assertTrue(all(states[n]["state"] == "ok" for n in ("Signature (HMAC)", "Rules (20 m/s, 30 m)", "Kalman + chi-square", "ML arbiter", "Jamming / no fix")))
        s = {x["name"]: x["state"] for x in layer_states(df.iloc[:50])}
        self.assertEqual((s["Rules (20 m/s, 30 m)"], s["Kalman + chi-square"], s["ML arbiter"]), ("alert", "alert", "alert"))
        self.assertEqual({x["name"]: x["state"] for x in layer_states(df.iloc[:102])}["Signature (HMAC)"], "alert")
        self.assertEqual({x["name"]: x["state"] for x in layer_states(df.iloc[:84])}["Jamming / no fix"], "alert")
        self.assertEqual({x["name"]: x["state"] for x in layer_states(df.iloc[:21])}["ML arbiter"], "warn")   # veto at t = 20

    def test_lights_for_a_legacy_detector(self):
        make_log(self.p, legacy_format=True)
        s = {x["name"]: x["state"] for x in layer_states(load_log(self.p).iloc[:30])}
        self.assertEqual((s["Signature (HMAC)"], s["ML arbiter"]), ("off", "off"))

    def test_map_view_fits_a_kilometre(self):
        lat, lon, zoom = map_view([17.385, 17.394], [78.4867, 78.4867])
        self.assertAlmostEqual(lat, 17.3895, places=3)
        self.assertTrue(14 <= zoom <= 17, zoom)                   # ~1 km across a ~900 px map
        self.assertEqual(map_view([], [])[2], 14)

    def test_beep_is_a_valid_wav_and_summary_mentions_episodes(self):
        with wave.open(io.BytesIO(beep_wav()), "rb") as w:
            self.assertEqual((w.getnchannels(), w.getsampwidth()), (1, 2)); self.assertGreater(w.getnframes(), 1000)
        make_log(self.p, signed=True); df = load_log(self.p)
        txt = summary_text(df, attack_episodes(df), "x.csv")
        self.assertIn("attack episodes: 3", txt); self.assertIn("SPOOFING", txt)


class TestPage(unittest.TestCase):
    """Runs the real Streamlit page headlessly (no browser) and checks that it renders without errors."""

    def run_page(self, **kw):
        from streamlit.testing.v1 import AppTest
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "log.csv")
            if kw.pop("empty", False):
                open(p, "w").close()
            else:
                make_log(p, **kw)
            os.environ["GPS_LOG_FILE"], os.environ["GPS_DASH_NO_REFRESH"] = p, "1"
            at = AppTest.from_file(os.path.join(ROOT, "laptop_a", "dashboard.py"), default_timeout=60).run()
            os.environ.pop("GPS_LOG_FILE"); os.environ.pop("GPS_DASH_NO_REFRESH")
            return at

    def test_page_renders_with_a_signed_log(self):
        at = self.run_page(signed=True)
        self.assertEqual(len(at.exception), 0, [e.value for e in at.exception])
        self.assertGreaterEqual(len(at.metric), 15)
        self.assertTrue(any("Attack history" in s.value for s in at.subheader))
        self.assertTrue(any("Signed GPS packets" in s.value for s in at.subheader))

    def test_page_renders_with_a_legacy_detector_log(self):
        at = self.run_page(legacy_format=True)
        self.assertEqual(len(at.exception), 0, [e.value for e in at.exception])
        self.assertFalse(any("Signed GPS packets" in s.value for s in at.subheader))

    def test_page_waits_politely_when_there_is_no_data(self):
        at = self.run_page(empty=True)
        self.assertEqual(len(at.exception), 0)
        self.assertTrue(any("Waiting for data" in w.value for w in at.warning))


if __name__ == "__main__":
    unittest.main(verbosity=2)