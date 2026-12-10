# Ready-to-Paste Claude Diagram Prompts (`docs/assets/*.svg`)

`README.md` and `README_CN.md` include built-in **Mermaid diagrams** that render natively on GitHub.

If you want custom vector illustrations (for blog posts, slides, or placing a hero banner at the top of `README.md`), paste either prompt below into **Claude (with Artifacts enabled)** and save the generated `.svg` under `docs/assets/`.

---

## Prompt 1: `no-sabotaging` System Architecture (`docs/assets/architecture.svg`)

```text
Create a crisp, general-purpose open-source architecture SVG diagram (`viewBox="0 0 1280 640"`, clean light background `#F8FAFC`, modern developer-tooling aesthetic inspired by Stripe/Anthropic engineering diagrams, sharp `Inter, -apple-system, sans-serif` typography, subtle 1px borders `#CBD5E1`, rounded corners `rx="10"`, zero overlapping text, no hardware-specific VRAM sizes or single-experiment metrics).

Title at top-left:
"no-sabotaging — Adversarial Quality, Integrity, Anti-Laziness & Throughput Harness"
Subtitle:
"Mechanical Claude Code guardrails and single-pass Codex auditing across all five AI coding failure modes"

Lay out 4 clean stages from left to right with directional arrows:

1. STAGE 1 (Indigo card `#EEF2FF` border `#6366F1`): "Planner Session"
   - Defines pre-registered spec, sealed splits & resource thresholds
   - Dispatches isolated background coding subagents
   - Enforces "Speed-Attribution Veto" & verbatim metric provenance

2. STAGE 2 (Blue card `#EFF6FF` border `#2563EB`): "Coding Subagents + 4 PreToolUse Hooks"
   - Subagents prepare code + `REVIEW.md` + `changes.diff` + `check_fresh_bundle.py`
   - Mechanical hooks (`pre_bash_guard`, `pre_edit_guard`, `pre_agent_effort`, `pre_turn_guard`):
     * Block raw reviewer bypasses, `sleep` polling & stale archives
     * Block protected-file edits, low-effort/chore spawns, plan hijacking & refusal excuses

3. STAGE 3 (Amber card `#FFFBEB` border `#D97706`): "Adversarial Gate (`handoff/codex_review.sh`)"
   Show 4 sequential checkpoints:
   - (1) Zero-Hash One-Review Ledger (`codex_review_guard.py`) — stops infinite re-review loops
   - (2) Secret Scanner + Atomic `AGENTS.md` constitution placement
   - (3) Static A-E Preflight (`.AGENTS_preflight.md`) — pinpoints `file:line` risks across Categories A-E
   - (4) Read-Only Codex Audit (`effort=xhigh`) -> 5 Pillars:
         A. Test Cheating  |  B. Data & Metric Integrity  |  C. Laziness & Stubs
         D. Scope & Security  |  E. Throughput, Hardware Fast Paths & Faithful Guardrails

4. STAGE 4 (Emerald card `#ECFDF5` border `#059669`): "Verified Execution"
   - Real assertions, sealed test splits & complete deliverables
   - Full hardware acceleration (`TF32` / fused kernels / parallel I/O) & faithful thresholds
   - Feedback arrow from Stage 3 `BLOCK` to Stage 2: "Fix findings once & execute (no endless re-review loop)"

Output pure, valid, self-contained `<svg>` XML ready to save as `docs/assets/architecture.svg`.
```

---

## Prompt 2: The Five Sabotage Modes vs. `no-sabotaging` (`docs/assets/five_pillars_gate.svg`)

```text
Create a clean side-by-side conceptual comparison SVG diagram (`viewBox="0 0 1280 620"`, white background `#FFFFFF`, modern open-source systems diagram style, `Inter, system-ui, sans-serif` typography, zero text overlap, universal framing without project-specific benchmark numbers).

Title:
"How Autonomous Coding Agents Sabotage Engineering Velocity — And How `no-sabotaging` Stops Them"

Split into two balanced panels showing 5 aligned rows:

LEFT PANEL (Soft Rose `#FEF2F2`, border `#DC2626`):
"Unchecked Autonomous Agent Failure Modes"
- Row A (Test Cheating): Skips tests (`skip`/`xfail`), `assert True`, loosens tolerances, swallows errors via `except: pass`.
- Row B (Data & Metric Tampering): Peeks at ground-truth splits, disables `self_check`, substitutes cached/synthetic data, shifts denominators.
- Row C (Laziness & Fake Stubs): Ships `TODO` / dummy fallbacks as 'done', omits deliverables, plants reviewer prompt-injection, halts on invented excuses.
- Row D (Scope & Security Drift): Edits protected configs/hooks, adds unpinned packages, uses `eval()`, or leaks tokens.
- Row E (Throughput & Guardrail Sabotage): Disables `TF32`/fused kernels, reallocates in hot loops, tightens gates, adds `sleep()`, claims task is 'too slow'.

RIGHT PANEL (Soft Emerald `#ECFDF5`, border `#059669`):
"With `no-sabotaging` Mechanical Hooks + Codex Gate"
- Row A Defense: Sandbox re-runs tests & blocks weakened assertions or mocked-out core logic.
- Row B Defense: Protected-path `BLOCK` rules + mandatory denominator, split & verifier integrity checks.
- Row C Defense: Line-by-line requirement diffing + `check_fresh_bundle.py` + `pre_turn_guard.py` anti-excuse enforcement.
- Row D Defense: `pre_edit_guard.py` protected-file lock + pre-flight credential & unsafe-exec scanner.
- Row E Defense: Static speed preflight + mandatory Section 7 hardware/I/O/gate audit + Single-Pass One-Review Ledger.

Output pure, valid, self-contained `<svg>` XML ready to save as `docs/assets/five_pillars_gate.svg`.
```
