# GPS_Live_Demo/core/kalman_layer.py
# Layer 2: INS-aided Kalman filter + statistical (chi-square) consistency tests.
#
# Idea: the INS gives us velocity.  Using it we PREDICT where the vehicle should be, then compare
# with where GPS says it is.  The difference (innovation) is normalised by the filter's own
# uncertainty.  If GPS were genuine, that normalised value follows a chi-square distribution;
# a value far in the tail means "GPS does not agree with the INS" -> spoofing.
# When flagged, the GPS measurement is REJECTED (gated), so the filter keeps following the INS.
#
# Three tests are used:
#   1. single-step test (NIS)        -> sudden jumps
#   2. 5 s window of mean innovation -> consistent drift
#   3. 15 s window                   -> very slow drift
# Real GPS errors are NOT white Gaussian noise (they drift slowly and have heavy tails), so each test
# is calibrated against its own recent behaviour (median of recent unflagged values).  Window tests wait
# for a short warm-up so that calibration exists.
import math
from collections import deque
import config as cfg

M_PER_DEG = 111320.0
CHI2_2DOF_QUANTILE = {0.5: 1.386, 0.75: 2.773, 0.9: 4.605, 0.95: 5.991}   # quantiles of chi-square, 2 degrees of freedom


def _g(name, default):
    return getattr(cfg, name, default)


class KalmanLayer:
    name = "kalman"

    def __init__(self, q_std=None, r_std=None, nis_threshold=None, window=None, win_threshold=None,
                 adapt_noise=None, long_window=None, long_win_threshold=None, max_gain=None, clear_on_strong=None,
                 confirm=None, hard_threshold=None, warmup=None, history=None, max_scale=None, scale_quantile=None):
        self.q = float(q_std if q_std is not None else _g("KF_Q_STD", 0.4)) ** 2           # process noise (m^2 / step)
        self.r = float(r_std if r_std is not None else _g("KF_R_STD", _g("GPS_NOISE_M", 1.5))) ** 2
        self.nis_thr = float(nis_threshold if nis_threshold is not None else _g("KF_NIS_THRESHOLD", 40.0))
        self.window = int(window if window is not None else _g("KF_WINDOW", 5))
        self.win_thr = float(win_threshold if win_threshold is not None else _g("KF_WIN_THRESHOLD", 30.0))
        self.long_window = int(long_window if long_window is not None else _g("KF_LONG_WINDOW", 15))
        self.long_thr = float(long_win_threshold if long_win_threshold is not None else _g("KF_LONG_WIN_THRESHOLD", 30.0))
        self.adapt = bool(adapt_noise if adapt_noise is not None else _g("KF_ADAPT_NOISE", True))
        self.max_gain = max_gain if max_gain is not None else _g("KF_MAX_GAIN", None)
        self.clear_on_strong = bool(clear_on_strong if clear_on_strong is not None else _g("KF_CLEAR_ON_STRONG", True))
        self.confirm = bool(confirm if confirm is not None else _g("KF_CONFIRM", True))      # 2 strong steps in a row ...
        self.hard_thr = float(hard_threshold if hard_threshold is not None else _g("KF_HARD_THRESHOLD", 100.0))  # ... unless huge
        self.warmup = int(warmup if warmup is not None else _g("KF_WARMUP", 20))             # trusted steps before window tests start
        self.max_scale = float(max_scale if max_scale is not None else _g("KF_MAX_SCALE", 40.0))
        self.scale_q = float(scale_quantile if scale_quantile is not None else _g("KF_SCALE_QUANTILE", 0.5))
        hist = int(history if history is not None else _g("KF_HISTORY", 120))
        self.h_nis, self.h_win, self.h_long = deque(maxlen=hist), deque(maxlen=hist), deque(maxlen=hist)
        self.prev_raw = False
        self.origin = None          # (lat0, lon0)
        self.est = None             # (east, north) metres from origin
        self.P = None               # position variance (same for east and north)
        self.win = deque(maxlen=self.window)
        self.win2 = deque(maxlen=max(1, self.long_window))
        self.prev_ins = None

    # ---- helpers -------------------------------------------------------------
    def _enu(self, lat, lon):
        lat0, lon0 = self.origin
        return ((lon - lon0) * M_PER_DEG * math.cos(math.radians(lat0)), (lat - lat0) * M_PER_DEG)

    def _latlon(self, e, n):
        lat0, lon0 = self.origin
        return (lat0 + n / M_PER_DEG, lon0 + e / (M_PER_DEG * math.cos(math.radians(lat0))))

    def _ins_velocity(self, ctx, ins_en):
        h = getattr(ctx, "ins_heading", None)
        if h is not None:
            hr = math.radians(h)
            return (ctx.ins_speed * math.sin(hr), ctx.ins_speed * math.cos(hr))
        if self.prev_ins is not None:                       # fall back: INS position difference
            return ((ins_en[0] - self.prev_ins[0]) / ctx.dt, (ins_en[1] - self.prev_ins[1]) / ctx.dt)
        return None

    def _scale(self, hist, minimum):
        """How much larger than textbook-Gaussian the recent (trusted) statistics are."""
        if not self.adapt or len(hist) < minimum:
            return 1.0
        h = sorted(hist)
        q = h[min(len(h) - 1, int(self.scale_q * len(h)))]
        return min(max(1.0, q / CHI2_2DOF_QUANTILE[self.scale_q]), self.max_scale)

    # ---- main entry ----------------------------------------------------------
    def check(self, ctx):
        flags, m = set(), {}
        if self.origin is None:
            self.origin = (ctx.ins_lat, ctx.ins_lon)
            self.origin = (ctx.fix["lat"], ctx.fix["lon"]) if ctx.fix else self.origin
        ins_en = self._enu(ctx.ins_lat, ctx.ins_lon)
        v = self._ins_velocity(ctx, ins_en)
        self.prev_ins = ins_en

        # 1) PREDICT with INS velocity
        if self.est is not None and v is not None:
            self.est = (self.est[0] + v[0] * ctx.dt, self.est[1] + v[1] * ctx.dt)
            self.P += self.q

        if ctx.fix is None:                                  # no GPS: just coast on INS
            if self.est is not None:
                m["kf_lat"], m["kf_lon"] = self._latlon(*self.est)
            return flags, m

        z = self._enu(ctx.fix["lat"], ctx.fix["lon"])
        if self.est is None:                                 # first GPS fix: initialise
            self.est, self.P = z, self.r
            m["kf_lat"], m["kf_lon"] = self._latlon(*self.est)
            return flags, m

        # 2) INNOVATION and its statistics
        ye, yn = z[0] - self.est[0], z[1] - self.est[1]
        S = self.P + self.r
        nis = (ye * ye + yn * yn) / S                        # ~ chi-square, 2 degrees of freedom
        scale = self._scale(self.h_nis, 20)
        raw = nis / scale > self.nis_thr
        strong = raw if not self.confirm else (nis / scale > self.hard_thr or (raw and self.prev_raw))
        suspicious = raw and not strong                      # one-off outlier: ignore this fix, but do not alarm yet
        self.prev_raw = raw

        win_stat = long_stat = None
        win_scale = long_scale = 1.0
        spoof = strong
        if strong and self.clear_on_strong:
            self.win.clear(); self.win2.clear()              # strong alarm already covers the windows
        elif not suspicious:
            self.win.append((ye, yn)); self.win2.append((ye, yn))
            if len(self.win) == self.window:                 # consistent drift
                me = sum(a for a, _ in self.win) / self.window
                mn = sum(b for _, b in self.win) / self.window
                win_stat = self.window * (me * me + mn * mn) / S
                win_scale = self._scale(self.h_win, self.warmup)
                if len(self.h_win) >= self.warmup and win_stat / win_scale > self.win_thr:
                    spoof = True
            if self.long_window > 0 and len(self.win2) == self.long_window:   # very slow drift
                me = sum(a for a, _ in self.win2) / self.long_window
                mn = sum(b for _, b in self.win2) / self.long_window
                long_stat = self.long_window * (me * me + mn * mn) / S
                long_scale = self._scale(self.h_long, self.warmup)
                if len(self.h_long) >= self.warmup and long_stat / long_scale > self.long_thr:
                    spoof = True

        # 3) UPDATE only with trusted GPS (gating); learn the noise level only from trusted steps
        if spoof:
            flags.add("SPOOFING")
        elif suspicious:
            pass                                             # skip the update with a doubtful fix
        else:
            K = self.P / S
            if self.max_gain is not None:
                K = min(K, float(self.max_gain))
            self.est = (self.est[0] + K * ye, self.est[1] + K * yn)
            self.P = (1.0 - K) * self.P
            self.h_nis.append(nis)
            if win_stat is not None:
                self.h_win.append(win_stat)
            if long_stat is not None:
                self.h_long.append(long_stat)

        m["kf_nis"] = nis
        m["kf_win_stat"] = win_stat
        m["kf_noise_scale"] = scale
        m["kf_innov_m"] = math.hypot(ye, yn)
        m["kf_ye"], m["kf_yn"] = ye, yn
        m["kf_sigma_m"] = math.sqrt(S)
        m["kf_lat"], m["kf_lon"] = self._latlon(*self.est)
        return flags, m