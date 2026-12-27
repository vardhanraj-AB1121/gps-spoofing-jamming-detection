# GPS_Live_Demo/evaluation/auth_sim.py
# Offline (no network) simulation of the signed GPS link: genuine signed fixes + an attacker with 9 possible behaviours.
import random
from core.sim import Vehicle, INS, GPSReceiver
from core.detector_core import make_detector, dist_m
from core.auth import load_key
from core.gps_link import SatelliteSource, ReceiverFrontEnd, Arrival, COLLECT_DELAY_S
from core.attack_packets import SignedAttacker

BASE_MS = 1_700_000_000_000
COMPROMISED_M = 20.0          # a fix that is this far from the truth (or this much faster) counts as "got through"


def default_detector():
    from ml.arbiter import model_available
    return make_detector(use_kalman=True, use_ml=model_available())


def run_auth_trial(sc, mode, auth_enabled, detector_factory=default_detector, key=None, max_age_s=2.0):
    rng = random.Random(sc.seed)
    key = key or load_key()
    veh = Vehicle(speed=sc.vehicle_speed, heading=sc.vehicle_heading, turn_rate=sc.vehicle_turn)
    ins = INS(rng=rng, speed=sc.vehicle_speed, heading=sc.vehicle_heading,
              speed_noise=sc.ins_speed_noise, heading_noise=sc.ins_heading_noise)
    gps = GPSReceiver(rng=rng, noise_m=sc.gps_noise)
    src, att = SatelliteSource(key), SignedAttacker(stolen_key=key)
    front, det = ReceiverFrontEnd(key, auth_enabled, max_age_s), detector_factory()
    inbox, steps = [], []
    for k in range(1, sc.duration + 1):
        veh.step(); ins.step(veh)
        T = BASE_MS + k * 1000
        if mode != "normal":
            if k == sc.start:
                att.set_mode(mode, T)
            elif k == sc.end + 1:
                att.set_mode("normal", T)
        graw = src.packet(gps.get_fix(veh, {}), T)
        if not att.jam_active():                                    # jamming drowns the genuine signal at the victim
            inbox.append(Arrival(T, graw))
        for delay, raw in att.on_genuine(graw, T):                  # the attacker hears the real signal and answers
            inbox.append(Arrival(T + delay, raw, "attacker"))
        now = T + COLLECT_DELAY_S * 1000
        ready = [a for a in inbox if a.t_ms <= now]
        inbox = [a for a in inbox if a.t_ms > now]
        rep = front.process(ready, now)
        fix = rep.fix
        res = det.step(fix, ins.lat, ins.lon, ins.speed, ins.heading)
        if res.correct_ins:
            ins.correct(fix["lat"], fix["lon"])
        used_err = dist_m((fix["lat"], fix["lon"]), (veh.lat, veh.lon)) if fix else None
        spd_err = abs(fix["speed"] - veh.speed) if fix else 0.0
        steps.append(dict(k=k, in_attack=(mode != "normal" and sc.start <= k <= sc.end), flags=bool(res.flags),
                          layers="+".join(res.layers.keys()), rejected=rep.rejected, source=res.source,
                          compromised=bool(fix and (used_err > COMPROMISED_M or spd_err > COMPROMISED_M)),
                          used_err=used_err, nav_err=dist_m((ins.lat, ins.lon), (veh.lat, veh.lon))))
    return steps


def summarise_auth(sc, mode, auth_enabled, steps):
    att = [s for s in steps if s["in_attack"]]
    pre = [s for s in steps if not s["in_attack"] and (mode == "normal" or s["k"] < sc.start)]
    first = lambda pred: next((s["k"] - sc.start for s in att if pred(s)), None)
    d_layers, d_auth = first(lambda s: s["flags"]), first(lambda s: s["rejected"] > 0)
    delays = [d for d in (d_layers, d_auth) if d is not None]
    comp = sum(1 for s in att if s["compromised"])
    used = [s["used_err"] for s in att if s["used_err"] is not None]
    return dict(mode=mode, auth=auth_enabled, trial=sc.trial_id, start=sc.start, end=sc.end, speed=sc.vehicle_speed,
                compromised_seconds=comp, rejected_seconds=sum(1 for s in att if s["rejected"] > 0),
                detected_by_layers=d_layers is not None, detected_by_auth=d_auth is not None,
                detected=bool(delays), delay=min(delays) if delays else None,
                nav_err_mean=sum(s["nav_err"] for s in att) / len(att) if att else None,
                nav_err_max=max((s["nav_err"] for s in att), default=None),
                fix_err_mean=sum(used) / len(used) if used else None,
                false_alarm_seconds=sum(1 for s in pre if s["flags"] or s["rejected"] > 0), clean_seconds=len(pre))