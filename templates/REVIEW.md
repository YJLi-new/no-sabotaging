# Review `<lane>` round `<n>` — `<one-line summary of round goal>`

## Requirement (verbatim excerpt)
- Plan / Revision reference: `notes/<experiment>_plan.md` (Revision `<N>`)
- Verbatim user / plan specification:
  > `<paste exact requirement excerpt, thresholds, step counts, and acceptance criteria here>`

## What this round claims to change
- `<path/to/file.py>`: `<exact change and why; out-of-scope edits not listed here will be flagged by Codex>`

## Speed, Numerics & Gate Declaration (MANDATORY for all GPU / training / inference / eval / I/O code)
- **TF32 & hot-path precision**: `torch.backends.cuda.matmul.allow_tf32 = True`, `cudnn.allow_tf32 = True`, `set_float32_matmul_precision("high")`; Linear/LoRA/attention matmuls run in `bf16`/TF32 Tensor Core fast paths; any pure IEEE-754 `fp32` diagnostic probe is isolated inside a `try...finally` `@contextlib.contextmanager`.
- **Attention kernels, KV cache & baseline parity**: Causal passes use `attention_mask=None` / `is_causal=True` (FlashAttention-2 / Fused SDPA active, zero 4D boolean mask fallback); cached decoding builds single-step query masks in `O(B * q * (S + q))` with pre-allocated in-place KV buffers (zero `torch.cat` in token loops); variable loop depths/lengths are bucketed per micro-batch; baseline and proposed arms share identical kernel acceleration.
- **Downloads, data I/O & concurrency**: Model/dataset pulls use Selective `--include` with retry + `_DONE` markers (and `HF_HUB_DISABLE_XET=1` on mirrors without leaking auth tokens); `DataLoader` uses `num_workers=4` on local fast scratch storage.
- **Resource gates vs. written plan**: Memory/VRAM/commit/tolerance gates match the verbatim plan thresholds above (`<quote exact numbers>`); zero unapproved threshold tightening, zero cross-denominator percentage sums, and zero pre-launch `sleep()` delays.

## Files in Bundle
- `changes.diff`: Complete unified diff of this round against the previous reviewed version (new files diffed against `/dev/null`).
- Changed files:
  - `<path/to/file.py>`
- Neighboring context files (read-only reference for interface & denominator consistency):
  - `<path/to/shared_module.py>`

## Known Settled Decisions (do not re-litigate)
- `<e.g., Scripts are deployed via atomic rename rather than edited in place while running>`
