"""Surrogate models.

Two heads:

* a **feasibility classifier** over the whole DOE, converged and failed alike --
  predicts whether a design point is usable, which is NOT the same as whether
  Aspen converged (see `feasible_label`);
* **regressors** fitted on the converged subset only, predicting purity,
  conversion, duty and TAC.

Fitting regressors on the full set would be a mistake: failed cases have no
responses, and imputing them teaches the surrogate physics that does not exist.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor, RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    mean_absolute_error,
    r2_score,
    roc_auc_score,
)
from sklearn.model_selection import KFold, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

FEATURES = [
    "n_stages", "reac_start", "reac_end", "feed_meoh_stage", "feed_sa_stage",
    "reflux_ratio", "distillate_rate", "meoh_sa_ratio", "pressure", "holdup",
]

TARGETS = ["ms_mass_purity", "ms_purity", "conversion", "rd_reb_duty", "tac"]

# Tree ensembles cannot extrapolate, but an optimiser will happily drive them into
# corners where the prediction is still nonsense -- a mole fraction above 1, a
# negative duty. Clipping to physical bounds is not cosmetic: without it NSGA-II
# chases impossible designs and the Pareto front is meaningless.
PHYSICAL_BOUNDS: dict[str, tuple[float, float]] = {
    "ms_purity": (0.0, 1.0),
    "ms_mass_purity": (0.0, 1.0),
    "conversion": (0.0, 1.0),
    "rd_reb_duty": (0.0, np.inf),
    "tac": (0.0, np.inf),
}


# A design point is "feasible" if it makes sellable product, not if the solver
# happened to converge. In the 2000-case Aspen sweep only 35 cases failed to
# converge -- 1.75% -- so a classifier on convergence scores 98% by answering
# "yes" every time and learns nothing. The useful boundary is elsewhere: of the
# 1,965 converged cases, 272 produce essentially no methyl salicylate at all.
#
# That split is not a threshold I picked. The purity histogram is bimodal with
# an empty gap between them: 272 cases below 0.1, then 1, 1, 4 and 11 cases
# across the whole 0.1-0.5 range, then the main mass from 0.5 up. Any cut
# between 0.1 and 0.4 gives the same partition, so the boundary is a real
# feature of the process -- the column either establishes a reactive regime or
# it does not -- and the classifier learns where that cliff sits in the design
# space. That is the question an optimiser actually needs answered.
FEASIBLE_PURITY = 0.1

# Neighbours used by the trust region; see SurrogateBundle.novelty.
NOVELTY_K = 5


def feasible_label(df: pd.DataFrame, threshold: float = FEASIBLE_PURITY) -> pd.Series:
    """1 where the case converged AND produced product, else 0."""
    ok = df["converged"].astype(bool)
    for col in ("ms_mass_purity", "ms_purity"):
        if col in df.columns:
            return (ok & (df[col].fillna(0.0) >= threshold)).astype(int)
    return ok.astype(int)


def _make_regressor():
    try:
        from xgboost import XGBRegressor

        return XGBRegressor(
            n_estimators=600, max_depth=5, learning_rate=0.045,
            subsample=0.85, colsample_bytree=0.85,
            reg_lambda=1.0, n_jobs=-1, random_state=0,
        )
    except ImportError:
        return GradientBoostingRegressor(
            n_estimators=500, max_depth=4, learning_rate=0.05, random_state=0
        )


@dataclass
class SurrogateBundle:
    """Everything needed to evaluate a design point without Aspen."""

    classifier: Pipeline
    regressors: dict[str, object] = field(default_factory=dict)
    features: list[str] = field(default_factory=lambda: list(FEATURES))
    metrics: dict = field(default_factory=dict)
    # Observed range of each target in the training data, and the training
    # points themselves in standardised feature space. Both exist to stop the
    # optimiser mining extrapolation artefacts -- see `predict` and `novelty`.
    train_ranges: dict = field(default_factory=dict)
    train_points: np.ndarray | None = None
    train_mean: np.ndarray | None = None
    train_std: np.ndarray | None = None
    novelty_scale: float = 1.0
    novelty_k: int = 5

    # ---------------------------------------------------------- prediction

    def predict_feasible(self, X: pd.DataFrame) -> np.ndarray:
        return self.classifier.predict_proba(X[self.features])[:, 1]

    def predict(self, X: pd.DataFrame) -> pd.DataFrame:
        out = pd.DataFrame(index=X.index)
        for name, model in self.regressors.items():
            values = model.predict(X[self.features])
            low, high = PHYSICAL_BOUNDS.get(name, (-np.inf, np.inf))
            # Gradient-boosted trees are additive, so although no single tree
            # can leave the training range the SUM of 600 of them can. The RD
            # reboiler duty model duly predicted -2,386 cal/s at one corner of
            # the design space, against a training minimum of 101,746, and
            # NSGA-II parked its entire front on that one impossible point.
            # A physical bound of (0, inf) does not catch it; the observed data
            # range does.
            seen = self.train_ranges.get(name)
            if seen:
                low, high = max(low, seen[0]), min(high, seen[1])
            out[name] = np.clip(values, low, high)
        out["p_feasible"] = self.predict_feasible(X)
        return out

    def novelty(self, X: pd.DataFrame) -> np.ndarray:
        """How far each row sits from the body of the training data.

        Mean distance to the k nearest training points, expressed as a multiple
        of the median such distance within the training set. 1.0 means "as
        densely surrounded as a typical training point"; large values mean the
        surrogate is guessing.

        k matters. With k=1 a single stray neighbour satisfies the constraint,
        and in round 2 NSGA-II exploited exactly that: its front sat 1.8-2.7
        units from the nearest INFILL point while scoring 0.83-1.36 overall,
        because a handful of isolated sweep cases were close enough. Averaging
        over k neighbours asks for a populated neighbourhood rather than a
        lucky one.
        """
        if self.train_points is None:
            return np.zeros(len(X))
        z = (X[self.features].to_numpy(dtype=float) - self.train_mean) / self.train_std
        # ~2,300 x 10 training points: a brute-force distance matrix is cheap
        # and avoids a dependency.
        d = np.linalg.norm(z[:, None, :] - self.train_points[None, :, :], axis=2)
        k = min(self.novelty_k, d.shape[1])
        return np.sort(d, axis=1)[:, :k].mean(axis=1) / self.novelty_scale

    # ------------------------------------------------------------- storage

    def save(self, directory: str | Path) -> None:
        d = Path(directory)
        d.mkdir(parents=True, exist_ok=True)
        joblib.dump(self.classifier, d / "classifier.joblib")
        for name, model in self.regressors.items():
            joblib.dump(model, d / f"regressor_{name}.joblib")
        if self.train_points is not None:
            joblib.dump(
                {
                    "points": self.train_points,
                    "mean": self.train_mean,
                    "std": self.train_std,
                    "scale": self.novelty_scale,
                    "k": self.novelty_k,
                },
                d / "trust_region.joblib",
            )
        (d / "metadata.json").write_text(
            json.dumps(
                {
                    "features": self.features,
                    "metrics": self.metrics,
                    "train_ranges": {k: list(v) for k, v in self.train_ranges.items()},
                },
                indent=2,
            ),
            encoding="utf-8",
        )

    @classmethod
    def load(cls, directory: str | Path) -> "SurrogateBundle":
        d = Path(directory)
        meta = json.loads((d / "metadata.json").read_text(encoding="utf-8"))
        regressors = {
            p.stem.replace("regressor_", ""): joblib.load(p)
            for p in d.glob("regressor_*.joblib")
        }
        bundle = cls(
            classifier=joblib.load(d / "classifier.joblib"),
            regressors=regressors,
            features=meta["features"],
            metrics=meta.get("metrics", {}),
            train_ranges={
                k: tuple(v) for k, v in (meta.get("train_ranges") or {}).items()
            },
        )
        trust = d / "trust_region.joblib"
        if trust.exists():
            t = joblib.load(trust)
            bundle.train_points = t["points"]
            bundle.train_mean = t["mean"]
            bundle.train_std = t["std"]
            bundle.novelty_scale = float(t["scale"])
            bundle.novelty_k = int(t.get("k", NOVELTY_K))
        return bundle


def train(df: pd.DataFrame, targets: list[str] | None = None, seed: int = 0) -> SurrogateBundle:
    targets = targets or [t for t in TARGETS if t in df.columns]
    features = [f for f in FEATURES if f in df.columns]

    # ---- feasibility classifier, trained on everything
    X_all = df[features]
    y_all = feasible_label(df)
    Xtr, Xte, ytr, yte = train_test_split(
        X_all, y_all, test_size=0.2, random_state=seed, stratify=y_all
    )
    clf = Pipeline([
        ("scale", StandardScaler()),
        ("rf", RandomForestClassifier(
            n_estimators=500, min_samples_leaf=2, class_weight="balanced",
            n_jobs=-1, random_state=seed,
        )),
    ])
    clf.fit(Xtr, ytr)

    proba = clf.predict_proba(Xte)[:, 1]
    metrics: dict = {
        "classifier": {
            "n_train": int(len(Xtr)),
            "accuracy": float(accuracy_score(yte, proba > 0.5)),
            "roc_auc": float(roc_auc_score(yte, proba)) if yte.nunique() > 1 else None,
            "feasible_fraction": float(y_all.mean()),
            "label": f"converged and ms_mass_purity >= {FEASIBLE_PURITY}",
            "converged_fraction": float(df["converged"].astype(bool).mean()),
        },
        "regressors": {},
    }

    # ---- regressors, converged subset only
    ok = df[df["converged"].astype(bool)]
    regressors: dict[str, object] = {}
    train_ranges: dict[str, tuple[float, float]] = {}
    for target in targets:
        subset = ok.dropna(subset=[target])
        if len(subset) < 40:
            continue
        Xtr, Xte, ytr, yte = train_test_split(
            subset[features], subset[target], test_size=0.2, random_state=seed
        )
        model = _make_regressor()
        model.fit(Xtr, ytr)
        pred = model.predict(Xte)

        cv_scores = []
        for tr_idx, te_idx in KFold(5, shuffle=True, random_state=seed).split(subset):
            m = _make_regressor()
            m.fit(subset[features].iloc[tr_idx], subset[target].iloc[tr_idx])
            cv_scores.append(
                r2_score(subset[target].iloc[te_idx], m.predict(subset[features].iloc[te_idx]))
            )

        regressors[target] = model
        train_ranges[target] = (float(subset[target].min()), float(subset[target].max()))
        metrics["regressors"][target] = {
            "n_train": int(len(Xtr)),
            "r2_holdout": float(r2_score(yte, pred)),
            "mae_holdout": float(mean_absolute_error(yte, pred)),
            "r2_cv_mean": float(np.mean(cv_scores)),
            "r2_cv_std": float(np.std(cv_scores)),
        }

    # ---- trust region: where the surrogate has actually seen data
    pts = ok[features].to_numpy(dtype=float)
    mean = pts.mean(axis=0)
    std = np.where(pts.std(axis=0) == 0, 1.0, pts.std(axis=0))
    z = (pts - mean) / std
    dd = np.linalg.norm(z[:, None, :] - z[None, :, :], axis=2)
    np.fill_diagonal(dd, np.inf)
    k = min(NOVELTY_K, dd.shape[1])
    scale = float(np.median(np.sort(dd, axis=1)[:, :k].mean(axis=1))) or 1.0
    metrics["trust_region"] = {
        "n_points": int(len(z)),
        "k": int(k),
        "median_knn_distance": scale,
    }

    return SurrogateBundle(classifier=clf, regressors=regressors,
                           features=features, metrics=metrics,
                           train_ranges=train_ranges, train_points=z,
                           train_mean=mean, train_std=std, novelty_scale=scale,
                           novelty_k=NOVELTY_K)


def shap_importance(bundle: SurrogateBundle, df: pd.DataFrame, target: str):
    """Mean absolute SHAP value per feature. Returns None if shap is absent."""
    try:
        import shap
    except ImportError:
        return None
    model = bundle.regressors.get(target)
    if model is None:
        return None
    sample = df[bundle.features].sample(min(len(df), 800), random_state=0)
    values = shap.TreeExplainer(model).shap_values(sample)
    return (
        pd.Series(np.abs(values).mean(axis=0), index=bundle.features)
        .sort_values(ascending=False)
    )
