# GPS_Live_Demo/ml/arbiter.py
# The ML arbiter sits on top of the rules + Kalman layers.
#   * rules alarms always stand (they are conservative)
#   * a Kalman-only alarm is VETOED when the model says "this looks like normal GPS error" (probability < p_low)
#   * the model can raise an alarm on its own when it is confident (probability >= p_high)
import os, json
import numpy as np
from ml.features import FeatureBuilder

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DIR = os.path.join(ROOT, "models", "ml_arbiter")


def model_available(model_dir=None):
    return os.path.exists(os.path.join(model_dir or DEFAULT_DIR, "meta.json"))


class MLArbiter:
    def __init__(self, model_dir=None, use_veto=True, use_boost=True):
        d = model_dir or DEFAULT_DIR
        if not model_available(d):
            raise FileNotFoundError(f"No trained ML model in {d}. Run: python ml/train.py")
        with open(os.path.join(d, "meta.json"), encoding="utf-8") as f:
            self.meta = json.load(f)
        self.kind = self.meta["kind"]
        self.p_high, self.p_low = float(self.meta["p_high"]), float(self.meta["p_low"])
        self.use_veto, self.use_boost = use_veto, use_boost
        if self.kind == "xgb":
            import xgboost as xgb
            self.model = xgb.Booster()
            self.model.load_model(os.path.join(d, "model.ubj"))
            self.model.set_param({"device": "cpu", "nthread": 1})      # one row at a time: CPU is faster than a GPU here
        else:
            import joblib
            self.model = joblib.load(os.path.join(d, "model.joblib"))
        self.fb = FeatureBuilder()

    def predict(self, x):
        x = x.reshape(1, -1)
        if self.kind == "xgb":
            return float(self.model.inplace_predict(x)[0])
        return float(self.model.predict_proba(x)[0, 1])

    def decide(self, ctx, by_layer, flags, metrics):
        x = self.fb.update(ctx, metrics, ctx.context)          # always feed the history, even when nothing is flagged
        p = self.predict(x) if ctx.fix is not None else None
        metrics["ml_p"] = p
        by = {k: list(v) for k, v in by_layer.items()}
        if p is not None and self.use_veto and "kalman" in by and "rules" not in by and p < self.p_low:
            del by["kalman"]
            metrics["ml_vetoed"] = 1.0
        if p is not None and self.use_boost and p >= self.p_high:
            by.setdefault("ml", []).append("SPOOFING")
        final = set()
        for v in by.values():
            final |= set(v)
        return final, by