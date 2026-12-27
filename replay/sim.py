# GPS_Live_Demo/replay/sim.py
# Drop-in replacements for core.sim.Vehicle / GPSReceiver that replay a real track.
# (core.sim.INS is reused as is: it just needs a vehicle with .speed and .heading.)
import random
from core.sim import offset


class ReplayVehicle:
    """Walks along a ReplayTrack, one second per step.  lat/lon = reference path (our truth)."""
    def __init__(self, track, start):
        self.track, self.i = track, int(start)
        self._load()

    def _load(self):
        tr, i = self.track, self.i
        self.lat, self.lon = float(tr.lat_ref[i]), float(tr.lon_ref[i])
        self.speed, self.heading = float(tr.speed_b[i]), float(tr.heading_b[i])
        self.raw_lat = float(tr.lat_raw[i]) if tr.lat_raw is not None else None
        self.raw_lon = float(tr.lon_raw[i]) if tr.lon_raw is not None else None

    def step(self, dt=1.0):
        self.i = min(self.i + 1, len(self.track) - 1)
        self._load()


class ReplayGPSReceiver:
    """real=True : the GPS fix is the RECORDED position (real noise and real glitches).
       real=False: reference path + Gaussian noise."""
    def __init__(self, rng=None, noise_m=1.5, real=False):
        self.rng = rng or random
        self.noise_m, self.real = noise_m, real

    def get_fix(self, vehicle, attack):
        if attack.get("jam"):
            return None
        if self.real and vehicle.raw_lat is not None:
            lat, lon = vehicle.raw_lat, vehicle.raw_lon
        else:
            lat, lon = offset(vehicle.lat, vehicle.lon, self.rng.gauss(0, self.noise_m), self.rng.gauss(0, self.noise_m))
        speed = vehicle.speed + self.rng.gauss(0, 0.2)
        lat, lon = offset(lat, lon, attack.get("north_m", 0), attack.get("east_m", 0))
        speed += attack.get("speed_add", 0)
        return {"lat": lat, "lon": lon, "speed": speed}


_CONTEXT_KEYS = ("cn0_mean", "n_signals", "n_sats", "agc_db_mean")


def context_at(track, idx):
    """Real signal-quality values (C/N0, satellites, AGC) of a phone track at index idx, or None."""
    if track is None or not track.extras:
        return None
    out = {k: float(track.extras[k][idx]) for k in _CONTEXT_KEYS if k in track.extras}
    return out or None