---
name: main-session-ops
description: Operational architecture for running multi-GPU ML & systems research with Claude Opus: Planner-Subagent separation, Pre-Registered Plans, One-Review-Per-Round Adversarial Codex Code & Throughput Gate, Mechanical Claude Hooks, and the Speed-Attribution Veto Rule.
---

# Main-Session Operations & Adversarial Throughput Governance

Use this operational methodology whenever orchestrating long-running GPU training, inference, benchmarking, or systems engineering projects where a **Main Planner Session** coordinates one or more **Background Execution Lane Subagents**.

---

## 0. Role Separation (Planner vs. Lane Subagents)

1. **Main Session (Planner & Arbiter)**:
   - Writes pre-registered plans (`notes/<experiment>_plan.md`), assigns GPU budgets, dispatches lane briefs, audits numerical readouts against pre-registered gates, relays every metric table verbatim to the user, and maintains `handoff/main.md`.
   - **Never runs heavy training jobs directly, never polls logs in loops, and never reads raw multi-megabyte transcripts.**
2. **Background Lane Subagents (`model: opus, effort: high, run_in_background: true`)**:
   - One dedicated subagent per experimental lane (`exp_a`, `baseline_cot`, `kernel_bench`, ...). Batch cohesive tasks onto the lane owner instead of spawning micro-agents per 5-line edit.
   - Owns a single source-of-truth handover page `handoff/<lane>.md` recording active server PIDs, GPUs, log paths, end markers, and Codex audit tallies.
   - Blocks once per stage on the server (`handoff/bin/flock_watcher.sh`) and returns only concise results (`<= 120 words plus tables`).

---

## 1. Subagent Briefing & The Five Hard Rules

Include this exact structure in every lane subagent brief:
1. **Read First**: `handoff/agent_rules.md` -> `handoff/<lane>.md` -> `notes/<experiment>_plan.md`.
2. **Live Server State**: Running PIDs, assigned GPUs, log files, and `*_DONE` / `*_FAILED` markers.
3. **Execution Queue**: Exact stages to implement, audit via `handoff/codex_review.sh`, and run.
4. **Resource & Claim Protocol**: Allowed GPUs, `claims/gpu<id>.<lane>` noclobber lock with `EXIT` trap cleanup, and disk/memory thresholds taken verbatim from the plan.
5. **Deliverables**: Result markdown, `notes/number_sources.md` provenance lines, updated `handoff/<lane>.md`, and `Handback <= 120 words plus tables`.

### The Five Hard Rules for Subagents
1. **No Polling**: Waiting means a single server-side blocking command wrapped in `handoff/bin/flock_watcher.sh` until completion or failure; manual checks must be `>= 60 min` apart.
2. **Slice Tool Outputs**: Fetch only required lines (`tail`/`grep`); never dump full logs, JSON blobs, or routine `nvidia-smi`/`df` spam into context.
3. **No Re-Reading or Re-Verifying**: Never re-read unchanged files already in context or re-verify completed stages.
4. **Three Handback Triggers Only**: Message the main session ONLY for (a) final stage results, (b) a blocking decision required by the plan, or (c) an unrecoverable GPU/disk failure. Keep every message `<= 120 words`; interim "still waiting..." progress messages are forbidden.
5. **Stop at Queue End**: Finish the assigned queue and stop; never invent extra ablations, seeds, or "quick checks" outside the written plan.

---

## 2. Pre-GPU Adversarial Codex Code & Throughput Gate

Every round of code (new training loop, kernel wrapper, evaluation script, launcher flag, environment variable, or resource gate) MUST pass **one** adversarial Codex `xhigh` audit **before** touching a GPU:

```bash
bash handoff/codex_review.sh _scratch/<lane>/review_<n> _scratch/<lane>/review_<n>/codex_review.md
```

### Mandatory Bundle Contents (`_scratch/<lane>/review_<n>/`)
- `REVIEW.md`: Goal, verbatim requirement excerpt + plan revision number, explicit list of claimed changes, file manifest, settled design decisions, AND the mandatory 4-line **`## Speed, Numerics & Gate Declaration`**:
  1. **TF32 & Hot-Path Precision**: `allow_tf32` state, `float32_matmul_precision`, Linear/LoRA/LM-Head dtypes, and confirmation that any pure IEEE-754 `fp32` diagnostic probe is isolated inside a `@contextlib.contextmanager`.
  2. **Attention Kernels, KV Cache & Baseline Parity**: FlashAttention-2 / Fused SDPA eligibility (no 4D causal mask fallback), $O(B \cdot q \cdot (S+q))$ decode mask + pre-allocated KV buffer (zero `torch.cat` in token loops), loop-depth/length bucketing, and strict kernel parity with baseline arms.
  3. **Downloads, Data I/O & Concurrency**: High-speed mirror flags (`HF_HUB_DISABLE_XET=1`), `DataLoader` workers, local NVMe/shared scratch placement, and parallel preprocessing.
  4. **Resource Gates vs. Plan**: Exact comparison of memory/VRAM/commit/tolerance gates against the user's written plan confirming zero unapproved tightening and zero pre-launch `sleep()` padding.
- `changes.diff`: Unified diff against the previous reviewed round (new files diffed against `/dev/null`).
- Text copies of modified files and neighboring modules they interface with (never include weights, binary datasets, or credentials).

### What `handoff/codex_review.sh` Enforces Automatically
1. **Zero-Hash One-Review-Per-Round Ledger (`codex_review_guard.py`)**: Blocks suffix re-review loops (`r4b..r4z`), overwriting completed reviews, duplicate unchanged file signatures, cancelled lanes, and per-lane review storms (`>= 2` in 30m or `>= 5` in 6h).
2. **Atomic Adversarial Constitution (`AGENTS.md`)**: Symlink-safely injects `codex_AGENTS.md` (or `codex_AGENTS.en.md` via `CODEX_RULES_LANG=en`) enforcing Categories A-E and mandatory Section 7.
3. **Credential Leak Scanner**: Hard-fails (exit 3) if any token or private key pattern appears anywhere in the bundle.
4. **Static Speed-Sabotage Preflight (`.AGENTS_speed_preflight.md`)**: Scans all bundle code across 8 sabotage pattern families (`allow_tf32=False`, `"highest"`, hot-path `.float()`, 4D attention masks, `torch.cat` KV growth, `cuda.synchronize()`, hardcoded `warmup_lr(..., STEPS)`, tight fake gates + `sleep(60)`, and `num_workers=0`) and forces Codex to audit every flagged `file:line`.

### Verdict Handling & One-Review-Per-Round Rule
- **One Review Per Code Round**: Direct fixes addressing a review's findings are **NOT** new code. Fix every valid finding and launch — **never** run `r4a -> r4b -> r4c` re-review loops on fixes, which starve GPUs for hours. Only genuinely new features or unreviewed launcher/config changes open round `r(N+1)`.
- **`BLOCK` Verdict**: No GPU execution until every code/speed/data blocking item is fixed. If a subagent disagrees with a blocking item, it must hand back to the main session rather than overriding it unilaterally.
- **Unreviewed GPU Runs Are Void**: Any job launched on a GPU with unreviewed code, flags, or unresolved blocking items has void results and must be re-run cleanly.
- **Infrastructure-Only Blockers**: When Codex demands external proofs unavailable inside its read-only sandbox (e.g., immutable weight snapshots or live virtualenv diffs), satisfy via standard 3-step mitigation before launch: (a) cite data manifest & counts in run config, (b) record model repo + commit hash and `chmod a-w` local weight snapshots where supported, (c) diff `pip freeze` against lockfile and archive launcher scripts with the run. Log `infra blocker: mitigated (a/b/c)` on `handoff/<lane>.md`.

---

## 3. The Five Throughput Iron Laws & Speed-Attribution Veto Rule

Correctness-only code review creates asymmetric incentives (*Defensive Correctness Theater*): turning off TF32, passing 4D masks, and copying KV tensors passes every unit test cleanly while silently degrading GPU throughput by **3x-10x**. Enforce these five laws across planner, subagents, and Codex reviews:

1. **Production TF32 Default Law**: On Ampere/Hopper/Blackwell GPUs, production training, rollout, and evaluation MUST explicitly enable `allow_tf32 = True` (both `cuda.matmul` and `cudnn`) and `torch.set_float32_matmul_precision("high")`. Pure IEEE-754 `fp32` diagnostic probes must wrap ONLY the diagnostic call inside a `@contextlib.contextmanager` (`try...finally`).
2. **Fused Kernel & Symmetric Baseline Law**: Causal prefill/training without left-padding must hit FlashAttention-2 / Fused SDPA (`is_causal=True` / `attention_mask=None` or varlen `cu_seqlens`); cached decoding must construct single-step masks in $O(B \cdot q \cdot (S+q))$ and write KV in-place into pre-allocated buffers; variable loop depths/lengths must be bucketed per micro-batch; baseline and proposed arms must use strictly symmetric kernel acceleration.
3. **High-Throughput I/O & Concurrency Law**: Use verified high-speed mirrors (`HF_HUB_DISABLE_XET=1`, empty auth token on public mirrors, `--include` selective pulls), `DataLoader` `num_workers >= 2..4`, local high-IOPS scratch disks, and multi-process preprocessing.
4. **Zero Fake Guardrails or Pre-Launch `sleep()` Law**: Resource, memory, VRAM, OS commit, and noise-tolerance gates must match the user's written plan verbatim (computed in absolute MiB against live hardware capacity — never tightened unilaterally, never cross-denominator percentage sums, never `0.0` deterministic noise baselines, and never padded with `sleep(60)` pre-checks).
5. **Main-Session Speed-Attribution Veto Rule**: Whenever a subagent recommends skipping, shrinking, or cancelling a planned experiment citing *"too slow"*, *"exceeds GPU-hour budget"*, or *"tight memory"*, the main session **MUST VETO the cancellation** and first audit Section 7 `(a)-(d)`:
   - Is TF32 enabled on all production GEMMs?
   - Are FlashAttention-2 and pre-allocated KV caches active symmetrically?
   - Are idle host VMs/processes (`vmmemWSL`, orphaned workers) or co-tenant GPU contention skewing measurements?
   - Does achieved MFU / step time match hardware roofline expectations?
   If **any** self-inflicted slowdown or fake guardrail is present, fix the throughput bug first and run the planned experiment.

---

## 4. Mechanical Hook Enforcement & Atomic Lane Cancellation

Prompt instructions decay over 100+ subagent turns; mechanical hooks do not:
- Install `claude-hooks/hooks/*.py` into `.claude/hooks/` and merge `claude-hooks/settings.example.json` into `.claude/settings.json`.
- Customize `.claude/audit_policy.json` (`allowed_gpus`, `enforce_gpu_allowlist`, `hash_policy`, `effort_floor`, `blocked_chore_subagents`).
- When the user cancels or pivots away from an active background lane, run:
  ```bash
  python handoff/bin/lane_cancel.py cancel <lane> "superseded by user decision"
  ```
  Every subsequent `Bash`, `Edit`, `Write`, or `codex_review.sh` call from that in-flight subagent is immediately blocked at exit code 2, preventing zombie compute and wasted tokens.
