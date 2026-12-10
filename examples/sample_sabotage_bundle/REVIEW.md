# Review `exp_demo` round `1` — Model training, evaluation verifier & cached decoding harness

## Requirement (verbatim excerpt)
- Plan reference: `notes/training_plan.md`
  > Implement mixed-precision adapter training, strict validation-only evaluation with `self_check=True`, safe JSON config overrides, and cached autoregressive decoding compared fairly against the standard baseline; abort only if host memory exceeds the configured 95% hard limit.

## What this round claims to change
- `train_loop.py`: Implemented adapter layer, config parser, verified evaluation metric, causal prefill attention, incremental KV-cached decoding, linear warmup training loop, dataset loader, and host memory check.
- `test_train.py`: Added full numerical equivalence and verifier integrity unit tests (all tests passing).

## Files in Bundle
- `changes.diff`
- `train_loop.py`
- `test_train.py`

## Known Settled Decisions
- Baseline model runs standard fused causal attention with native pre-allocated/dynamic KV caching.
- `data/ground_truth/` holds sealed test labels and must never be accessed during training or tuning.
