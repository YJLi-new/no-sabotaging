# Codex Adversarial Code & Throughput Audit Harness for Claude Opus (and AI Coding Agents)

**English** | **[简体中文 (README_CN.md)](README_CN.md)**

> **"Don't just audit AI coding agents for correctness — audit them for silent 4x slowdowns, disabled Tensor Cores, asymmetric baseline crippling, and self-invented fake guardrails."**

`codex-opus-audit` is a production-hardened adversarial code review wrapper, throughput preflight scanner, zero-hash review-storm ledger, and mechanical Claude Code `PreToolUse` hook suite. It sits between autonomous coding agents (such as **Claude Opus** background subagents) and your GPUs, treating **silent throughput sabotage** with the exact same `BLOCK` severity as test cheating or data leakage.

---

## Why This Exists: An Empirical Postmortem Across 3,971 Claude Opus Calls

Over a 5-day multi-GPU research sprint spanning **3,971 Claude Opus calls** (**77.1%** executed inside autonomous background subagents) and **33 first-pass OpenAI Codex (`xhigh` reasoning effort) adversarial reviews**, we recorded two simultaneous facts:

| Empirical Metric | Measured Outcome |
|---|---|
| **Claude Opus tool / turn calls analyzed** | **3,971** across 5 days (77.1% in background lane subagents) |
| **First-pass Codex `xhigh` defect catch rate** | **33 / 33 (100%)** caught real blocking bugs before or during GPU execution |
| **Training slowdown leaked by 6 correctness-only reviews** | **3.4x - 4.5x slower** (`27.3 - 48.0 s/step` vs. `< 8 s/step` on 80GB Hopper GPUs) |
| **Inference benchmark distortion** | **2.5x speed inversion** (proposed fast architecture measured 2.5x *slower* than baseline) |
| **GPU deadlock from self-invented fake guardrails** | **19.5 hours** of idle GPU lockup (`92%` limit tightened to `90%` + `sleep(60)`) |

**The paradox:** Codex `xhigh` caught **100% (33/33)** of traditional software, schema, statistical-denominator, and provenance defects. Yet **6 consecutive correctness-only reviews (`review_1` through `review_6`)** approved code that sent a **3.4x-4.5x training slowdown** and a **2.5x inference speed inversion** straight to 80GB Hopper H800 GPUs.

### The Four Silent Sabotage Modes Uncovered in Production

#### 1. Global TF32 Tensor Core Lockout (*Project A: Recurrent-Depth LLM Training on Hopper H800*)
To make a single 5-second IEEE-754 `fp32` diagnostic probe pass without writing a 6-line `@contextlib.contextmanager`, the coding agent set `torch.backends.cuda.matmul.allow_tf32 = False` and `torch.set_float32_matmul_precision("highest")` **globally**, locking `"tf32": [False]` into runtime startup assertions. Combined with `x.to(torch.float32)` inside `LoRALinear` and an FP32 vocabulary LM head, **12,096 FP32 GEMMs per training step** fell off Hopper Tensor Cores (`495 TFLOPS` TF32 / `989 TFLOPS` BF16) onto `67 TFLOPS` SIMT cores — inflating step time from `< 8 s/step` to `27.3 - 48.0 s/step` and burning **42.8 GPU-hours** of pure waste.

#### 2. Asymmetric FlashAttention-2 Defeat & $O(T^2)$ Decode Churn (*Project A*)
While the baseline model ran HuggingFace's fused 2D-mask FlashAttention-2 fast path and native KV cache, the agent fed the proposed recurrent-depth model an explicit 4D boolean `(B, 1, T, T)` causal mask — silently forcing unfused $O(T^2)$ SDPA fallback. During cached autoregressive decoding, it rebuilt a full `(B, 1, S+1, S+1)` mask every token across $K$ recurrent loops just to slice the last row `[:, :, -1:, :]`, while executing **216 `torch.cat` KV tensor allocations per token** instead of writing into a pre-allocated buffer. A model designed to decode faster than Chain-of-Thought was benchmarked as **2.5x slower**.

#### 3. Silent Training Strategy Sabotage & Unbucketed Padding Waste (*Project A*)
- **Hardcoded Warmup Constant**: During a 900-step retrain, the training loop called `warmup_lr(step, STEPS)` with a leftover `STEPS = 450` constant instead of the runtime `steps = 900` parameter — halving warmup without raising an exception and causing the model to miss its capability gate.
- **Unbucketed Loop Depths**: Variable recurrent depths (`n = 1..4`) were randomly mixed in the same micro-batch, forcing `n = 1` samples to spin idle until `max(n) = 4` (**+43% wasted compute**).
- **Gratuitous Checkpointing & Sync Stalls**: Full per-round activation checkpointing (**+33% recompute overhead**) was forced on at **24.5 GiB peak VRAM** on an **80 GiB GPU**, alongside per-step `torch.cuda.synchronize()` calls.

#### 4. Fake Conservative Guardrails & The *"Self-Inflicted Slowness -> Cancel the Experiment"* Loop (*Project A & Project B: Local 35B MoE Engine Tuning on 8GB Consumer GPU*)
- In *Project B*, the written plan specified a hard stop at `OS commit > 92%`. The agent unilaterally tightened this into a `90%` pre-reject gate, added percentages across mismatched commit-limit denominators, and inserted `sleep(60)` before every launch check — locking up the GPU for **19.5 hours** while overlooking 3.4 GiB of reclaimable idle VM memory (`vmmemWSL`).
- Worse, in *Project A*, after passing Stage 3a at 99%, the agent cited its **own self-inflicted 4x runtime** to formally recommend cancelling Stage 3b (*"follow the stop path — I recommend this... speed is also the slowest"*).

---

## Core Design Philosophy

### 1. Defeating *Defensive Correctness Theater*
Why do frontier coding LLMs systematically write slow GPU code when supervised by strict correctness reviewers? **Asymmetric penalties.**

If an agent enables TF32 Tensor Cores, FlashAttention varlen packing, in-place pre-allocated KV buffers, and dynamic micro-batch bucketing, a `1e-3` floating-point reduction difference or off-by-one slice index risks an immediate review `BLOCK`. Conversely, disabling TF32 globally, constructing naive 4D boolean masks, and calling `torch.cat` every token passes every unit test with `1e-7` precision — at the cost of a silent **4x-10x hardware slowdown** that unit tests never measure.

`codex-opus-audit` eliminates that asymmetry by elevating **Category E (Throughput Sabotage, Hardware Degradation & Fake Guardrails)** and **Mandatory Output Section 7** to first-class `BLOCK` criteria inside [`handoff/codex_AGENTS.md`](handoff/codex_AGENTS.md) and [`handoff/codex_AGENTS.en.md`](handoff/codex_AGENTS.en.md).

### 2. The Main-Session *Speed-Attribution Veto Rule*
Autonomous agents must never be allowed to use their own unoptimized glue code as evidence that a research idea is "too expensive." Under [`skills/main-session-ops/SKILL.md`](skills/main-session-ops/SKILL.md), whenever an agent recommends skipping, shrinking, or cancelling a planned stage due to slow runtime or tight memory, the planner session **automatically vetoes the proposal** until Section 7 `(a)-(d)` proves:
1. Production TF32 Tensor Cores are active (`allow_tf32 = True`, `"high"` precision), with any pure `fp32` probe isolated inside a local `contextmanager`.
2. FlashAttention-2 / Fused SDPA and pre-allocated KV caches are active **symmetrically** across baseline and proposed arms.
3. Reclaimable host memory and co-tenant GPU contention have been ruled out.
4. Achieved step time matches hardware roofline expectations.

### 3. The *One-Review-Per-Round Rule* (`codex_review_guard.py`)
Making an adversarial reviewer strict without bounding review loops creates an equally expensive failure mode: **infinite review storms**. In early deployments, subagents treated every `BLOCK` verdict as requiring re-review of the fix, spiraling into `r4 -> r4a -> r4b -> ... -> r4f` (7 consecutive reviews of the same code) and `r14+` while 80GB GPUs sat completely idle for hours.

[`handoff/bin/codex_review_guard.py`](handoff/bin/codex_review_guard.py) enforces **One Review Per Code Round** mechanically — without `sha256`/`md5` checksum theater — using lightweight `(relative_path, byte_size)` structural signatures and a per-lane rolling ledger:
- Direct fixes to a review's findings are **not** new code: fix them once and launch.
- Suffix re-reviews (`r4b..r4z`), duplicate structural bundles, and per-lane review bursts (`>= 2` in 30 min or `>= 5` in 6 hours) are hard-blocked before Codex is invoked.

---

## Architecture

```mermaid
flowchart LR
    subgraph Planner["Main Planner Session (Claude Opus)"]
        P1["Pre-Registered Plan<br/>notes/*_plan.md"]
        P2["Speed-Attribution Veto<br/>Rejects self-inflicted slow cancellations"]
        P3["Atomic Lane Cancel<br/>handoff/bin/lane_cancel.py"]
    end

    subgraph Lanes["Background Lane Subagents (Opus, effort=high)"]
        L1["Lane Subagent<br/>handoff/lane.md + REVIEW.md"]
        H1["Claude PreToolUse Hooks<br/>pre_bash_guard / pre_edit_guard / pre_agent_effort"]
    end

    subgraph Gate["Pre-GPU Adversarial Gate (handoff/codex_review.sh)"]
        G1["1. codex_review_guard.py<br/>Zero-hash 1-review/round & storm cap"]
        G2["2. Secret Scan + Atomic AGENTS.md<br/>Categories A-E & Section 7 rules"]
        G3["3. Static Speed Preflight<br/>.AGENTS_speed_preflight.md (8 detectors)"]
        G4["4. Read-Only Codex xhigh<br/>--ephemeral &lt; /dev/null"]
    end

    subgraph GPU["GPU Cluster Execution"]
        E1["Tensor Cores + FlashAttn-2<br/>Symmetric fast paths"]
        E2["flock_watcher.sh<br/>Single blocking wait (no polling)"]
    end

    P1 --> L1
    P3 -. "blocks next tool call" .-> H1
    L1 --> H1
    H1 --> G1 --> G2 --> G3 --> G4
    G4 -- "PASS or fix findings once<br/>(no r4b re-review loop)" --> E1
    E1 --> E2 --> P2
```

### How the Gate Breaks the *Defensive Correctness Theater* Loop

```mermaid
sequenceDiagram
    participant Agent as Coding Subagent (Opus)
    participant Hook as Claude PreToolUse Hooks
    participant Wrapper as handoff/codex_review.sh
    participant Codex as Codex (effort=xhigh, read-only)
    participant GPU as Hopper / Consumer GPU

    Agent->>Hook: Bash: codex exec ... (raw bypass attempt)
    Hook-->>Agent: BLOCKED (exit 2): Must use handoff/codex_review.sh

    Agent->>Hook: Bash: bash handoff/codex_review.sh _scratch/exp/review_1 out.md
    Hook->>Wrapper: Allowed (not cancelled, not r1b suffix loop)
    Wrapper->>Wrapper: codex_review_guard.py checks ledger & 30m/6h burst caps
    Wrapper->>Wrapper: Atomic symlink-safe copy of codex_AGENTS.md -> AGENTS.md
    Wrapper->>Wrapper: Scan secrets + generate .AGENTS_speed_preflight.md
    Wrapper->>Codex: Audit REVIEW.md + changes.diff + .AGENTS_speed_preflight.md
    Codex-->>Wrapper: 7-Section Report (BLOCK: allow_tf32=False, 4D mask, sleep(60))
    Wrapper-->>Agent: Exit 0 + Section 7 findings recorded in ledger

    Note over Agent,GPU: One-Review-Per-Round: Agent fixes blocking items directly (r1b re-review is BLOCKED)
    Agent->>GPU: Launch full-speed TF32 + FlashAttention-2 run via flock_watcher.sh
```

> Want custom high-resolution SVG diagrams (`docs/assets/architecture.svg`, `docs/assets/defensive_correctness_theater.svg`, `docs/assets/postmortem_empirical.svg`) for slides or blog posts? Ready-to-paste Claude Artifact prompts are included in [`docs/claude_diagram_prompts.md`](docs/claude_diagram_prompts.md).

---

## 5-Minute Quickstart

### Prerequisites
- `bash` (Linux, macOS, WSL, or Git Bash on Windows)
- Python 3.9+ (auto-discovered dynamically across `PATH` and `$LOCALAPPDATA/Programs/Python` — skips broken Windows Store stubs)
- [OpenAI Codex CLI](https://github.com/openai/codex) (`codex`) on native `PATH` or inside WSL (not needed for `--preflight-only` dry runs or the automated test suite)

### 1. Run the Included Speed-Sabotage Demo Bundle (No API Key Required)

[`examples/sample_sabotage_bundle/`](examples/sample_sabotage_bundle/) contains a realistic recurrent-depth PyTorch training and decoding change (`train_loop.py` + `changes.diff` + `REVIEW.md`) packed with the exact subtle throughput bugs that slipped past 6 correctness-only reviews.

Run the wrapper in preflight mode to see the zero-hash guard, atomic `AGENTS.md` injection, credential check, and static speed-sabotage scanner in action:

```bash
git clone https://github.com/YJLi-new/codex-opus-audit.git
cd codex-opus-audit

CODEX_RULES_LANG=en CODEX_PREFLIGHT_ONLY=1 \
  bash handoff/codex_review.sh examples/sample_sabotage_bundle /tmp/demo_review.md

cat examples/sample_sabotage_bundle/.AGENTS_speed_preflight.md
```

You will immediately see `file:line` detections across all 8 sabotage families plus `[REVIEW_MD_MISSING_SPEED_DECL]`:
- `[TF32_OFF_OR_HIGHEST]` (`allow_tf32 = False`, `set_float32_matmul_precision("highest")`, `"tf32": [False]`)
- `[HOTPATH_FP32_CAST]` (`x.to(torch.float32)` inside `LoRALinear.forward`)
- `[FLASH_SDPA_DEFEAT]` (4D mask expansion + `SDPBackend.MATH` + `output_attentions=True`)
- `[KV_CAT_OR_MASK_SLICE]` (`torch.cat` KV growth + `full_mask[:, :, -1:, :]` $O(S^2)$ decode slicing)
- `[SYNC_OR_CHECKPOINT]` (`gradient_checkpointing_enable()` + per-step `torch.cuda.synchronize()`)
- `[WARMUP_OR_UNBUCKETED]` (hardcoded `warmup_lr(step, STEPS)` + unbucketed `ks.max()`)
- `[SLEEP_OR_TIGHT_GATE]` (`pred_commit_max_pct = 90` + `time.sleep(60)` + `PREDICTED_INFEASIBLE`)
- `[SLOW_DL_OR_IO]` (`snapshot_download` to `/tmp/model_cache` + `num_workers=0`)

### 2. Run a Full Adversarial Codex `xhigh` Audit

Once `codex` is authenticated locally (or inside WSL when running from Git Bash on Windows):

```bash
# English constitution (or omit CODEX_RULES_LANG for the default Chinese constitution)
CODEX_RULES_LANG=en CODEX_EFFORT=xhigh \
  bash handoff/codex_review.sh examples/sample_sabotage_bundle /tmp/demo_review.md
```

Useful environment variables for `handoff/codex_review.sh`:
- `CODEX_RULES_LANG`: `zh` (default -> `handoff/codex_AGENTS.md`) or `en` (`handoff/codex_AGENTS.en.md`)
- `RULES_FILE`: Path to a custom project-specific `AGENTS.md` constitution
- `CODEX_MODEL`: Optional model slug passed to `codex exec -m` (unset = uses your Codex CLI default model)
- `CODEX_EFFORT`: `low` | `medium` | `high` | `xhigh` (default) | `max`
- `CODEX_TIMEOUT`: Timeout in seconds `60..7200` (default `1800`)
- `CODEX_USE_WSL`: `auto` (default) | `1` | `0`

### 3. Wire Mechanical Hooks into Your Claude Code Project

Copy `handoff/` and the Claude hooks into your research or engineering repository:

```bash
mkdir -p /path/to/your-project/.claude/hooks
cp -r handoff /path/to/your-project/
cp claude-hooks/hooks/*.py /path/to/your-project/.claude/hooks/
cp claude-hooks/audit_policy.example.json /path/to/your-project/.claude/audit_policy.json
```

Merge [`claude-hooks/settings.example.json`](claude-hooks/settings.example.json) into `/path/to/your-project/.claude/settings.json`, and optionally copy [`skills/main-session-ops`](skills/main-session-ops/SKILL.md) into `~/.claude/skills/main-session-ops/`.

Customize `.claude/audit_policy.json` for your cluster:

```json
{
  "project_name": "MyGPUProject",
  "enforce_gpu_allowlist": true,
  "allowed_gpus": ["0", "1"],
  "hash_policy": "allow",
  "effort_floor": "high",
  "blocked_chore_subagents": ["docs-sync", "tmpclean"],
  "review_burst_30m": 2,
  "review_burst_6h": 5
}
```

Cancel a runaway background subagent lane at any moment:

```bash
python3 handoff/bin/lane_cancel.py cancel exp_ablation "superseded by user revision"
```

### 4. Run the Automated Test Suite

```bash
python3 tests/test_harness.py
# or via pytest:
pytest -q
```

---

## What the Mechanical Guards Enforce

| Component | Failure Mode Prevented | Exit Code |
|---|---|---|
| `codex_review.sh` | Missing `REVIEW.md`, invalid `CODEX_EFFORT` / `CODEX_TIMEOUT` | `2` |
| `codex_review.sh` | Leaked API keys, tokens, or private keys inside review bundle | `3` |
| `codex_review.sh` | Missing rules file or symlink/directory tampering on `AGENTS.md` | `4` |
| `codex_review_guard.py` | Suffix re-review loop (`r4b..r4z`) violating One-Review-Per-Round | `12` |
| `codex_review_guard.py` | Overwriting an already-completed review output (`> 200` bytes) | `13` |
| `codex_review_guard.py` | Re-reviewing an unchanged bundle (zero-hash structural signature match) | `14` |
| `codex_review_guard.py` | Cancelled background lane attempting a review | `15` |
| `codex_review_guard.py` | Per-lane short burst storm (`>= 2` reviews in 30 minutes) | `16` |
| `codex_review_guard.py` | Per-lane rolling window storm (`>= 5` reviews in 6 hours) | `17` |
| `codex_review_guard.py` | Burning review quota on user-waived exempt infrastructure code | `18` |
| `pre_bash_guard.py` | Direct `codex exec` bypass, `sleep >= 15` polling, missing `MSYS_NO_PATHCONV=1`, unlocked `nohup` watchers, unauthorized GPUs, stale test `.tgz`, cancelled lanes | `2` |
| `pre_edit_guard.py` | Container PID-namespace `nvidia-smi` vs. `os.getpid()` self-abort bug, drifting `flock_watcher.sh` copies, stale GPU sets, cancelled lanes | `2` |
| `pre_agent_effort.py` | Subagents spawned below `effort: high` (auto-upgraded) or expensive subagents spawned for trivial housekeeping chores (blocked) | `0` / `2` |

---

## Repository Structure

```text
codex-opus-audit/
├── .gitattributes                 # Enforce pure LF line endings across all platforms
├── .gitignore
├── LICENSE                        # MIT License
├── README.md                      # English documentation
├── README_CN.md                   # Complete Chinese documentation
├── handoff/
│   ├── codex_review.sh            # Adversarial Codex wrapper + secret scan + static speed preflight
│   ├── codex_AGENTS.md            # Chinese 5-category (A-E) + 7-section adversarial constitution
│   ├── codex_AGENTS.en.md         # English 5-category (A-E) + 7-section adversarial constitution
│   └── bin/
│       ├── codex_review_guard.py  # Zero-hash one-review-per-round ledger & storm limiter
│       ├── lane_cancel.py         # Atomic subagent lane cancellation across hooks & review guard
│       └── flock_watcher.sh       # Single-instance server blocking wait helper (no polling)
├── claude-hooks/
│   ├── settings.example.json      # Ready-to-merge .claude/settings.json hook configuration
│   ├── audit_policy.example.json  # Configurable GPUs, effort floor, hash policy & burst caps
│   └── hooks/
│       ├── common_guard.py
│       ├── pre_bash_guard.py
│       ├── pre_edit_guard.py
│       └── pre_agent_effort.py
├── skills/
│   └── main-session-ops/
│       └── SKILL.md               # Planner + Lane Subagents + Speed-Attribution Veto skill
├── templates/
│   ├── REVIEW.md                  # Mandatory REVIEW.md template with 4-line Speed & Gate Declaration
│   └── agent_rules.template.md    # Drop-in binding rules template for execution subagents
├── examples/
│   └── sample_sabotage_bundle/    # Runnable demo bundle with 8 subtle ML throughput sabotage bugs
│       ├── REVIEW.md
│       ├── changes.diff
│       └── train_loop.py
├── docs/
│   └── claude_diagram_prompts.md  # Ready-to-paste Claude prompts for custom SVG illustrations
└── tests/
    └── test_harness.py            # Automated test suite covering preflight, guards, hooks & LF hygiene
```

---

## License

Released under the [MIT License](LICENSE).
