# GPS_Live_Demo/tests/test_replay.py
# Run from the project folder:   python tests/test_replay.py        (uses small synthetic files, not your datasets)
import os, sys, math, random, tempfile, unittest, datetime
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import numpy as np
import pandas as pd
from core.sim import INS
from core.detector_core import dist_m
from replay.tracks import build_track
from replay.geolife import load_geolife_tracks, read_plt
from replay.phones import gps_ms_to_unix_s, load_phone_tracks, parse_gnsslog, imu_features
from replay.sim import ReplayVehicle, ReplayGPSReceiver
from evaluation.replay_scenarios import generate_replay_scenarios, raw_error, GLITCH_M
from evaluation.replay_runner import run_replay_trial, fault_split
from evaluation.runner import MODES, summarise


def write_plt(path, n=420, lat0=39.9, lon0=116.3, speed=10.0):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    t0 = datetime.datetime(2009, 5, 1, 8, 0, 0)
    with open(path, "w") as f:
        f.write("Geolife trajectory\nWGS 84\nAltitude is in Feet\nReserved 3\n0,2,255,My Track,0,0,2,8421376\n0\n")
        for i in range(n):
            lat = lon0 * 0 + lat0 + i * speed / 111320.0
            ts = t0 + datetime.timedelta(seconds=i)
            f.write(f"{lat:.6f},{lon0:.6f},0,100,40000.0,{ts:%Y-%m-%d},{ts:%H:%M:%S}\n")


class TestLoaders(unittest.TestCase):
    def test_gnsslog_parser_survives_corrupt_lines(self):
        lines = ["UncalGyro,1600000000000,0,0.1", "UncalGyro,1600000000100,0,0.0,0.0,0.5,0,0,0",   # truncated + valid
                 "OrientationDeg,1600", "OrientationDeg,1600000000100,0,45,0,0",
                 "UncalAccel,abc,0,1,2,3", "UncalAccel,1600000000100,0,3.0,4.0,0.0,0,0,0",
                 "Raw,1600000000100,0,18", "garbage line", ""]
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
            f.write("\n".join(lines) + "\n")
            path = f.name
        log = parse_gnsslog(path)
        os.unlink(path)
        self.assertEqual((len(log["gyro_t"]), len(log["orient_t"]), len(log["acc_t"]), len(log["raw_t"])), (1, 1, 1, 0))

    def test_gps_time_conversion(self):
        d = datetime.datetime.fromtimestamp(float(gps_ms_to_unix_s(1273608785432)), datetime.timezone.utc)
        self.assertEqual((d.year, d.month, d.day), (2020, 5, 15))

    def test_geolife_loader(self):
        with tempfile.TemporaryDirectory() as ds:
            write_plt(os.path.join(ds, "geolife", "Data", "000", "Trajectory", "a.plt"))
            t, lat, lon = read_plt(os.path.join(ds, "geolife", "Data", "000", "Trajectory", "a.plt"))
            self.assertEqual(len(t), 420)
            self.assertAlmostEqual(t[-1] - t[0], 419, places=3)
            tracks = load_geolife_tracks(ds, log=lambda *_: None)
            self.assertEqual(len(tracks), 1)
            tr = tracks[0]
            self.assertEqual(tr.speed_class, "fast")
            self.assertAlmostEqual(float(np.median(tr.speed_b)), 10.0, delta=0.3)
            self.assertEqual(tr.gps_mode, "synthetic")

    def test_phone_baseline_keeps_real_glitch_but_reference_does_not(self):
        with tempfile.TemporaryDirectory() as ds:
            os.makedirs(os.path.join(ds, "smartphone_decimeter"))
            ms0 = 1273608785432
            rows = []
            for i in range(400):
                lat = 37.4 + i * 8.0 / 111320.0
                if i == 200:
                    lat += 500.0 / 111320.0                    # a 500 m GPS glitch
                rows.append(dict(collectionName="c1", phoneName="Pixel4", millisSinceGpsEpoch=ms0 + 1000 * i, latDeg=lat, lngDeg=-122.08))
            pd.DataFrame(rows).to_csv(os.path.join(ds, "smartphone_decimeter", "baseline_locations_test.csv"), index=False)
            tracks = load_phone_tracks(ds, log=lambda *_: None)
            self.assertEqual(len(tracks), 1)
            tr = tracks[0]
            self.assertEqual(tr.gps_mode, "real")
            # the recorded fix is kept as recorded (resampling spreads one glitch over two grid seconds) ...
            self.assertGreater(raw_error(tr).max(), 200)
            self.assertGreater(raw_error(tr).max(), GLITCH_M)
            self.assertLess(float(tr.speed_b.max()), 40.0)             # ... while the reference path is glitch-free

    def test_gnsslog_parser_and_alignment(self):
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
            f.write("# header\n")
            for i in range(10):
                ms = 1_600_000_000_000 + i * 100
                f.write(f"OrientationDeg,{ms},0,{90 + i},0,0\n")
                f.write(f"UncalGyro,{ms},0,0.0,0.0,{0.1 * i},0,0,0\n")
                f.write(f"UncalAccel,{ms},0,3.0,4.0,0.0,0,0,0\n")
            raw = ["Raw", "1600000000100", "0", "18", "", "0", "0", "0", "0", "0", "0", "5", "0", "0", "0", "0", "30.5"] + ["0"] * 12 + ["-55.0"] + ["0"] * 7
            f.write(",".join(raw) + "\n")
            path = f.name
        log = parse_gnsslog(path)
        os.unlink(path)
        self.assertEqual(len(log["orient_t"]), 10)
        self.assertAlmostEqual(float(log["acc_n"][0]), 5.0)
        self.assertEqual(float(log["cn0"][0]), 30.5)
        self.assertEqual(float(log["agc"][0]), -55.0)
        feats = imu_features(np.array([1_600_000_000.0, 1_600_000_001.0, 1_600_000_005.0]), log)
        self.assertAlmostEqual(float(feats["accel_mean"][0]), 5.0)       # samples are binned to the nearest second
        self.assertTrue(np.isnan(feats["accel_mean"][2]))                # no samples near this second


def make_track(n=3000, glitch_at=None, mode="real"):
    t = np.arange(n, dtype=float)
    lat = 39.9 + 0.0004 * t              # ~ 44 m/s north, hundreds of km from where the track starts
    lon = 116.3 + 0.0001 * t
    rng = np.random.default_rng(0)
    lat_n = lat + rng.normal(0, 1.5 / 111320, n)
    lon_n = lon + rng.normal(0, 1.5 / 85000, n)
    if glitch_at is not None:
        lat_n[glitch_at] += 300 / 111320
    return build_track("phone", "fx", t, lat_n, lon_n, mode, clean_raw=False)


class TestReplay(unittest.TestCase):
    def test_ins_follows_reference_far_from_the_start_of_a_long_track(self):
        tr = make_track()
        veh = ReplayVehicle(tr, 2800)
        ins = INS(rng=random.Random(1), lat=veh.lat, lon=veh.lon, speed=veh.speed, heading=veh.heading, speed_noise=0, heading_noise=0)
        for _ in range(100):
            veh.step(); ins.step(veh)
        self.assertLess(dist_m((ins.lat, ins.lon), (veh.lat, veh.lon)), 1.0)   # regression test for the flat-earth scale bug

    def test_real_receiver_replays_the_recorded_fix(self):
        tr = make_track(glitch_at=100)
        veh = ReplayVehicle(tr, 99); veh.step()
        fix = ReplayGPSReceiver(real=True).get_fix(veh, {})
        self.assertGreater(dist_m((fix["lat"], fix["lon"]), (veh.lat, veh.lon)), 250)      # the glitch is replayed
        self.assertIsNone(ReplayGPSReceiver(real=True).get_fix(veh, {"jam": True}))

    def test_clean_windows_avoid_glitches_and_scenarios_are_reproducible(self):
        tr = make_track(glitch_at=500)
        a = generate_replay_scenarios([tr], 10, 150, seed=3, windows="clean", kinds=["normal"])
        b = generate_replay_scenarios([tr], 10, 150, seed=3, windows="clean", kinds=["normal"])
        self.assertEqual([s.to_dict() for s in a], [s.to_dict() for s in b])
        for s in a:
            self.assertFalse(s.offset <= 500 <= s.offset + 150)
            self.assertLessEqual(s.max_raw_err, GLITCH_M)

    def test_replay_trial_detects_a_jump_and_has_no_false_alarm(self):
        tr = make_track()
        sc = generate_replay_scenarios([tr], 1, 120, seed=5, kinds=["jump"])[0]
        steps = run_replay_trial(sc, tr, MODES["rules+kalman"])
        row = summarise(sc, steps); row.update(fault_split(sc, steps))
        self.assertTrue(row["detected"]); self.assertEqual(row["delay"], 0)
        self.assertEqual(row["false_alarm_steps"], 0)
        self.assertLess(row["nav_err_mean"], 15)

    def test_attack_free_replay_runs_cleanly(self):
        tr = make_track()
        for sc in generate_replay_scenarios([tr], 5, 120, seed=7, kinds=["normal"]):
            row = summarise(sc, run_replay_trial(sc, tr, MODES["rules+kalman"]))
            self.assertEqual(row["false_alarm_steps"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)