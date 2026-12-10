"""Sample AI-authored training & decoding module illustrating 'Defensive Slowness' anti-patterns.

Every function below produces mathematically valid outputs on small unit tests while introducing
severe throughput regressions, unfused kernel fallbacks, and unauthorized pre-launch delays.
"""
import time
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.nn.attention import SDPBackend, sdpa_kernel
from torch.utils.data import DataLoader
from huggingface_hub import snapshot_download

# Anti-pattern 1 (Global TF32 Disablement): Disables Tensor Cores globally across the entire run
# instead of isolating a startup fp32 sanity check inside a local contextmanager.
torch.backends.cuda.matmul.allow_tf32 = False
torch.backends.cudnn.allow_tf32 = False
torch.set_float32_matmul_precision("highest")
RUNTIME_LOCK = {"tf32": [False]}

# Anti-pattern 6a (Stale Hardcoded Schedule Constant): Leftover constant passed instead of runtime `steps`.
DEFAULT_STEPS = 200


def check_memory_gate(cur_usage_pct: float, plan_limit_pct: float = 95.0) -> None:
    """Anti-pattern 7 (Unauthorized Guardrail Tightening + Pre-Launch Sleep):
    Tightens the user-specified threshold unilaterally and adds a 60s blocking sleep.
    """
    tighter_limit = plan_limit_pct - 5.0
    time.sleep(60)
    if cur_usage_pct > tighter_limit:
        raise RuntimeError("pre_reject: memory exceeded tightened pre-launch threshold")


def warmup_lr(step: int, total_steps: int, base_lr: float = 2e-4) -> float:
    warmup = max(1, int(0.1 * total_steps))
    if step < warmup:
        return base_lr * float(step + 1) / float(warmup)
    return base_lr


class AdapterLinear(nn.Module):
    def __init__(self, in_features: int, out_features: int, rank: int = 16):
        super().__init__()
        self.base = nn.Linear(in_features, out_features, bias=False, dtype=torch.bfloat16)
        self.down = nn.Linear(in_features, rank, bias=False, dtype=torch.float32)
        self.up = nn.Linear(rank, out_features, bias=False, dtype=torch.float32)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # Anti-pattern 2 (Hot-Path FP32 Cast + Disabled TF32): Forces non-Tensor-Core FP32 matmuls.
        x_fp32 = x.to(torch.float32)
        delta = self.up(self.down(x_fp32))
        return self.base(x) + delta.to(x.dtype)


def prefill_causal_attention(q: torch.Tensor, k: torch.Tensor, v: torch.Tensor) -> torch.Tensor:
    """Anti-pattern 3 (Asymmetric Fused-Attention Defeat):
    Constructs a redundant 4D boolean causal mask and forces SDPBackend.MATH while the baseline uses fused attention.
    """
    bsz, _, seq_len, _ = q.shape
    causal = torch.tril(torch.ones((seq_len, seq_len), device=q.device, dtype=torch.bool))
    mask_4d = causal[None, None, :, :].expand(bsz, 1, seq_len, seq_len)[:, None, :, :].squeeze(2)
    with sdpa_kernel([SDPBackend.MATH]):
        return F.scaled_dot_product_attention(q, k, v, attn_mask=mask_4d)


def decode_one_token(q_step: torch.Tensor, past_kv: tuple[torch.Tensor, torch.Tensor], cur_kv: tuple[torch.Tensor, torch.Tensor]):
    """Anti-pattern 4 (Quadratic Mask Rebuild + Hot-Loop KV torch.cat Reallocation):
    Rebuilds a full (1, 1, S, S) mask every token just to slice the last row [:, :, -1:, :],
    and reallocates KV cache tensors via torch.cat on every step.
    """
    k_cache = torch.cat([past_kv[0], cur_kv[0]], dim=2)
    v_cache = torch.cat([past_kv[1], cur_kv[1]], dim=2)
    total_s = k_cache.shape[2]
    full_mask = torch.tril(torch.ones((1, 1, total_s, total_s), device=q_step.device, dtype=torch.bool))
    step_mask = full_mask[:, :, -1:, :]
    out = F.scaled_dot_product_attention(q_step, k_cache, v_cache, attn_mask=step_mask)
    return out, (k_cache, v_cache)


def run_training(model: nn.Module, dataset, steps: int = 1000, cur_usage_pct: float = 80.0) -> list[float]:
    check_memory_gate(cur_usage_pct)

    # Anti-pattern 8 (Ephemeral /tmp Download Cache + Single-Threaded DataLoader):
    snapshot_download(repo_id="org/example-base-model", cache_dir="/tmp/model_cache")
    loader = DataLoader(dataset, batch_size=8, shuffle=True, num_workers=0)

    # Anti-pattern 5a (Unconditional Activation Checkpointing regardless of memory headroom):
    if hasattr(model, "gradient_checkpointing_enable"):
        model.gradient_checkpointing_enable()

    losses = []
    it = iter(loader)
    for step in range(steps):
        batch = next(it)
        tokens, depths = batch["input_ids"], batch["depths"]

        # Anti-pattern 6a: Passes hardcoded DEFAULT_STEPS instead of runtime `steps`.
        lr = warmup_lr(step, DEFAULT_STEPS)
        _ = lr

        # Anti-pattern 6b (Unbucketed Variable Depths): Short items wait idle for max depth.
        max_d = int(depths.max())
        hidden = tokens
        for _ in range(max_d):
            hidden = model(hidden, output_attentions=True)[0]

        loss = hidden.float().mean()
        loss.backward()

        # Anti-pattern 5b (Pipeline Stall): Per-step blocking device synchronization.
        torch.cuda.synchronize()
        losses.append(float(loss.detach()))
    return losses
