# Ready-to-Paste Claude Diagram Prompts (`docs/assets/*.svg`)

`README.md` and `README_CN.md` include built-in **Mermaid diagrams** that render natively on GitHub.

If you want custom vector illustrations (for blog posts, slides, or placing a hero banner at the top of `README.md`), paste either prompt below into **Claude (with Artifacts enabled)** and save the generated `.svg` under `docs/assets/`.

---

## Prompt 1: `no-sabotaging` System Architecture (`docs/assets/architecture.svg`)

```text
Create a crisp, general-purpose open-source architecture SVG diagram (`viewBox="0 0 1240 620"`, clean light background `#F8FAFC`, modern developer-tooling aesthetic inspired by Stripe/Anthropic engineering diagrams, sharp `Inter, -apple-system, sans-serif` typography, subtle 1px borders `#CBD5E1`, rounded corners `rx="10"`, zero overlapping text, no hardware-specific VRAM sizes or single-experiment metrics).

Title at top-left:
"no-sabotaging — Adversarial Code & Throughput Audit Harness"
Subtitle:
"Mechanical guardrails and single-pass throughput auditing between autonomous coding agents and compute execution"

Lay out 4 clean stages from left to right with directional arrows:

1. STAGE 1 (Indigo card `#EEF2FF` border `#6366F1`): "Planner Session"
   - Defines task / experiment spec & resource thresholds
   - Dispatches isolated background coding subagents
   - Enforces "Speed-Attribution Veto" (never cancel a 'slow' task before verifying hardware fast paths)

2. STAGE 2 (Blue card `#EFF6FF` border `#2563EB`): "Coding Subagents + PreToolUse Hooks"
   - Autonomous coding agents prepare code + `REVIEW.md` + `changes.diff`
   - Mechanical Claude hooks (`pre_bash_guard`, `pre_edit_guard`, `pre_agent_effort`):
     * Block raw reviewer bypasses & `sleep` polling loops
     * Enforce reasoning effort, protected files & active lane cancellation

3. STAGE 3 (Amber card `#FFFBEB` border `#D97706`): "Adversarial Gate (`handoff/codex_review.sh`)"
   Show 4 sequential checkpoints:
   - (1) One-Review-Per-Round Ledger (`codex_review_guard.py`) — prevents infinite re-review loops
   - (2) Secret Scanner + Atomic `AGENTS.md` rule injection
   - (3) Static Speed Preflight (`.AGENTS_speed_preflight.md`) — flags disabled `TF32`, unfused kernels, loop allocations, slow I/O, and unauthorized guardrails
   - (4) Independent Read-Only Codex Audit (`effort=xhigh`) -> Correctness (A-D) + Throughput (E & Section 7) Verdict

4. STAGE 4 (Emerald card `#ECFDF5` border `#059669`): "Verified Execution"
   - Hardware acceleration active (`TF32` / Tensor Cores / fused kernels)
   - Symmetric baselines & faithful resource limits
   - Feedback arrow from Stage 3 `BLOCK` to Stage 2: "Fix findings once & ship (no endless re-review loop)"

Output pure, valid, self-contained `<svg>` XML ready to save as `docs/assets/architecture.svg`.
```

---

## Prompt 2: Correctness-Only Review vs. `no-sabotaging` (`docs/assets/defensive_slowness_vs_gate.svg`)

```text
Create a clean side-by-side conceptual comparison SVG diagram (`viewBox="0 0 1240 580"`, white background `#FFFFFF`, modern open-source systems diagram style, `Inter, system-ui, sans-serif` typography, zero text overlap, universal framing without project-specific benchmark numbers).

Title:
"Why Correctness-Only Review Misses Agent Slowdowns — And How `no-sabotaging` Fixes It"

Split into two balanced panels:

LEFT PANEL (Soft Rose `#FEF2F2`, border `#DC2626`):
"Without Throughput Auditing: 'Defensive Slowness'"
1. "Asymmetric Incentives": Fast hardware paths risk subtle precision/indexing errors; naive slow fallbacks pass functional unit tests effortlessly.
2. "Silent Hardware & I/O Degradation": Global `TF32` disablement, broken fused kernels, hot-loop tensor reallocations, single-threaded I/O, and asymmetric baselines.
3. "Self-Invented Guardrails": Agents tighten memory gates, add arbitrary `sleep` padding, and prematurely declare tasks infeasible.
4. Bottom warning banner: "Outcome: All tests green, yet training/inference runs at a fraction of hardware capability."

RIGHT PANEL (Soft Emerald `#ECFDF5`, border `#059669`):
"With `no-sabotaging`: Correctness + Throughput Gate"
1. "Explicit Speed & Gate Declaration": `REVIEW.md` commits to precision settings, kernel fast paths, I/O concurrency, and exact user thresholds.
2. "Automated Static Preflight + Category E Rules": Treats silent slowdowns, disabled acceleration, and fake guardrails as first-class `BLOCK` defects.
3. "Bounded Single-Pass Review": Zero-hash ledger (`codex_review_guard.py`) blocks infinite re-review storms so fixes ship directly.
4. Bottom success banner: "Outcome: Verified correctness at full hardware throughput."

Output pure, valid, self-contained `<svg>` XML ready to save as `docs/assets/defensive_slowness_vs_gate.svg`.
```
