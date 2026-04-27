"""PyTorch + NumPy dual implementation of the rank-8 shared-basis quadratic model.

Per AI-Model-HE-Integration-Proposal-v3 §2:
  Input(8) -> Linear(8->H) -> x^2 -> Linear(H->5) -> (clip in frontend)

H defaults to 8 (sweet spot per §2.2); can be changed for ablation.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import torch
import torch.nn as nn


@dataclass
class ModelConfig:
    input_dim: int = 8
    hidden_dim: int = 8
    output_dim: int = 5
    n_anchors: int = 4  # medical anchor neurons
    xavier_gain: float = 1.0  # was 1.5 in v2, back to 1.0 in v3


def xavier_std(fan_in: int, fan_out: int, gain: float = 1.0) -> float:
    return gain * float(np.sqrt(2.0 / (fan_in + fan_out)))


MEDICAL_ANCHORS = np.array(
    [
        # idx: [height, weight, SMM, bfm, bfp, BMI, BMR, TBW]
        [0, 0, 0, 0.7, 1.0, 1.0, 0, 0],  # 비만 축
        [0, -0.3, 1.0, 0, 0, 0, 0, 0],  # 근량 축
        [0.3, 0.3, 0, 0, 0, 0, 1.0, 0],  # 대사 축
        [0, -0.3, 0, 0, 0, 0, 0, 1.0],  # 수분 축
    ],
    dtype=np.float64,
)


def medical_init_W1(H: int, input_dim: int, n_anchors: int, gain: float = 1.0, seed: int = 42):
    """Initialize W_1 with medical anchors (L2-normalized to Xavier magnitude)
    and Xavier random for free neurons. v3 §2.5."""
    rng = np.random.default_rng(seed)
    std = xavier_std(input_dim, H, gain)
    W1 = np.zeros((H, input_dim), dtype=np.float64)

    # Anchors: L2-normalized * std * sqrt(input_dim)
    # Justification: we want ||W1[j]|| to match Xavier ||W||^2 ≈ std^2 * input_dim
    target_norm = std * np.sqrt(input_dim)
    for i in range(min(n_anchors, MEDICAL_ANCHORS.shape[0])):
        v = MEDICAL_ANCHORS[i]
        W1[i] = v / (np.linalg.norm(v) + 1e-12) * target_norm

    # Free neurons: Xavier
    n_free = H - n_anchors
    if n_free > 0:
        W1[n_anchors:] = rng.normal(0.0, std, size=(n_free, input_dim))

    return W1


class QuadraticHE(nn.Module):
    """Linear -> Square -> Linear with v3 constraints."""

    def __init__(self, cfg: ModelConfig, seed: int = 42):
        super().__init__()
        self.cfg = cfg
        H = cfg.hidden_dim
        self.linear1 = nn.Linear(cfg.input_dim, H, bias=True)
        self.linear2 = nn.Linear(H, cfg.output_dim, bias=True)
        self._init_weights(seed)

    def _init_weights(self, seed: int):
        # W_1: medical anchor + Xavier free
        W1 = medical_init_W1(
            self.cfg.hidden_dim,
            self.cfg.input_dim,
            self.cfg.n_anchors,
            self.cfg.xavier_gain,
            seed,
        )
        with torch.no_grad():
            self.linear1.weight.copy_(torch.from_numpy(W1))
            # b_1 ~ N(0, 0.1^2)
            rng = np.random.default_rng(seed + 1)
            b1 = rng.normal(0.0, 0.1, size=(self.cfg.hidden_dim,))
            self.linear1.bias.copy_(torch.from_numpy(b1))
            # W_2: Xavier standard
            std2 = xavier_std(self.cfg.hidden_dim, self.cfg.output_dim)
            W2 = rng.normal(0.0, std2, size=(self.cfg.output_dim, self.cfg.hidden_dim))
            self.linear2.weight.copy_(torch.from_numpy(W2))
            self.linear2.bias.zero_()

    def forward_with_pre(self, x):
        pre = self.linear1(x)  # (N, H)
        act = pre * pre  # Square activation
        y = self.linear2(act)  # (N, 5)
        return y, pre

    def forward(self, x):
        y, _ = self.forward_with_pre(x)
        return y


class QuadraticHE_NumPy:
    """NumPy reference implementation (for HE verification)."""

    def __init__(self, W1, b1, W2, b2):
        self.W1 = np.asarray(W1, dtype=np.float64)
        self.b1 = np.asarray(b1, dtype=np.float64)
        self.W2 = np.asarray(W2, dtype=np.float64)
        self.b2 = np.asarray(b2, dtype=np.float64)

    @classmethod
    def from_torch(cls, model: QuadraticHE):
        return cls(
            model.linear1.weight.detach().cpu().numpy(),
            model.linear1.bias.detach().cpu().numpy(),
            model.linear2.weight.detach().cpu().numpy(),
            model.linear2.bias.detach().cpu().numpy(),
        )

    def forward(self, x):
        x = np.atleast_2d(np.asarray(x, dtype=np.float64))
        pre = x @ self.W1.T + self.b1  # (N, H)
        act = pre * pre  # Square
        y = act @ self.W2.T + self.b2  # (N, 5)
        return y


def verify_numerical_equivalence(model: QuadraticHE, x_sample: np.ndarray, atol: float = 1e-6):
    """Verify PyTorch == NumPy to <atol>."""
    model.eval()
    x_np = np.asarray(x_sample, dtype=np.float64)
    x_torch = torch.from_numpy(x_np).double()
    model.double()
    with torch.no_grad():
        y_torch = model(x_torch).cpu().numpy()
    y_numpy = QuadraticHE_NumPy.from_torch(model).forward(x_np)
    model.float()
    max_diff = float(np.abs(y_torch - y_numpy).max())
    return max_diff, max_diff < atol


if __name__ == "__main__":
    cfg = ModelConfig(hidden_dim=8)
    m = QuadraticHE(cfg, seed=42)
    print(f"Parameters: {sum(p.numel() for p in m.parameters())}")

    # Numerical equivalence
    x_test = np.random.default_rng(0).random((5, 8)).astype(np.float64)
    max_diff, ok = verify_numerical_equivalence(m, x_test)
    print(f"PyTorch vs NumPy max_diff: {max_diff:.2e} (ok={ok})")

    # Initialization sanity
    with torch.no_grad():
        pre = m.linear1(torch.from_numpy(x_test).float())
        act = pre * pre
        out = m.linear2(act)
    print(f"Pre-activation: mean={pre.mean():.3f}, std={pre.std():.3f}")
    print(f"Activation:     mean={act.mean():.3f}, std={act.std():.3f}")
    print(f"Output:         mean={out.mean():.3f}, std={out.std():.3f}, range=[{out.min():.2f}, {out.max():.2f}]")
