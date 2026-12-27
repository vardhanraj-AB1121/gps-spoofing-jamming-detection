# GPS_Live_Demo/ml/features.py
# Per-second features for the ML arbiter.  The SAME class builds the features for training and for live use.
import math
from collections import deque
import numpy as np

M_PER_DEG = 111320.0
FEATURE_NAMES = [
    "ins_speed",
    "pos_gap_log", "pos_gap_mean5_log", "pos_gap_max5_log", "pos_gap_mean15_log", "pos_gap_slope10",
    "speed_gap", "speed_gap_mean5", "speed_gap_max5", "speed_gap_std10", "rep_gap",
    "nis_log", "nis_mean5_log", "win_stat_log", "noise_scale", "sigma_m",
    "innov_len", "innov_mean_len5", "innov_dir_ratio5", "innov_mean_len15", "innov_dir_ratio15",
    "course_diff", "course_diff_mean5",
    "nofix_run", "nofix_count10",
    "cn0_mean", "n_signals", "n_sats", "agc_db", "cn0_delta30",
]
NAN = float("nan")


def _f(x):
    return NAN if x is None else float(x)


def _log1p(x):
    return NAN if x is None or x != x else math.log1p(max(x, 0.0))


def _nanmean(v):
    v = [x for x in v if x == x]
    return sum(v) / len(v) if v else NAN


def _nanmax(v):
    v = [x for x in v if x == x]
    return max(v) if v else NAN


def _nanstd(v):
    v = [x for x in v if x == x]
    if len(v) < 3:
        return NAN
    m = sum(v) / len(v)
    return math.sqrt(sum((x - m) ** 2 for x in v) / len(v))


def _slope(v):
    """Least-squares slope per step of the valid values."""
    pts = [(i, x) for i, x in enumerate(v) if x == x]
    if len(pts) < 4:
        return NAN
    n = len(pts)
    sx = sum(i for i, _ in pts); sy = sum(x for _, x in pts)
    sxx = sum(i * i for i, _ in pts); sxy = sum(i * x for i, x in pts)
    d = n * sxx - sx * sx
    return (n * sxy - sx * sy) / d if d else NAN


class FeatureBuilder:
    def __init__(self):
        self.pos_gap = deque(maxlen=15)
        self.speed_gap = deque(maxlen=10)
        self.nis = deque(maxlen=5)
        self.innov = deque(maxlen=15)          # (ye, yn) or None
        self.course = deque(maxlen=5)
        self.nofix = deque(maxlen=10)
        self.cn0 = deque(maxlen=30)

    def update(self, ctx, metrics, context=None):
        fix = ctx.fix
        pg = metrics.get("pos_gap"); sg = metrics.get("speed_gap")
        rep = metrics.get("gps_speed_reported")
        nis = metrics.get("kf_nis")
        self.pos_gap.append(NAN if pg is None else float(pg))
        self.speed_gap.append(NAN if sg is None else float(sg))
        self.nis.append(NAN if nis is None else float(nis))
        ye, yn = metrics.get("kf_ye"), metrics.get("kf_yn")
        self.innov.append(None if ye is None else (float(ye), float(yn)))
        self.nofix.append(1.0 if fix is None else 0.0)

        # GPS course (from the last two fixes) against the INS heading
        cd = NAN
        if fix is not None and ctx.prev_fix is not None and ctx.ins_heading is not None and ctx.ins_speed > 2.0:
            la0, lo0 = ctx.prev_fix
            dn = (fix["lat"] - la0) * M_PER_DEG
            de = (fix["lon"] - lo0) * M_PER_DEG * math.cos(math.radians(la0))
            if math.hypot(de, dn) > 0.5:
                gc = math.degrees(math.atan2(de, dn)) % 360
                cd = abs((gc - ctx.ins_heading + 180.0) % 360.0 - 180.0)
        self.course.append(cd)

        # innovation statistics (direction consistency = drift signature)
        def innov_stats(n):
            vec = [v for v in list(self.innov)[-n:] if v is not None]
            if len(vec) < max(3, n // 2):
                return NAN, NAN
            me = sum(a for a, _ in vec) / len(vec); mn = sum(b for _, b in vec) / len(vec)
            mean_len = math.hypot(me, mn)
            avg_len = sum(math.hypot(a, b) for a, b in vec) / len(vec)
            return mean_len, (mean_len / avg_len if avg_len > 1e-9 else NAN)

        ml5, r5 = innov_stats(5)
        ml15, r15 = innov_stats(15)
        last = self.innov[-1]
        il = NAN if last is None else math.hypot(*last)

        ctxd = context or {}
        cn0 = _f(ctxd.get("cn0_mean"))
        if cn0 == cn0:
            self.cn0.append(cn0)
        hist = [x for x in self.cn0]
        cn0_delta = cn0 - float(np.median(hist)) if cn0 == cn0 and len(hist) >= 10 else NAN

        run = 0
        for v in reversed(self.nofix):
            if v == 1.0:
                run += 1
            else:
                break
        pgl = list(self.pos_gap)
        sgl = list(self.speed_gap)
        row = [
            float(ctx.ins_speed),
            _log1p(pg), _log1p(_nanmean(pgl[-5:])), _log1p(_nanmax(pgl[-5:])), _log1p(_nanmean(pgl)), _slope(pgl[-10:]),
            _f(sg), _nanmean(sgl[-5:]), _nanmax(sgl[-5:]), _nanstd(sgl),
            abs(rep - ctx.ins_speed) if rep is not None else NAN,
            _log1p(nis), _log1p(_nanmean(list(self.nis))), _log1p(metrics.get("kf_win_stat")),
            _f(metrics.get("kf_noise_scale")), _f(metrics.get("kf_sigma_m")),
            il, ml5, r5, ml15, r15,
            cd, _nanmean(list(self.course)),
            float(run), float(sum(self.nofix)),
            cn0, _f(ctxd.get("n_signals")), _f(ctxd.get("n_sats")), _f(ctxd.get("agc_db_mean", ctxd.get("agc_db"))), cn0_delta,
        ]
        return np.asarray(row, dtype=np.float32)