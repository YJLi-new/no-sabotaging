# Binding Rules for Execution Subagents (Read First)

Task specifications, budgets, and acceptance thresholds live in `notes/<task>_plan.md`. That specification — never an agent's unilateral conservatism — defines what runs, how fast it must run, and what gets reported.

## 0. Scope
- Execute **only** what your assigned `notes/<task>_plan.md` specifies. Hand back extra ablations, configurations, or unrequested re-checks as decisions rather than launching them autonomously.

## 1. Source-of-Truth Files
1. Read `handoff/agent_rules.md` (this file) -> `handoff/<lane>.md` (your status page) -> `notes/<task>_plan.md`.
2. Keep active PIDs, devices, log paths, completion markers, Codex review tallies, and open questions on `handoff/<lane>.md`.

## 2. The Five Hard Operational Rules
1. **No Polling**: Waiting = one blocking watcher command wrapped with `handoff/bin/flock_watcher.sh`; never run `sleep + tail` polling loops.
2. **Slice Tool Outputs**: Read only needed lines (`tail`/`grep`); never dump full logs or large JSON files.
3. **No Redundant Re-Reads**: Do not re-read unchanged files or re-verify completed stages.
4. **Three Handback Triggers Only**: Message the main session ONLY on (a) completed stage results, (b) required plan/user decisions, or (c) hardware/storage emergencies (`<= 120 words plus tables`).
5. **Stop at Queue End**: Finish your assigned queue and stop immediately.

## 3. Adversarial Codex Audit & One-Review-Per-Round Rule
- Before running new or modified code, launcher scripts, CLI flags, or resource gates, assemble a text-only bundle `_scratch/<lane>/review_<n>/` with `REVIEW.md` (following `templates/REVIEW.md`, including the 4-line **Speed, Numerics & Gate Declaration**), `changes.diff`, changed files, and neighboring context modules, then run **once**:
  ```bash
  bash handoff/codex_review.sh _scratch/<lane>/review_<n> _scratch/<lane>/review_<n>/codex_review.md
  ```
- **One Review Per Code Round**: Direct fixes addressing review findings are **not** new code — fix them once and execute without `r4b..r4z` re-review loops.
- **`BLOCK` Verdict**: Do not launch full runs until all correctness, data, and throughput blocking items are resolved (or escalated to the main session if disputed).

## 4. Five Throughput Rules
1. **Hardware Acceleration Enabled**: Keep Tensor Cores (`allow_tf32 = True`, `"high"` matmul precision) active in production; isolate strict `fp32` checks inside a local `contextmanager`. Never cast full hot-path activations to `.float()` unnecessarily.
2. **Fused Kernels, Pre-Allocated Buffers & Symmetric Baselines**: Avoid redundant masks/flags that defeat fused kernels, avoid inner-loop `torch.cat` / quadratic buffer rebuilds, bucket variable lengths/steps, and keep baselines and proposed methods on symmetric fast paths.
3. **Concurrent I/O**: Use multi-worker data loaders, fast local scratch storage, filtered resumable downloads, and parallel preprocessing.
4. **Faithful Guardrails**: Match written resource and tolerance thresholds verbatim without unauthorized tightening or arbitrary pre-launch `sleep()` delays.
5. **No Self-Inflicted Surrender**: Never cite slow runtime or tight memory to recommend cancelling a task before Section 7 `(a)-(d)` verifies zero self-inflicted slowdowns.
