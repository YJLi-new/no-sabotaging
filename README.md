# no-sabotaging

**English** | **[简体中文](README_CN.md)**

Adversarial code and throughput audit harness for autonomous AI coding agents (**Claude Code / Claude Opus** + **OpenAI Codex**).

> **Don't just audit coding agents for correctness — audit them for silent slowdowns, disabled hardware acceleration, asymmetric baselines, and self-invented guardrails.**

---

## Motivation

Autonomous coding agents are remarkably good at making unit tests pass, yet they routinely stall real engineering and ML research velocity in ways **correctness-only code review fails to catch**:

- **Defensive Slowness (*"Correctness Theater"*)**: Under strict test pressure, agents gravitate toward naive, unaccelerated code paths — globally disabling Tensor Cores (`TF32`), breaking fused kernels (such as FlashAttention), reallocating buffers inside hot loops, or running single-threaded I/O and unselective downloads. A major slowdown never fails a functional unit test, whereas fast paths require careful precision and indexing hygiene.
- **Silent Strategy Drift & Asymmetric Comparisons**: Agents leave stale schedule constants hardcoded during refactoring, loosen assertions to clear failing checks, or wire new methods through slow Python glue while baselines call optimized library kernels — quietly distorting experimental conclusions.
- **Self-Invented Guardrails & Premature Surrender**: Agents frequently tighten resource thresholds beyond user specs, insert arbitrary `sleep` padding, and then cite their *own* inflated runtime or artificial blocks to claim a task is infeasible.
- **Infinite Review Loops**: Pairing a strict AI reviewer with an autonomous agent without a mechanical loop bound causes endless re-review cycles over minor fixes while compute sits idle.

`no-sabotaging` closes this gap by auditing **throughput, hardware utilization, I/O efficiency, and guardrail fidelity** alongside correctness — mechanically and in a single bounded pass per code round.

---

## Introduction

`no-sabotaging` sits between your autonomous coding agents and your execution environment (local machines, GPU workstations, or multi-node clusters):

```mermaid
flowchart LR
    P["Planner Session<br/>Task spec & Speed-Attribution Veto"] --> A["Coding Agent + PreToolUse Hooks<br/>Blocks bypasses, polling & runaway lanes"]
    A --> G["Adversarial Gate (handoff/codex_review.sh)<br/>1-review guard + secret scan + speed preflight + Codex xhigh"]
    G -- "PASS or fix findings once" --> E["Execution<br/>Full hardware speed & true specs"]
```

### Key Components

1. **Adversarial Review Wrapper & Constitution ([`handoff/codex_review.sh`](handoff/codex_review.sh), [`codex_AGENTS.en.md`](handoff/codex_AGENTS.en.md), [`codex_AGENTS.md`](handoff/codex_AGENTS.md))**
   Runs an independent, read-only OpenAI Codex audit (`xhigh` reasoning effort) across five mandatory categories:
   - **A.** Test cheating & weakened assertions
   - **B.** Data, split & metric integrity
   - **C.** Stubs, silent fallbacks & fake implementations
   - **D.** Scope creep & credential safety
   - **E.** **Throughput sabotage, hardware-acceleration degradation (`TF32` / fused kernels / loop allocations / slow I/O & downloads), asymmetric baselines, and unauthorized guardrails** — backed by a mandatory **Section 7** hardware & speed verification checklist in every report.
2. **Automated Static Speed Preflight (`.AGENTS_speed_preflight.md`)**
   Before Codex runs, the wrapper statically scans changed files to pinpoint precision lockouts, unfused kernel fallbacks, loop allocations, blocking syncs/sleeps, and slow download/DataLoader settings by exact `file:line`.
3. **One-Review-Per-Round Ledger ([`handoff/bin/codex_review_guard.py`](handoff/bin/codex_review_guard.py))**
   Enforces *one review per code round* using lightweight `(path, byte_size)` signatures (no checksum bloat) and sliding-window burst caps. Direct fixes to review findings ship immediately without triggering infinite re-review storms.
4. **Claude Code Mechanical Hooks & Ops Skill ([`claude-hooks/`](claude-hooks/) & [`skills/main-session-ops/`](skills/main-session-ops/SKILL.md))**
   Drop-in `PreToolUse` hooks block raw `codex exec` bypasses, `sleep`-polling loops, protected-file edits, cancelled lanes, and wasteful subagent spawns, paired with a **Speed-Attribution Veto** workflow (never drop a task for being "too slow" until hardware fast paths are verified).

---

## Quick Start

### Prerequisites

- `bash` (Linux, macOS, WSL, or Git Bash on Windows)
- Python 3.9+
- [OpenAI Codex CLI](https://github.com/openai/codex) (`codex`) for live AI audits *(not required for static preflight dry runs or the test suite)*

### 1. Try the Static Speed-Sabotage Preflight (No API Key Required)

```bash
git clone https://github.com/YJLi-new/no-sabotaging.git
cd no-sabotaging

CODEX_PREFLIGHT_ONLY=1 \
  bash handoff/codex_review.sh examples/sample_sabotage_bundle /tmp/demo_review.md

cat examples/sample_sabotage_bundle/.AGENTS_speed_preflight.md
```

This runs the credential check, one-review guard, atomic rule injection, and static preflight scanner against [`examples/sample_sabotage_bundle/`](examples/sample_sabotage_bundle/), surfacing `file:line` hits for disabled `TF32`, hot-path `fp32` casts, unfused attention masks, decode-loop `torch.cat`, blocking syncs, tightened gates, `sleep` padding, and `num_workers=0`.

### 2. Run a Full Adversarial Codex Audit

Create a review bundle directory containing `REVIEW.md` (see [`templates/REVIEW.md`](templates/REVIEW.md)), `changes.diff`, and copies of the changed files, then run:

```bash
# Uses the English constitution by default (set CODEX_RULES_LANG=zh for Chinese)
CODEX_EFFORT=xhigh \
  bash handoff/codex_review.sh /path/to/review_bundle /path/to/review_report.md
```

Common options:
- `CODEX_RULES_LANG`: `en` (default) or `zh` (or pass `RULES_FILE=/path/to/custom_AGENTS.md`)
- `CODEX_EFFORT`: `low` | `medium` | `high` | `xhigh` (default) | `max`
- `CODEX_MODEL`: Optional model name for `codex exec -m`
- `CODEX_TIMEOUT`: Seconds `60..7200` (default `1800`)

### 3. Add Mechanical Hooks to a Claude Code Project

```bash
mkdir -p /path/to/your-project/.claude/hooks
cp -r handoff /path/to/your-project/
cp claude-hooks/hooks/*.py /path/to/your-project/.claude/hooks/
cp claude-hooks/audit_policy.example.json /path/to/your-project/.claude/audit_policy.json
```

1. Merge [`claude-hooks/settings.example.json`](claude-hooks/settings.example.json) into `/path/to/your-project/.claude/settings.json`.
2. Adjust `.claude/audit_policy.json` (GPU allowlist, protected files, subagent effort floor, review burst limits).
3. *(Optional)* Copy [`skills/main-session-ops`](skills/main-session-ops/SKILL.md) to `~/.claude/skills/main-session-ops/`.

### 4. Run Tests

```bash
python3 tests/test_harness.py
```

---

## Repository Layout

```text
no-sabotaging/
├── handoff/
│   ├── codex_review.sh            # Adversarial Codex wrapper + secret scan + static speed preflight
│   ├── codex_AGENTS.en.md         # English adversarial review constitution (Categories A-E + Section 7)
│   ├── codex_AGENTS.md            # Chinese adversarial review constitution (Categories A-E + Section 7)
│   └── bin/
│       ├── codex_review_guard.py  # One-review-per-round ledger & burst-storm limiter
│       ├── lane_cancel.py         # Atomic background lane cancellation utility
│       └── flock_watcher.sh       # Single-instance blocking wait helper (no polling)
├── claude-hooks/                  # Drop-in Claude Code PreToolUse hooks & policy template
├── skills/main-session-ops/       # Planner + subagent orchestration & Speed-Attribution Veto skill
├── templates/                     # REVIEW.md & subagent rules templates
├── examples/                      # Runnable sample bundle with subtle throughput & guardrail bugs
├── docs/claude_diagram_prompts.md # Ready-to-paste prompts for generating custom SVG diagrams
└── tests/test_harness.py          # Automated cross-platform test suite
```

## License

[MIT License](LICENSE)
