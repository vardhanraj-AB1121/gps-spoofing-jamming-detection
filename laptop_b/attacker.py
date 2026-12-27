# GPS_Live_Demo/laptop_b/attacker.py
import os, sys, time, json, socket, threading
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import *

mode, mode_start = "normal", time.time()

MENU = """
=========== ATTACKER CONSOLE (Laptop B) ===========
 1 = normal (no attack)
 2 = POSITION JUMP  (~1 km sudden shift)
 3 = SLOW DRIFT     (position slowly pulled away)
 4 = SPEED SPOOF    (fake speed +50 m/s)
 5 = JAMMING        (GPS signal blocked)
 0 = quit
===================================================
"""
NAMES = {"1": "normal", "2": "jump", "3": "drift", "4": "speed", "5": "jam"}


def keyboard():
    global mode, mode_start
    print(MENU, flush=True)
    while True:
        try:
            c = input("Choose attack > ").strip()
        except EOFError:
            time.sleep(1000)
        if c == "0":
            os._exit(0)
        if c in NAMES:
            mode, mode_start = NAMES[c], time.time()
            print(f"[B] Mode changed to: {mode.upper()}", flush=True)


def build_packet():
    el = time.time() - mode_start
    p = {"mode": mode, "north_m": 0, "east_m": 0, "speed_add": 0, "jam": False}
    if mode == "jump":
        p["north_m"], p["east_m"] = 700, 700
    elif mode == "drift":
        p["north_m"], p["east_m"] = 1.5 * el, 3.0 * el
    elif mode == "speed":
        p["speed_add"] = 50
    elif mode == "jam":
        p["jam"] = True
    return p


if __name__ == "__main__":
    threading.Thread(target=keyboard, daemon=True).start()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    print(f"[B] Sending to Laptop A at {LAPTOP_A_IP}:{PORT}", flush=True)
    while True:
        sock.sendto(json.dumps(build_packet()).encode(), (LAPTOP_A_IP, PORT))
        time.sleep(TICK_SECONDS)
