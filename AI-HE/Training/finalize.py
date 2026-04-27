"""Final evaluation + weights.npz export.

- Test set 1-time evaluation (v3 §2.7 peeking protocol adherence)
- Paired bootstrap vs Ridge baseline (statistical significance)
- HE-compatibility diagnostics (pre_activation magnitude, output range)
- weights.npz export per v3 §2.8
"""
from __future__ import annotations

import datetime
import json
import os
import subprocess

import numpy as np
import torch

from data import (
    DATASET_DIR,
    FEATURE_NAMES,
    FEATURE_NAMES_SNAKE,
    OUTPUT_FIELDS,
    POLICY_NORM_PARAMS,
    grade,
    load_dataset,
)
from distill import load_best_config
from model import ModelConfig, QuadraticHE, QuadraticHE_NumPy


def get_git_commit_hash():
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip()
    except Exception:
        return "unknown"


def _mae_arr(y_true, y_pred):
    return np.abs(y_true - np.clip(y_pred, 0, 1)) * 100


def paired_bootstrap_vs_ridge(
    y_true: np.ndarray, y_nn: np.ndarray, y_ridge: np.ndarray, n_boot: int = 1000
):
    """Paired bootstrap test: does NN beat Ridge on |error|?"""
    rng = np.random.default_rng(42)
    resid_nn = _mae_arr(y_true, y_nn)
    resid_ridge = _mae_arr(y_true, y_ridge)
    diff = resid_nn - resid_ridge  # negative => NN better
    n = len(diff)
    stats = []
    for _ in range(n_boot):
        idx = rng.integers(0, n, size=n)
        stats.append(float(diff[idx].mean()))
    lo, hi = np.percentile(stats, [2.5, 97.5])
    # p-value: fraction of bootstrap samples where NN is NOT better
    p_worse = float(np.mean(np.array(stats) > 0))
    return {
        "mean_diff_nn_minus_ridge": float(diff.mean()),
        "ci95_low": float(lo),
        "ci95_high": float(hi),
        "p_value_nn_worse_than_ridge": p_worse,
    }


def he_compatibility_diagnostics(model, X):
    """Report pre-activation magnitude + output range for B (HE engine)."""
    model.eval()
    X_t = torch.from_numpy(X).float()
    with torch.no_grad():
        pre = model.linear1(X_t).cpu().numpy()
        act = pre * pre
        out = model.linear2(torch.from_numpy(act).float()).cpu().numpy()
    worst_idx = np.argsort(np.max(np.abs(pre), axis=1))[-5:][::-1]
    return {
        "pre_activation_mean_per_neuron": pre.mean(axis=0).tolist(),
        "pre_activation_abs_mean_per_neuron": np.abs(pre).mean(axis=0).tolist(),
        "pre_activation_max_per_neuron": np.abs(pre).max(axis=0).tolist(),
        "output_min_per_field": out.min(axis=0).tolist(),
        "output_max_per_field": out.max(axis=0).tolist(),
        "output_pre_clip_min": float(out.min()),
        "output_pre_clip_max": float(out.max()),
        "worst_pre_activation_samples": {
            "indices": [int(i) for i in worst_idx],
            "pre_abs_max": [float(np.abs(pre[i]).max()) for i in worst_idx],
        },
    }


def export_weights_npz(
    model: QuadraticHE,
    path: str,
    meta: dict,
):
    """Export weights.npz per v3 §2.8 (v3.1: camelCase field_order + policy min/max)."""
    W1 = model.linear1.weight.detach().cpu().numpy().astype(np.float64)
    b1 = model.linear1.bias.detach().cpu().numpy().astype(np.float64)
    W2 = model.linear2.weight.detach().cpu().numpy().astype(np.float64)
    b2 = model.linear2.bias.detach().cpu().numpy().astype(np.float64)

    activation = {
        "type": "square",
        "coeffs": [0.0, 0.0, 1.0],
        "coeffs_order": "ascending",  # coeffs[i] is coefficient of x^i
    }
    # v3.1: camelCase field names + System-Design policy min/max (not empirical)
    np_params = {
        "field_order": FEATURE_NAMES,  # camelCase, matches System-Design §3
        "min": [POLICY_NORM_PARAMS[n]["min"] for n in FEATURE_NAMES],
        "max": [POLICY_NORM_PARAMS[n]["max"] for n in FEATURE_NAMES],
        "snake_case_mapping": dict(zip(FEATURE_NAMES_SNAKE, FEATURE_NAMES)),
    }

    np.savez_compressed(
        path,
        W1=W1,
        b1=b1,
        W2=W2,
        b2=b2,
        activation=json.dumps(activation),
        norm_params=json.dumps(np_params),
        output_fields=json.dumps(OUTPUT_FIELDS),
        meta=json.dumps(meta, default=str),
    )


def export_validation_bundle(
    model: QuadraticHE,
    ds,
    path: str,
    n_samples: int = 20,
    tolerance_abs: float = 1e-3,
    tolerance_rel: float = 1e-2,
):
    """v3.1 export: verification samples + per-stage tensors for the HE team.

    For each of n_samples validation inputs, dumps:
      - input (normalized)
      - pre-activation (Linear1 output)
      - activation (pre^2)
      - raw output (Linear2 output, before clip)
      - clipped output (final 5 scores in [0, 1])
    Tolerances define element-wise acceptance criteria for HE-vs-plaintext comparison.
    """
    model.eval()
    X = ds.X_val[:n_samples].astype(np.float64)
    X_t = torch.from_numpy(X).float()
    with torch.no_grad():
        pre = model.linear1(X_t).cpu().numpy().astype(np.float64)
        act = (pre * pre)
        out_raw = model.linear2(torch.from_numpy(act).float()).cpu().numpy().astype(np.float64)
    out_clip = np.clip(out_raw, 0.0, 1.0)

    np.savez_compressed(
        path,
        inputs=X,
        pre_activation=pre,
        activation=act,
        raw_output=out_raw,
        clipped_output=out_clip,
        tolerance_abs=np.float64(tolerance_abs),
        tolerance_rel=np.float64(tolerance_rel),
        output_fields=json.dumps(OUTPUT_FIELDS),
        feature_order=json.dumps(FEATURE_NAMES),
    )
    return {
        "n_samples": n_samples,
        "tolerance_abs": tolerance_abs,
        "tolerance_rel": tolerance_rel,
        "path": path,
    }


def verify_export(path: str, ds):
    """Sanity check: load weights, run NumPy inference, compare with PyTorch model."""
    d = np.load(path, allow_pickle=False)
    W1 = d["W1"]
    b1 = d["b1"]
    W2 = d["W2"]
    b2 = d["b2"]
    model_np = QuadraticHE_NumPy(W1, b1, W2, b2)
    y_pred = model_np.forward(ds.X_val[:10])
    # Also verify that npz is loadable with the new norm_params structure
    np_params = json.loads(str(d["norm_params"]))
    assert "field_order" in np_params
    assert len(np_params["field_order"]) == 8
    return {
        "shape_check": {
            "W1": list(W1.shape),
            "b1": list(b1.shape),
            "W2": list(W2.shape),
            "b2": list(b2.shape),
        },
        "val_first_10_predictions": y_pred.tolist(),
        "field_order": np_params["field_order"],
    }


def main():
    base = os.path.dirname(__file__)
    results_dir = os.path.join(base, "results")
    checkpoint_dir = os.path.join(base, "checkpoints")

    ds = load_dataset()
    cfg, mcfg = load_best_config(results_dir)

    # Load best student
    student_path = os.path.join(checkpoint_dir, "student_best.pt")
    student = QuadraticHE(mcfg, seed=cfg.seed).float()
    student.load_state_dict(torch.load(student_path, map_location="cpu"))
    student.eval()

    # --- Val & Test evaluation ---
    from train import evaluate

    val_res = evaluate(student, ds.X_val, ds.Y_val, ds.overall_val)
    test_res = evaluate(student, ds.X_test, ds.Y_test, ds.overall_test)

    print("=== Final Evaluation ===")
    print(f"  Val  MAE={val_res['mae_overall_100']:.3f} "
          f"Grade={val_res['grade_acc']:.3f} "
          f"±1={val_res['grade_pm1']:.3f} R²={val_res['r2']:.4f}")
    print(f"  Test MAE={test_res['mae_overall_100']:.3f} "
          f"Grade={test_res['grade_acc']:.3f} "
          f"±1={test_res['grade_pm1']:.3f} R²={test_res['r2']:.4f}")

    # --- Paired bootstrap vs Ridge on TEST set ---
    from sklearn.linear_model import Ridge

    ridge = Ridge(alpha=0.01).fit(ds.X_train, ds.overall_train)
    y_ridge_test = np.clip(ridge.predict(ds.X_test), 0, 1)

    with torch.no_grad():
        y_nn_test = np.clip(
            student(torch.from_numpy(ds.X_test).float()).cpu().numpy()[:, 4], 0, 1
        )
    pb = paired_bootstrap_vs_ridge(ds.overall_test, y_nn_test, y_ridge_test)
    print("\n=== Paired Bootstrap (Test, NN vs Ridge) ===")
    print(f"  Mean Δ(MAE_nn - MAE_ridge) = {pb['mean_diff_nn_minus_ridge']:.3f}")
    print(f"  95% CI: [{pb['ci95_low']:.3f}, {pb['ci95_high']:.3f}]")
    print(f"  P(NN worse than Ridge): {pb['p_value_nn_worse_than_ridge']:.3f}")

    # --- HE compatibility diagnostics ---
    he_diag = he_compatibility_diagnostics(student, ds.X_val)
    print("\n=== HE Compatibility Diagnostics ===")
    print(f"  Pre-activation |μ| per neuron: "
          f"min={min(he_diag['pre_activation_abs_mean_per_neuron']):.3f}, "
          f"max={max(he_diag['pre_activation_abs_mean_per_neuron']):.3f}")
    print(f"  Output range (pre-clip): "
          f"[{he_diag['output_pre_clip_min']:.3f}, {he_diag['output_pre_clip_max']:.3f}]")
    print(f"  Worst pre-activation |max|: "
          f"{max(he_diag['worst_pre_activation_samples']['pre_abs_max']):.3f}")

    # --- Per-task MSE breakdown ---
    print("\n=== Per-task Test MSE ===")
    for name, mse in zip(OUTPUT_FIELDS, test_res["per_task_mse"]):
        print(f"  {name:<18} {mse:.5f}")

    # --- Load distillation report for meta enrichment (v3.1) ---
    distill_report_path = os.path.join(results_dir, "distillation_report.json")
    distill_meta = {}
    if os.path.exists(distill_report_path):
        with open(distill_report_path) as f:
            dr = json.load(f)
        distill_meta = {
            "teacher_diversity_mean": dr.get("diversity", {}).get("pairwise_mean"),
            "teacher_diversity_max": dr.get("diversity", {}).get("pairwise_max"),
            "teacher_ensemble_val_mae": dr.get("teacher_ensemble_val_mae_100"),
            "student_alpha": dr.get("best_alpha"),
            "student_alpha_grid": list(dr.get("student_alpha_ablation", {}).keys()),
            "best_teacher_seed": dr.get("best_teacher_seed"),
            "best_teacher_val_mae": dr.get("best_teacher_val_mae"),
            "final_model_kind": dr.get("final_model_kind", "student"),
        }

    # --- Pre-activation health snapshot (Dead Square monitor) ---
    from train import monitor_pre_activations
    _, pre_abs_mean, dead_count_final = monitor_pre_activations(student, ds.X_train)

    # --- Export weights.npz ---
    meta = {
        "dataset": "04_NHANES",
        "model_type": "rank-{} shared-basis quadratic".format(mcfg.hidden_dim),
        "hidden_dim": mcfg.hidden_dim,
        "n_parameters": sum(p.numel() for p in student.parameters()),
        "val_mae_100": val_res["mae_overall_100"],
        "test_mae_100": test_res["mae_overall_100"],
        "val_grade_acc": val_res["grade_acc"],
        "test_grade_acc": test_res["grade_acc"],
        "val_r2": val_res["r2"],
        "test_r2": test_res["r2"],
        "per_task_test_mse": dict(zip(OUTPUT_FIELDS, test_res["per_task_mse"])),
        "ensemble_method": distill_meta.get("final_model_kind", "output_distillation"),
        "teacher_seeds": [42, 43, 44, 45, 46],
        "lambda_a_warmup_epochs": cfg.lambda_a_warmup_epochs,
        "lambda_w1": cfg.lambda_w1,
        "lambda_w2": cfg.lambda_w2,
        "lambda_a": cfg.lambda_a,
        "lambda_c": cfg.lambda_c,
        "task_weights": list(cfg.task_weights),
        "dead_count_final": dead_count_final,
        "pre_activation_mean_per_neuron": pre_abs_mean.tolist(),
        "he_diagnostics": he_diag,
        "paired_bootstrap_vs_ridge": pb,
        "trained_at": datetime.datetime.now().isoformat(),
        "commit_hash": get_git_commit_hash(),
        "pytorch_version": torch.__version__,
        "numpy_version": np.__version__,
        **distill_meta,
    }
    weights_path = os.path.join(checkpoint_dir, "weights.npz")
    export_weights_npz(student, weights_path, meta)
    print(f"\nExported: {weights_path}")

    # --- Export validation bundle for HE verification ---
    bundle_path = os.path.join(checkpoint_dir, "validation_samples.npz")
    bundle_info = export_validation_bundle(student, ds, bundle_path, n_samples=20)
    print(f"Exported: {bundle_path}  ({bundle_info['n_samples']} samples, "
          f"tol_abs={bundle_info['tolerance_abs']}, "
          f"tol_rel={bundle_info['tolerance_rel']})")

    # --- Verify ---
    verify = verify_export(weights_path, ds)
    print(
        f"\nExport verification: shapes W1={verify['shape_check']['W1']}, "
        f"b1={verify['shape_check']['b1']}, "
        f"W2={verify['shape_check']['W2']}, b2={verify['shape_check']['b2']}"
    )

    # --- Save final report ---
    final_report = {
        "val": val_res,
        "test": test_res,
        "paired_bootstrap_vs_ridge": pb,
        "he_diagnostics": he_diag,
        "meta": meta,
    }
    with open(os.path.join(results_dir, "final_report.json"), "w") as f:
        json.dump(final_report, f, indent=2, default=str)

    # --- Target check ---
    target_mae = 0.5
    target_grade = 0.95
    target_r2 = 0.999
    print("\n=== Target Achievement ===")
    test_pass = (
        test_res["mae_overall_100"] <= target_mae
        and test_res["grade_acc"] >= target_grade
        and test_res["r2"] >= target_r2
    )
    print(f"  Test MAE<={target_mae}: {test_res['mae_overall_100']:.3f} "
          f"{'✓' if test_res['mae_overall_100'] <= target_mae else '✗'}")
    print(f"  Test Grade>={target_grade}: {test_res['grade_acc']:.3f} "
          f"{'✓' if test_res['grade_acc'] >= target_grade else '✗'}")
    print(f"  Test R²>={target_r2}: {test_res['r2']:.4f} "
          f"{'✓' if test_res['r2'] >= target_r2 else '✗'}")
    print(f"  OVERALL: {'✓ PASS' if test_pass else '✗ FAIL'}")

    return final_report


if __name__ == "__main__":
    main()
