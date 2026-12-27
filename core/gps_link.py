# GPS_Live_Demo/core/gps_link.py
# The "GPS link": signed fixes from a satellite-source model -> receiver front end (verify, choose a fix).
# Used by the live programs (over UDP) and by the offline evaluation (in memory), so both behave identically.
import json, socket, threading, time
from collections import Counter
from dataclasses import dataclass, field
from typing import Optional, List
from core.auth import Verifier, Verdict, make_fix_packet, parse_packet

COLLECT_DELAY_S = 0.35        # the receiver collects the packets of one second this long after the genuine fix was sent


@dataclass
class Arrival:
    t_ms: float
    raw: bytes
    addr: str = "local"       # "local" = the genuine source inside Laptop A


@dataclass
class TickReport:
    fix: Optional[dict]                   # the fix handed to the detector (None = no usable fix)
    counts: dict = field(default_factory=dict)
    source_addr: str = ""                 # who sent the chosen fix
    attacker_mode: str = ""               # log-only label that attacker packets carry (never used for decisions)
    rejected_addrs: dict = field(default_factory=dict)   # sender address -> number of rejected packets

    @property
    def rejected(self):
        return sum(self.counts.get(k, 0) for k in ("bad_signature", "stale", "replay", "malformed"))


class SatelliteSource:
    """Signs the genuine GPS fix of every second (this models the authenticated navigation message)."""

    def __init__(self, key, start_seq=1):
        self.key, self.seq = key, start_seq

    def packet(self, fix, ts_ms):
        raw = make_fix_packet(self.seq, ts_ms, fix["lat"], fix["lon"], fix["speed"], self.key)
        self.seq += 1
        return raw


class ReceiverFrontEnd:
    """auth_enabled=True : only packets with a valid signature, fresh timestamp and unused sequence number can become the fix.
       auth_enabled=False: legacy GPS - every well-formed fix packet is trusted (this is what spoofers exploit).
       Among acceptable packets the LAST arrival wins (a spoofer that answers the real signal overpowers it)."""

    def __init__(self, key, auth_enabled=True, max_age_s=2.0):
        self.auth_enabled = auth_enabled
        self.verifier = Verifier(key, max_age_s=max_age_s)
        self.totals = Counter()

    def process(self, arrivals: List[Arrival], now_ms) -> TickReport:
        counts, chosen, label, bad = Counter(), None, "", Counter()
        for a in sorted(arrivals, key=lambda x: x.t_ms):
            pkt = parse_packet(a.raw)
            if pkt is None or pkt.get("type") != "fix":
                counts["malformed"] += 1; bad[a.addr] += 1
                continue
            if self.auth_enabled:
                v = self.verifier.verify(pkt, now_ms)
                counts[v.value] += 1
                ok = v is Verdict.OK
                if not ok:
                    bad[a.addr] += 1
            else:
                try:
                    float(pkt["lat"]); float(pkt["lon"]); float(pkt["speed"])
                except (KeyError, TypeError, ValueError):
                    counts["malformed"] += 1
                    continue
                counts["unverified"] += 1
                ok = True
            if pkt.get("mode"):
                label = str(pkt["mode"])
            if ok:
                chosen = (pkt, a.addr)
        self.totals.update(counts)
        if chosen is None:
            return TickReport(None, dict(counts), "", label, dict(bad))
        pkt, addr = chosen
        return TickReport({"lat": float(pkt["lat"]), "lon": float(pkt["lon"]), "speed": float(pkt["speed"])}, dict(counts), addr, label, dict(bad))


class UdpInbox:
    """Live receiver socket: collects fix packets (and 'jam' heartbeats) that reach Laptop A."""

    def __init__(self, port, jam_timeout_s=3.0):
        self.port, self.jam_timeout = port, jam_timeout_s
        self._lock = threading.Lock()
        self._arrivals: List[Arrival] = []
        self._jam_until = 0.0
        self._blocked = {}
        self._sock = None

    def start(self):
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.bind(("0.0.0.0", self.port))
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while True:
            raw, addr = self._sock.recvfrom(4096)
            now = time.time()
            ip = addr[0]
            with self._lock:
                if self._blocked.get(ip, 0) > now:
                    continue                                  # blocked attacker: dropped before any processing
            p = parse_packet(raw)
            if p is not None and p.get("type") == "jam":     # physical-layer jamming: no cryptography can stop it
                with self._lock:
                    self._jam_until = now + self.jam_timeout
                continue
            with self._lock:
                self._arrivals.append(Arrival(now * 1000.0, raw, ip))

    def add_local(self, raw, t_ms):
        with self._lock:
            self._arrivals.append(Arrival(t_ms, raw, "local"))

    def drain(self):
        with self._lock:
            out, self._arrivals = self._arrivals, []
        return out

    def jam_active(self):
        with self._lock:
            return time.time() < self._jam_until

    def block(self, ip, seconds):
        with self._lock:
            self._blocked[ip] = time.time() + seconds

    def is_blocked(self, ip):
        with self._lock:
            return self._blocked.get(ip, 0) > time.time()