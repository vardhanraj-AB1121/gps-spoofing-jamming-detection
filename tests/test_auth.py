# GPS_Live_Demo/tests/test_auth.py
# Run from the project folder:   python tests/test_auth.py
import os, sys, json, socket, time, random, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from core.auth import make_fix_packet, parse_packet, Verifier, Verdict, sign, load_key
from core.gps_link import SatelliteSource, ReceiverFrontEnd, Arrival, UdpInbox, COLLECT_DELAY_S
from core.attack_packets import SignedAttacker, MODES, GUESS_KEY
from core.detector_core import make_detector
from evaluation.scenarios import generate_scenarios
from evaluation.auth_sim import run_auth_trial, summarise_auth

KEY = b"unit-test-key"
FIX = {"lat": 17.3850123, "lon": 78.4867456, "speed": 14.987}


def pkt(seq=1, ts=1_000_000, key=KEY, lat=None):
    raw = make_fix_packet(seq, ts, lat if lat is not None else FIX["lat"], FIX["lon"], FIX["speed"], key)
    return parse_packet(raw)


class TestSigning(unittest.TestCase):
    def test_valid_packet_is_accepted(self):
        self.assertEqual(Verifier(KEY).verify(pkt(), 1_000_300), Verdict.OK)

    def test_signature_survives_json_round_trip_with_awkward_floats(self):
        v = Verifier(KEY)
        rng = random.Random(1)
        for i in range(200):
            raw = make_fix_packet(i, 1_000_000, rng.uniform(-80, 80), rng.uniform(-180, 180), rng.uniform(0, 60), KEY)
            self.assertEqual(v.verify(parse_packet(raw), 1_000_100), Verdict.OK)

    def test_tampered_content_is_rejected(self):
        p = pkt(); p["lat"] += 0.001
        self.assertEqual(Verifier(KEY).verify(p, 1_000_300), Verdict.BAD_SIG)

    def test_wrong_key_and_unsigned_are_rejected(self):
        self.assertEqual(Verifier(KEY).verify(pkt(key=b"other"), 1_000_300), Verdict.BAD_SIG)
        self.assertEqual(Verifier(KEY).verify(pkt(key=None), 1_000_300), Verdict.BAD_SIG)

    def test_stale_and_future_timestamps_are_rejected(self):
        v = Verifier(KEY, max_age_s=2.0, max_future_s=1.0)
        self.assertEqual(v.verify(pkt(seq=1, ts=1_000_000), 1_005_000), Verdict.STALE)
        self.assertEqual(v.verify(pkt(seq=2, ts=1_010_000), 1_000_000), Verdict.STALE)
        self.assertEqual(v.verify(pkt(seq=3, ts=1_000_000), 1_001_500), Verdict.OK)       # inside the window

    def test_replay_is_rejected(self):
        v = Verifier(KEY)
        p = pkt()
        self.assertEqual(v.verify(p, 1_000_300), Verdict.OK)
        self.assertEqual(v.verify(p, 1_000_400), Verdict.REPLAY)

    def test_forged_packet_cannot_poison_the_replay_memory(self):
        v = Verifier(KEY)
        self.assertEqual(v.verify(pkt(seq=7, key=b"forger"), 1_000_300), Verdict.BAD_SIG)
        self.assertEqual(v.verify(pkt(seq=7), 1_000_300), Verdict.OK)                       # the genuine packet with the same seq still works

    def test_malformed_packets(self):
        v = Verifier(KEY)
        self.assertEqual(v.verify({"seq": 1}, 0), Verdict.MALFORMED)
        self.assertEqual(v.verify({"seq": "x", "ts": 1, "lat": 1, "lon": 1, "speed": 1, "sig": ""}, 0), Verdict.MALFORMED)

    def test_default_key_loads(self):
        self.assertIsInstance(load_key(), bytes)


class TestFrontEnd(unittest.TestCase):
    def setUp(self):
        self.src = SatelliteSource(KEY)

    def _forged(self, key=GUESS_KEY, ts=1_000_005, seq=1):
        return make_fix_packet(seq, ts, FIX["lat"] + 0.006, FIX["lon"], FIX["speed"], key)

    def test_auth_on_ignores_the_forgery_and_uses_the_genuine_fix(self):
        fe = ReceiverFrontEnd(KEY, auth_enabled=True)
        genuine = self.src.packet(FIX, 1_000_000)
        rep = fe.process([Arrival(1_000_000, genuine), Arrival(1_000_010, self._forged(), "10.0.0.9")], 1_000_350)
        self.assertAlmostEqual(rep.fix["lat"], FIX["lat"], places=6)
        self.assertEqual(rep.rejected, 1)
        self.assertEqual(rep.rejected_addrs, {"10.0.0.9": 1})

    def test_legacy_mode_lets_the_forgery_win(self):
        fe = ReceiverFrontEnd(KEY, auth_enabled=False)
        genuine = self.src.packet(FIX, 1_000_000)
        rep = fe.process([Arrival(1_000_000, genuine), Arrival(1_000_010, self._forged(), "10.0.0.9")], 1_000_350)
        self.assertAlmostEqual(rep.fix["lat"], FIX["lat"] + 0.006, places=6)           # last arrival wins
        self.assertEqual(rep.rejected, 0)

    def test_no_packet_means_no_fix(self):
        self.assertIsNone(ReceiverFrontEnd(KEY).process([], 1_000_350).fix)

    def test_attacker_log_label_is_never_used_for_decisions(self):
        fe = ReceiverFrontEnd(KEY)
        p = parse_packet(self.src.packet(FIX, 1_000_000)); p["mode"] = "harmless_label"
        rep = fe.process([Arrival(1_000_000, json.dumps(p).encode())], 1_000_350)
        self.assertIsNotNone(rep.fix)                                                   # extra field does not break the signature
        self.assertEqual(rep.attacker_mode, "harmless_label")


class TestAttackerModes(unittest.TestCase):
    def feed(self, mode, ticks=14, stolen=True, auth=True):
        """Returns the verdict counts the receiver sees for the attacker's packets in each tick."""
        src, att = SatelliteSource(KEY), SignedAttacker(stolen_key=KEY if stolen else None)
        fe = ReceiverFrontEnd(KEY, auth_enabled=auth)
        att.set_mode(mode)
        out = []
        for k in range(1, ticks + 1):
            T = 1_000_000 + k * 1000
            g = src.packet(FIX, T)
            arrivals = [] if att.jam_active() else [Arrival(T, g)]
            arrivals += [Arrival(T + d, r, "atk") for d, r in att.on_genuine(g, T)]
            out.append(fe.process(arrivals, T + 350))
        return out

    def test_forged_modes_are_all_rejected_and_never_become_the_fix(self):
        for mode in ("forged_jump", "forged_drift", "forged_speed"):
            for rep in self.feed(mode):
                self.assertEqual(rep.counts.get("bad_signature"), 1, mode)
                self.assertNotEqual(rep.source_addr, "atk")

    def test_replay_of_old_packets_is_rejected(self):
        reps = self.feed("replay_old", ticks=20)
        late = reps[12:]
        self.assertTrue(all(r.rejected >= 1 and r.source_addr != "atk" for r in late))

    def test_stolen_key_packets_pass_the_signature_check(self):
        for mode in ("stolen_jump", "stolen_drift"):
            reps = self.feed(mode)
            self.assertTrue(all(r.counts.get("ok") == 2 and r.source_addr == "atk" for r in reps), mode)

    def test_stolen_key_attacker_without_the_key_cannot_use_those_modes(self):
        reps = self.feed("stolen_jump", stolen=False)
        self.assertTrue(all(r.counts.get("bad_signature") == 1 for r in reps))

    def test_meaconing_delay_stays_inside_the_freshness_window(self):
        reps = self.feed("meaconing", ticks=10)
        accepted_from_attacker = [r for r in reps[2:] if r.source_addr == "atk"]
        self.assertGreaterEqual(len(accepted_from_attacker), 6)                        # jam + 1 s old packet gets through

    def test_every_mode_exists(self):
        self.assertEqual(sorted(MODES), list(range(1, 10)))


class TestOfflineSimulation(unittest.TestCase):
    def trial(self, mode, auth, seed=3):
        sc = generate_scenarios(1, 130, seed, kinds=["jump"])[0]
        sc.start, sc.end, sc.vehicle_speed = 40, 80, 20.0
        steps = run_auth_trial(sc, mode, auth, lambda: make_detector(use_kalman=True), key=KEY)
        return summarise_auth(sc, mode, auth, steps)

    def test_signing_stops_forged_attacks_completely(self):
        for mode in ("forged_jump", "forged_drift", "forged_speed", "replay_old"):
            on, off = self.trial(mode, True), self.trial(mode, False)
            self.assertEqual(on["compromised_seconds"], 0, mode)
            self.assertGreater(on["rejected_seconds"], 0, mode)
            self.assertGreater(off["compromised_seconds"], 0, mode)
            self.assertTrue(off["detected_by_layers"], mode)                            # without signing the other layers still catch it

    def test_stolen_key_passes_signing_but_is_caught_by_the_layers(self):
        for mode in ("stolen_jump", "stolen_drift"):
            r = self.trial(mode, True)
            self.assertGreater(r["compromised_seconds"], 0)
            self.assertEqual(r["rejected_seconds"], 0)
            self.assertTrue(r["detected_by_layers"], mode)
            self.assertLess(r["nav_err_max"], 25.0, mode)

    def test_jamming_is_not_affected_by_signing(self):
        a, b = self.trial("jam", True), self.trial("jam", False)
        self.assertTrue(a["detected_by_layers"] and b["detected_by_layers"])
        self.assertEqual(a["rejected_seconds"], 0)

    def test_no_attack_no_false_alarms(self):
        for seed in range(4):
            r = self.trial("normal", True, seed)
            self.assertEqual(r["false_alarm_seconds"], 0)

    def test_trial_is_deterministic(self):
        self.assertEqual(self.trial("stolen_drift", True), self.trial("stolen_drift", True))


class TestUdpInbox(unittest.TestCase):
    def test_collects_fix_packets_handles_jam_and_blocks_senders(self):
        s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
        box = UdpInbox(port); box.start()
        tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        tx.sendto(make_fix_packet(1, 1000, 1.0, 2.0, 3.0, KEY), ("127.0.0.1", port))
        tx.sendto(json.dumps({"type": "jam"}).encode(), ("127.0.0.1", port))
        time.sleep(0.3)
        got = box.drain()
        self.assertEqual(len(got), 1)                                                   # the jam heartbeat is not a fix
        self.assertEqual(got[0].addr, "127.0.0.1")
        self.assertTrue(box.jam_active())
        box.block("127.0.0.1", 5)
        tx.sendto(make_fix_packet(2, 1000, 1.0, 2.0, 3.0, KEY), ("127.0.0.1", port))
        time.sleep(0.3)
        self.assertEqual(box.drain(), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)