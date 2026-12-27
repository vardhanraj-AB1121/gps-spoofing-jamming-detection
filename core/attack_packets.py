# GPS_Live_Demo/core/attack_packets.py
# What the attacker laptop does with the GPS signals it can receive ("eavesdrop"), for each attack mode.
# Shared by the live attacker (laptop_b/attacker_signed.py) and the offline evaluation, so both behave identically.
from collections import deque
from core.auth import make_fix_packet, parse_packet
from core.sim import offset

MODES = {
    1: "normal",            # only listens
    2: "forged_jump",       # fake fix 990 m away, NO valid signature
    3: "forged_drift",      # fake fix slowly pulled away, no valid signature
    4: "forged_speed",      # fake speed +50 m/s, no valid signature
    5: "jam",               # drowns the real signal (physical layer)
    6: "replay_old",        # re-sends genuine signed packets from 10 s ago
    7: "stolen_jump",       # attacker HAS the key: validly signed fake fix 990 m away
    8: "stolen_drift",      # attacker HAS the key: validly signed, slowly drifting fake fix
    9: "meaconing",         # jam + re-send the previous genuine signed packet (delay stays inside the freshness window)
}
GUESS_KEY = b"attacker-guess-not-the-real-key"
SEQ_SPACE = 1_000_000        # a key-holding attacker uses its own sequence numbers


class SignedAttacker:
    def __init__(self, stolen_key=None, guess_key=GUESS_KEY):
        self.stolen_key, self.guess_key = stolen_key, guess_key
        self.mode = "normal"
        self.t0_ms = None                        # timestamp of the first genuine packet after the mode was set
        self.history = deque(maxlen=40)          # genuine packets eavesdropped so far: (parsed dict, raw bytes)
        self.counter = 0

    def set_mode(self, mode, now_ms=None):
        self.mode, self.t0_ms, self.counter = mode, None, 0

    def jam_active(self):
        return self.mode in ("jam", "meaconing")

    def on_genuine(self, raw, now_ms):
        """Called when the attacker receives a genuine packet.  Returns a list of (delay_ms, raw_bytes) to transmit."""
        pkt = parse_packet(raw)
        if pkt is None:
            return []
        self.history.append((pkt, raw))
        self.counter += 1
        if self.t0_ms is None:
            self.t0_ms = pkt["ts"]
        k = int(round((pkt["ts"] - self.t0_ms) / 1000.0)) + 1      # seconds since the attack began (uses the victim's own clock)
        m = self.mode
        if m in ("forged_jump", "stolen_jump", "forged_drift", "stolen_drift", "forged_speed"):
            if "jump" in m:
                north, east, dv = 700.0, 700.0, 0.0
            elif "drift" in m:
                north, east, dv = 1.5 * k, 3.0 * k, 0.0
            else:
                north, east, dv = 0.0, 0.0, 50.0
            lat, lon = offset(pkt["lat"], pkt["lon"], north, east)
            if m.startswith("stolen") and self.stolen_key:
                out = make_fix_packet(pkt["seq"] + SEQ_SPACE, pkt["ts"] + 5, lat, lon, pkt["speed"] + dv, self.stolen_key, {"mode": m})
            else:
                out = make_fix_packet(pkt["seq"], pkt["ts"] + 5, lat, lon, pkt["speed"] + dv, self.guess_key, {"mode": m})
            return [(5, out)]
        if m == "replay_old" and len(self.history) > 10:
            return [(5, self._tag(self.history[-11][1], m))]
        if m == "meaconing" and len(self.history) > 1:
            return [(5, self._tag(self.history[-2][1], m))]
        return []

    @staticmethod
    def _tag(raw, mode):
        """Add the log-only 'mode' label.  The signature does not cover it, so the packet stays valid."""
        p = parse_packet(raw)
        p["mode"] = mode
        import json
        return json.dumps(p, separators=(",", ":")).encode("utf-8")