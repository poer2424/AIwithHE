"""Training loop with v3 features.

- Task-weighted MSE + W_1/W_2 L2 + Pre-activation L2 (warmup-aware) + consistency
- Dead Square monitoring with auto-response
- Cosine LR with warmup
- SWA in the last K epochs
- Early stopping
"""
from __future__ import annotations

import copy
import math
import random
from dataclasses import asdict, dataclass, field

import numpy as np
import torch
import torch.nn.functional as F
from torch.optim.swa_utils import AveragedModel, SWALR


def seed_all(seed: int):
    """Set all known RNG seeds for reproducibility (v3.1)."""
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
    torch.backends.cudnn.deterministic = True
    torch.backends.cudnn.benchmark = False

from data import Dataset, grade
from model import ModelConfig, QuadraticHE


@dataclass
class TrainConfig:
    # Optimizer
    lr: float = 1e-3
    lr_min: float = 1e-5
    warmup_epochs: int = 5
    # Schedule
    max_epochs: int = 300
    batch_size: int = 64
    early_stopping_patience: int = 20
    # Regularization
    lambda_w1: float = 1e-3
    lambda_w2: float = 1e-3
    lambda_a: float = 5e-5  # pre-activation L2 base (after warmup)
    lambda_a_warmup_epochs: int = 30  # λ_a = 0 until this epoch
    lambda_a_ramp_epochs: int = 20
    lambda_c: float = 0.03  # consistency loss
    # Task weights
    task_weights: tuple[float, ...] = (0.3, 0.3, 0.3, 0.3, 1.0)  # [obesity, muscle, metabolic, hydration, overall]
    # SWA
    swa_start_epoch: int = 200  # within last 100 epochs
    swa_lr: float = 1e-4
    # Dead Square
    dead_threshold: float = 0.05
    dead_count_warn: int = 1  # warn and halve lambda_a
    dead_count_halt: int = 3  # halt training
    # Misc
    seed: int = 42
    device: str = "cpu"


@dataclass
class TrainLog:
    epoch: list = field(default_factory=list)
    train_loss: list = field(default_factory=list)
    val_loss: list = field(default_factory=list)
    val_mae_overall_100: list = field(default_factory=list)
    val_grade_acc: list = field(default_factory=list)
    val_grade_pm1: list = field(default_factory=list)
    val_r2: list = field(default_factory=list)
    pre_act_mean_per_neuron: list = field(default_factory=list)
    pre_act_abs_per_neuron: list = field(default_factory=list)
    dead_count: list = field(default_factory=list)
    lambda_a_effective: list = field(default_factory=list)
    w1_norm: list = field(default_factory=list)
    w2_norm: list = field(default_factory=list)
    halted: bool = False
    halt_reason: str | None = None


def lambda_a_schedule(epoch: int, base: float, warmup: int, ramp: int) -> float:
    if epoch < warmup:
        return 0.0
    phase = min((epoch - warmup) / max(ramp, 1), 1.0)
    return base * phase


def cosine_lr(epoch: int, cfg: TrainConfig) -> float:
    if epoch < cfg.warmup_epochs:
        return cfg.lr * (epoch + 1) / cfg.warmup_epochs
    t = (epoch - cfg.warmup_epochs) / max(cfg.max_epochs - cfg.warmup_epochs, 1)
    t = min(t, 1.0)
    return cfg.lr_min + 0.5 * (cfg.lr - cfg.lr_min) * (1 + math.cos(math.pi * t))


def evaluate(model, X, Y, overall_true) -> dict:
    model.eval()
    with torch.no_grad():
        y_pred = model(torch.from_numpy(X).float()).cpu().numpy()
    y_pred_clip = np.clip(y_pred, 0.0, 1.0)
    overall_pred = y_pred_clip[:, 4]
    mae_100 = float(np.mean(np.abs(overall_true - overall_pred)) * 100)

    g_true = grade(overall_true)
    g_pred = grade(overall_pred)
    acc = float(np.mean(g_true == g_pred))
    pm1 = float(np.mean(np.abs(g_true - g_pred) <= 1))

    ss_res = float(np.sum((overall_true - overall_pred) ** 2))
    ss_tot = float(np.sum((overall_true - overall_true.mean()) ** 2))
    r2 = 1.0 - ss_res / (ss_tot + 1e-12)

    # Per-task MSE
    per_task_mse = ((y_pred_clip - Y) ** 2).mean(axis=0).tolist()

    return {
        "mae_overall_100": mae_100,
        "grade_acc": acc,
        "grade_pm1": pm1,
        "r2": r2,
        "per_task_mse": per_task_mse,
    }


def monitor_pre_activations(
    model, X, threshold: float | None = None
) -> tuple[np.ndarray, np.ndarray, int]:
    """Detect 'dead' neurons in the x² activation path.

    v3.1: threshold is now adaptive. Previous fixed 0.05 caused false positives
    on wide hidden layers. Use a fraction (0.1x) of batch mean |pre_activation|
    so threshold scales with the actual activation magnitude.
    """
    model.eval()
    with torch.no_grad():
        pre = model.linear1(torch.from_numpy(X).float()).cpu().numpy()  # (N, H)
    mean_signed = pre.mean(axis=0)  # (H,)
    mean_abs = np.abs(pre).mean(axis=0)  # (H,)
    if threshold is None:
        # Adaptive threshold: 10% of the average |pre| across all neurons,
        # floored at 1e-3 to avoid being thrown off by globally-small activations.
        threshold = max(float(mean_abs.mean()) * 0.1, 1e-3)
    dead_count = int((mean_abs < threshold).sum())
    return mean_signed, mean_abs, dead_count


def compute_loss(model, x_batch, y_batch, epoch: int, cfg: TrainConfig) -> tuple[torch.Tensor, dict]:
    y_pred, pre = model.forward_with_pre(x_batch)

    # Task-weighted MSE
    weights = torch.tensor(cfg.task_weights, dtype=y_pred.dtype, device=y_pred.device)
    task_mse = ((y_pred - y_batch) ** 2).mean(dim=0)  # (5,)
    data_loss = (task_mse * weights).sum()

    # W_1 L2
    l2_w1 = (model.linear1.weight ** 2).sum()
    # W_2 L2 (v3 §2.5 addition)
    l2_w2 = (model.linear2.weight ** 2).sum()
    # Pre-activation L2 (warmup-aware)
    lambda_a_eff = lambda_a_schedule(
        epoch, cfg.lambda_a, cfg.lambda_a_warmup_epochs, cfg.lambda_a_ramp_epochs
    )
    l2_pre = (pre ** 2).sum(dim=1).mean()

    # Consistency loss: overall ≈ mean of 4 categories
    pred_mean_cat = y_pred[:, :4].mean(dim=1)
    pred_overall = y_pred[:, 4]
    consistency = F.mse_loss(pred_overall, pred_mean_cat)

    loss = (
        data_loss
        + cfg.lambda_w1 * l2_w1
        + cfg.lambda_w2 * l2_w2
        + lambda_a_eff * l2_pre
        + cfg.lambda_c * consistency
    )

    info = {
        "data_loss": float(data_loss.detach()),
        "l2_w1": float(l2_w1.detach()),
        "l2_w2": float(l2_w2.detach()),
        "l2_pre": float(l2_pre.detach()),
        "consistency": float(consistency.detach()),
        "lambda_a_eff": lambda_a_eff,
    }
    return loss, info


def train_single(
    ds: Dataset,
    cfg: TrainConfig,
    model_cfg: ModelConfig | None = None,
    verbose: bool = False,
) -> tuple[QuadraticHE, TrainLog, dict]:
    """Train a single model. Returns (best_model, log, final_eval)."""
    seed_all(cfg.seed)

    if model_cfg is None:
        model_cfg = ModelConfig()
    model = QuadraticHE(model_cfg, seed=cfg.seed).float()
    optimizer = torch.optim.Adam(model.parameters(), lr=cfg.lr, weight_decay=0)

    X_tr = torch.from_numpy(ds.X_train).float()
    Y_tr = torch.from_numpy(ds.Y_train).float()
    n = X_tr.shape[0]

    log = TrainLog()
    best_val_mae = float("inf")
    best_state = copy.deepcopy(model.state_dict())
    best_epoch = 0
    patience_counter = 0

    # SWA
    swa_model = AveragedModel(model)
    swa_started = False

    # Current lambda_a can be adjusted by dead square response
    current_lambda_a = cfg.lambda_a

    for epoch in range(cfg.max_epochs):
        # LR schedule
        lr_now = cosine_lr(epoch, cfg)
        for g in optimizer.param_groups:
            g["lr"] = lr_now

        # Shuffle
        perm = torch.randperm(n)
        batch_losses = []
        for i in range(0, n, cfg.batch_size):
            idx = perm[i : i + cfg.batch_size]
            x_b = X_tr[idx]
            y_b = Y_tr[idx]

            # Use current_lambda_a (may have been adjusted)
            cfg_epoch = TrainConfig(**{**asdict(cfg), "lambda_a": current_lambda_a})
            loss, info = compute_loss(model, x_b, y_b, epoch, cfg_epoch)
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
            batch_losses.append(float(loss.detach()))

        train_loss = float(np.mean(batch_losses))

        # Eval
        eval_res = evaluate(model, ds.X_val, ds.Y_val, ds.overall_val)

        # Pre-activation monitoring — adaptive threshold (v3.1)
        mean_signed, mean_abs, dead_count = monitor_pre_activations(
            model, ds.X_train, threshold=None
        )

        lam_a_eff = lambda_a_schedule(
            epoch, current_lambda_a, cfg.lambda_a_warmup_epochs, cfg.lambda_a_ramp_epochs
        )
        w1_n = float(model.linear1.weight.norm())
        w2_n = float(model.linear2.weight.norm())

        log.epoch.append(epoch)
        log.train_loss.append(train_loss)
        log.val_mae_overall_100.append(eval_res["mae_overall_100"])
        log.val_grade_acc.append(eval_res["grade_acc"])
        log.val_grade_pm1.append(eval_res["grade_pm1"])
        log.val_r2.append(eval_res["r2"])
        log.pre_act_mean_per_neuron.append(mean_signed.tolist())
        log.pre_act_abs_per_neuron.append(mean_abs.tolist())
        log.dead_count.append(dead_count)
        log.lambda_a_effective.append(lam_a_eff)
        log.w1_norm.append(w1_n)
        log.w2_norm.append(w2_n)

        # Dead Square auto-response (v3 §2.5)
        if dead_count >= cfg.dead_count_halt:
            log.halted = True
            log.halt_reason = f"dead_count={dead_count} at epoch {epoch}"
            if verbose:
                print(f"[epoch {epoch}] HALT: {log.halt_reason}")
            break
        if cfg.dead_count_warn <= dead_count < cfg.dead_count_halt:
            current_lambda_a *= 0.5  # auto-halve
            if verbose:
                print(
                    f"[epoch {epoch}] dead_count={dead_count}, "
                    f"halving lambda_a -> {current_lambda_a:.2e}"
                )

        # SWA
        if epoch >= cfg.swa_start_epoch:
            swa_model.update_parameters(model)
            swa_started = True

        # Early stopping on val_mae_overall_100
        if eval_res["mae_overall_100"] < best_val_mae - 1e-4:
            best_val_mae = eval_res["mae_overall_100"]
            best_state = copy.deepcopy(model.state_dict())
            best_epoch = epoch
            patience_counter = 0
        else:
            patience_counter += 1
            if patience_counter >= cfg.early_stopping_patience:
                if verbose:
                    print(f"[epoch {epoch}] Early stopping. Best: {best_val_mae:.3f} at epoch {best_epoch}")
                break

        if verbose and epoch % 20 == 0:
            print(
                f"[epoch {epoch:3d}] train_loss={train_loss:.4f} "
                f"val_mae={eval_res['mae_overall_100']:.3f} "
                f"grade={eval_res['grade_acc']:.3f} "
                f"dead={dead_count} "
                f"w1={w1_n:.2f} w2={w2_n:.2f}"
            )

    # Pick best model (or SWA if started and better)
    model.load_state_dict(best_state)
    final_best = evaluate(model, ds.X_val, ds.Y_val, ds.overall_val)

    if swa_started:
        # v3.1: QuadraticHE has no BatchNorm, so update_bn was a no-op wrapped
        # in try/except (silent failure). Drop it entirely.
        swa_eval = evaluate(swa_model.module, ds.X_val, ds.Y_val, ds.overall_val)
        if swa_eval["mae_overall_100"] < final_best["mae_overall_100"]:
            final_best = swa_eval
            model.load_state_dict(swa_model.module.state_dict())

    final_best["best_epoch"] = best_epoch
    return model, log, final_best


if __name__ == "__main__":
    from data import load_dataset

    ds = load_dataset()
    cfg = TrainConfig(max_epochs=300, seed=42)
    mcfg = ModelConfig(hidden_dim=8)
    print(f"Training QuadraticHE (H={mcfg.hidden_dim}) ...")
    model, log, final = train_single(ds, cfg, mcfg, verbose=True)
    print("\nFinal:", final)
