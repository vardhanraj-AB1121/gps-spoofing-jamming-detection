# GPS_Live_Demo/replay/tracks.py
# Common track handling: 1 Hz resampling, outlier removal, smoothing -> a "reference" path with speed/heading.
import math
import numpy as np
import pandas as pd
from dataclasses import dataclass, field
from typing import Optional, Dict

M_PER_DEG = 111320.0


def to_enu(lat, lon, lat0, lon0):
    lat, lon = np.asarray(lat, float), np.asarray(lon, float)
    return (lon - lon0) * M_PER_DEG * math.cos(math.radians(lat0)), (lat - lat0) * M_PER_DEG


def from_enu(e, n, lat0, lon0):
    return lat0 + np.asarray(n) / M_PER_DEG, lon0 + np.asarray(e) / (M_PER_DEG * math.cos(math.radians(lat0)))


@dataclass
class ReplayTrack:
    source: str                       # "geolife" | "phone"
    track_id: str
    t: np.ndarray                     # unix seconds, 1 Hz grid
    lat_ref: np.ndarray               # smoothed reference path (treated as the truth)
    lon_ref: np.ndarray
    speed: np.ndarray                 # m/s from the reference path
    heading: np.ndarray               # degrees from north, clockwise
    lat_raw: Optional[np.ndarray] = None   # measured GPS (real noise), if the data has it
    lon_raw: Optional[np.ndarray] = None
    speed_b: Optional[np.ndarray] = None     # backward-difference speed/heading: motion between second i-1 and i
    heading_b: Optional[np.ndarray] = None   # (this is what the replay INS "measures", so INS and path agree)
    speed_class: str = ""             # walk | slow | fast
    gps_mode: str = "synthetic"       # "real": use lat_raw/lon_raw as the GPS; "synthetic": reference + noise
    meta: Dict = field(default_factory=dict)
    extras: Dict[str, np.ndarray] = field(default_factory=dict)   # IMU / signal features per second (phones)

    def __len__(self):
        return len(self.t)


def remove_speed_outliers(t, e, n, max_speed=55.0):
    """Drop points that imply an impossible speed from the previous kept point."""
    keep = [0]
    for i in range(1, len(t)):
        j = keep[-1]
        dt = max(t[i] - t[j], 1e-3)
        if math.hypot(e[i] - e[j], n[i] - n[j]) / dt <= max_speed:
            keep.append(i)
    return np.array(keep)


def split_on_gaps(t, max_gap):
    cuts = np.where(np.diff(t) > max_gap)[0] + 1
    return np.split(np.arange(len(t)), cuts)


def resample_1hz(t, lat, lon):
    """Linear interpolation onto an integer-second grid."""
    grid = np.arange(math.ceil(t[0]), math.floor(t[-1]) + 1, 1.0)
    return grid, np.interp(grid, t, lat), np.interp(grid, t, lon)


def smooth_reference(e, n, med=7, avg=9):
    out = []
    for v in (e, n):
        s = pd.Series(v).rolling(med, center=True, min_periods=1).median()
        s = s.rolling(avg, center=True, min_periods=1).mean()
        out.append(s.to_numpy())
    return out[0], out[1]


def kinematics(e, n, dt=1.0, min_speed=0.5):
    """Speed and heading (deg from north) from a regular path.  Heading is held while (almost) stationary."""
    de, dn = np.gradient(e, dt), np.gradient(n, dt)
    speed = np.hypot(de, dn)
    heading = np.degrees(np.arctan2(de, dn)) % 360
    last = None
    for i in range(len(heading)):
        if speed[i] < min_speed:
            if last is not None:
                heading[i] = last
        else:
            last = heading[i]
    first = next((h for h, s in zip(heading, speed) if s >= min_speed), 0.0)
    for i in range(len(heading)):                     # fill the leading stationary part
        if speed[i] < min_speed and (i == 0 or last is None):
            heading[i] = first
        else:
            break
    return speed, heading


def _step_vectors(lat, lon, dt=1.0):
    """Backward-difference east/north velocity (m/s) using the LOCAL longitude scale (long tracks stay accurate)."""
    lat, lon = np.asarray(lat, float), np.asarray(lon, float)
    dlat, dlon = np.diff(lat), np.diff(lon)
    mid = np.radians((lat[1:] + lat[:-1]) / 2)
    dn = np.concatenate([[0.0], dlat * M_PER_DEG / dt])
    de = np.concatenate([[0.0], dlon * M_PER_DEG * np.cos(mid) / dt])
    if len(de) > 1:
        de[0], dn[0] = de[1], dn[1]
    return de, dn


def kinematics_backward(lat, lon, dt=1.0, min_speed=0.5):
    de, dn = _step_vectors(lat, lon, dt)
    speed = np.hypot(de, dn)
    heading = np.degrees(np.arctan2(de, dn)) % 360
    moving = np.where(speed >= min_speed)[0]
    last = heading[moving[0]] if len(moving) else 0.0
    for i in range(len(heading)):
        if speed[i] >= min_speed:
            last = heading[i]
        else:
            heading[i] = last
    return speed, heading


def classify_speed(speed):
    m = float(np.median(speed))
    return "walk" if m < 2.5 else ("slow" if m < 8.0 else "fast")


def build_track(source, track_id, t, lat, lon, gps_mode, meta=None, keep_raw=True, clean_raw=True):
    """t, lat, lon: raw measured positions on any time grid -> ReplayTrack on a 1 Hz grid.

    The reference path (our "truth") is always built from outlier-free, smoothed data.
    clean_raw=False keeps the measured GPS exactly as recorded (glitches included) so real noise can be replayed."""
    t, lat, lon = np.asarray(t, float), np.asarray(lat, float), np.asarray(lon, float)
    lat0, lon0 = float(lat[0]), float(lon[0])
    e, n = to_enu(lat, lon, lat0, lon0)
    k = remove_speed_outliers(t, e, n)
    if len(k) < 10:
        return None
    grid = np.arange(math.ceil(t[0]), math.floor(t[-1]) + 1, 1.0)
    if len(grid) < 10:
        return None
    e_g = np.interp(grid, t[k], e[k])                   # cleaned path on the grid
    n_g = np.interp(grid, t[k], n[k])
    e_r, n_r = smooth_reference(e_g, n_g)
    lat_r, lon_r = from_enu(e_r, n_r, lat0, lon0)
    speed_b, heading_b = kinematics_backward(lat_r, lon_r)       # what the replay INS "measures" (local, accurate scale)
    speed, heading = speed_b.copy(), heading_b.copy()            # classification / inspection use the same values
    if clean_raw:
        lat_raw, lon_raw = from_enu(e_g, n_g, lat0, lon0)
    else:
        lat_raw, lon_raw = np.interp(grid, t, lat), np.interp(grid, t, lon)
    return ReplayTrack(source=source, track_id=track_id, t=grid, lat_ref=lat_r, lon_ref=lon_r, speed=speed,
                       heading=heading, lat_raw=lat_raw if keep_raw else None, lon_raw=lon_raw if keep_raw else None,
                       speed_b=speed_b, heading_b=heading_b, speed_class=classify_speed(speed), gps_mode=gps_mode, meta=meta or {})