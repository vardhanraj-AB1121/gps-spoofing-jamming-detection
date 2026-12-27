# ------------------------------------------------------------
# GPS_Live_Demo/config.py   (same file on BOTH laptops)
# ------------------------------------------------------------

# >>> Laptop B must put Laptop A's IP address here <<<
# (use "127.0.0.1" to test everything on ONE laptop)
LAPTOP_A_IP = "127.0.0.1"
PORT = 5005

# Vehicle (simulated)
START_LAT = 17.3850
START_LON = 78.4867
SPEED_MPS = 15.0          # vehicle speed (m/s)
START_HEADING = 45.0      # degrees (0 = North, 90 = East)
TURN_RATE = 0.3           # degrees per second (gentle curve)
TICK_SECONDS = 1.0        # 1 update per second

# Sensor noise
GPS_NOISE_M = 1.5
INS_SPEED_NOISE = 0.3
INS_HEADING_NOISE = 0.5

# Detection rules
SPEED_THRESHOLD = 20.0    # m/s  (from your PPT)
POS_THRESHOLD = 30.0      # metres (catches slow drift)
NO_FIX_LIMIT = 2          # seconds without GPS fix => jamming
RECOVERY_SECONDS = 5      # clean seconds needed to trust GPS again

# Defence
AUTO_BLOCK = True         # block the attacker's IP after detection
BLOCK_SECONDS = 20
HEARTBEAT_TIMEOUT = 3.0   # attacker silent this long => attack over
ALERT_SOUND = True        # beep when an attack is detected (set False to mute)