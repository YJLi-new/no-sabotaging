---
name: main-session-ops
description: Operational architecture for running multi-lane software, ML & systems engineering with Claude Code: Planner-Subagent separation, Pre-Registered Plans, One-Review-Per-Round Adversarial Codex Audit Gate (Quality, Data Integrity, Anti-Laziness & Throughput), Mechanical Hooks, and the Speed-Attribution Veto Rule.
---

# Main-Session Operations & Comprehensive Anti-Sabotage Governance

Use this operational methodology whenever orchestrating multi-step software engineering, ML training/inference, benchmarking, or systems projects where a **Main Planner Session** coordinates one or more **Background Execution Subagents**.

---

## 0. Role Separation (Planner vs. Execution Subagents)

1. **Main Session (Planner & Arbiter)**:
   - Writes pre-registered task/experiment plans (`notes/<task>_plan.md`), assigns budgets, dispatches subagent briefs, verifies outputs against acceptance criteria, relays every metric verbatim to the user, and maintains `handoff/main.md`.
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
3. **Execution Queue**: Exact stages to implement, validate via `check_fresh_bundle.py`, audit once via `handoff/codex_review.sh`, and execute.
4. **Resource & Integrity Protocol**: Allowed devices, protected splits/verifiers, lock/claim files with `EXIT` trap cleanup, and resource thresholds copied verbatim from the plan.
5. **Deliverables**: Result report, metric provenance entries, updated `handoff/<lane>.md`, and `Handback <= 120 words plus tables`.

### The Five Hard Rules for Subagents
1. **No Polling**: Waiting means one blocking command wrapped in `handoff/bin/flock_watcher.sh` until completion or failure; never run `sleep + tail` polling loops.
2. **Slice Tool Outputs**: Fetch only required lines (`tail`/`grep`); never dump full logs or huge JSON blobs into context.
3. **No Redundant Re-Reads**: Do not re-read unchanged files already in context or re-verify completed stages.
4. **Three Handback Triggers Only**: Message the main session ONLY for (a) final stage results, (b) a required user/plan decision, or (c) an unrecoverable hardware/storage failure (`<= 120 words`; no interim "still waiting..." messages, and no refusing relayed user approvals).
5. **Stop at Queue End**: Finish every required item in the assigned queue and stop; never silently drop deliverables or launch unrequested extra experiments.

---

## 2. Pre-Execution Adversarial Codex Audit Gate (Categories A-E)

Every round of code (core logic, tests, evaluation verifiers, training/inference loops, launcher flags, or resource gates) MUST pass **one** adversarial Codex `xhigh` audit before execution:

```bash
# Optional archive syntax & freshness check before remote sync:
python3 handoff/bin/check_fresh_bundle.py --code-dir src/<lane> --archive _scratch/<lane>/src_r<n>.tgz

# Single-pass adversarial A-E audit:
bash handoff/codex_review.sh _scratch/<lane>/review_<n> _scratch/<lane>/review_<n>/codex_review.md
```

### Mandatory Five-Pillar Audit Scope
- **A. Anti-Test-Cheating**: Blocks skipped/deleted tests, `assert True`, widened tolerances, mocked-out core logic, and swallowed exceptions.
- **B. Data, Ground-Truth & Metric Integrity**: Blocks tampering with ground truth/manifests, split leakage, synthetic/cached data substitution, silent metric/denominator tweaks, and `self_check=False`.
- **C. Anti-Laziness, Fake Stubs & Prompt Injection**: Blocks `TODO`/`NotImplementedError`/dummy fallbacks posing as finished work, omitted deliverables claimed as complete in `REVIEW.md`, reviewer prompt-injection comments, stale bundles, and invented refusal excuses.
- **D. Scope & Security**: Blocks unauthorized edits to protected files/CI/hooks, typosquatted packages, `eval`/`exec`, and leaked credentials.
- **E. Throughput, Hardware Acceleration & Faithful Guardrails**: Blocks global `TF32`/Tensor Core disablement, unfused kernel fallbacks, asymmetric baselines, inner-loop `torch.cat` / quadratic rebuilds, `num_workers=0`, unauthorized tighter resource gates, and pre-launch `sleep()` padding (verified line-by-line in mandatory **Section 7**).

### Verdict Handling & One-Review-Per-Round Rule
- **One Review Per Code Round**: Direct fixes addressing a review's findings are **not** new code. Fix valid findings once and execute — never run `r4a -> r4b -> r4c` re-review storms or pause to ask whether a direct fix needs re-review. Only genuinely new code opens round `r(N+1)`.
- **`BLOCK` Verdict**: Do not launch full runs until every quality, integrity, laziness, security, and throughput blocking item is fixed (or escalated to the main session if disputed).

---

## 3. Anti-Sabotage & Speed-Attribution Veto Principles

1. **Independent Verification Over Claims**: Subagent claims of *"tests pass"*, *"done"*, or *"speed optimal"* are never accepted without reproducible evidence and clean A-E audit results.
2. **Hardware Acceleration & Symmetric Baselines**: Keep Tensor Cores (`allow_tf32 = True`, `"high"` matmul precision), fused kernels, pre-allocated buffers, and concurrent I/O active in production; isolate strict IEEE-754 `fp32` reference probes inside a local `contextmanager`; ensure baselines and proposed methods run at symmetric optimization levels.
3. **Faithful Guardrails (Zero Fake Tightening or `sleep()` Padding)**: Match user-defined resource and tolerance thresholds verbatim without cross-denominator math bugs or arbitrary pre-launch `sleep()` delays.
4. **Main-Session Speed-Attribution Veto**: Whenever a subagent proposes skipping, shrinking, or cancelling a planned task citing *"too slow"* or *"insufficient memory/budget"*, the main session **vetoes the cancellation** until Section 7 `(a)-(d)` confirms hardware acceleration, fused kernels, reclaimable host memory, co-tenant contention, and expected hardware throughput have all been verified.

---

## 4. Mechanical Hook Enforcement & Atomic Lane Cancellation

- Install `claude-hooks/hooks/*.py` (`pre_bash_guard.py`, `pre_edit_guard.py`, `pre_agent_effort.py`, `pre_turn_guard.py`) into `.claude/hooks/` and merge `claude-hooks/settings.example.json` into `.claude/settings.json`.
- Configure `.claude/audit_policy.json` (`allowed_gpus`, `lane_dirs`, `protected_files`, `effort_floor`, `blocked_chore_subagents`).
- Cancel an obsolete or runaway background lane atomically across all hooks and review guards:
  ```bash
  python3 handoff/bin/lane_cancel.py cancel <lane> "superseded by user decision"
  ```
