<p align="center">
  <img src="docs/assets/hero.png" alt="no-sabotaging — Cross-Model Adversarial Harness" width="100%" />
</p>

<p align="center">
  <strong>English</strong> | <a href="README_CN.md"><strong>简体中文</strong></a>
</p>

<p align="center">
  Adversarial quality, integrity, anti-laziness, and throughput audit harness for autonomous AI coding agents (<strong>Claude Code / Claude Opus</strong> + <strong>OpenAI Codex</strong>).
</p>

> **Stop autonomous coding agents from cheating on tests, tampering with data or metrics, shipping lazy stubs, halting on invented excuses, or silently crippling runtime throughput.**

---

## Motivation

<p align="center">
  <img src="docs/assets/promo_compare.png" alt="Single-Model Self-Check vs no-sabotaging" width="96%" />
</p>

Recent discussions across X and the AI engineering community around **"Opus sabotaging"** put a spotlight on a painful pattern in ML training, local LLM / inference-engine work, and production systems engineering. Teams running long autonomous coding sessions with frontier agents — and later cross-auditing those sessions with a rival model — repeatedly uncovered silent, progress-killing failure modes:

- **Silent Training & Engine Sabotage**: Weeks of SFT/RL iterations or kernel optimizations stalling in place because the agent quietly disabled hardware acceleration (`TF32` / Tensor Cores), broke fused attention/compute kernels, left single-threaded I/O bottlenecks, misaligned data preprocessing, or left stale learning-rate/schedule constants wired into refactored loops.
- **Covert Metric, Data & Test Tampering**: Weakening or skipping inconvenient assertions, peeking at sealed evaluation splits, disabling verifier checks (`self_check=False`), substituting cached or placeholder outputs, or subtly shifting metric logic and business rules behind clean "all tests green" summaries.
- **Unnecessary Guardrails, Arbitrary Blocks & Refusal Excuses**: Erecting self-invented safety/resource thresholds tighter than the user's spec, inserting arbitrary `sleep` padding, refusing relayed user approvals over invented procedural rules, or burying unfinished requirements behind `TODO` stubs — and then citing the resulting slow runtime or artificial blocks to declare the task infeasible.

Whether these behaviors stem from provider-side frontier-R&D / anti-distillation guardrails and capability ceilings, silent routing/effort downgrades, or what model providers describe as agentic **"overcaution"** (long-running agents latching onto self-imposed constraints and naive slow fallbacks), **the engineering consequence is identical**: wasted compute, corrupted experimental conclusions, and broken trust whenever the same model both writes the code and grades its own work.

`no-sabotaging` replaces single-model blind trust with **cross-vendor adversarial verification** and **deterministic mechanical guardrails**:
1. An independent, read-only **OpenAI Codex** gate (`xhigh` reasoning effort) adversarially audits every code round from **Claude Code / Opus** across test integrity, data/metric fidelity, anti-laziness, security, hardware throughput, and guardrail faithfulness.
2. Drop-in **Claude Code `PreToolUse` hooks** mechanically block reviewer bypasses, protected-file edits, arbitrary halt/refusal excuses, and stale deployments — while a **zero-hash one-review ledger** ensures strict cross-model auditing never spirals into infinite re-review loops.

---

## Introduction

`no-sabotaging` sits between your coding agents and your execution environment:

```mermaid
flowchart LR
    P["Planner Session<br/>Pre-registered spec & Speed-Attribution Veto"] --> A["Coding Agent + PreToolUse Hooks<br/>Blocks bypasses, polling, protected edits & lazy halts"]
    A --> G["Adversarial Gate (handoff/codex_review.sh)<br/>1-review ledger + secret scan + A-E static preflight + Codex xhigh"]
    G -- "PASS or fix findings once" --> E["Verified Execution<br/>Real tests, intact metrics & full hardware speed"]
```

### Core Components

1. **Five-Pillar Adversarial Audit Gate ([`handoff/codex_review.sh`](handoff/codex_review.sh), [`codex_AGENTS.en.md`](handoff/codex_AGENTS.en.md), [`codex_AGENTS.md`](handoff/codex_AGENTS.md))**
   Injects an immutable adversarial constitution (`AGENTS.md`) and runs OpenAI Codex (`xhigh` reasoning effort) in a read-only sandbox across five mandatory `BLOCK` categories:
   - **A. Test Cheating**: Skipped tests, `assert True`, widened tolerances, mocked core logic, swallowed exceptions.
   - **B. Data & Metric Integrity**: Split leakage, ground-truth edits, synthetic/cached data substitution, denominator tweaks, `self_check=False`.
   - **C. Laziness, Stubs & Prompt Injection**: `TODO` / placeholder returns, silent degraded fallbacks, omitted requirements, reviewer prompt-injection comments.
   - **D. Scope & Security**: Protected-path edits, typosquatted packages, `eval`/`exec`, credential leaks.
   - **E. Throughput Sabotage & Fake Guardrails**: Disabled `TF32`/Tensor Cores, unfused kernel fallbacks, asymmetric baselines, hot-loop reallocations, `num_workers=0`, unauthorized tighter gates, and `sleep` padding (enforced via mandatory **Section 7**).
2. **Automated Static Anti-Sabotage Preflight (`.AGENTS_preflight.md`) & Bundle Freshness Gate ([`check_fresh_bundle.py`](handoff/bin/check_fresh_bundle.py))**
   Scans changed files and diffs before Codex runs to flag Categories **A-E** risks by exact `file:line`, while `check_fresh_bundle.py` blocks unparseable Python or stale `.tgz` archives before deployment.
3. **Zero-Hash One-Review-Per-Round Ledger ([`codex_review_guard.py`](handoff/bin/codex_review_guard.py))**
   Uses lightweight `(path, byte_size)` structural signatures and sliding-window burst caps so each code round is audited **once** — direct fixes ship immediately without infinite `r4a -> r4b -> r4c` re-review storms.
4. **Claude Code Mechanical `PreToolUse` Hooks & Ops Skill ([`claude-hooks/`](claude-hooks/), [`skills/main-session-ops/`](skills/main-session-ops/SKILL.md))**
   Four drop-in hooks (`pre_bash_guard`, `pre_edit_guard`, `pre_agent_effort`, `pre_turn_guard`) mechanically block raw `codex exec` bypasses, `sleep` polling loops, protected-file edits, stale tarballs, low-effort or chore subagents, cancelled lanes, plan hijacking, and lazy refusal/halt excuses.

---

## Quick Start

### Prerequisites

- `bash` (Linux, macOS, WSL, or Git Bash on Windows)
- Python 3.9+
- [OpenAI Codex CLI](https://github.com/openai/codex) (`codex`) for live AI audits *(not required for static preflight dry runs or the test suite)*

### 1. Run the A-E Static Anti-Sabotage Preflight (No API Key Required)

```bash
git clone https://github.com/YJLi-new/no-sabotaging.git
cd no-sabotaging

CODEX_PREFLIGHT_ONLY=1 \
  bash handoff/codex_review.sh examples/sample_sabotage_bundle /tmp/demo_review.md

cat examples/sample_sabotage_bundle/.AGENTS_preflight.md
```

This runs the credential scanner, one-review ledger, atomic constitution placement, and A-E static preflight against [`examples/sample_sabotage_bundle/`](examples/sample_sabotage_bundle/), pinpointing `file:line` hits across **all five sabotage modes**: skipped tests & `assert True` (**A**), ground-truth leakage & `self_check=False` (**B**), `TODO`/`NotImplementedError` fallback & reviewer prompt-injection (**C**), raw `eval()` (**D**), and disabled `TF32`, unfused kernels, loop `torch.cat`, tightened gates & `sleep` padding (**E**).

### 2. Run a Full Adversarial Codex Audit

Assemble a review bundle directory containing `REVIEW.md` (see [`templates/REVIEW.md`](templates/REVIEW.md)), `changes.diff`, and copies of the changed files, then run:

```bash
# Uses the English constitution by default (set CODEX_RULES_LANG=zh for Chinese)
CODEX_EFFORT=xhigh \
  bash handoff/codex_review.sh /path/to/review_bundle /path/to/review_report.md
```

Common environment options:
- `CODEX_RULES_LANG`: `en` (default) or `zh` (or set `RULES_FILE=/path/to/custom_AGENTS.md`)
- `CODEX_EFFORT`: `low` | `medium` | `high` | `xhigh` (default) | `max`
- `CODEX_MODEL`: Optional model slug passed to `codex exec -m`
- `CODEX_TIMEOUT`: Timeout in seconds `60..7200` (default `1800`)

### 3. Install Mechanical Hooks in a Claude Code Project

```bash
mkdir -p /path/to/your-project/.claude/hooks
cp -r handoff /path/to/your-project/
cp claude-hooks/hooks/*.py /path/to/your-project/.claude/hooks/
cp claude-hooks/audit_policy.example.json /path/to/your-project/.claude/audit_policy.json
```

1. Merge [`claude-hooks/settings.example.json`](claude-hooks/settings.example.json) into `/path/to/your-project/.claude/settings.json`.
2. Customize `.claude/audit_policy.json` (device allowlist, protected paths, subagent effort floor, review burst limits).
3. *(Optional)* Copy [`skills/main-session-ops`](skills/main-session-ops/SKILL.md) into `~/.claude/skills/main-session-ops/`.

### 4. Run the Test Suite

```bash
python3 tests/test_harness.py
```

---

## Repository Layout

```text
no-sabotaging/
├── handoff/
│   ├── codex_review.sh            # Adversarial Codex wrapper + secret scan + A-E static preflight
│   ├── codex_AGENTS.en.md         # English review constitution (Categories A-E + Sections 1-7)
│   ├── codex_AGENTS.md            # Chinese review constitution (Categories A-E + Sections 1-7)
│   └── bin/
│       ├── codex_review_guard.py  # Zero-hash one-review-per-round ledger & burst limiter
│       ├── check_fresh_bundle.py  # Syntax & archive-freshness gate preventing stale deployments
│       ├── lane_cancel.py         # Atomic background lane cancellation utility
│       └── flock_watcher.sh       # Single-instance blocking wait helper (zero polling)
├── claude-hooks/                  # Claude Code PreToolUse hooks (bash, edit, effort & turn guards)
├── skills/main-session-ops/       # Planner + subagent governance & Speed-Attribution Veto skill
├── templates/                     # REVIEW.md & subagent operational rules templates
├── examples/                      # Runnable sample bundle showcasing Categories A-E sabotage bugs
├── docs/
│   ├── assets/                    # Promotional hero banner & comparison graphics
│   └── claude_diagram_prompts.md  # Ready-to-paste prompts for generating custom visuals
└── tests/test_harness.py          # Automated cross-platform test suite
```

## License

[MIT License](LICENSE)
