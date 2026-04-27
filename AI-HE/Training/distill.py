"""Output Distillation pipeline (v3 §2.6).

Phase 1: Train 5 teachers (5 different seeds) with the best autopilot config.
Phase 2: Build soft labels = mean of teacher predictions.
Phase 3: Train student with α ablation over {0.3, 0.5, 0.7}.
Phase 4: Pick best student by val MAE.

Also reports teacher diversity (Procrustes + cosine similarity).
"""
from __future__ import annotations

import copy
import json
import os
from dataclasses import asdict

import numpy as np
import torch
import torch.nn.functional as F
from scipy.linalg import orthogonal_procrustes

from data import load_dataset, grade
from model import ModelConfig, QuadraticHE
from train import TrainConfig, train_single, evaluate


def load_best_config(results_dir: str) -> tuple[TrainConfig, ModelConfig]:
    """Load best config from autopilot history."""
    path = os.path.join(results_dir, "best_config.json")
    with open(path) as f:
        d = json.load(f)
    tc_d = d["train_config"]
    mc_d = d["model_config"]
    # Convert task_weights list -> tuple
    if isinstance(tc_d.get("task_weights"), list):
        tc_d["task_weights"] = tuple(tc_d["task_weights"])
    return TrainConfig(**tc_d), ModelConfig(**mc_d)


def teacher_diversity(teachers: list[QuadraticHE]) -> dict:
    """Procrustes-aligned pairwise cosine similarity of W_1.

    Returns mean and max similarity; v3 requires mean < 0.95 for sufficient diversity.
    """
    n = len(teachers)
    W1s = [t.linear1.weight.detach().cpu().numpy() for t in teachers]
    sims = []
    for i in range(n):
        for j in range(i + 1, n):
            # Orthogonal Procrustes alignment
            R, _ = orthogonal_procrustes(W1s[i], W1s[j])
            W1_i_aligned = W1s[i] @ R
            # Cosine similarity per row, then mean
            row_sims = []
            for k in range(W1s[i].shape[0]):
                a = W1_i_aligned[k]
                b = W1s[j][k]
                na = np.linalg.norm(a) + 1e-12
                nb = np.linalg.norm(b) + 1e-12
                row_sims.append(float(np.dot(a, b) / (na * nb)))
            sims.append(float(np.mean(row_sims)))
    return {
        "pairwise_mean": float(np.mean(sims)),
        "pairwise_max": float(np.max(sims)),
        "pairwise_min": float(np.min(sims)),
        "all_pairs": sims,
    }


def train_teachers(
    ds, cfg: TrainConfig, mcfg: ModelConfig, seeds=(42, 43, 44, 45, 46), verbose=True
):
    teachers = []
    results = []
    for seed in seeds:
        tc = copy.deepcopy(cfg)
        tc.seed = seed
        if verbose:
            print(f"\n[Teacher seed={seed}]")
        model, _, final = train_single(ds, tc, mcfg, verbose=False)
        if verbose:
            print(
                f"  MAE={final['mae_overall_100']:.3f} "
                f"Grade={final['grade_acc']:.3f} R²={final['r2']:.4f}"
            )
        teachers.append(model)
        results.append(final)
    return teachers, results


def generate_soft_labels(teachers, X):
    """Mean of teacher predictions (clipped to [0,1])."""
    preds = []
    X_t = torch.from_numpy(X).float()
    for m in teachers:
        m.eval()
        with torch.no_grad():
            y = m(X_t).cpu().numpy()
        preds.append(np.clip(y, 0.0, 1.0))
    return np.mean(np.stack(preds, axis=0), axis=0)


def train_student(
    ds,
    cfg: TrainConfig,
    mcfg: ModelConfig,
    Y_soft_train: np.ndarray,
    Y_soft_val: np.ndarray,
    alpha: float,
    verbose: bool = False,
):
    """Student training with distillation: α*MSE(true) + (1-α)*MSE(soft)."""
    import copy as _copy
    import math

    torch.manual_seed(cfg.seed + 100)
    np.random.seed(cfg.seed + 100)

    model = QuadraticHE(mcfg, seed=cfg.seed + 100).float()
    optimizer = torch.optim.Adam(model.parameters(), lr=cfg.lr, weight_decay=0)

    X_tr = torch.from_numpy(ds.X_train).float()
    Y_tr = torch.from_numpy(ds.Y_train).float()
    Y_tr_soft = torch.from_numpy(Y_soft_train).float()
    n = X_tr.shape[0]

    best_val_mae = float("inf")
    best_state = _copy.deepcopy(model.state_dict())
    patience_counter = 0

    for epoch in range(cfg.max_epochs):
        # LR schedule (same as train.py cosine_lr)
        if epoch < cfg.warmup_epochs:
            lr_now = cfg.lr * (epoch + 1) / cfg.warmup_epochs
        else:
            t = (epoch - cfg.warmup_epochs) / max(cfg.max_epochs - cfg.warmup_epochs, 1)
            t = min(t, 1.0)
            lr_now = cfg.lr_min + 0.5 * (cfg.lr - cfg.lr_min) * (1 + math.cos(math.pi * t))
        for g in optimizer.param_groups:
            g["lr"] = lr_now

        perm = torch.randperm(n)
        for i in range(0, n, cfg.batch_size):
            idx = perm[i : i + cfg.batch_size]
            x_b = X_tr[idx]
            y_true = Y_tr[idx]
            y_soft = Y_tr_soft[idx]
            y_pred, pre = model.forward_with_pre(x_b)

            weights = torch.tensor(cfg.task_weights, dtype=y_pred.dtype, device=y_pred.device)
            # Data loss (true)
            loss_true = (((y_pred - y_true) ** 2).mean(dim=0) * weights).sum()
            # Distillation loss (soft)
            loss_soft = (((y_pred - y_soft) ** 2).mean(dim=0) * weights).sum()
            data_loss = alpha * loss_true + (1 - alpha) * loss_soft

            l2_w1 = (model.linear1.weight ** 2).sum()
            l2_w2 = (model.linear2.weight ** 2).sum()
            # Pre-activation L2 with same warmup schedule
            if epoch < cfg.lambda_a_warmup_epochs:
                lam_a = 0.0
            else:
                phase = min((epoch - cfg.lambda_a_warmup_epochs) / max(cfg.lambda_a_ramp_epochs, 1), 1.0)
                lam_a = cfg.lambda_a * phase
            l2_pre = (pre ** 2).sum(dim=1).mean()

            pred_mean_cat = y_pred[:, :4].mean(dim=1)
            pred_overall = y_pred[:, 4]
            consistency = F.mse_loss(pred_overall, pred_mean_cat)

            loss = (
                data_loss
                + cfg.lambda_w1 * l2_w1
                + cfg.lambda_w2 * l2_w2
                + lam_a * l2_pre
                + cfg.lambda_c * consistency
            )
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()

        ev = evaluate(model, ds.X_val, ds.Y_val, ds.overall_val)
        if ev["mae_overall_100"] < best_val_mae - 1e-4:
            best_val_mae = ev["mae_overall_100"]
            best_state = _copy.deepcopy(model.state_dict())
            patience_counter = 0
        else:
            patience_counter += 1
            if patience_counter >= cfg.early_stopping_patience:
                break

    model.load_state_dict(best_state)
    final = evaluate(model, ds.X_val, ds.Y_val, ds.overall_val)
    return model, final


def run_distillation(save_dir: str, verbose: bool = True):
    ds = load_dataset()
    cfg, mcfg = load_best_config(save_dir)

    # Phase 1: Train 5 teachers
    print(f"=== Phase 1: Train 5 teachers (H={mcfg.hidden_dim}) ===")
    teachers, teacher_results = train_teachers(ds, cfg, mcfg, verbose=verbose)

    # Phase 2: Diversity
    print("\n=== Phase 2: Teacher Diversity ===")
    diversity = teacher_diversity(teachers)
    print(
        f"  Pairwise mean cosine: {diversity['pairwise_mean']:.4f} "
        f"(v3 requires < 0.95)"
    )
    print(f"  Pairwise max:  {diversity['pairwise_max']:.4f}")
    print(f"  Pairwise min:  {diversity['pairwise_min']:.4f}")

    # Phase 3: Soft labels
    print("\n=== Phase 3: Soft label generation ===")
    Y_soft_train = generate_soft_labels(teachers, ds.X_train)
    Y_soft_val = generate_soft_labels(teachers, ds.X_val)
    # Teacher ensemble performance on val
    overall_soft_val = Y_soft_val[:, 4]
    mae_ens_100 = float(np.mean(np.abs(ds.overall_val - np.clip(overall_soft_val, 0, 1))) * 100)
    g_t = grade(ds.overall_val)
    g_p = grade(np.clip(overall_soft_val, 0, 1))
    grade_ens = float(np.mean(g_t == g_p))
    print(f"  Teacher ensemble val MAE: {mae_ens_100:.3f}, grade: {grade_ens:.3f}")

    # Phase 4: Student α ablation
    print("\n=== Phase 4: Student α ablation ===")
    alphas = [0.3, 0.5, 0.7]
    student_results = {}
    best_alpha = None
    best_student = None
    best_mae = float("inf")
    for a in alphas:
        print(f"\n[Student α={a}]")
        student, final = train_student(ds, cfg, mcfg, Y_soft_train, Y_soft_val, a, verbose=False)
        print(
            f"  MAE={final['mae_overall_100']:.3f} "
            f"Grade={final['grade_acc']:.3f} R²={final['r2']:.4f}"
        )
        student_results[str(a)] = final
        if final["mae_overall_100"] < best_mae:
            best_mae = final["mae_overall_100"]
            best_alpha = a
            best_student = student

    print(f"\n=== Best α = {best_alpha} (val MAE {best_mae:.3f}) ===")

    # v3.1: Compare Best Teacher (single seed) vs Best Student.
    # Rationale: Output distillation has a rank gap; single teacher may be
    # just as HE-efficient (1 model export) while achieving lower MAE.
    best_teacher_idx = int(np.argmin([r["mae_overall_100"] for r in teacher_results]))
    best_teacher = teachers[best_teacher_idx]
    best_teacher_mae = teacher_results[best_teacher_idx]["mae_overall_100"]
    best_teacher_seed = [42, 43, 44, 45, 46][best_teacher_idx]
    print(
        f"\n=== Teacher vs Student comparison ==="
    )
    print(
        f"  Best single Teacher (seed={best_teacher_seed}): Val MAE {best_teacher_mae:.3f}"
    )
    print(f"  Best Student (α={best_alpha}): Val MAE {best_mae:.3f}")

    final_model_kind = "student"
    final_model = best_student
    final_val_mae = best_mae
    if best_teacher_mae < best_mae:
        print(
            f"  ✓ Teacher is better (by {best_mae - best_teacher_mae:.3f}) — "
            f"export single teacher (HE cost unchanged)"
        )
        final_model = best_teacher
        final_val_mae = best_teacher_mae
        final_model_kind = f"teacher_seed_{best_teacher_seed}"
    else:
        print(f"  ✓ Student is better — export student")

    # Save artifacts
    os.makedirs(save_dir, exist_ok=True)
    checkpoint_dir = os.path.join(os.path.dirname(save_dir), "checkpoints")
    os.makedirs(checkpoint_dir, exist_ok=True)

    # Save final model (student OR single teacher depending on comparison)
    best_student_path = os.path.join(checkpoint_dir, "student_best.pt")
    torch.save(final_model.state_dict(), best_student_path)

    with open(os.path.join(save_dir, "distillation_report.json"), "w") as f:
        json.dump(
            {
                "teachers_results": teacher_results,
                "diversity": diversity,
                "teacher_ensemble_val_mae_100": mae_ens_100,
                "teacher_ensemble_grade_acc": grade_ens,
                "student_alpha_ablation": student_results,
                "best_alpha": best_alpha,
                "best_student_val": student_results[str(best_alpha)],
                "best_teacher_idx": best_teacher_idx,
                "best_teacher_seed": best_teacher_seed,
                "best_teacher_val_mae": best_teacher_mae,
                "final_model_kind": final_model_kind,
                "final_val_mae": final_val_mae,
                "config": {"train": asdict(cfg), "model": asdict(mcfg)},
            },
            f,
            indent=2,
            default=str,
        )

    return final_model, mcfg, cfg, student_results, best_alpha, final_model_kind


if __name__ == "__main__":
    save_dir = os.path.join(os.path.dirname(__file__), "results")
    final_model, mcfg, cfg, results, alpha, kind = run_distillation(save_dir)
    print(f"\nSaved distillation report and student_best.pt (model_kind={kind})")
