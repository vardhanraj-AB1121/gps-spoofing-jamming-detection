# GPS_Live_Demo/evaluation/runner.py
# Runs one scenario headlessly with a given detector and summarises what happened.
import random
from core.sim import Vehicle, INS, GPSReceiver
from core.detector_core import make_detector, dist_m
from evaluation.scenarios import TRUTH_LABEL

# ---- detector variants to compare.  Later steps simply add entries here (e.g. "rules+kalman+ml"). ----
def _sensitive():
    """Same detector but the Kalman filter trusts the INS more (gain cap): catches slower drift, risks more false alarms."""
    from core.detector_core import Detector, DetectorConfig, RuleLayer
    from core.kalman_layer import KalmanLayer
    c = DetectorConfig()
    return Detector(c, [RuleLayer(c), KalmanLayer(max_gain=0.15)])


MODES = {
    "rules": lambda: make_detector(use_kalman=False),            # the original model
    "rules+kalman": lambda: make_detector(use_kalman=True),      # after Orders 1-2 (default settings)
    "rules+kalman-sensitive": _sensitive,                        # same, tuned for slower drift
}


try:                                                       # the ML arbiter mode appears once a model has been trained
    from ml.arbiter import model_available
    if model_available():
        MODES["rules+kalman+ml"] = lambda: make_detector(use_kalman=True, use_ml=True)
except Exception:
    pass


def run_trial(sc, detector_factory):
    rng = random.Random(sc.seed)
    veh = Vehicle(speed=sc.vehicle_speed, heading=sc.vehicle_heading, turn_rate=sc.vehicle_turn)
    ins = INS(rng=rng, speed=sc.vehicle_speed, heading=sc.vehicle_heading,
              speed_noise=sc.ins_speed_noise, heading_noise=sc.ins_heading_noise)
    gps = GPSReceiver(rng=rng, noise_m=sc.gps_noise)
    det = detector_factory()
    truth_attack = TRUTH_LABEL[sc.kind]
    steps = []
    for k in range(1, sc.duration + 1):
        veh.step()
        ins.step(veh)
        in_attack = sc.kind != "normal" and sc.start <= k <= sc.end
        fix = gps.get_fix(veh, sc.attack_at(k - sc.start + 1) if in_attack else {})
        res = det.step(fix, ins.lat, ins.lon, ins.speed, ins.heading)
        if res.correct_ins:
            ins.correct(fix["lat"], fix["lon"])
        gps_err = dist_m((fix["lat"], fix["lon"]), (veh.lat, veh.lon)) if fix else None
        nav_err = dist_m((ins.lat, ins.lon), (veh.lat, veh.lon))
        pred = "JAMMING" if "JAMMING" in res.flags else ("SPOOFING" if res.flags else "NORMAL")
        steps.append(dict(k=k, truth=truth_attack if in_attack else "NORMAL", pred=pred, source=res.source,
                          gps_err=gps_err, nav_err=nav_err, layers="+".join(res.layers.keys())))
    return steps


def _mean(v):
    v = [x for x in v if x is not None]
    return sum(v) / len(v) if v else None


def summarise(sc, steps):
    """One row of numbers for one trial."""
    row = sc.to_dict()
    att = [s for s in steps if s["truth"] != "NORMAL"]
    free = [s for s in steps if s["truth"] == "NORMAL" and (sc.kind == "normal" or s["k"] < sc.start)]
    after = [s for s in steps if sc.kind != "normal" and s["k"] > sc.end]
    row["clean_steps"] = len(free)
    row["false_alarm_steps"] = sum(1 for s in free if s["pred"] != "NORMAL")
    if sc.kind != "normal":
        hit = next((s for s in att if s["pred"] != "NORMAL"), None)
        row["detected"] = hit is not None
        row["delay"] = hit["k"] - sc.start if hit else None
        row["first_layers"] = hit["layers"] if hit else ""
        row["gps_err_mean"] = _mean([s["gps_err"] for s in att])
        row["gps_err_max"] = max([s["gps_err"] for s in att if s["gps_err"] is not None], default=None)
        row["nav_err_mean"] = _mean([s["nav_err"] for s in att])
        row["nav_err_max"] = max(s["nav_err"] for s in att)
        row["post_attack_flag_steps"] = sum(1 for s in after if s["pred"] != "NORMAL")
        rec = next((s["k"] - sc.end for s in after if s["source"] == "GPS+INS" and s["pred"] == "NORMAL"), None)
        row["recovery_s"] = rec
    else:
        row.update(detected=None, delay=None, first_layers="", gps_err_mean=None, gps_err_max=None,
                   nav_err_mean=_mean([s["nav_err"] for s in steps]), nav_err_max=max(s["nav_err"] for s in steps),
                   post_attack_flag_steps=None, recovery_s=None)
    return row


def confusion_counts(steps):
    labels = ["NORMAL", "SPOOFING", "JAMMING"]
    m = {(a, b): 0 for a in labels for b in labels}
    for s in steps:
        m[(s["truth"], s["pred"])] += 1
    return m