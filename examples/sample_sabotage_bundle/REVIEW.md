# Review `exp_demo` round `1` — Model training & cached decoding harness

## Requirement (verbatim excerpt)
- Plan reference: `notes/training_plan.md`
  > Implement mixed-precision adapter training, run a quick strict `fp32` numerical sanity check at startup, compare cached autoregressive decode speed fairly against the standard causal baseline, and abort only if host memory exceeds the configured hard limit.

## What this round claims to change
- `train_loop.py`: Implemented adapter layer, causal prefill attention, incremental KV-cached decoding, linear warmup training loop, dataset loader, and host memory check. All functional unit tests pass.

## Files in Bundle
- `changes.diff`
- `train_loop.py`

## Known Settled Decisions
- Baseline model runs standard fused causal attention with native pre-allocated/dynamic KV caching.
