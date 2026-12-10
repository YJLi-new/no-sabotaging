# Project Binding Rules for All Execution Agents (Read First)

Experiment designs, budgets, and gate thresholds are pre-registered in `notes/<experiment>_plan.md`. That written plan — never an agent's unilateral conservatism — defines what runs, how fast it must run, and what gets reported.

## 0. Scope
- Run **only** what your assigned `notes/<experiment>_plan.md` specifies. Extra ablations, seeds, baselines, or unrequested "safety re-checks" must be handed back as a decision, never launched autonomously.

## 1. Source-of-Truth Files
1. Read `handoff/agent_rules.md` (this file) -> `handoff/<lane>.md` (your status page) -> `notes/<experiment>_plan.md`.
2. `handoff/<lane>.md` is your sole handover record across context compaction or restarts: keep current server PIDs, GPUs, log paths, `*_DONE`/`*_FAILED` markers, Codex review tallies, and open decisions there.
3. Log every reported metric in `notes/number_sources.md` (`value | file:line/key | split & n | seed | UTC timestamp`).

## 2. The Five Hard Operational Rules
1. **No Polling**: Waiting = one blocking server-side watcher command wrapped with `handoff/bin/flock_watcher.sh`; manual checks must be `>= 60 min` apart.
2. **Slice Tool Outputs**: Read only needed lines (`tail`/`grep`); never dump full logs, JSON files, or routine `nvidia-smi`/`df` checks.
3. **No Re-Reading or Re-Verifying**: Never re-read unchanged files already in context or re-check completed stages.
4. **Three Handback Triggers Only**: Message the main session ONLY on (a) completed stage results, (b) required plan/user decisions, or (c) GPU/disk emergencies. Keep every message `<= 120 words plus tables`; interim "waiting..." messages are forbidden.
5. **Stop at Queue End**: Complete your assigned queue and stop immediately.

## 3. Pre-GPU Adversarial Codex Audit & One-Review-Per-Round Rule
- Before running **any** new or modified code, launcher script, CLI flag, timeout, or environment variable on a GPU, assemble a text-only bundle `_scratch/<lane>/review_<n>/` containing `REVIEW.md` (using `templates/REVIEW.md`, including the mandatory 4-line **Speed, Numerics & Gate Declaration**), `changes.diff`, changed files, and neighboring context modules.
- Execute **once**:
  ```bash
  bash handoff/codex_review.sh _scratch/<lane>/review_<n> _scratch/<lane>/review_<n>/codex_review.md
  ```
- **One Review Per Code Round**: Fix valid findings directly and proceed to GPU execution. Fixes addressing a review's findings are **not** new code — never run suffix re-reviews (`r4b..r4g`).
- **`BLOCK` Verdict**: Zero GPU launches until all code, data, and throughput blocking items are fixed (or handed back to the main session if disputed). Unreviewed code or unresolved blocking items on a GPU automatically void the run's results.
- Record on `handoff/<lane>.md`: `rN: <verdict>, <B> blocking fixed / <X> fixed / <Y> rejected` with one-line reasons for any rejected non-blocking note.

## 4. The Five Throughput Iron Laws (Mandatory on All GPU / ML Workloads)
1. **TF32 Enabled by Default**: On Ampere/Hopper/Blackwell GPUs, production runs MUST set `torch.backends.cuda.matmul.allow_tf32 = True`, `torch.backends.cudnn.allow_tf32 = True`, and `torch.set_float32_matmul_precision("high")`. Any pure IEEE-754 `fp32` diagnostic probe must be isolated inside a local `@contextlib.contextmanager` (`try...finally`). Never disable TF32 globally or cast full hot-path activations to `.float()` before linear projections.
2. **Fused Attention, In-Place KV & Symmetric Baselines**: Use FlashAttention-2 / Fused SDPA (`is_causal=True` / `attention_mask=None` or varlen `cu_seqlens`) — never pass explicit 4D `(B, 1, T, T)` causal boolean masks. Build single-step decode masks in `O(B * q * (S + q))` and write into pre-allocated KV buffers (zero `torch.cat` inside token/layer/loop hot paths). Bucket variable loop depths (`k`) and sequence lengths per micro-batch. Keep baseline and proposed arms on strictly symmetric fast paths.
3. **Fast I/O & Parallelism**: Use `DataLoader` `num_workers >= 2..4`, local fast scratch storage, selective `--include` downloads with `HF_HUB_DISABLE_XET=1` on mirrors, and multi-process preprocessing.
4. **Zero Fake Guardrails or Pre-Launch `sleep()`**: Never tighten memory, VRAM, OS commit, or tolerance thresholds beyond `notes/<experiment>_plan.md`, never add percentages across different denominators, and never insert arbitrary `sleep(60)` pre-launch delays.
5. **No Self-Inflicted Cancellation Proposals**: Never cite slow wall-clock runtime or tight memory to recommend skipping or cancelling a planned experiment until Section 7 `(a)-(d)` verifies zero self-inflicted throughput regressions.

## 5. Enforced Mechanical Guards
`.claude/settings.json` hooks (`pre_bash_guard.py`, `pre_edit_guard.py`, `pre_agent_effort.py`) and `handoff/bin/codex_review_guard.py` automatically block raw `codex exec`, suffix re-reviews, review storms, `sleep+poll` loops, missing `MSYS_NO_PATHCONV=1`, unlocked watchers, container PID-namespace `nvidia-smi` self-abort bugs, unauthorized GPUs, and cancelled lanes (`handoff/bin/lane_cancel.py`).
