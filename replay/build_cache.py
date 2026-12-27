# GPS_Live_Demo/replay/build_cache.py
# Run once from the project folder (takes a few minutes; the big GnssLog files are the slow part):
#     python replay/build_cache.py
#     python replay/build_cache.py --datasets D:\path\to\datasets
#     python replay/build_cache.py --no-imu              (positions only, much faster)
#     python replay/build_cache.py --max-phones 3        (parse only 3 phone logs - quick test)
import os, sys, time, pickle, argparse
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from replay.paths import datasets_dir, cache_dir
from replay.geolife import load_geolife_tracks
from replay.phones import load_phone_tracks


def save(tracks, name):
    p = os.path.join(cache_dir(), name)
    with open(p, "wb") as f:
        pickle.dump(tracks, f, protocol=4)
    return p


def load_cached(name):
    p = os.path.join(cache_dir(), name)
    if not os.path.exists(p):
        return None
    with open(p, "rb") as f:
        return pickle.load(f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--datasets", default=None)
    ap.add_argument("--no-imu", action="store_true")
    ap.add_argument("--max-phones", type=int, default=None)
    ap.add_argument("--max-geolife-files", type=int, default=None)
    ap.add_argument("--skip-geolife", action="store_true")
    ap.add_argument("--skip-phones", action="store_true")
    a = ap.parse_args()
    ds = datasets_dir(a.datasets)
    print("datasets folder:", ds)
    if not os.path.isdir(ds):
        sys.exit("!! datasets folder not found - pass --datasets <path>")
    t0 = time.time()
    if not a.skip_geolife:
        print("GeoLife ...")
        tr = load_geolife_tracks(ds, max_files=a.max_geolife_files)
        print("  saved ->", save(tr, "geolife_tracks.pkl"), f"({len(tr)} tracks, {sum(len(t) for t in tr) / 3600:.1f} hours)")
    if not a.skip_phones:
        print("Smartphone Decimeter ...")
        tr = load_phone_tracks(ds, with_imu=not a.no_imu, max_phones=a.max_phones)
        print("  saved ->", save(tr, "phone_tracks.pkl"), f"({len(tr)} tracks, {sum(len(t) for t in tr) / 3600:.1f} hours)")
    print(f"done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()