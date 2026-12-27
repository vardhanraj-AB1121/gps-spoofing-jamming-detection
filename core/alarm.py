import platform, subprocess, threading
from config import ALERT_SOUND


def _beep(kind):
    try:
        system = platform.system()
        if system == "Windows":
            import winsound
            if kind == "JAMMING":
                winsound.Beep(700, 400)                 # one long low beep
            else:
                winsound.Beep(1600, 200)                # two quick high beeps
                winsound.Beep(1100, 200)
        elif system == "Darwin":                        # macOS
            subprocess.run(["afplay", "/System/Library/Sounds/Sosumi.aiff"])
        else:                                           # Linux: terminal bell
            print("\a", end="", flush=True)
    except Exception:
        pass


def alarm(kind):
    if ALERT_SOUND:
        threading.Thread(target=_beep, args=(kind,), daemon=True).start()