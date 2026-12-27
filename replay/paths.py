# GPS_Live_Demo/replay/paths.py
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def datasets_dir(override=None):
    """Default: <project>/datasets   (override with --datasets or the GPS_DATASETS environment variable)."""
    return override or os.environ.get("GPS_DATASETS") or os.path.join(ROOT, "datasets")


def cache_dir():
    d = os.path.join(ROOT, "cache")
    os.makedirs(d, exist_ok=True)
    return d