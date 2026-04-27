"""Baselines for establishing performance targets.

Runs 7 baseline models on overallScore regression + grade classification and
reports MAE / grade accuracy with 95% bootstrap CI.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass

import numpy as np
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.linear_model import LinearRegression, LogisticRegression, Ridge
from sklearn.neighbors import KNeighborsRegressor
from sklearn.preprocessing import PolynomialFeatures

from data import grade, load_dataset


def bootstrap_ci(values: np.ndarray, metric_fn, n_boot: int = 1000, seed: int = 42):
    rng = np.random.default_rng(seed)
    n = len(values) if isinstance(values, np.ndarray) else len(values[0])
    stats = []
    for _ in range(n_boot):
        idx = rng.integers(0, n, size=n)
        stats.append(metric_fn(idx))
    lo, hi = np.percentile(stats, [2.5, 97.5])
    return float(np.mean(stats)), float(lo), float(hi)


@dataclass
class BaselineResult:
    name: str
    val_mae_100: float  # MAE in 0-100 scale
    val_mae_ci: tuple[float, float]
    val_grade_acc: float
    val_grade_pm1_acc: float
    val_r2: float

    def to_dict(self):
        return {
            "name": self.name,
            "val_mae_100": self.val_mae_100,
            "val_mae_ci_low": self.val_mae_ci[0],
            "val_mae_ci_high": self.val_mae_ci[1],
            "val_grade_acc": self.val_grade_acc,
            "val_grade_pm1_acc": self.val_grade_pm1_acc,
            "val_r2": self.val_r2,
        }


def _evaluate(y_true: np.ndarray, y_pred: np.ndarray, name: str) -> BaselineResult:
    y_pred = np.clip(y_pred, 0.0, 1.0)
    # MAE in 0-100 scale (raw score scale)
    mae_100 = float(np.mean(np.abs(y_true - y_pred)) * 100)
    # Bootstrap CI
    residuals = np.abs(y_true - y_pred) * 100

    def _mae(idx):
        return float(residuals[idx].mean())

    _, lo, hi = bootstrap_ci(residuals, _mae)

    g_true = grade(y_true)
    g_pred = grade(y_pred)
    acc = float(np.mean(g_true == g_pred))
    pm1 = float(np.mean(np.abs(g_true - g_pred) <= 1))

    # R^2
    ss_res = float(np.sum((y_true - y_pred) ** 2))
    ss_tot = float(np.sum((y_true - y_true.mean()) ** 2))
    r2 = 1.0 - ss_res / (ss_tot + 1e-12)

    return BaselineResult(
        name=name,
        val_mae_100=mae_100,
        val_mae_ci=(lo, hi),
        val_grade_acc=acc,
        val_grade_pm1_acc=pm1,
        val_r2=r2,
    )


def run_baselines():
    ds = load_dataset()
    X_tr, y_tr = ds.X_train, ds.overall_train
    X_va, y_va = ds.X_val, ds.overall_val

    results = []

    # 1. Majority class (grade 3)
    # Just predict train mean
    mean_pred = np.full_like(y_va, y_tr.mean())
    results.append(_evaluate(y_va, mean_pred, "MeanPredictor"))

    # 2. Majority class label (grade-wise)
    g_tr = grade(y_tr)
    majority_grade = int(np.bincount(g_tr).argmax())
    # Map grade back to midpoint of bucket
    bucket_midpoints = {1: 0.10, 2: 0.30, 3: 0.50, 4: 0.70, 5: 0.90}
    majority_pred = np.full_like(y_va, bucket_midpoints[majority_grade])
    results.append(_evaluate(y_va, majority_pred, "MajorityGrade"))

    # 3. 2-feature logistic (bfp, bmi)
    X_tr_2f = np.column_stack([X_tr[:, 4], X_tr[:, 5]])  # bfp, bmi
    X_va_2f = np.column_stack([X_va[:, 4], X_va[:, 5]])
    # Use LinearRegression then sigmoid for smooth [0,1]
    lr_2f = LinearRegression().fit(X_tr_2f, y_tr)
    pred_2f = np.clip(lr_2f.predict(X_va_2f), 0, 1)
    results.append(_evaluate(y_va, pred_2f, "TwoFeatureLinear"))

    # 4. k-NN (k=10)
    knn = KNeighborsRegressor(n_neighbors=10).fit(X_tr, y_tr)
    pred = knn.predict(X_va)
    results.append(_evaluate(y_va, pred, "kNN(10)"))

    # 5. LinearRegression
    lr = LinearRegression().fit(X_tr, y_tr)
    pred = lr.predict(X_va)
    results.append(_evaluate(y_va, pred, "LinearRegression"))

    # 6. Ridge (alpha grid)
    best_ridge_mae = np.inf
    best_alpha = 1.0
    for alpha in [0.01, 0.1, 1.0, 10.0]:
        r = Ridge(alpha=alpha).fit(X_tr, y_tr)
        m = np.mean(np.abs(y_va - np.clip(r.predict(X_va), 0, 1)))
        if m < best_ridge_mae:
            best_ridge_mae = m
            best_alpha = alpha
    ridge = Ridge(alpha=best_alpha).fit(X_tr, y_tr)
    pred = ridge.predict(X_va)
    results.append(_evaluate(y_va, pred, f"Ridge(alpha={best_alpha})"))

    # 7. Poly2 + Ridge (the mathematical upper bound of our model's expressiveness)
    poly = PolynomialFeatures(degree=2, include_bias=False)
    X_tr_p = poly.fit_transform(X_tr)
    X_va_p = poly.transform(X_va)
    best_p2_mae = np.inf
    best_p2_alpha = 1.0
    for alpha in [0.1, 1.0, 10.0, 100.0]:
        r = Ridge(alpha=alpha).fit(X_tr_p, y_tr)
        m = np.mean(np.abs(y_va - np.clip(r.predict(X_va_p), 0, 1)))
        if m < best_p2_mae:
            best_p2_mae = m
            best_p2_alpha = alpha
    poly_ridge = Ridge(alpha=best_p2_alpha).fit(X_tr_p, y_tr)
    pred = poly_ridge.predict(X_va_p)
    results.append(_evaluate(y_va, pred, f"Poly2+Ridge(alpha={best_p2_alpha})"))

    # 8. GradientBoosting (depth=3)
    gbm = GradientBoostingRegressor(
        n_estimators=200, max_depth=3, learning_rate=0.05, random_state=42
    ).fit(X_tr, y_tr)
    pred = gbm.predict(X_va)
    results.append(_evaluate(y_va, pred, "GradientBoosting"))

    return results


def format_table(results):
    header = f"{'Model':<35} {'MAE(0-100)':>12} {'95% CI':>20} {'Grade Acc':>10} {'±1 Grade':>10} {'R²':>8}"
    print(header)
    print("-" * len(header))
    for r in results:
        ci = f"[{r.val_mae_ci[0]:.2f}, {r.val_mae_ci[1]:.2f}]"
        print(
            f"{r.name:<35} {r.val_mae_100:>12.3f} {ci:>20} "
            f"{r.val_grade_acc:>10.3f} {r.val_grade_pm1_acc:>10.3f} {r.val_r2:>8.3f}"
        )


if __name__ == "__main__":
    print("Running 8 baselines on 04_NHANES (val set)...\n")
    results = run_baselines()
    format_table(results)

    out_path = os.path.join(os.path.dirname(__file__), "results", "baselines.json")
    with open(out_path, "w") as f:
        json.dump([r.to_dict() for r in results], f, indent=2)
    print(f"\nSaved: {out_path}")

    # Target derivation (v3 §2.7)
    ridge = [r for r in results if r.name.startswith("Ridge(")][0]
    poly2 = [r for r in results if r.name.startswith("Poly2+Ridge")][0]
    majority = [r for r in results if r.name == "MajorityGrade"][0]

    print("\n=== TARGET DERIVATION (v3 §2.7) ===")
    print(f"Ridge MAE: {ridge.val_mae_100:.2f} → Target MAE ≤ {ridge.val_mae_100:.2f}")
    print(
        f"Majority grade acc: {majority.val_grade_acc:.3f} "
        f"→ Target grade acc ≥ {majority.val_grade_acc + 0.15:.3f}"
    )
    print(f"Poly2+Ridge R²: {poly2.val_r2:.3f} → Target R² ≥ {poly2.val_r2 * 0.95:.3f}")
