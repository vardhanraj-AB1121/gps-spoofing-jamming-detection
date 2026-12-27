# GPS_Live_Demo/core/detector_core.py
# Pure detection logic: NO sockets, NO sleeping, NO printing.
# The same class is used by the live demo, the tests, and (later) the evaluation and replay scripts.
from dataclasses import dataclass, field
from typing import Optional, Dict, List, Set, Tuple
from geopy.distance import geodesic
import config as cfg


def dist_m(a, b):
    return geodesic(a, b).meters


@dataclass
class DetectorConfig:
    speed_threshold: float = cfg.SPEED_THRESHOLD
    pos_threshold: float = cfg.POS_THRESHOLD
    no_fix_limit: int = cfg.NO_FIX_LIMIT
    recovery_seconds: int = cfg.RECOVERY_SECONDS
    dt: float = cfg.TICK_SECONDS
    ins_correct_gap: float = 10.0       # trust GPS to correct INS only below this gap (m)


@dataclass
class Context:
    """Everything a detection layer may look at in one time step."""
    t: int
    fix: Optional[dict]                 # {"lat","lon","speed"} or None (no GPS fix)
    prev_fix: Optional[Tuple[float, float]]
    ins_lat: float
    ins_lon: float
    ins_speed: float
    dt: float
    ins_heading: Optional[float] = None
    metrics: Dict = field(default_factory=dict)     # metrics of the layers that already ran this step
    context: Optional[dict] = None                  # optional signal-quality info (C/N0, satellites, AGC)


@dataclass
class StepResult:
    t: int
    status: str                         # NORMAL | SPOOFING | JAMMING | RECOVERING
    source: str                         # "GPS+INS" | "INS ONLY"
    flags: List[str]                    # which attacks were flagged this step
    layers: Dict[str, List[str]]        # which layer raised which flag
    metrics: Dict[str, Optional[float]] # gps_speed_calc, speed_gap, pos_gap, ...
    correct_ins: bool                   # caller should pull INS towards this (trusted) GPS fix

    @property
    def attack(self):
        return bool(self.flags)


class RuleLayer:
    """Layer 1: the fixed-threshold rules from our abstract (+ position-gap rule for slow drift)."""
    name = "rules"

    def __init__(self, c: DetectorConfig):
        self.c = c
        self.no_fix = 0

    def check(self, ctx: Context):
        flags: Set[str] = set()
        m: Dict[str, Optional[float]] = dict(gps_speed_calc=None, gps_speed_reported=None,
                                              speed_gap=None, pos_gap=None)
        if ctx.fix is None:
            self.no_fix += 1
            if self.no_fix >= self.c.no_fix_limit:
                flags.add("JAMMING")
            return flags, m
        self.no_fix = 0
        cur = (ctx.fix["lat"], ctx.fix["lon"])
        pos_gap = dist_m(cur, (ctx.ins_lat, ctx.ins_lon))
        m["pos_gap"] = pos_gap
        m["gps_speed_reported"] = ctx.fix["speed"]
        if ctx.prev_fix:
            m["gps_speed_calc"] = dist_m(ctx.prev_fix, cur) / ctx.dt
            m["speed_gap"] = abs(m["gps_speed_calc"] - ctx.ins_speed)
        rep_gap = abs(ctx.fix["speed"] - ctx.ins_speed)
        if ((m["speed_gap"] is not None and m["speed_gap"] > self.c.speed_threshold)
                or rep_gap > self.c.speed_threshold or pos_gap > self.c.pos_threshold):
            flags.add("SPOOFING")
        return flags, m


class Detector:
    """Runs all detection layers, then makes the decision (GPS+INS or INS ONLY, recovery)."""

    def __init__(self, config: Optional[DetectorConfig] = None, layers=None, arbiter=None):
        self.c = config or DetectorConfig()
        self.layers = layers if layers is not None else [RuleLayer(self.c)]
        self.arbiter = arbiter                  # optional ML arbiter (can veto / add alarms)
        self.last_ctx = None
        self.t = 0
        self.prev_fix = None
        self.clean = 0
        self.source = "GPS+INS"
        self.status = "NORMAL"

    def step(self, fix: Optional[dict], ins_lat: float, ins_lon: float, ins_speed: float,
             ins_heading: Optional[float] = None, context: Optional[dict] = None) -> StepResult:
        self.t += 1
        ctx = Context(self.t, fix, self.prev_fix, ins_lat, ins_lon, ins_speed, self.c.dt, ins_heading, context=context)
        self.last_ctx = ctx

        flags: Set[str] = set()
        metrics: Dict[str, Optional[float]] = {}
        by_layer: Dict[str, List[str]] = {}
        for layer in self.layers:
            f, m = layer.check(ctx)
            flags |= f
            metrics.update(m)
            ctx.metrics.update(m)
            if f:
                by_layer[layer.name] = sorted(f)
        if self.arbiter is not None:             # ML arbiter: may veto a Kalman-only alarm, or add one
            flags, by_layer = self.arbiter.decide(ctx, by_layer, flags, metrics)
        self.prev_fix = (fix["lat"], fix["lon"]) if fix else None

        # ---- decision engine ----
        correct_ins = False
        if "JAMMING" in flags:
            self.status, self.source, self.clean = "JAMMING", "INS ONLY", 0
        elif "SPOOFING" in flags:
            self.status, self.source, self.clean = "SPOOFING", "INS ONLY", 0
        elif fix is not None:
            self.clean += 1
            if self.source == "INS ONLY":
                if self.clean >= self.c.recovery_seconds:
                    self.source, self.status = "GPS+INS", "NORMAL"
                else:
                    self.status = "RECOVERING"
            else:
                self.status = "NORMAL"
            pg = metrics.get("pos_gap")
            if pg is not None and pg < self.c.ins_correct_gap:
                correct_ins = True

        return StepResult(self.t, self.status, self.source, sorted(flags), by_layer, metrics, correct_ins)


def make_detector(use_kalman: bool = True, use_ml: bool = False, config: Optional[DetectorConfig] = None,
                  ml_dir: Optional[str] = None) -> Detector:
    """Detector with layer 1 (rules), optionally layer 2 (Kalman + chi-square tests) and the ML arbiter."""
    c = config or DetectorConfig()
    layers = [RuleLayer(c)]
    if use_kalman:
        from core.kalman_layer import KalmanLayer
        layers.append(KalmanLayer())
    arbiter = None
    if use_ml:
        from ml.arbiter import MLArbiter
        arbiter = MLArbiter(ml_dir)
    return Detector(c, layers, arbiter)