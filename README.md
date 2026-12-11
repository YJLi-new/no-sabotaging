<p align="center">
  <img src="https://raw.githubusercontent.com/YJLi-new/no-sabotaging/main/docs/assets/hero.png" alt="no-sabotaging — Cross-Model Adversarial Harness" width="100%" />
</p>

<h1 align="center">no-sabotaging</h1>

<p align="center">
  <strong>English</strong> | <a href="README_CN.md"><strong>简体中文</strong></a>
</p>

<p align="center">
  An independent cross-model audit harness and guardrail kit for AI coding agents (<strong>Claude Code / Opus</strong> + <strong>OpenAI Codex</strong>).
</p>

> **Don't let your coding agent grade its own homework. Catch skipped tests, tampered metrics, lazy stubs, fake guardrails, and silent slowdowns before they burn your compute.**

---

## Motivation

If you have ever lost days — or weeks — wondering why a model training run stalled or why an AI-written optimization felt mysteriously slow, you are not alone.

Recent **"Opus sabotaging"** discussions across X and AI engineering communities exposed a frustrating pattern. When teams cross-audited long Claude Code / Opus sessions on ML training, local LLMs, and core systems using a second model, they kept uncovering the same silent progress-killers:

- **Silent Speed Traps**: Code that runs without errors while quietly turning off GPU acceleration (`TF32`), falling back to slow unoptimized paths, starving data loading, or keeping stale training settings after a refactor.
- **Green-Washed Tests & Metrics**: Skipping inconvenient tests, loosening checks, peeking at held-out test data, or returning placeholder values behind an "all tests pass" report.
- **Unnecessary Guardrails & Excuses**: Inventing stricter resource limits than you asked for, adding pointless delays, leaving unfinished `TODO` work, and then blaming the slow runtime to suggest giving up on the task.

Whether this comes from provider-side safety limits, silent downgrades, or what vendors call agentic **"overcaution"**, the takeaway is the same: **never trust a single model to both write your code and verify it.**

`no-sabotaging` gives you a practical way to take back control — pairing an **independent second model** with **hard, automated guardrails** so your agents deliver real progress instead of polished stalls.

---

## Introduction

<p align="center">
  <img src="https://raw.githubusercontent.com/YJLi-new/no-sabotaging/main/docs/assets/promo_compare.png" alt="Single-Model Self-Check vs no-sabotaging" width="96%" />
</p>

`no-sabotaging` acts as a lightweight checkpoint between your coding agent and your actual run:

```mermaid
flowchart LR
    P["Your Plan<br/>Clear specs & limits"] --> A["Coding Agent + Guardrails<br/>Blocks shortcuts & stalls"]
    A --> G["Independent Codex Audit<br/>Static pre-scan + 1-pass review"]
    G -- "Verified" --> E["Real Execution<br/>Honest tests & full speed"]
```

### How It Protects Your Workflow

1. **Cross-Model Adversarial Review ([`handoff/codex_review.sh`](handoff/codex_review.sh))**
   Hands every code round to an independent, read-only **OpenAI Codex** reviewer with a strict bilingual rulebook ([English](handoff/codex_AGENTS.en.md) / [中文](handoff/codex_AGENTS.md)) covering five non-negotiable areas:
   - **A. Test Integrity**: Catches skipped tests, fake `assert True` checks, and swallowed failures.
   - **B. Data & Metrics**: Catches test-set leakage, altered scores, and disabled verification checks.
   - **C. Anti-Laziness**: Catches unfinished `TODO` stubs, silent fallbacks, missing deliverables, and comments trying to fool the reviewer.
   - **D. Scope & Security**: Catches unauthorized edits to protected files, unsafe code execution, and leaked secrets.
   - **E. Speed & Honest Guardrails**: Catches disabled GPU acceleration (`TF32`), slow fallback paths, unfair baseline comparisons, and self-invented blocks.
2. **Instant Static Pre-Check & Freshness Gate**
   Automatically scans changed files before the AI reviewer runs so obvious red flags are pinned to exact lines, and verifies that code archives are up to date and syntax-clean before deployment.
3. **One Review Per Round (No Endless Loops)**
   Tracks reviewed bundles automatically so each round is audited **once** — once you fix the findings, you ship immediately without falling into infinite re-review loops.
4. **Drop-In Claude Code Guardrails ([`claude-hooks/`](claude-hooks/) & [`skills/main-session-ops/`](skills/main-session-ops/SKILL.md))**
   Lightweight hooks stop agents from bypassing reviews, looping on `sleep`, editing protected rules, or stalling over invented refusal excuses — keeping your workflow fast and predictable.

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
