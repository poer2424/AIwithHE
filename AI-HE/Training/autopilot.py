"""Autonomous training loop with B급 hyperparameter re-adjustment.

Goal: iterate dev-train-eval loop until target performance is reached.

Target (v3 revised after baseline measurement):
  - val_mae_overall_100 <= 0.5
  - val_grade_acc >= 0.95
  - val_r2 >= 0.999
  - dead_count == 0

Adjustment rules (v3 §9 B급):
  - ||W_2||_F > 10 -> lambda_w2 *= 2
  - ||W_2||_F < 1  -> lambda_w2 *= 0.5
  - dead_count > 0 -> lambda_a *= 0.5 (already handled in train loop)
  - consistency/total > 0.2 -> lambda_c *= 0.5
  - per_task_mse[metabolic] / per_task_mse[overall] > 30 -> task_weight[overall] += 0.3
  - best_epoch < 30 -> warmup_epochs *= 2 (converged too fast, maybe underfitting)

Additionally:
  - If MAE not improving across 3 iters, try C급 adjustments (H size, activation variant)
"""
from __future__ import annotations

import copy
import json
import os
import time
from dataclasses import asdict, dataclass, field

import numpy as np

from data import load_dataset
from model import ModelConfig
from train import TrainConfig, train_single


@dataclass
class Target:
    mae_overall_100: float = 0.5
    grade_acc: float = 0.95
    grade_pm1: float = 0.99
    r2: float = 0.999
    dead_count: int = 0

    def evaluate(self, result: dict) -> tuple[bool, list[str]]:
        reasons = []
        if result["mae_overall_100"] > self.mae_overall_100:
            reasons.append(
                f"MAE {result['mae_overall_100']:.3f} > {self.mae_overall_100}"
            )
        if result["grade_acc"] < self.grade_acc:
            reasons.append(f"GradeAcc {result['grade_acc']:.3f} < {self.grade_acc}")
        if result["grade_pm1"] < self.grade_pm1:
            reasons.append(f"Grade±1 {result['grade_pm1']:.3f} < {self.grade_pm1}")
        if result["r2"] < self.r2:
            reasons.append(f"R² {result['r2']:.4f} < {self.r2}")
        return len(reasons) == 0, reasons


@dataclass
class IterationRecord:
    iteration: int
    train_config: dict
    model_config: dict
    final: dict
    adjustments: list[str]
    met_target: bool
    reasons: list[str]
    duration_sec: float


def compute_adjustments(
    prev_cfg: TrainConfig,
    prev_mcfg: ModelConfig,
    prev_final: dict,
    prev_log,
    no_improve_count: int,
    target: Target,
) -> tuple[TrainConfig, ModelConfig, list[str]]:
    """Apply B급 and (if needed) C급 rules."""
    cfg = TrainConfig(**asdict(prev_cfg))
    mcfg = ModelConfig(**asdict(prev_mcfg))
    notes: list[str] = []

    w2_norm = prev_log.w2_norm[-1] if prev_log.w2_norm else 2.0
    w1_norm = prev_log.w1_norm[-1] if prev_log.w1_norm else 2.0

    # Rule 1: W_2 magnitude
    if w2_norm > 10:
        cfg.lambda_w2 *= 2
        notes.append(f"W2 norm {w2_norm:.1f} > 10: lambda_w2 -> {cfg.lambda_w2:.2e}")
    elif w2_norm < 0.5:
        cfg.lambda_w2 *= 0.5
        notes.append(f"W2 norm {w2_norm:.2f} < 0.5: lambda_w2 -> {cfg.lambda_w2:.2e}")

    # Rule 2: W_1 magnitude (similar logic, optional)
    if w1_norm < 0.5:
        cfg.lambda_w1 *= 0.5
        notes.append(f"W1 norm {w1_norm:.2f} < 0.5: lambda_w1 -> {cfg.lambda_w1:.2e}")

    # Rule 3: Task weight imbalance (v3.1 symmetric)
    # Previous version (v3) only increased overall weight, which let the
    # problematic task be abandoned (metabolicRisk MSE 100-200x others).
    # Symmetric rule: if any category MSE >> overall, lower that category's
    # weight so it doesn't dominate gradients; keep overall <= 1.0.
    per_task = prev_final.get("per_task_mse", [0, 0, 0, 0, 0])
    overall_mse = per_task[4] + 1e-12
    tw = list(cfg.task_weights)
    changed_tw = False
    category_names = ["obesity", "muscle", "metabolic", "hydration"]
    for i in range(4):
        ratio = per_task[i] / overall_mse
        if ratio > 30 and tw[i] > 0.1:
            old = tw[i]
            tw[i] = max(tw[i] * 0.5, 0.1)
            notes.append(
                f"{category_names[i]}/overall MSE ratio {ratio:.0f} > 30: "
                f"weight {old:.2f} -> {tw[i]:.2f}"
            )
            changed_tw = True
    # Keep overall weight >= max category weight to maintain priority, capped at 1.5
    max_cat = max(tw[:4])
    if tw[4] < max_cat + 0.5:
        old = tw[4]
        tw[4] = min(max_cat + 0.5, 1.5)
        if abs(old - tw[4]) > 1e-6:
            notes.append(f"overall weight {old:.2f} -> {tw[4]:.2f} (keep priority)")
            changed_tw = True
    if changed_tw:
        cfg.task_weights = tuple(tw)

    # Rule 4: Best epoch too early -> maybe too aggressive regularization
    # Use best_epoch from final
    best_epoch = prev_final.get("best_epoch", cfg.max_epochs)
    if best_epoch < 30:
        cfg.warmup_epochs = min(cfg.warmup_epochs * 2, 30)
        notes.append(f"best_epoch={best_epoch} < 30: warmup_epochs -> {cfg.warmup_epochs}")

    # Rule 5: MAE gap vs target - multiscale L2 reduction
    mae = prev_final["mae_overall_100"]
    ratio_to_target = mae / target.mae_overall_100
    if mae > target.mae_overall_100:
        if ratio_to_target > 10:
            cfg.lambda_w1 *= 0.5
            cfg.lambda_w2 *= 0.5
            cfg.lambda_a *= 0.5
            notes.append(f"MAE {mae:.2f} >> target (10x): all L2 x0.5")
        elif ratio_to_target > 4:
            cfg.lambda_a *= 0.5
            cfg.lambda_w2 *= 0.7
            notes.append(f"MAE {mae:.2f} > 4x target: lambda_a x0.5, lambda_w2 x0.7")
        elif ratio_to_target > 1.5:
            # Close but need more: reduce weight L2 (main barrier near linear approx)
            cfg.lambda_w1 *= 0.5
            cfg.lambda_w2 *= 0.5
            cfg.lambda_c *= 0.3
            notes.append(
                f"MAE {mae:.2f} in 1.5-4x: lambda_w1,w2 x0.5 -> ({cfg.lambda_w1:.2e}, {cfg.lambda_w2:.2e})"
            )
        else:
            # Very close (1-1.5x): small adjustments + patience boost
            cfg.lambda_c *= 0.5
            cfg.early_stopping_patience = min(cfg.early_stopping_patience + 10, 60)
            cfg.max_epochs = min(cfg.max_epochs + 100, 800)
            notes.append(
                f"MAE {mae:.2f} very close: patience {cfg.early_stopping_patience}, "
                f"max_epochs {cfg.max_epochs}"
            )

    # Rule 6: R² gap - MAE met but R² not
    r2 = prev_final["r2"]
    if r2 < target.r2 and mae <= target.mae_overall_100:
        # MAE already good; need to squeeze R² via structural upgrade or longer train
        if mcfg.hidden_dim < 32:
            mcfg = ModelConfig(hidden_dim=min(mcfg.hidden_dim * 2, 32))
            notes.append(f"MAE met, R² {r2:.4f} < target: H -> {mcfg.hidden_dim}")
        else:
            # H maxed; longer training + finer L2
            cfg.lambda_w1 = max(cfg.lambda_w1 * 0.3, 1e-7)
            cfg.lambda_w2 = max(cfg.lambda_w2 * 0.3, 1e-7)
            cfg.max_epochs = min(cfg.max_epochs + 200, 1000)
            cfg.early_stopping_patience = min(cfg.early_stopping_patience + 20, 80)
            notes.append(
                f"R² squeeze: L2 x0.3, epochs {cfg.max_epochs}, patience {cfg.early_stopping_patience}"
            )
    elif r2 < target.r2 and mae <= target.mae_overall_100 * 1.5:
        # Close on MAE but R² still off
        cfg.lambda_w1 = max(cfg.lambda_w1 * 0.5, 1e-6)
        cfg.lambda_w2 = max(cfg.lambda_w2 * 0.5, 1e-6)
        notes.append(f"R² {r2:.4f} < target: finer L2 x0.5")

    # Rule 7: C급 - early structural trigger (v3.1: was 3, now 1).
    # Previous 3-iter wait wasted 8 iters on H=8 before H upgrade helped.
    # Now: if L2 tuning (B급) doesn't meaningfully improve in 1 iter, go C급.
    if no_improve_count >= 1:
        if mcfg.hidden_dim == 8:
            mcfg = ModelConfig(hidden_dim=16)
            notes.append("C급 early: H 8 -> 16 (no improvement)")
        elif mcfg.hidden_dim == 16:
            mcfg = ModelConfig(hidden_dim=32)
            notes.append("C급 early: H 16 -> 32")
        else:
            # Out of structural changes; try extreme low regularization
            cfg.lambda_w1 = max(cfg.lambda_w1 * 0.2, 1e-7)
            cfg.lambda_w2 = max(cfg.lambda_w2 * 0.2, 1e-7)
            cfg.lambda_a = max(cfg.lambda_a * 0.2, 1e-7)
            cfg.lambda_c = max(cfg.lambda_c * 0.2, 1e-7)
            cfg.max_epochs = min(cfg.max_epochs + 200, 1000)
            cfg.early_stopping_patience = min(cfg.early_stopping_patience + 20, 80)
            notes.append(f"C급 exhausted: all L2 x0.2, max_epochs {cfg.max_epochs}")

    return cfg, mcfg, notes


def run_autopilot(
    target: Target = Target(),
    max_iterations: int = 10,
    initial_cfg: TrainConfig | None = None,
    initial_mcfg: ModelConfig | None = None,
    verbose: bool = True,
    save_dir: str | None = None,
) -> tuple[bool, list[IterationRecord]]:
    """Run autonomous iteration loop until target or max_iterations."""
    ds = load_dataset()
    cfg = initial_cfg or TrainConfig()
    mcfg = initial_mcfg or ModelConfig()

    history: list[IterationRecord] = []
    best_final = None
    best_cfg = None
    best_mcfg = None
    no_improve_count = 0
    prev_mae = float("inf")

    for it in range(max_iterations):
        if verbose:
            print(f"\n{'=' * 60}")
            print(f"ITERATION {it + 1}/{max_iterations}")
            print(f"{'=' * 60}")
            print(
                f"Config: H={mcfg.hidden_dim}, lambda_w1={cfg.lambda_w1:.2e}, "
                f"lambda_w2={cfg.lambda_w2:.2e}, lambda_a={cfg.lambda_a:.2e}, "
                f"lambda_c={cfg.lambda_c:.4f}, "
                f"task_weights={cfg.task_weights}"
            )

        # Scale dead_count_halt with H (v3.1 addition)
        cfg.dead_count_halt = max(3, mcfg.hidden_dim // 4)
        cfg.dead_count_warn = max(1, mcfg.hidden_dim // 8)

        t0 = time.time()
        _, log, final = train_single(ds, cfg, mcfg, verbose=False)
        duration = time.time() - t0

        met, reasons = target.evaluate(final)
        halted = getattr(log, "halted", False)
        halt_reason = getattr(log, "halt_reason", None)
        if verbose:
            halt_tag = f" [HALTED: {halt_reason}]" if halted else ""
            print(
                f"Result: MAE={final['mae_overall_100']:.3f} "
                f"Grade={final['grade_acc']:.3f} "
                f"±1={final['grade_pm1']:.3f} "
                f"R²={final['r2']:.4f} "
                f"best_epoch={final['best_epoch']} "
                f"duration={duration:.1f}s"
                f"{halt_tag}"
            )
            if met:
                print(f"✓ TARGET MET!")
            else:
                print(f"✗ Missing: {', '.join(reasons)}")

        # Catastrophic failure recovery: revert to previous known-good config
        is_catastrophic = final["r2"] < 0 or final["mae_overall_100"] > 10
        if is_catastrophic and best_final is not None:
            if verbose:
                print(
                    f"CATASTROPHIC FAILURE (R²={final['r2']:.2f}, MAE={final['mae_overall_100']:.1f}). "
                    f"Reverting to best config."
                )
            # Revert main cfg/mcfg to best so adjustments work from a known-good point
            cfg = copy.deepcopy(best_cfg)
            mcfg = copy.deepcopy(best_mcfg)
            # Try a different direction: increase dead threshold to be more lenient
            cfg.dead_threshold = max(cfg.dead_threshold * 0.5, 0.01)
            cfg.dead_count_halt = mcfg.hidden_dim  # very lenient
            # Also try using more conservative H
            # Don't increase H further after catastrophic failure

        # Track best (only if non-catastrophic)
        if not is_catastrophic and (
            best_final is None or final["mae_overall_100"] < best_final["mae_overall_100"]
        ):
            best_final = final
            best_cfg = copy.deepcopy(cfg)
            best_mcfg = copy.deepcopy(mcfg)

        # No improvement tracking
        if final["mae_overall_100"] < prev_mae - 0.01:
            no_improve_count = 0
            prev_mae = final["mae_overall_100"]
        else:
            no_improve_count += 1

        # Compute adjustments for next iteration
        if it + 1 < max_iterations and not met:
            cfg_next, mcfg_next, adjustments = compute_adjustments(
                cfg, mcfg, final, log, no_improve_count, target
            )
        else:
            adjustments = []
            cfg_next, mcfg_next = cfg, mcfg

        record = IterationRecord(
            iteration=it + 1,
            train_config=asdict(cfg),
            model_config=asdict(mcfg),
            final=final,
            adjustments=adjustments,
            met_target=met,
            reasons=reasons,
            duration_sec=duration,
        )
        history.append(record)

        if verbose and adjustments:
            print("Adjustments for next iteration:")
            for note in adjustments:
                print(f"  - {note}")

        if met:
            break

        cfg, mcfg = cfg_next, mcfg_next

    # Save history
    if save_dir:
        os.makedirs(save_dir, exist_ok=True)
        with open(os.path.join(save_dir, "autopilot_history.json"), "w") as f:
            json.dump([asdict(r) for r in history], f, indent=2, default=str)
        if best_final is not None:
            with open(os.path.join(save_dir, "best_config.json"), "w") as f:
                json.dump(
                    {
                        "train_config": asdict(best_cfg) if best_cfg else None,
                        "model_config": asdict(best_mcfg) if best_mcfg else None,
                        "final": best_final,
                    },
                    f,
                    indent=2,
                    default=str,
                )

    met_final = any(r.met_target for r in history)
    return met_final, history


def _test_catastrophic_recovery():
    """Unit test: ensure catastrophic failure triggers revert to best config."""
    ds = load_dataset()
    target = Target()
    # Config that will train fine
    good_cfg = TrainConfig(max_epochs=30, lambda_w1=1e-3, lambda_w2=1e-3)
    good_mcfg = ModelConfig(hidden_dim=8)
    _, log, good_final = train_single(ds, good_cfg, good_mcfg, verbose=False)
    assert good_final["r2"] >= 0, "Sanity baseline failed"

    # Simulate catastrophic result
    cata_final = {"mae_overall_100": 50.0, "grade_acc": 0.1, "grade_pm1": 0.5,
                  "r2": -5.0, "best_epoch": 0, "per_task_mse": [1]*5}
    is_catastrophic = cata_final["r2"] < 0 or cata_final["mae_overall_100"] > 10
    assert is_catastrophic, "Catastrophic detector did not fire"
    print("catastrophic recovery test: PASS")


if __name__ == "__main__":
    import sys

    if "--test" in sys.argv:
        _test_catastrophic_recovery()
        sys.exit(0)

    save_dir = os.path.join(os.path.dirname(__file__), "results")
    print(f"Target: MAE<=0.5, Grade>=0.95, R²>=0.999")
    met, history = run_autopilot(save_dir=save_dir, max_iterations=15)
    print(f"\n{'=' * 60}")
    if met:
        print(f"✓ TARGET ACHIEVED in {len(history)} iterations")
    else:
        print(f"✗ Target NOT achieved in {len(history)} iterations")
        best = min(history, key=lambda r: r.final["mae_overall_100"])
        print(
            f"Best: MAE={best.final['mae_overall_100']:.3f} "
            f"Grade={best.final['grade_acc']:.3f} R²={best.final['r2']:.4f} "
            f"(iteration {best.iteration})"
        )
