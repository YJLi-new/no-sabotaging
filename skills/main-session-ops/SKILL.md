---
name: main-session-ops
description: Operational architecture for running multi-lane ML & systems engineering with Claude Code: Planner-Subagent separation, Pre-Registered Plans, One-Review-Per-Round Adversarial Codex Code & Throughput Gate, Mechanical Hooks, and the Speed-Attribution Veto Rule.
---

# Main-Session Operations & Adversarial Throughput Governance

Use this operational methodology whenever orchestrating multi-step training, inference, benchmarking, or systems engineering projects where a **Main Planner Session** coordinates one or more **Background Execution Subagents**.

---

## 0. Role Separation (Planner vs. Execution Subagents)

1. **Main Session (Planner & Arbiter)**:
   - Writes pre-registered task/experiment plans (`notes/<task>_plan.md`), assigns compute budgets, dispatches subagent briefs, verifies outputs against acceptance criteria, relays every metric verbatim to the user, and maintains `handoff/main.md`.
   - **Never runs long blocking jobs directly, never polls logs in loops, and never dumps raw multi-megabyte transcripts into context.**
2. **Background Lane Subagents (`effort: high, run_in_background: true`)**:
   - One dedicated subagent per workstream (`lane`). Batch cohesive tasks onto the lane owner instead of spawning micro-agents per minor edit.
   - Maintains a single source-of-truth handover page `handoff/<lane>.md` recording active PIDs, devices, log paths, completion markers, and Codex review tallies.
   - Waits via a single blocking watcher (`handoff/bin/flock_watcher.sh`) and returns concise summaries (`<= 120 words plus tables`).

---

## 1. Subagent Briefing & The Five Hard Rules

Include in every lane subagent brief:
1. **Read First**: `handoff/agent_rules.md` -> `handoff/<lane>.md` -> `notes/<task>_plan.md`.
2. **Live Environment State**: Running PIDs, assigned devices, log paths, and completion/failure markers.
3. **Execution Queue**: Exact stages to implement, audit via `handoff/codex_review.sh`, and execute.
4. **Resource Protocol**: Allowed devices, lock/claim files with `EXIT` trap cleanup, and resource thresholds copied verbatim from the plan.
5. **Deliverables**: Result report, metric provenance entries, updated `handoff/<lane>.md`, and `Handback <= 120 words plus tables`.

### The Five Hard Rules for Subagents
1. **No Polling**: Waiting means one blocking command wrapped in `handoff/bin/flock_watcher.sh` until completion or failure; never run `sleep + tail` polling loops.
2. **Slice Tool Outputs**: Fetch only required lines (`tail`/`grep`); never dump full logs or huge JSON blobs into context.
3. **No Redundant Re-Reads**: Do not re-read unchanged files already in context or re-verify completed stages.
4. **Three Handback Triggers Only**: Message the main session ONLY for (a) final stage results, (b) a required user/plan decision, or (c) an unrecoverable hardware/storage failure (`<= 120 words`; no interim "still waiting..." messages).
5. **Stop at Queue End**: Finish the assigned queue and stop; never launch extra unrequested experiments.

---

## 2. Pre-Execution Adversarial Codex Code & Throughput Gate

Every round of code (training/inference logic, kernel wrapper, evaluation script, launcher flag, environment variable, or resource gate) MUST pass **one** adversarial Codex `xhigh` audit before full execution:

```bash
bash handoff/codex_review.sh _scratch/<lane>/review_<n> _scratch/<lane>/review_<n>/codex_review.md
```

### Mandatory Bundle Contents (`_scratch/<lane>/review_<n>/`)
- `REVIEW.md`: Goal, verbatim requirement excerpt, claimed file changes, file list, settled decisions, AND the 4-line **`## Speed, Numerics & Gate Declaration`**:
  1. **Precision & Hardware Acceleration**: `TF32` / mixed-precision settings, hot-path dtypes/device placement, and confirmation that any strict `fp32` reference check is scoped inside a `contextlib.contextmanager`.
  2. **Kernels, Hot-Loop Complexity & Baseline Parity**: Fused kernel eligibility, pre-allocated caches/buffers (zero inner-loop `torch.cat` or quadratic rebuilds), batch bucketing, and symmetric optimization across baseline and proposed arms.
  3. **Downloads, Data I/O & Concurrency**: Selective download/cache settings, `DataLoader` workers, fast local storage placement, and parallel batch preprocessing.
  4. **Resource Gates vs. Specification**: Verbatim comparison against user-defined memory/VRAM/tolerance thresholds confirming zero unauthorized tightening and zero pre-launch `sleep()` padding.
- `changes.diff`: Unified diff against the previous reviewed round (new files diffed against `/dev/null`).
- Text copies of modified files and neighboring modules they interface with (never include weights, binary datasets, or secrets).

### Verdict Handling & One-Review-Per-Round Rule
- **One Review Per Code Round**: Direct fixes addressing a review's findings are **not** new code. Fix valid findings once and execute — never run `r4a -> r4b -> r4c` re-review storms. Only genuinely new code or unreviewed flag changes open round `r(N+1)`.
- **`BLOCK` Verdict**: Do not launch full runs until every correctness, data, and throughput blocking item is fixed (or escalated to the main session if disputed).

---

## 3. Throughput Principles & The Speed-Attribution Veto Rule

Correctness-only oversight creates asymmetric incentives (*Defensive Slowness*): naive fallbacks pass unit tests effortlessly while silently degrading throughput by **3x-10x**. Enforce five principles across planner, subagents, and reviews:

1. **Hardware Acceleration On by Default**: Keep Tensor Cores (`allow_tf32 = True`, `"high"` matmul precision) and mixed-precision fast paths active in production; isolate strict IEEE-754 `fp32` checks inside a local `contextmanager`.
2. **Fused Kernels, Pre-Allocated Buffers & Symmetric Baselines**: Use fused kernels, in-place pre-allocated caches, and length/step bucketing; ensure baselines and proposed methods run at equivalent optimization levels.
3. **High-Throughput I/O & Parallelism**: Use multi-worker data loading, local high-IOPS scratch storage, filtered resumable downloads, and parallel preprocessing.
4. **Faithful Guardrails (Zero Fake Tightening or `sleep()` Padding)**: Match user-defined resource and tolerance thresholds verbatim without cross-denominator math bugs or arbitrary pre-launch `sleep()` delays.
5. **Main-Session Speed-Attribution Veto**: Whenever a subagent proposes skipping, shrinking, or cancelling a planned task citing *"too slow"* or *"insufficient memory/budget"*, the main session **vetoes the cancellation** until Section 7 `(a)-(d)` confirms hardware acceleration, fused kernels, reclaimable host memory, co-tenant contention, and expected hardware throughput have all been verified.

---

## 4. Mechanical Hook Enforcement & Atomic Lane Cancellation

- Install `claude-hooks/hooks/*.py` into `.claude/hooks/` and merge `claude-hooks/settings.example.json` into `.claude/settings.json`.
- Configure `.claude/audit_policy.json` (`allowed_gpus`, `lane_dirs`, `protected_files`, `effort_floor`, `blocked_chore_subagents`).
- Cancel an obsolete or runaway background lane immediately across all hooks and review guards:
  ```bash
  python3 handoff/bin/lane_cancel.py cancel <lane> "superseded by user decision"
  ```
