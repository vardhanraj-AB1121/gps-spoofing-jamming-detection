# GPS_Live_Demo/evaluation/replay_runner.py
import random
from core.sim import INS
from core.detector_core import dist_m
from evaluation.scenarios import TRUTH_LABEL
from evaluation.replay_scenarios import GLITCH_M
from replay.sim import ReplayVehicle, ReplayGPSReceiver, context_at


def run_replay_trial(sc, track, detector_factory):
    rng = random.Random(sc.seed)
    veh = ReplayVehicle(track, sc.offset)
    ins = INS(rng=rng, lat=veh.lat, lon=veh.lon, speed=veh.speed, heading=veh.heading,
              speed_noise=sc.ins_speed_noise, heading_noise=sc.ins_heading_noise)
    gps = ReplayGPSReceiver(rng=rng, noise_m=sc.gps_noise, real=(sc.gps_mode == "real"))
    det = detector_factory()
    truth_attack = TRUTH_LABEL[sc.kind]
    steps = []
    for k in range(1, sc.duration + 1):
        veh.step()
        ins.step(veh)
        in_attack = sc.kind != "normal" and sc.start <= k <= sc.end
        fix = gps.get_fix(veh, sc.attack_at(k - sc.start + 1) if in_attack else {})
        res = det.step(fix, ins.lat, ins.lon, ins.speed, ins.heading, context_at(track, veh.i))
        if res.correct_ins:
            ins.correct(fix["lat"], fix["lon"])
        gps_err = dist_m((fix["lat"], fix["lon"]), (veh.lat, veh.lon)) if fix else None
        nav_err = dist_m((ins.lat, ins.lon), (veh.lat, veh.lon))
        raw_err = dist_m((veh.raw_lat, veh.raw_lon), (veh.lat, veh.lon)) if veh.raw_lat is not None else 0.0
        pred = "JAMMING" if "JAMMING" in res.flags else ("SPOOFING" if res.flags else "NORMAL")
        steps.append(dict(k=k, truth=truth_attack if in_attack else "NORMAL", pred=pred, source=res.source,
                          gps_err=gps_err, nav_err=nav_err, layers="+".join(res.layers.keys()), raw_err=raw_err))
    return steps


def fault_split(sc, steps):
    """Alarms in attack-free time, split by whether the recorded GPS was genuinely faulty (> GLITCH_M) at that second."""
    free = [s for s in steps if s["truth"] == "NORMAL" and (sc.kind == "normal" or s["k"] < sc.start)]
    return dict(glitch_seconds=sum(1 for s in free if s["raw_err"] > GLITCH_M),
                alarms_with_good_gps=sum(1 for s in free if s["pred"] != "NORMAL" and s["raw_err"] <= GLITCH_M),
                alarms_on_gps_fault=sum(1 for s in free if s["pred"] != "NORMAL" and s["raw_err"] > GLITCH_M))