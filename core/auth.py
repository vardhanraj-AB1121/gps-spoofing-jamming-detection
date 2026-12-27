# GPS_Live_Demo/core/auth.py
# HMAC-SHA256 signing and verification of GPS fix packets (pure functions, no network).
#
# A genuine GPS fix is sent as a JSON packet:  {"v":1, "type":"fix", "seq":N, "ts":unix_ms, "lat":..., "lon":..., "speed":..., "sig":"<hex>"}
# The signature covers  version | seq | ts | lat | lon | speed  and needs the secret key.
# The receiver rejects a packet when:  the signature is wrong (forged), the timestamp is outside the freshness window (stale / delayed),
# or the sequence number was already used (replay).  This is the same idea as Galileo's OSNMA message authentication.
import hmac, hashlib, json, os
from collections import deque
from enum import Enum

DEFAULT_KEY = "demo-shared-secret-change-me"      # demo only: set the AUTH_KEY environment variable (or config.AUTH_KEY) on Laptop A


def load_key(explicit=None):
    try:
        import config
        cfg_key = getattr(config, "AUTH_KEY", None)
    except Exception:
        cfg_key = None
    k = explicit or os.environ.get("GPS_AUTH_KEY") or cfg_key or DEFAULT_KEY
    return k.encode("utf-8") if isinstance(k, str) else k


def canonical(seq, ts, lat, lon, speed, v=1):
    return f"{v}|{int(seq)}|{int(ts)}|{float(lat):.7f}|{float(lon):.7f}|{float(speed):.3f}".encode("ascii")


def sign(key, seq, ts, lat, lon, speed, v=1):
    return hmac.new(key, canonical(seq, ts, lat, lon, speed, v), hashlib.sha256).hexdigest()


def make_fix_packet(seq, ts_ms, lat, lon, speed, key=None, extra=None):
    """Bytes of a fix packet.  key=None -> unsigned packet (empty signature)."""
    p = {"v": 1, "type": "fix", "seq": int(seq), "ts": int(ts_ms), "lat": float(lat), "lon": float(lon),
         "speed": float(speed), "sig": sign(key, seq, ts_ms, lat, lon, speed) if key else ""}
    if extra:
        p.update(extra)
    return json.dumps(p, separators=(",", ":")).encode("utf-8")


def parse_packet(raw):
    try:
        p = json.loads(raw.decode("utf-8"))
        return p if isinstance(p, dict) else None
    except Exception:
        return None


class Verdict(str, Enum):
    OK = "ok"
    BAD_SIG = "bad_signature"
    STALE = "stale"
    REPLAY = "replay"
    MALFORMED = "malformed"


class Verifier:
    """Checks order:  format -> signature -> freshness -> replay.
    (Signature first, so an attacker cannot fill the replay memory with sequence numbers of unsigned packets.)"""

    def __init__(self, key, max_age_s=2.0, max_future_s=1.0, memory=2000):
        self.key = key
        self.max_age_ms = max_age_s * 1000.0
        self.max_future_ms = max_future_s * 1000.0
        self._order, self._seen = deque(maxlen=memory), set()

    def verify(self, pkt, now_ms):
        try:
            seq, ts = int(pkt["seq"]), int(pkt["ts"])
            lat, lon, speed, sig = float(pkt["lat"]), float(pkt["lon"]), float(pkt["speed"]), str(pkt["sig"])
            v = int(pkt.get("v", 1))
        except (KeyError, TypeError, ValueError):
            return Verdict.MALFORMED
        if not hmac.compare_digest(sign(self.key, seq, ts, lat, lon, speed, v), sig):
            return Verdict.BAD_SIG
        age = now_ms - ts
        if age > self.max_age_ms or age < -self.max_future_ms:
            return Verdict.STALE
        if seq in self._seen:
            return Verdict.REPLAY
        if len(self._order) == self._order.maxlen:
            self._seen.discard(self._order[0])
        self._order.append(seq)
        self._seen.add(seq)
        return Verdict.OK