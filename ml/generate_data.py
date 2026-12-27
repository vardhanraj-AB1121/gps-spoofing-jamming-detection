# GPS_Live_Demo/ml/generate_data.py
# Builds the training set: many labelled trials (simulated, GeoLife replay, phone replay), one feature row per second.
#     python ml/generate_data.py                       (200 trials per type and source, ~3-6 minutes)
#     python ml/generate_data.py --trials 50           (quick test)
#     python ml/generate_data.py --workers 4           (use several CPU cores)
import os, sys, time, random, argparse
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import numpy as np
from core.sim import Vehicle, INS, GPSReceiver
from core.detector_core import make_detector
from evaluation.scenarios import generate_scenarios, TRUTH_LABEL
from evaluation.replay_scenarios import generate_replay_scenarios, GLITCH_M
from replay.sim import ReplayVehicle, ReplayGPSReceiver, context_at
from replay.build_cache import load_cached
from ml.features import FeatureBuilder, FEATURE_NAMES

LABEL = {"NORMAL": 0, "SPOOFING": 1, "JAMMING": 2}
_TRACKS = {}


def collect_trial(sc, track=None):
    rng = random.Random(sc.seed)
    if track is None:
        veh = Vehicle(speed=sc.vehicle_speed, heading=sc.vehicle_heading, turn_rate=sc.vehicle_turn)
        ins = INS(rng=rng, speed=sc.vehicle_speed, heading=sc.vehicle_heading,
                  speed_noise=sc.ins_speed_noise, heading_noise=sc.ins_heading_noise)
        gps = GPSReceiver(rng=rng, noise_m=sc.gps_noise)
    else:
        veh = ReplayVehicle(track, sc.offset)
        ins = INS(rng=rng, lat=veh.lat, lon=veh.lon, speed=veh.speed, heading=veh.heading,
                  speed_noise=sc.ins_speed_noise, heading_noise=sc.ins_heading_noise)
        gps = ReplayGPSReceiver(rng=rng, noise_m=sc.gps_noise, real=(sc.gps_mode == "real"))
    det = make_detector(use_kalman=True)                    # rules + Kalman; the arbiter is trained on top of them
    fb = FeatureBuilder()
    truth = LABEL[TRUTH_LABEL[sc.kind]]
    X, meta = [], []
    for k in range(1, sc.duration + 1):
        veh.step(); ins.step(veh)
        in_attack = sc.kind != "normal" and sc.start <= k <= sc.end
        fix = gps.get_fix(veh, sc.attack_at(k - sc.start + 1) if in_attack else {})
        cx = context_at(track, veh.i) if track is not None else None
        res = det.step(fix, ins.lat, ins.lon, ins.speed, ins.heading, cx)
        if res.correct_ins:
            ins.correct(fix["lat"], fix["lon"])
        X.append(fb.update(det.last_ctx, res.metrics, cx))
        glitch = 0
        if track is not None and veh.raw_lat is not None:
            from core.detector_core import dist_m
            glitch = int(dist_m((veh.raw_lat, veh.raw_lon), (veh.lat, veh.lon)) > GLITCH_M)
        meta.append((truth if in_attack else 0, int("rules" in res.layers), int("kalman" in res.layers),
                     k - sc.start + 1 if in_attack else -1, glitch, int(fix is None)))
    return np.asarray(X, np.float32), np.asarray(meta, np.int16)


def _init(sources_needed):
    for name, f in (("geolife", "geolife_tracks.pkl"), ("phone", "phone_tracks.pkl")):
        if name in sources_needed:
            _TRACKS[name] = {t.track_id: t for t in (load_cached(f) or [])}


def _work(job):
    source, sc = job
    track = None if source == "sim" else _TRACKS[source][sc.track_id]
    X, M = collect_trial(sc, track)
    if source == "sim":
        group = f"sim:{sc.trial_id}"
    elif source == "geolife":
        group = f"geolife:{track.meta['user']}"
    else:
        group = f"phone:{track.meta['collection']}"
    return source, sc, group, X, M


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--trials", type=int, default=200, help="trials per scenario type and source")
    ap.add_argument("--duration", type=int, default=150)
    ap.add_argument("--seed", type=int, default=1234, help="keep different from the evaluation seed (2026)")
    ap.add_argument("--sources", default="sim,geolife,phone")
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--out", default=os.path.join(ROOT, "data_ml", "train_data.npz"))
    a = ap.parse_args()
    sources = [s.strip() for s in a.sources.split(",")]
    _init(sources)
    jobs = []
    for i, src in enumerate(sources):
        if src == "sim":
            scen = generate_scenarios(a.trials, a.duration, a.seed)
        else:
            tracks = list(_TRACKS[src].values())
            if not tracks:
                print(f"!! no cache for {src} - run replay/build_cache.py first"); continue
            scen = generate_replay_scenarios(tracks, a.trials, a.duration, a.seed + i,
                                             windows="all" if src == "phone" else "clean")
        jobs += [(src, s) for s in scen]
    print(f"{len(jobs)} trials x {a.duration} s  ->  about {len(jobs) * a.duration:,} training rows")
    t0 = time.time()
    if a.workers > 1:
        import multiprocessing as mp
        pool = mp.Pool(a.workers, initializer=_init, initargs=(sources,))
        it = pool.imap(_work, jobs, chunksize=8)
    else:
        it = map(_work, jobs)
    Xs, Ms, G, S, K, T, MAG, CL = [], [], [], [], [], [], [], []
    for n, (source, sc, group, X, M) in enumerate(it, 1):
        Xs.append(X); Ms.append(M)
        G += [group] * len(X); S += [source] * len(X); K += [sc.kind] * len(X); T += [sc.trial_id] * len(X)
        MAG += [sc.magnitude] * len(X)
        if n % 200 == 0:
            print(f"  {n}/{len(jobs)} trials  ({time.time() - t0:.0f}s)", flush=True)
    X = np.concatenate(Xs); M = np.concatenate(Ms)
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    np.savez_compressed(a.out, X=X, y=M[:, 0].astype(np.int8), rules=M[:, 1].astype(np.int8), kalman=M[:, 2].astype(np.int8),
                        since=M[:, 3], glitch=M[:, 4].astype(np.int8), nofix=M[:, 5].astype(np.int8),
                        group=np.array(G), source=np.array(S), kind=np.array(K), trial=np.array(T, np.int32),
                        magnitude=np.array(MAG, np.float32), features=np.array(FEATURE_NAMES))
    y = M[:, 0]
    print(f"saved {a.out}: {len(X):,} rows | normal {np.mean(y == 0):.0%}, spoofing {np.mean(y == 1):.0%}, jamming {np.mean(y == 2):.0%} | {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()