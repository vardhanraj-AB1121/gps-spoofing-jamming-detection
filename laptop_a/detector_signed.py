# GPS_Live_Demo/laptop_a/detector_signed.py   -  Laptop A with AUTHENTICATED GPS (signed packets)
#   python laptop_a/detector_signed.py --eavesdrop <Laptop B IP>      (B can then hear the real GPS packets, like a real spoofer)
#   python laptop_a/detector_signed.py --eavesdrop 127.0.0.1          (everything on one laptop)
#   python laptop_a/detector_signed.py --no-auth ...                  (legacy GPS: trusts every packet - shows what signing prevents)
import os, sys, time, csv, socket, argparse
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from config import *
from core.sim import Vehicle, INS, GPSReceiver
from core.detector_core import make_detector, dist_m
from core.alarm import alarm
from core.auth import load_key
from core.gps_link import UdpInbox, SatelliteSource, ReceiverFrontEnd, COLLECT_DELAY_S
from ml.arbiter import model_available

DATA_DIR = os.path.join(ROOT, "data")
LOG_FILE = os.path.join(DATA_DIR, "live_log.csv")
EAVES_PORT = globals().get("EAVESDROP_PORT", 5006)
COLUMNS = ["t", "clock", "true_lat", "true_lon", "gps_lat", "gps_lon", "gps_speed_calc", "gps_speed_reported", "ins_speed",
           "speed_gap", "pos_gap_m", "nav_lat", "nav_lon", "nav_source", "status", "gps_error_m", "nav_error_m", "attacker_mode", "blocked",
           "layers", "kf_nis", "kf_lat", "kf_lon", "ml_p",
           "auth_mode", "fix_source", "pk_ok", "pk_bad_sig", "pk_stale", "pk_replay", "pk_malformed", "pk_unverified", "ml_vetoed"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--eavesdrop", default="", help="IP of the attacker laptop that may listen to the real GPS packets")
    ap.add_argument("--no-auth", action="store_true", help="legacy GPS without authentication")
    ap.add_argument("--max-age", type=float, default=2.0, help="freshness window in seconds")
    ap.add_argument("--no-block", action="store_true", help="do not block attacker IP addresses")
    ap.add_argument("--no-ml", action="store_true")
    a = ap.parse_args()
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(LOG_FILE, "w", newline="") as f:
        csv.writer(f).writerow(COLUMNS)

    key = load_key()
    auth = not a.no_auth
    inbox = UdpInbox(PORT)
    inbox.start()
    eaves = (a.eavesdrop, EAVES_PORT) if a.eavesdrop else None
    tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    veh, ins, gps = Vehicle(), INS(), GPSReceiver()
    source, front = SatelliteSource(key), ReceiverFrontEnd(key, auth_enabled=auth, max_age_s=a.max_age)
    use_ml = (not a.no_ml) and model_available()
    det = make_detector(use_ml=use_ml)
    print(f"[A] GPS authentication: {'ON (HMAC-SHA256, freshness %.1f s)' % a.max_age if auth else 'OFF (legacy - every packet is trusted)'}")
    print(f"[A] detection layers: rules + Kalman" + (" + ML arbiter" if use_ml else ""))
    print(f"[A] listening for GPS packets on UDP {PORT};  " + (f"copies of the real packets go to {a.eavesdrop}:{EAVES_PORT}" if eaves else "no eavesdropper configured (use --eavesdrop <ip>)"))
    print("[A] Ctrl+C to stop\n", flush=True)

    next_tick = time.time()
    while True:
        veh.step(); ins.step(veh)
        t_ms = int(time.time() * 1000)
        raw = source.packet(gps.get_fix(veh, {}), t_ms)                  # the genuine, signed GPS fix of this second
        if not inbox.jam_active():                                       # jamming drowns it at the vehicle ...
            inbox.add_local(raw, t_ms)
        if eaves:                                                        # ... but a nearby attacker still hears the real signal
            try:
                tx.sendto(raw, eaves)
            except OSError:
                pass
        time.sleep(COLLECT_DELAY_S)
        now_ms = time.time() * 1000
        rep = front.process(inbox.drain(), now_ms)
        fix = rep.fix
        res = det.step(fix, ins.lat, ins.lon, ins.speed, ins.heading)
        if res.correct_ins:
            ins.correct(fix["lat"], fix["lon"])

        c = rep.counts
        if rep.rejected:
            alarm("SPOOFING")
            print(f"[A] >>> {rep.rejected} FORGED / STALE / REPLAYED GPS packet(s) rejected "
                  f"(bad signature {c.get('bad_signature', 0)}, stale {c.get('stale', 0)}, replay {c.get('replay', 0)}, malformed {c.get('malformed', 0)})", flush=True)
        if res.attack:
            alarm(res.status)
        if not a.no_block:
            culprits = [ip for ip, n in rep.rejected_addrs.items() if ip != "local" and n >= 1]
            if res.attack and rep.source_addr not in ("", "local"):
                culprits.append(rep.source_addr)                         # a validly signed fix from a remote sender that turned out wrong
            for ip in set(culprits):
                if not inbox.is_blocked(ip):
                    inbox.block(ip, BLOCK_SECONDS)
                    print(f"[A] >>> ATTACK STOPPED: blocking sender {ip} for {BLOCK_SECONDS}s", flush=True)

        m, nav = res.metrics, (ins.lat, ins.lon)
        gps_err = dist_m((fix["lat"], fix["lon"]), (veh.lat, veh.lon)) if fix else None
        nav_err = dist_m(nav, (veh.lat, veh.lon))
        r = lambda x, n=2: "" if x is None else round(x, n)
        row = [res.t, time.strftime("%H:%M:%S"), round(veh.lat, 7), round(veh.lon, 7),
               r(fix["lat"], 7) if fix else "", r(fix["lon"], 7) if fix else "",
               r(m.get("gps_speed_calc")), r(m.get("gps_speed_reported")), r(ins.speed), r(m.get("speed_gap")), r(m.get("pos_gap")),
               round(nav[0], 7), round(nav[1], 7), res.source, res.status, r(gps_err), r(nav_err), rep.attacker_mode or "normal",
               int(any(inbox.is_blocked(ip) for ip in rep.rejected_addrs)), "+".join(res.layers.keys()), r(m.get("kf_nis")),
               r(m.get("kf_lat"), 7), r(m.get("kf_lon"), 7), r(m.get("ml_p"), 3),
               "signed" if auth else "legacy", ("remote" if rep.source_addr not in ("", "local") else "genuine") if fix else "none",
               c.get("ok", 0), c.get("bad_signature", 0), c.get("stale", 0), c.get("replay", 0), c.get("malformed", 0), c.get("unverified", 0), r(m.get("ml_vetoed"), 0)]
        with open(LOG_FILE, "a", newline="") as f:
            csv.writer(f).writerow(row)
        print(f"t={res.t:3d} | {res.status:10s} | source={res.source:8s} | fix={('remote' if rep.source_addr not in ('', 'local') else 'genuine') if fix else 'none':7s} | "
              f"packets ok={c.get('ok', c.get('unverified', 0))} rejected={rep.rejected} | GPS err={r(gps_err, 0)!s:>5} m | NAV err={r(nav_err, 1)} m | by={'+'.join(res.layers.keys()) or '-'}", flush=True)
        next_tick += TICK_SECONDS
        time.sleep(max(0, next_tick - time.time()))


if __name__ == "__main__":
    main()