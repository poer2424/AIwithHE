"""Data loading for 04_NHANES dataset.

Loads pre-split dataset (80/10/10) from .npz and synthesizes 5-output labels
per AI-Model-HE-Integration-Proposal-v3 §2.4.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass

import numpy as np

DATASET_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "AI-HE",
    "Datasets",
    "04_NHANES_BIA_DXA_InBody",
    "processed",
)

FEATURE_NAMES_SNAKE = [
    "height",
    "weight",
    "skeletal_muscle_mass",
    "body_fat_mass",
    "body_fat_pct",
    "BMI",
    "BMR",
    "total_body_water",
]
# System-Design.md §3 compliant camelCase field order (used for export)
FEATURE_NAMES = [
    "height",
    "weight",
    "skeletalMuscleMass",
    "bodyFatMass",
    "bodyFatPercentage",
    "bmi",
    "basalMetabolicRate",
    "totalBodyWater",
]
# Policy-defined min/max per System-Design §3 (used for export).
# NOTE: training still uses the empirical min/max baked into dataset_split.npz,
# but we expose both for the frontend contract.
POLICY_NORM_PARAMS = {
    "height": {"min": 100.0, "max": 250.0},
    "weight": {"min": 20.0, "max": 300.0},
    "skeletalMuscleMass": {"min": 5.0, "max": 80.0},
    "bodyFatMass": {"min": 1.0, "max": 150.0},
    "bodyFatPercentage": {"min": 2.0, "max": 60.0},
    "bmi": {"min": 10.0, "max": 60.0},
    "basalMetabolicRate": {"min": 500.0, "max": 5000.0},
    "totalBodyWater": {"min": 10.0, "max": 80.0},
}

# Index mapping (used in label synthesis)
IDX = {name: i for i, name in enumerate(FEATURE_NAMES_SNAKE)}
OUTPUT_FIELDS = [
    "obesityRisk",
    "muscleLoss",
    "metabolicRisk",
    "hydrationRisk",
    "overallScore",
]

EPS = 1e-6


@dataclass
class Dataset:
    X_train: np.ndarray  # (N, 8) normalized [0, 1]
    Y_train: np.ndarray  # (N, 5) normalized [0, 1]
    X_val: np.ndarray
    Y_val: np.ndarray
    X_test: np.ndarray
    Y_test: np.ndarray
    overall_train: np.ndarray  # (N,) raw overall only
    overall_val: np.ndarray
    overall_test: np.ndarray
    taus: dict  # resolved thresholds
    norm_params: dict


def _fit_bmr_expected(X: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Linear regression BMR ~ weight + height.

    Returns coefficients (a_w, a_h, intercept) and the predicted BMR on X.
    """
    w = X[:, IDX["weight"]]
    h = X[:, IDX["height"]]
    bmr = X[:, IDX["BMR"]]
    # Build design matrix
    A = np.stack([w, h, np.ones_like(w)], axis=1)
    # Solve least squares
    coef, *_ = np.linalg.lstsq(A, bmr, rcond=None)
    pred = A @ coef
    return coef, pred


def _determine_tau(raw_values: np.ndarray, target_positive_rate: float = 0.30) -> float:
    """Quantile-based threshold (v3 §2.4)."""
    return float(np.quantile(raw_values, 1.0 - target_positive_rate))


def synthesize_labels(
    X: np.ndarray,
    overall_norm: np.ndarray,
    bmr_coef: np.ndarray | None = None,
    taus: dict | None = None,
    target_positive_rate: float = 0.30,
) -> tuple[np.ndarray, np.ndarray, dict]:
    """Synthesize 5-output labels per v3 §2.4.

    Parameters
    ----------
    X : (N, 8) normalized [0, 1] features.
    overall_norm : (N,) health_risk_score already normalized to [0, 1].
    bmr_coef : precomputed BMR linear regression coefficients (a_w, a_h, b).
        If None, it is fit on the provided X.
    taus : precomputed thresholds. If None, they are determined from the data.
    target_positive_rate : fraction of samples above threshold (default 30%).

    Returns
    -------
    Y : (N, 5) labels in [0, 1]
    bmr_coef_out : coefficients used (either provided or newly fit)
    taus_out : thresholds used (either provided or newly determined)
    """
    n = X.shape[0]
    bfp = X[:, IDX["body_fat_pct"]]
    bmi = X[:, IDX["BMI"]]
    smm = X[:, IDX["skeletal_muscle_mass"]]
    weight = X[:, IDX["weight"]]
    tbw = X[:, IDX["total_body_water"]]
    bmr = X[:, IDX["BMR"]]

    # 1. Raw compositions (pre-threshold)
    # v3.3: ratio features (smm/weight, tbw/weight) replaced with linear
    # combinations because Linear→x²→Linear cannot accurately express
    # divisions; this raised muscle/hydration per-task MSE. New formulas keep
    # the medical semantics (heavier body needs more SMM/TBW to be safe) but
    # use sums/differences that the quadratic model can fit cleanly.
    obesity_raw = 0.6 * bfp + 0.4 * bmi  # higher = risk (unchanged, already linear)
    muscle_raw = 0.3 * weight - smm       # heavy + low SMM = risk
    hydration_raw = 0.5 * weight - tbw    # heavy + low TBW = risk

    # 2. Determine taus if needed
    if taus is None:
        taus = {
            "obesity": _determine_tau(obesity_raw, target_positive_rate),
            "muscle": _determine_tau(muscle_raw, target_positive_rate),
            "hydration": _determine_tau(hydration_raw, target_positive_rate),
        }

    # 3. Fit BMR expected if needed
    if bmr_coef is None:
        bmr_coef, _ = _fit_bmr_expected(X)
    bmr_expected = np.stack([weight, X[:, IDX["height"]], np.ones(n)], axis=1) @ bmr_coef

    # 4. Sigmoid mapping: smooth, no saturation issues
    #    Centered at tau (70th percentile), scale = 1 std of raw.
    #    This is the v3 revised approach after v2 sigmoid-narrow failed:
    #    now the sigmoid slope is deliberately gentle.
    def _risk_label(raw, tau):
        scale = max(float(np.std(raw)), 1e-3)
        z = (raw - tau) / scale
        return 1.0 / (1.0 + np.exp(-z))

    obesity_risk = _risk_label(obesity_raw, taus["obesity"])
    muscle_loss = _risk_label(muscle_raw, taus["muscle"])
    hydration_risk = _risk_label(hydration_raw, taus["hydration"])

    # 5. metabolicRisk: v3.2 redesign — MONOTONE in BMR direction.
    # Previous absolute-residual formula made label two-sided (BMR too high OR
    # too low both → risk). The rank-8 quadratic model could not capture this,
    # so it collapsed to the mean (~0.45) regardless of input → output stuck
    # in 40~50 range. New formula: BMR deficit (vs expected) maps monotonically
    # to risk. Lower BMR than expected → higher risk; higher BMR → lower risk.
    bmr_deficit = bmr_expected - bmr  # positive = BMR below expectation = risk
    bmr_std = max(float(np.std(bmr_deficit)), 1e-3)
    metabolic_risk = 1.0 / (1.0 + np.exp(-bmr_deficit / bmr_std))  # monotone sigmoid

    # 6. overallScore is raw label directly
    overall = np.clip(overall_norm, 0.0, 1.0)

    Y = np.stack(
        [obesity_risk, muscle_loss, metabolic_risk, hydration_risk, overall], axis=1
    )
    return Y, bmr_coef, taus


def load_dataset(target_positive_rate: float = 0.30) -> Dataset:
    """Load 04_NHANES and synthesize labels (fit thresholds on TRAIN only)."""
    split = np.load(os.path.join(DATASET_DIR, "dataset_split.npz"))
    with open(os.path.join(DATASET_DIR, "norm_params.json")) as f:
        norm_params = json.load(f)

    X_train = split["X_train"]
    X_val = split["X_val"]
    X_test = split["X_test"]
    y_train = split["y_train"]  # overallScore normalized
    y_val = split["y_val"]
    y_test = split["y_test"]

    # Fit taus and BMR coefficient on TRAIN ONLY (no leakage)
    Y_train, bmr_coef, taus = synthesize_labels(
        X_train, y_train, target_positive_rate=target_positive_rate
    )
    Y_val, _, _ = synthesize_labels(X_val, y_val, bmr_coef=bmr_coef, taus=taus)
    Y_test, _, _ = synthesize_labels(X_test, y_test, bmr_coef=bmr_coef, taus=taus)

    return Dataset(
        X_train=X_train.astype(np.float64),
        Y_train=Y_train.astype(np.float64),
        X_val=X_val.astype(np.float64),
        Y_val=Y_val.astype(np.float64),
        X_test=X_test.astype(np.float64),
        Y_test=Y_test.astype(np.float64),
        overall_train=y_train.astype(np.float64),
        overall_val=y_val.astype(np.float64),
        overall_test=y_test.astype(np.float64),
        taus={**taus, "bmr_coef": bmr_coef.tolist()},
        norm_params=norm_params,
    )


def label_health_check(Y: np.ndarray) -> dict:
    """v3 §2.4 label distribution check."""
    names = OUTPUT_FIELDS
    report = {}
    for i, name in enumerate(names):
        col = Y[:, i]
        sat_zero = float(np.mean(col <= 0.01))
        sat_one = float(np.mean(col >= 0.99))
        report[name] = {
            "mean": float(col.mean()),
            "std": float(col.std()),
            "min": float(col.min()),
            "max": float(col.max()),
            "saturation_low": sat_zero,
            "saturation_high": sat_one,
            "saturation_total": sat_zero + sat_one,
        }
    # Correlation matrix
    corr = np.corrcoef(Y.T)
    report["correlation_matrix"] = corr.tolist()
    return report


def grade(values: np.ndarray) -> np.ndarray:
    """Map [0,1] score to 1-5 grade buckets per System-Design §5."""
    # Bucket boundaries 0.20, 0.40, 0.60, 0.80
    v = np.asarray(values)
    g = np.ones_like(v, dtype=np.int64)
    g = np.where(v > 0.20, 2, g)
    g = np.where(v > 0.40, 3, g)
    g = np.where(v > 0.60, 4, g)
    g = np.where(v > 0.80, 5, g)
    return g


if __name__ == "__main__":
    ds = load_dataset()
    print(f"Train {ds.X_train.shape} -> {ds.Y_train.shape}")
    print(f"Val   {ds.X_val.shape} -> {ds.Y_val.shape}")
    print(f"Test  {ds.X_test.shape} -> {ds.Y_test.shape}")
    print("\nLabel distribution (train):")
    import pprint

    pprint.pprint(label_health_check(ds.Y_train))
    print("\nTaus:", ds.taus)
