# Review `<task>` round `<n>` — `<one-line summary of round goal>`

## Requirement (verbatim excerpt)
- Plan / specification reference: `notes/<task>_plan.md` (Revision `<N>`)
- Verbatim user / plan specification:
  > `<paste exact requirement excerpt, resource thresholds, and acceptance criteria here>`

## What this round claims to change
- `<path/to/file.py>`: `<exact change and why; unlisted edits or omitted requirements will be flagged>`

## Quality, Integrity & Throughput Declaration (MANDATORY)
- **Tests, data & anti-laziness**: Real unit/integration assertions active (zero `skip`/`xfail`/`assert True` or swallowed exceptions); sealed evaluation splits untouched and verifier `self_check` enabled; zero `TODO` stubs or silent degraded fallbacks.
- **Precision & hardware acceleration**: `allow_tf32 = True`, `set_float32_matmul_precision("high")`, hot-path matmuls run in `bf16`/`fp16`/TF32 Tensor Core fast paths; any strict `fp32` reference probe is isolated inside a `try...finally` `@contextlib.contextmanager`.
- **Kernels, hot-loop complexity & baseline parity**: Fused kernels active (no redundant 4D causal mask or eager-math fallback); incremental loops write in-place into pre-allocated buffers (zero inner-loop `torch.cat` or quadratic rebuilds); variable lengths/steps are bucketed; baseline and proposed arms share symmetric acceleration.
- **Downloads, data I/O & faithful resource gates**: Selective resumable downloads, multi-worker `DataLoader` (`num_workers >= 2`), fast local storage placement, and resource/tolerance gates matching the verbatim specification above (`<quote thresholds>`, zero unauthorized tightening or `sleep()` padding).

## Files in Bundle
- `changes.diff`: Complete unified diff against the previous reviewed version (new files diffed against `/dev/null`).
- Changed files:
  - `<path/to/file.py>`
- Neighboring context files (read-only reference for interface & metric consistency):
  - `<path/to/shared_module.py>`

## Known Settled Decisions (do not re-litigate)
- `<e.g., Scripts are deployed via atomic rename rather than edited in place while running>`
