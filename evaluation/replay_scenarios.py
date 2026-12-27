# GPS_Live_Demo/evaluation/replay_scenarios.py
# Scenarios built from REAL tracks: random track, random window, then the same attack types as before.
import math, random
from dataclasses import dataclass
import numpy as np
import pandas as pd
from evaluation.scenarios import Scenario, DEFAULT_RANGES, KINDS
from replay.tracks import to_enu

GLITCH_M = 20.0       # a recorded GPS fix further than this from the reference path counts as a real GPS fault


@dataclass
class ReplayScenario(Scenario):
    source: str = ""
    track_id: str = ""
    offset: int = 0
    gps_mode: str = "synthetic"
    speed_class: str = ""
    device: str = ""
    max_raw_err: float = 0.0


def raw_error(track):
    """Distance (m) between the recorded GPS and the reference path, per second."""
    if track.lat_raw is None:
        return np.zeros(len(track))
    e, n = to_enu(track.lat_raw, track.lon_raw, track.lat_ref[0], track.lon_ref[0])
    er, nr = to_enu(track.lat_ref, track.lon_ref, track.lat_ref[0], track.lon_ref[0])
    return np.hypot(e - er, n - nr)


def generate_replay_scenarios(tracks, trials_per_kind=100, duration=150, seed=2026, ranges=None,
                              windows="clean", kinds=KINDS):
    """windows='clean': only windows without real GPS faults; 'all': any window (real glitches included)."""
    r = dict(DEFAULT_RANGES)
    if ranges:
        r.update(ranges)
    rng = random.Random(seed)
    pool = [t for t in tracks if len(t) >= duration + 2]
    if not pool:
        return []
    weights = [len(t) for t in pool]
    err_cache = {}
    out, tid = [], 0
    for kind in kinds:
        for _ in range(trials_per_kind):
            tr, off, mx = None, 0, 0.0
            for _try in range(200):
                tr = rng.choices(pool, weights)[0]
                off = rng.randrange(0, len(tr) - duration - 1)
                if tr.track_id not in err_cache:
                    err_cache[tr.track_id] = raw_error(tr)
                mx = float(err_cache[tr.track_id][off:off + duration + 1].max())
                if windows == "all" or mx <= GLITCH_M:
                    break
            else:
                continue                                # could not find a clean window (very unlikely)
            tid += 1
            u = lambda key: rng.uniform(*r[key])
            sc = ReplayScenario(
                trial_id=tid, kind=kind, seed=rng.randrange(2 ** 31), duration=duration, start=0, end=0,
                vehicle_speed=float(np.median(tr.speed[off:off + duration])), vehicle_turn=0.0, vehicle_heading=0.0,
                gps_noise=u("gps_noise"), ins_speed_noise=u("ins_speed_noise"), ins_heading_noise=u("ins_heading_noise"),
                source=tr.source, track_id=tr.track_id, offset=off, gps_mode=tr.gps_mode, speed_class=tr.speed_class,
                device=tr.meta.get("phone", tr.meta.get("mode", "")), max_raw_err=mx)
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