# GPS_Live_Demo/evaluation/scenarios.py
# Random but reproducible test scenarios: vehicle, sensor noise, attack type, timing and size.
import math, random
from dataclasses import dataclass, asdict

KINDS = ["normal", "jump", "drift", "speed", "jam"]
TRUTH_LABEL = {"normal": "NORMAL", "jump": "SPOOFING", "drift": "SPOOFING", "speed": "SPOOFING", "jam": "JAMMING"}

# Every value is sampled uniformly from (low, high), except drift_rate which is log-uniform.
DEFAULT_RANGES = {
    "vehicle_speed": (8.0, 25.0),        # m/s
    "vehicle_turn": (-1.0, 1.0),         # deg/s
    "gps_noise": (1.0, 2.0),             # m (std per axis)
    "ins_speed_noise": (0.2, 0.5),       # m/s
    "ins_heading_noise": (0.3, 0.8),     # deg
    "attack_start": (30, 70),            # s
    "attack_length": (20, 60),           # s
    "jump_m": (100.0, 2000.0),           # m
    "drift_rate": (0.3, 5.0),            # m/s growth (log-uniform)
    "speed_add": (25.0, 80.0),           # m/s
    "jam_length": (5, 40),               # s
}


@dataclass
class Scenario:
    trial_id: int
    kind: str
    seed: int
    duration: int
    start: int
    end: int                  # attack window [start, end], 1-based; 0/0 for normal runs
    vehicle_speed: float
    vehicle_turn: float
    vehicle_heading: float
    gps_noise: float
    ins_speed_noise: float
    ins_heading_noise: float
    magnitude: float = 0.0    # jump: metres | drift: m/s | speed: m/s
    bearing: float = 0.0      # degrees (direction of the position shift)

    def attack_at(self, k):
        """Attack dictionary for the k-th second of the attack (k = 1, 2, ...)."""
        b = math.radians(self.bearing)
        if self.kind == "jump":
            return {"north_m": self.magnitude * math.cos(b), "east_m": self.magnitude * math.sin(b)}
        if self.kind == "drift":
            d = self.magnitude * k
            return {"north_m": d * math.cos(b), "east_m": d * math.sin(b)}
        if self.kind == "speed":
            return {"speed_add": self.magnitude}
        if self.kind == "jam":
            return {"jam": True}
        return {}

    def to_dict(self):
        return asdict(self)


def generate_scenarios(trials_per_kind=100, duration=150, seed=2026, ranges=None, kinds=KINDS):
    r = dict(DEFAULT_RANGES)
    if ranges:
        r.update(ranges)
    rng = random.Random(seed)
    out, tid = [], 0
    for kind in kinds:
        for _ in range(trials_per_kind):
            tid += 1
            u = lambda key: rng.uniform(*r[key])
            sc = Scenario(
                trial_id=tid, kind=kind, seed=rng.randrange(2 ** 31), duration=duration, start=0, end=0,
                vehicle_speed=u("vehicle_speed"), vehicle_turn=u("vehicle_turn"),
                vehicle_heading=rng.uniform(0, 360), gps_noise=u("gps_noise"),
                ins_speed_noise=u("ins_speed_noise"), ins_heading_noise=u("ins_heading_noise"))
            if kind != "normal":
                sc.start = int(u("attack_start"))
                length = int(u("jam_length")) if kind == "jam" else int(u("attack_length"))
                sc.end = min(duration, sc.start + length)
                sc.bearing = rng.uniform(0, 360)
                if kind == "jump":
                    sc.magnitude = u("jump_m")
                elif kind == "drift":
                    lo, hi = r["drift_rate"]
                    sc.magnitude = math.exp(rng.uniform(math.log(lo), math.log(hi)))
                elif kind == "speed":
                    sc.magnitude = u("speed_add")
            out.append(sc)
    return out