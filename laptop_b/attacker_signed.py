# GPS_Live_Demo/laptop_b/attacker_signed.py   -  Laptop B against AUTHENTICATED GPS
#   python laptop_b/attacker_signed.py                 (attacker does NOT have the key)
#   python laptop_b/attacker_signed.py --stolen-key    (attacker has stolen the key: modes 7-9)
# Laptop A must run:  python laptop_a/detector_signed.py --eavesdrop <this laptop's IP>
import os, sys, time, json, socket, threading, argparse
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import *
from core.auth import load_key
from core.attack_packets import SignedAttacker, MODES

EAVES_PORT = globals().get("EAVESDROP_PORT", 5006)
MENU = """
============ ATTACKER CONSOLE (Laptop B) - authenticated GPS ============
 1 = normal            (only listens to the real GPS signal)
 2 = FORGED JUMP       (fake fix ~1 km away, no valid signature)
 3 = FORGED DRIFT      (fake fix slowly pulled away, no valid signature)
 4 = FORGED SPEED      (fake speed +50 m/s, no valid signature)
 5 = JAMMING           (drowns the real signal at the vehicle)
 6 = REPLAY            (re-sends real signed packets from 10 s ago)
 7 = STOLEN-KEY JUMP   (validly signed fake fix)          [needs --stolen-key]
 8 = STOLEN-KEY DRIFT  (validly signed, slowly drifting)  [needs --stolen-key]
 9 = MEACONING         (jam + re-send the previous real packet) [needs --stolen-key]
 0 = quit
=========================================================================
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stolen-key", action="store_true", help="the attacker knows the real key")
    a = ap.parse_args()
    att = SignedAttacker(stolen_key=load_key() if a.stolen_key else None)
    rx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); rx.bind(("0.0.0.0", EAVES_PORT))
    tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    target = (LAPTOP_A_IP, PORT)

    def send_later(delay_ms, raw):
        threading.Timer(delay_ms / 1000.0, lambda: tx.sendto(raw, target)).start()

    def keyboard():
        print(MENU, flush=True)
        while True:
            try:
                c = input("Choose attack > ").strip()
            except EOFError:
                time.sleep(1000)
            if c == "0":
                os._exit(0)
            if c.isdigit() and int(c) in MODES:
                name = MODES[int(c)]
                if name in ("stolen_jump", "stolen_drift", "meaconing") and not a.stolen_key:
                    print("[B] this mode needs the key - restart with --stolen-key", flush=True)
                    continue
                att.set_mode(name)
                print(f"[B] Mode: {name.upper()}", flush=True)

    def jam_heartbeat():
        while True:
            if att.jam_active():
                tx.sendto(json.dumps({"type": "jam", "mode": att.mode}).encode(), target)
            time.sleep(1.0)

    threading.Thread(target=keyboard, daemon=True).start()
    threading.Thread(target=jam_heartbeat, daemon=True).start()
    print(f"[B] sending to Laptop A at {LAPTOP_A_IP}:{PORT}; listening for the real GPS packets on UDP {EAVES_PORT}"
          f"{'  (key STOLEN)' if a.stolen_key else '  (no key)'}", flush=True)
    heard = 0
    while True:
        raw, _ = rx.recvfrom(4096)
        heard += 1
        if heard == 1:
            print("[B] hearing the real GPS packets from Laptop A", flush=True)
        for delay, out in att.on_genuine(raw, time.time() * 1000):
            send_later(delay, out)


if __name__ == "__main__":
    main()