# GPS_Live_Demo/laptop_a/detector.py
import os, sys, time, json, socket, threading, csv
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from config import *
from core.sim import Vehicle, INS, GPSReceiver
from core.detector_core import make_detector, dist_m
from core.alarm import alarm
from ml.arbiter import model_available

DATA_DIR = os.path.join(ROOT, "data")
LOG_FILE = os.path.join(DATA_DIR, "live_log.csv")
os.makedirs(DATA_DIR, exist_ok=True)

COLUMNS = ["t", "clock", "true_lat", "true_lon", "gps_lat", "gps_lon",
           "gps_speed_calc", "gps_speed_reported", "ins_speed",
           "speed_gap", "pos_gap_m", "nav_lat", "nav_lon", "nav_source",
           "status", "gps_error_m", "nav_error_m", "attacker_mode", "blocked",
           "layers", "kf_nis", "kf_lat", "kf_lon", "ml_p", "ml_vetoed"]


class AttackChannel:
    """Receives packets from Laptop B (the attacker)."""
    def __init__(self):
        self.lock = threading.Lock()
        self.data, self.last_time, self.last_ip = {}, 0.0, None
        self.blocked_ip, self.blocked_until = None, 0.0

    def listen(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.bind(("0.0.0.0", PORT))
        print(f"[A] Listening for GPS-signal packets on UDP port {PORT}")
        while True:
            raw, addr = sock.recvfrom(4096)
            with self.lock:
                if addr[0] == self.blocked_ip and time.time() < self.blocked_until:
                    continue                      # packet dropped (blocked)
                try:
                    self.data = json.loads(raw.decode())
                    self.last_time, self.last_ip = time.time(), addr[0]
                except Exception:
                    pass

    def get_attack(self):
        with self.lock:
            if time.time() - self.last_time > HEARTBEAT_TIMEOUT:
                return {}
            return dict(self.data)

    def block(self):
        with self.lock:
            if self.last_ip and time.time() >= self.blocked_until:
                self.blocked_ip = self.last_ip
                self.blocked_until = time.time() + BLOCK_SECONDS
                self.data = {}
                return self.last_ip
        return None

    def is_blocked(self):
        with self.lock:
            return time.time() < self.blocked_until


def main():
    with open(LOG_FILE, "w", newline="") as f:
        csv.writer(f).writerow(COLUMNS)

    channel = AttackChannel()
    threading.Thread(target=channel.listen, daemon=True).start()

    veh, ins, gps = Vehicle(), INS(), GPSReceiver()
    use_ml = bool(globals().get("USE_ML", True)) and model_available()
    det = make_detector(use_ml=use_ml)                # rules + Kalman (+ ML arbiter when a trained model exists)
    print(f"[A] detection layers: rules + Kalman" + (" + ML arbiter" if use_ml else "  (no trained ML model found - run ml/train.py)"))
    print("[A] Vehicle started. Press Ctrl+C to stop.\n", flush=True)

    next_tick = time.time()
    while True:
        veh.step()
        ins.step(veh)
        attack = channel.get_attack()
        fix = gps.get_fix(veh, attack)

        res = det.step(fix, ins.lat, ins.lon, ins.speed, ins.heading)
        if res.correct_ins:
            ins.correct(fix["lat"], fix["lon"])       # fusion with trusted GPS

        if res.attack:
            alarm(res.status)                         # beep
            if AUTO_BLOCK:
                ip = channel.block()
                if ip:
                    print(f"[A] >>> ATTACK STOPPED: blocking attacker {ip} for {BLOCK_SECONDS}s", flush=True)

        m = res.metrics
        nav = (ins.lat, ins.lon)
        gps_err = dist_m((fix["lat"], fix["lon"]), (veh.lat, veh.lon)) if fix else None
        nav_err = dist_m(nav, (veh.lat, veh.lon))

        def r(x, n=2):
            return "" if x is None else round(x, n)
        row = [res.t, time.strftime("%H:%M:%S"), round(veh.lat, 7), round(veh.lon, 7),
               r(fix["lat"], 7) if fix else "", r(fix["lon"], 7) if fix else "",
               r(m.get("gps_speed_calc")), r(m.get("gps_speed_reported")), r(ins.speed),
               r(m.get("speed_gap")), r(m.get("pos_gap")),
               round(nav[0], 7), round(nav[1], 7), res.source, res.status,
               r(gps_err), r(nav_err), attack.get("mode", "normal"),
               int(channel.is_blocked()),
               "+".join(res.layers.keys()), r(m.get("kf_nis")), r(m.get("kf_lat"), 7), r(m.get("kf_lon"), 7), r(m.get("ml_p"), 3), r(m.get("ml_vetoed"), 0)]
        with open(LOG_FILE, "a", newline="") as f:
            csv.writer(f).writerow(row)

        print(f"t={res.t:3d} | {res.status:10s} | source={res.source:8s} | "
              f"speed_gap={r(m.get('speed_gap'),1)!s:>6} | pos_gap={r(m.get('pos_gap'),1)!s:>7} m | "
              f"GPS err={r(gps_err,0)!s:>5} m | NAV err={r(nav_err,1)} m | by={'+'.join(res.layers.keys()) or '-'}", flush=True)

        next_tick += TICK_SECONDS
        time.sleep(max(0, next_tick - time.time()))


if __name__ == "__main__":
    main()