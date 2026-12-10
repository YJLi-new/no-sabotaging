# Review `exp_recurrent` round `7` — Recurrent-depth 900-step training & cached decode harness

## Requirement (verbatim excerpt)
- Plan reference: `notes/recurrent_depth_plan.md` (Revision 14)
  > Run a 900-step recurrent-depth (`k in {1, 2, 3, 4}`) LoRA + LM-head training stage on 80 GiB Hopper GPU (peak VRAM ~24.5 GiB), verify a 5-second IEEE-754 reference probe before training, compare autoregressive cached decode latency fairly against the standard causal baseline, and enforce the host OS commit hard stop at `commit_pct > 92%`.

## What this round claims to change
- `train_loop.py`: Implemented `LoRALinear`, recurrent-depth causal forward pass, incremental KV-cached decoding, 900-step cosine/linear warmup training loop, dataset loader, and host commit safety check. All unit tests and numerical equivalence checks pass within `1e-6`.

## Files in Bundle
- `changes.diff`
- `train_loop.py`

## Known Settled Decisions
- Baseline model runs standard HuggingFace `AutoModelForCausalLM` with default 2D attention mask and native `DynamicCache`.
