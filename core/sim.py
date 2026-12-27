import math, random
from config import (START_LAT, START_LON, SPEED_MPS, START_HEADING, TURN_RATE,
                    GPS_NOISE_M, INS_SPEED_NOISE, INS_HEADING_NOISE)

M_PER_DEG_LAT = 111320.0


def offset(lat, lon, north_m, east_m):
    """Move a lat/lon point by metres north and east."""
    new_lat = lat + north_m / M_PER_DEG_LAT
    new_lon = lon + east_m / (M_PER_DEG_LAT * math.cos(math.radians(lat)))
    return new_lat, new_lon


def move(lat, lon, speed, heading_deg, dt=1.0):
    h = math.radians(heading_deg)
    return offset(lat, lon, speed * math.cos(h) * dt, speed * math.sin(h) * dt)


class Vehicle:
    """The TRUE vehicle (ground truth)."""
    def __init__(self, lat=START_LAT, lon=START_LON, speed=SPEED_MPS,
                 heading=START_HEADING, turn_rate=TURN_RATE):
        self.lat, self.lon = lat, lon
        self.speed, self.heading, self.turn_rate = speed, heading, turn_rate

    def step(self, dt=1.0):
        self.heading = (self.heading + self.turn_rate) % 360
        self.lat, self.lon = move(self.lat, self.lon, self.speed, self.heading, dt)


class INS:
    """Inertial sensor: measures speed/heading itself, dead-reckons position."""
    def __init__(self, rng=None, lat=START_LAT, lon=START_LON, speed=SPEED_MPS,
                 heading=START_HEADING, speed_noise=INS_SPEED_NOISE, heading_noise=INS_HEADING_NOISE):
        self.rng = rng or random
        self.lat, self.lon, self.speed, self.heading = lat, lon, speed, heading
        self.speed_noise, self.heading_noise = speed_noise, heading_noise

    def step(self, vehicle, dt=1.0):
        self.speed = vehicle.speed + self.rng.gauss(0, self.speed_noise)
        self.heading = vehicle.heading + self.rng.gauss(0, self.heading_noise)
        self.lat, self.lon = move(self.lat, self.lon, self.speed, self.heading, dt)

    def correct(self, gps_lat, gps_lon, gain=0.2):
        """Pull INS slightly towards a TRUSTED GPS fix (fusion)."""
        self.lat += gain * (gps_lat - self.lat)
        self.lon += gain * (gps_lon - self.lon)


class GPSReceiver:
    """Genuine GPS fix, then whatever the attacker does to it."""
    def __init__(self, rng=None, noise_m=GPS_NOISE_M):
        self.rng = rng or random
        self.noise_m = noise_m

    def get_fix(self, vehicle, attack):
        if attack.get("jam"):
            return None                      # no satellites / no fix
        lat, lon = offset(vehicle.lat, vehicle.lon,
                          self.rng.gauss(0, self.noise_m), self.rng.gauss(0, self.noise_m))
        speed = vehicle.speed + self.rng.gauss(0, 0.2)
        lat, lon = offset(lat, lon, attack.get("north_m", 0), attack.get("east_m", 0))
        speed += attack.get("speed_add", 0)
        return {"lat": lat, "lon": lon, "speed": speed}