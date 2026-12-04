"""Stockout-risk model (MB2): HistGradientBoosting scores from a trained bundle.

A bundle is `histgb.joblib` plus `manifest.json`. The manifest pins the feature order,
sklearn version, checksum, training cutoff and the risk target. Loading refuses anything
that does not match, because joblib executes code and a silent mismatch gives wrong scores.
"""
import hashlib
import json
from pathlib import Path

from ..data import MART_FEATURES
from ..schemas import ArtifactError, as_date
from .targets import check_target

# Row fields first, then mart columns. Missing values stay NaN for HistGB's native branch.
ROW_FEATURES = ("available_stock", "sales_7d", "sales_30d", "sales_90d", "vel90", "dos", "revenue_90d",
                "days_since_last_receipt")
FEATURES = ROW_FEATURES + MART_FEATURES
PARAMS = {"max_iter": 300, "learning_rate": .05, "max_leaf_nodes": 31, "min_samples_leaf": 50,
          "l2_regularization": 1., "early_stopping": False}


def feature_matrix(rows, names=FEATURES):
    """Feature vectors in `names` order; None becomes NaN, never zero."""
    def value(row, name):
        if name == "vel90":
            return row.daily_demand
        if name == "dos":
            return row.days_of_supply
        return row.features[name] if name in row.features else getattr(row, name, None)

    return [[float("nan") if (v := value(row, name)) is None else float(v) for name in names] for row in rows]


class RiskModel:
    def __init__(self, model, manifest):
        self.model = model
        self.manifest = manifest
        self.version = manifest["artifact_version"]
        self.target = check_target(manifest.get("risk_target", "dispensary_stockout"))
        self.horizon_days = manifest.get("label_horizon_days")

    @classmethod
    def load(cls, artifact_path, manifest_path):
        """Load a local bundle you trained or trust (joblib runs code on load)."""
        import joblib
        import sklearn
        try:
            manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
            if hashlib.sha256(Path(artifact_path).read_bytes()).hexdigest() != manifest["sha256"]:
                raise ArtifactError("Model file does not match the manifest checksum")
            if manifest["sklearn_version"] != sklearn.__version__:
                raise ArtifactError(f"Model was trained with sklearn {manifest['sklearn_version']}, "
                                    f"installed is {sklearn.__version__}")
            as_date(manifest["supervised_data_cutoff"])
            model = joblib.load(artifact_path)
            if list(getattr(model, "feature_names_in_", [])) != manifest["features"]:
                raise ArtifactError("Model features disagree with the manifest")
            return cls(model, manifest)
        except ArtifactError:
            raise
        except (OSError, ValueError, KeyError) as exc:
            raise ArtifactError(f"Cannot load the risk model: {exc}") from exc

    def check_snapshot(self, snapshot):
        """Refuse other datasets and decision dates inside the training labels (look-ahead)."""
        if snapshot.data_version not in self.manifest["compatible_data_versions"]:
            raise ArtifactError("The mart was rebuilt from another export; retrain the risk model")
        if as_date(self.manifest["supervised_data_cutoff"]) > snapshot.analysis_date:
            raise ArtifactError(f"The model saw outcomes up to {self.manifest['supervised_data_cutoff']}; "
                                "choose a later analysis date")

    def score(self, rows):
        """Probability-like score in [0, 1] per row, in row order."""
        import pandas as pd
        if not rows:
            return ()
        features = self.manifest["features"]
        frame = pd.DataFrame(feature_matrix(rows, features), columns=features)
        positive = list(self.model.classes_).index(1)
        return tuple(float(p) for p in self.model.predict_proba(frame)[:, positive])

    def explain(self, row, reference_rows, top=6):
        """Local what-if explanation for one product (feature occlusion).

        Each feature in turn is reset to the median of the reference rows (the products active on
        the same date) and the row is re-scored. `effect` = score now - score with the median value,
        so a positive effect means this feature pushes the risk up. The model itself produces every
        number; nothing here is a hand-written rule.
        """
        import math
        import pandas as pd
        features = self.manifest["features"]
        base = feature_matrix([row], features)[0]
        columns = list(zip(*feature_matrix(reference_rows, features))) if reference_rows else []
        medians = []
        for values in columns:
            finite = sorted(v for v in values if not math.isnan(v))
            medians.append(finite[len(finite) // 2] if finite else float("nan"))
        variants, changed = [base], []
        for i, median in enumerate(medians):
            if math.isnan(median) or (not math.isnan(base[i]) and abs(base[i] - median) < 1e-9):
                continue
            variant = list(base)
            variant[i] = median
            variants.append(variant)
            changed.append(i)
        frame = pd.DataFrame(variants, columns=features)
        positive = list(self.model.classes_).index(1)
        probs = self.model.predict_proba(frame)[:, positive]
        score = float(probs[0])
        effects = []
        for k, i in enumerate(changed, start=1):
            effects.append({
                "feature": features[i],
                "value": None if math.isnan(base[i]) else base[i],
                "median": medians[i],
                "score_with_median": float(probs[k]),
                "effect": score - float(probs[k]),
            })
        effects.sort(key=lambda e: abs(e["effect"]), reverse=True)
        return {"score": score, "method": "occlusion-median", "reference_size": len(reference_rows),
                "effects": effects[:top]}
