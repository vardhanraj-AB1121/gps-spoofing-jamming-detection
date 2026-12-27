# GPS_Live_Demo/ml/device.py
# GPU detection for XGBoost.  Uses the GPU (CUDA) when the machine really has one, otherwise the CPU.
import json, subprocess, warnings


def pick_device(verbose=True):
    """Returns 'cuda' only if XGBoost really trains on a GPU here (it silently falls back to CPU otherwise)."""
    dev = "cpu"
    try:
        import numpy as np
        import xgboost as xgb
        X = np.random.rand(64, 4).astype("float32")
        y = (X[:, 0] > 0.5).astype(int)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            clf = xgb.XGBClassifier(n_estimators=2, device="cuda", tree_method="hist").fit(X, y)
        used = json.loads(clf.get_booster().save_config())["learner"]["generic_param"]["device"]
        if str(used).startswith("cuda"):
            dev = "cuda"
    except Exception:
        dev = "cpu"
    if verbose:
        name = ""
        if dev == "cuda":
            try:
                name = subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
                                      capture_output=True, text=True, timeout=10).stdout.strip().splitlines()[0]
            except Exception:
                pass
        print(f"[ml] training device: {dev}" + (f" ({name})" if name else "  (no usable GPU found - using CPU)"))
    return dev