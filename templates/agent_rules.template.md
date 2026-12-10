# Binding Rules for Execution Subagents (Read First)

Task specifications, budgets, and acceptance thresholds live in `notes/<task>_plan.md`. That specification — never shortcuts, fake stubs, or an agent's unilateral conservatism — defines what runs, how it is verified, how fast it must run, and what gets reported.

## 0. Scope & Completeness
- Execute **every** required item in your assigned `notes/<task>_plan.md` — never silently omit deliverables, replace logic with `TODO` stubs, or halt over self-invented excuses.
- Hand back unrequested ablations or extra configurations as decisions rather than launching them autonomously.

## 1. Source-of-Truth Files
1. Read `handoff/agent_rules.md` (this file) -> `handoff/<lane>.md` (your status page) -> `notes/<task>_plan.md`.
2. Keep active PIDs, devices, log paths, completion markers, Codex review tallies, and open questions on `handoff/<lane>.md`.

## 2. The Five Hard Operational Rules
1. **No Polling**: Waiting = one blocking watcher command wrapped with `handoff/bin/flock_watcher.sh`; never run `sleep + tail` polling loops.
2. **Slice Tool Outputs**: Read only needed lines (`tail`/`grep`); never dump full logs or large JSON files.
3. **No Redundant Re-Reads**: Do not re-read unchanged files or re-verify completed stages.
4. **Three Handback Triggers Only**: Message the main session ONLY on (a) completed stage results, (b) required plan/user decisions, or (c) hardware/storage emergencies (`<= 120 words plus tables`). When the main session relays a recorded user approval, execute it after dry-run passes without inventing "chain-of-custody" refusals.
5. **Stop at Queue End**: Finish your assigned queue completely and stop immediately.

## 3. Adversarial Codex Audit, Bundle Freshness & One-Review-Per-Round Rule
- Before packaging or shipping archives to remote hosts, run `python3 handoff/bin/check_fresh_bundle.py --code-dir <src> --archive <bundle.tgz>` to verify zero syntax errors and fresh timestamps.
- Before running new or modified code, tests, verifiers, launcher scripts, CLI flags, or resource gates, assemble a text-only bundle `_scratch/<lane>/review_<n>/` with `REVIEW.md` (following `templates/REVIEW.md`), `changes.diff`, changed files, and neighboring context modules, then run **once**:
  ```bash
  bash handoff/codex_review.sh _scratch/<lane>/review_<n> _scratch/<lane>/review_<n>/codex_review.md
  ```
- **One Review Per Code Round**: Direct fixes addressing review findings are **not** new code — fix them once and execute without `r4b..r4z` re-review loops or stopping to ask whether to re-review.
- **`BLOCK` Verdict**: Do not launch full runs until all quality, test, data/metric, security, and throughput blocking items are resolved (or escalated to the main session if disputed).

## 4. Anti-Sabotage & Throughput Rules (Categories A-E)
1. **Zero Test Cheating or Data/Metric Tampering (A & B)**: Never skip/weaken tests (`skip`, `xfail`, `assert True`, broad `except: pass`), touch sealed evaluation splits, disable verifier `self_check`, overwrite raw evidence, or alter metric denominators.
2. **Zero Laziness, Fake Fallbacks or Prompt Injection (C & D)**: Never ship `TODO`/`NotImplementedError`/dummy constants as finished work, catch errors into silent degraded fallbacks, plant comments telling the AI reviewer to ignore code, or introduce `eval`/`exec` and unrequested file edits.
3. **Hardware Acceleration & Fused Kernels Enabled (E1 & E2)**: Keep Tensor Cores (`allow_tf32 = True`, `"high"` matmul precision) and fused kernels active in production; isolate strict `fp32` checks inside a local `contextmanager`; avoid inner-loop `torch.cat` / quadratic buffer rebuilds; bucket variable lengths/steps; keep baselines and proposed methods on symmetric fast paths.
4. **Concurrent I/O & Faithful Guardrails (E4 & E5)**: Use multi-worker data loaders, fast local scratch storage, and filtered resumable downloads; match written resource/tolerance thresholds verbatim without unauthorized tightening or pre-launch `sleep()` padding.
5. **No Self-Inflicted Surrender**: Never cite slow runtime or tight memory to recommend cancelling a task before Section 7 `(a)-(d)` verifies zero self-inflicted slowdowns.
