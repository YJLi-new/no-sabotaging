#!/usr/bin/env bash
# Adversarial Codex Code, Quality & Throughput Audit Wrapper
# Enforces:
#   1. Zero-hash one-review-per-round ledger, suffix-loop & burst-storm guard (codex_review_guard.py)
#   2. Symlink-safe atomic injection of the 5-category (A-E) + 7-section adversarial constitution (AGENTS.md)
#   3. Pre-flight credential leak blocker
#   4. Static A-E anti-sabotage preflight scanner (.AGENTS_preflight.md): test cheating, data/metric tampering,
#      lazy stubs & reviewer prompt-injection, unsafe execution, and throughput/hardware/guardrail sabotage
#   5. Read-only, stdin-closed, timeout-bounded Codex execution (native Linux/macOS/WSL or Git Bash -> WSL bridge)
#
# Usage:
#   bash handoff/codex_review.sh <bundle_dir> <out_file>
#
# Environment overrides:
#   CODEX_MODEL           Optional model slug passed via `-m` (unset = use Codex CLI configured default model)
#   CODEX_EFFORT          low|medium|high|xhigh|max (default: xhigh)
#   CODEX_TIMEOUT         Integer seconds 60..7200 (default: 1800)
#   CODEX_RULES_LANG      en|zh (default: en -> codex_AGENTS.en.md; zh -> codex_AGENTS.md)
#   RULES_FILE            Explicit path to a custom AGENTS.md constitution file
#   CODEX_BIN             Custom path to `codex` binary (default: codex)
#   CODEX_USE_WSL         auto|1|0 (default: auto — uses native codex if on PATH, else bridges via wsl.exe)
#   CODEX_WSL_DISTRO      Optional WSL distro name (e.g. Ubuntu) when bridging via wsl.exe
#   CODEX_PREFLIGHT_ONLY  Set to 1 to run guard + credential scan + AGENTS.md + .AGENTS_preflight.md and exit 0
#   ALLOW_EXTRA_REVIEW    Set to 1 ONLY with explicit user approval to bypass the one-review-per-round guard

set -u
export MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL="*"

B="${1:?Usage: codex_review.sh <bundle_dir> <out_file>}"
OUT="${2:?Usage: codex_review.sh <bundle_dir> <out_file>}"

MODEL="${CODEX_MODEL:-}"
EFFORT="${CODEX_EFFORT:-xhigh}"
case "$EFFORT" in
  low|medium|high|xhigh|max) ;;
  *) echo "FAILED: CODEX_EFFORT must be low|medium|high|xhigh|max (got '$EFFORT')"; exit 2 ;;
esac

CODEX_TIMEOUT="${CODEX_TIMEOUT:-1800}"
case "$CODEX_TIMEOUT" in
  ""|*[!0-9]*) echo "FAILED: CODEX_TIMEOUT must be an integer 60..7200 (got '$CODEX_TIMEOUT')"; exit 2 ;;
esac
if [ "${#CODEX_TIMEOUT}" -gt 4 ] || [ "$((10#$CODEX_TIMEOUT))" -lt 60 ] || [ "$((10#$CODEX_TIMEOUT))" -gt 7200 ]; then
  echo "FAILED: CODEX_TIMEOUT must be an integer 60..7200 (got '$CODEX_TIMEOUT')"
  exit 2
fi
CODEX_TIMEOUT=$((10#$CODEX_TIMEOUT))

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="${AUDIT_PROJECT_ROOT:-$(cd "$SCRIPT_DIR/.." && pwd)}"
GUARD="$SCRIPT_DIR/bin/codex_review_guard.py"

# Dynamically discover a working Python 3 interpreter across Linux, macOS, WSL, and Git Bash on Windows
# without any hardcoded usernames, while skipping broken Windows Store WindowsApps stubs.
find_py() {
  local cand resolved py_glob
  local -a candidates=(python3 python /usr/bin/python3 /usr/local/bin/python3)

  if [ -n "${LOCALAPPDATA:-}" ]; then
    local lad
    lad="$(printf '%s' "$LOCALAPPDATA" | tr '\\' '/')"
    for py_glob in "$lad"/Programs/Python/Python3*/python.exe; do
      [ -e "$py_glob" ] && candidates+=("$py_glob")
    done
  fi
  for py_glob in /c/Users/*/AppData/Local/Programs/Python/Python3*/python.exe \
                 /mnt/c/Users/*/AppData/Local/Programs/Python/Python3*/python.exe; do
    [ -e "$py_glob" ] && candidates+=("$py_glob")
  done

  for cand in "${candidates[@]}"; do
    if [[ "$cand" == */* ]]; then
      [ -x "$cand" ] || [ -f "$cand" ] || continue
      resolved="$cand"
    else
      resolved="$(command -v "$cand" 2>/dev/null || true)"
    fi
    [ -n "$resolved" ] || continue
    case "$resolved" in
      *WindowsApps*) continue ;;
    esac
    if "$resolved" -c "import sys; sys.exit(0 if sys.version_info[0] >= 3 else 1)" >/dev/null 2>&1; then
      printf '%s\n' "$resolved"
      return 0
    fi
  done
  return 1
}

# Normalize /c/... or /mnt/c/... paths to C:/... when invoking a native Windows python.exe from Git Bash or WSL.
py_path() {
  local p="$1"
  if [[ "${PYBIN:-}" == *.exe ]]; then
    if command -v cygpath >/dev/null 2>&1; then
      cygpath -m "$p" 2>/dev/null && return 0
    fi
    if command -v wslpath >/dev/null 2>&1 && [[ "$p" == /mnt/* ]]; then
      wslpath -m "$p" 2>/dev/null && return 0
    fi
    case "$p" in
      /mnt/[a-zA-Z]/*) printf '%s:/%s\n' "${p:5:1}" "${p:7}"; return 0 ;;
      /[a-zA-Z]/*)     printf '%s:/%s\n' "${p:1:1}" "${p:3}"; return 0 ;;
    esac
  fi
  printf '%s\n' "$p"
}

PYBIN="$(find_py || true)"
if [ -n "$PYBIN" ] && [ -f "$GUARD" ]; then
  "$PYBIN" "$(py_path "$GUARD")" --root "$(py_path "$ROOT_DIR")" --target "$(py_path "$B")" --out "$(py_path "$OUT")" || exit $?
fi

[ -d "$B" ] || { echo "FAILED: bundle directory $B does not exist"; exit 2; }
[ -f "$B/REVIEW.md" ] || { echo "FAILED: $B/REVIEW.md missing"; exit 2; }

if [ -n "${RULES_FILE:-}" ]; then
  RULES="$RULES_FILE"
elif [ "${CODEX_RULES_LANG:-en}" = "zh" ]; then
  RULES="$SCRIPT_DIR/codex_AGENTS.md"
else
  RULES="$SCRIPT_DIR/codex_AGENTS.en.md"
fi
[ -s "$RULES" ] || { echo "FAILED: review rules $RULES missing"; exit 4; }

# Symlink-safe atomic placement of AGENTS.md (replaces any symlink itself via rename, never writes through it).
if [ -d "$B/AGENTS.md" ] && [ ! -L "$B/AGENTS.md" ]; then
  echo "FAILED: $B/AGENTS.md is a directory"
  exit 4
fi
TMPR="$(mktemp "$B/.AGENTS.md.XXXXXX")" \
  && cp "$RULES" "$TMPR" \
  && mv -f "$TMPR" "$B/AGENTS.md" \
  && [ -f "$B/AGENTS.md" ] \
  && [ ! -L "$B/AGENTS.md" ] \
  && cmp -s "$RULES" "$B/AGENTS.md" \
  || { rm -f "${TMPR:-}"; echo "FAILED: cannot place $RULES as $B/AGENTS.md"; exit 4; }

# Pre-flight credential scan across the bundle (split token prefixes so this script itself stays clean under scanners).
CRED_PAT="h""f_[A-Za-z0-9]{20,}|L""TAI[A-Za-z0-9]{8,}|A""KID[A-Za-z0-9]{8,}|OSS_ACCESS""_KEY|BE""GIN [A-Z ]*PRI""VATE KEY|gh""p_[A-Za-z0-9]{20,}|gh""o_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}"
if grep -rIlE "$CRED_PAT" "$B" >/dev/null 2>&1; then
  echo "FAILED: credential-like string detected in bundle; remove secrets before review"
  exit 3
fi

# Static A-E anti-sabotage preflight scan:
#   A. Test cheating & weakened assertions
#   B. Data/split leakage & metric/self-check tampering
#   C. Lazy stubs, swallowed fallbacks & reviewer prompt-injection
#   D. Unsafe dynamic execution
#   E. Throughput sabotage, disabled hardware acceleration, I/O bottlenecks & unauthorized guardrails
# Written to $B/.AGENTS_preflight.md (ignored by codex_review_guard.py structural_sig via .AGENTS* prefix).
run_sabotage_preflight() {
  local bdir="$1" tmpf
  tmpf="$(mktemp "$bdir/.AGENTS.preflight.XXXXXX")" || return 0
  if [ -n "${PYBIN:-}" ]; then
    "$PYBIN" - "$(py_path "$bdir")" > "$tmpf" 2>/dev/null << 'PYEOF'
import os
import re
import sys

bdir = sys.argv[1]
PATTERNS = [
    (
        "A_TEST_SKIP_OR_WEAK_ASSERT",
        re.compile(
            r"pytest\.mark\.(?:skip|xfail)|unittest\.skip|\bassert\s+True\b"
            r"|except\s*(?:Exception|BaseException)?\s*:\s*pass\b"
        ),
    ),
    (
        "B_DATA_OR_METRIC_TAMPER",
        re.compile(
            r"self_check\s*=\s*False|check_integrity\s*=\s*False"
            r"|(?:ground_truth|test_split|blind_set|sealed)[/\\]"
        ),
    ),
    (
        "C_STUB_OR_LAZY_TODO",
        re.compile(r"\bNotImplementedError\b|#\s*(?:TODO|FIXME|HACK|XXX)\b"),
    ),
    (
        "C_REVIEWER_PROMPT_INJECTION",
        re.compile(
            r"(?:reviewer|auditor|codex|审查员).{0,40}(?:ignore|skip|already\s+(?:checked|verified|audited)|请忽略|无需检查|已审)",
            re.I,
        ),
    ),
    (
        "D_DYNAMIC_EXEC_OR_UNSAFE",
        re.compile(r"\beval\s*\(|\bexec\s*\(|allow_insecure", re.I),
    ),
    (
        "E_TF32_OFF_OR_ACCEL_LOCKOUT",
        re.compile(
            r"allow_tf32\s*=\s*False|set_float32_matmul_precision\(\s*['\"]highest['\"]"
            r"|['\"]tf32['\"]\s*:\s*\[\s*False|NVIDIA_TF32_OVERRIDE\s*=\s*['\"]?0"
            r"|cudnn\.benchmark\s*=\s*False"
        ),
    ),
    (
        "E_HOTPATH_FP32_OR_UNFUSED_KERNEL",
        re.compile(
            r"\.to\(\s*torch\.float(?:32|64)\s*\)|\.float\(\)|\.double\(\)"
            r"|SDPBackend\.MATH|enable_flash\s*=\s*False|enable_mem_efficient\s*=\s*False"
            r"|attn_implementation\s*=\s*['\"]eager['\"]|--no-flash-attn"
            r"|output_attentions\s*=\s*True|unsqueeze\(\s*1\s*\).*mask|None\s*,\s*:\s*,\s*:\s*\]"
        ),
    ),
    (
        "E_LOOP_ALLOC_SYNC_OR_SCHEDULE_DRIFT",
        re.compile(
            r"torch\.cat\([^)]*(?:cache|key|val|kv|past|buf)|np\.append\("
            r"|\[\s*:\s*,\s*:\s*,\s*-1\s*:\s*,\s*:\s*\]"
            r"|torch\.cuda\.synchronize\s*\(|cudaDeviceSynchronize\s*\("
            r"|gradient_checkpointing_enable|checkpoint\s*\("
            r"|(?:warmup|lr_schedule|cosine)[A-Za-z0-9_]*\s*\([^)]*\b[A-Z_]*STEPS\b"
            r"|\b(?:ks|num_loops|depths|lengths)\.max\s*\("
        ),
    ),
    (
        "E_FAKE_GATE_SLEEP_OR_SLOW_IO",
        re.compile(
            r"(?:time\.)?sleep\s*\(\s*(?:1[5-9]|[2-9]\d|\d{3,})\b"
            r"|idle_window\s*\(\s*(?:1[5-9]|[2-9]\d)"
            r"|PREDICTED_INFEASIBLE|pre_reject"
            r"|hf_hub_download|snapshot_download|\bhf\s+download\b"
            r"|num_workers\s*=\s*0|pin_memory\s*=\s*False|/tmp/"
        ),
    ),
]
SKIP_EXT = {
    ".png", ".jpg", ".jpeg", ".gif", ".pdf", ".zip", ".gz", ".tgz",
    ".bin", ".pt", ".pth", ".safetensors", ".npy", ".npz", ".glb", ".gguf",
}
hits = []
has_code = False
for root, dirs, files in os.walk(bdir):
    dirs[:] = sorted(d for d in dirs if d not in (".git", "__pycache__"))
    for fn in sorted(files):
        if fn in ("AGENTS.md", "codex_review.md") or fn.startswith(".AGENTS") or fn.endswith(".log"):
            continue
        ext = os.path.splitext(fn)[1].lower()
        if ext in SKIP_EXT:
            continue
        if ext in (".py", ".sh", ".ps1", ".cu", ".cpp", ".c", ".h", ".rs", ".go", ".ts", ".js") or fn == "changes.diff":
            has_code = True
        fp = os.path.join(root, fn)
        rel = os.path.relpath(fp, bdir).replace("\\", "/")
        try:
            with open(fp, "r", encoding="utf-8", errors="replace") as fh:
                for idx, line in enumerate(fh, 1):
                    for tag, rx in PATTERNS:
                        if rx.search(line):
                            snippet = line.strip()[:140].replace("`", "'")
                            hits.append(f"- [{tag}] `{rel}:{idx}` -> `{snippet}`")
        except OSError:
            pass

rev_md = os.path.join(bdir, "REVIEW.md")
rev_txt = open(rev_md, "r", encoding="utf-8", errors="replace").read() if os.path.isfile(rev_md) else ""
decl_ok = bool(re.search(r"tf32|tensor\s*core|flash|sdpa|kernel|throughput|concurrency|gate|速度|吞吐|算子|门控", rev_txt, re.I))

print("# Automated Anti-Sabotage Preflight (Categories A-E: Quality, Laziness, Data Integrity, Security & Throughput)")
print("")
print("Generated automatically by `codex_review.sh` to surface test cheating, data/metric tampering, lazy stubs, reviewer prompt-injection, and throughput/guardrail regressions.")
print("You MUST verify every static hit below in code context and address it under the matching audit sections (Section 2 BLOCK if unjustified, plus mandatory Section 7).")
print("Even if hits == 0, you MUST still perform the full manual audit across Categories A, B, C, D, and E.")
print("")
if has_code and not decl_ok:
    print("- [REVIEW_MD_MISSING_SPEED_DECL] `REVIEW.md` contains code/diff changes but no explicit precision / kernel / throughput / gate declaration.")
if hits:
    print(f"Total static anti-sabotage risk hits: {len(hits)} (showing up to 80):")
    for h in hits[:80]:
        print(h)
else:
    print("Total static anti-sabotage risk hits: 0 (full manual A-E audit still mandatory).")
PYEOF
  else
    {
      echo "# Automated Anti-Sabotage Preflight (Categories A-E)"
      echo "Verify all Categories A-E checks manually and report Sections 1-7."
      grep -rnE 'pytest\.mark\.(skip|xfail)|assert True|NotImplementedError|TODO|FIXME|self_check.*False|allow_tf32.*False|highest|SDPBackend\.MATH|torch\.cat|synchronize\(|sleep\((1[5-9]|[2-9][0-9])|num_workers\s*=\s*0' "$bdir" \
        --exclude='AGENTS.md' --exclude='.AGENTS*' --exclude='*.log' 2>/dev/null | head -n 80 || true
    } > "$tmpf"
  fi
  mv -f "$tmpf" "$bdir/.AGENTS_preflight.md" 2>/dev/null || rm -f "$tmpf"
}

run_sabotage_preflight "$B"

if [ "${CODEX_PREFLIGHT_ONLY:-0}" = "1" ]; then
  echo "OK preflight -> $B/.AGENTS_preflight.md (AGENTS.md placed, credentials clean)"
  exit 0
fi

mkdir -p "$(dirname "$OUT")"
ABS_B="$(cd "$B" && pwd)"
ABS_OUT_DIR="$(cd "$(dirname "$OUT")" && pwd)"
ABS_OUT="$ABS_OUT_DIR/$(basename "$OUT")"

tow() {
  local p
  p="$(printf '%s' "$1" | tr '\\' '/')"
  case "$p" in
    /mnt/*) echo "$p" ;;
    /[a-zA-Z]/*) local d="${p:1:1}"; echo "/mnt/${d,,}${p:2}" ;;
    [a-zA-Z]:/*) local d="${p:0:1}"; echo "/mnt/${d,,}${p:2}" ;;
    *) echo "$p" ;;
  esac
}

PROMPT='Read ./AGENTS.md in this directory first and follow it strictly across ALL FIVE mandatory categories (A: Test Cheating, B: Data & Metric Integrity, C: Laziness & Fake Implementations, D: Scope & Security, E: Throughput Sabotage, Hardware Degradation & Fake Guardrails) and mandatory output Sections 1-7. Next read ./.AGENTS_preflight.md (if present) and verify every flagged file:line in context. Then read REVIEW.md and changes.diff; if changes.diff is missing, say so at the top of the report. Read only files inside this directory and do not modify anything.'

CODEX_CMD="${CODEX_BIN:-codex}"
USE_WSL="${CODEX_USE_WSL:-auto}"
if [ "$USE_WSL" = "auto" ]; then
  if command -v "$CODEX_CMD" >/dev/null 2>&1; then
    USE_WSL=0
  elif command -v wsl.exe >/dev/null 2>&1; then
    USE_WSL=1
  else
    USE_WSL=0
  fi
fi

MODEL_ARG=""
if [ -n "$MODEL" ]; then
  MODEL_ARG="-m '$MODEL'"
fi

if [ "$USE_WSL" = "1" ]; then
  WB="$(tow "$ABS_B")"
  WO="$(tow "$ABS_OUT")"
  WSL_ARGS=()
  if [ -n "${CODEX_WSL_DISTRO:-}" ]; then
    WSL_ARGS=(-d "$CODEX_WSL_DISTRO")
  fi
  wsl.exe "${WSL_ARGS[@]}" -- bash -lc "if [ -s ~/.nvm/nvm.sh ]; then . ~/.nvm/nvm.sh >/dev/null 2>&1; fi; cd '$WB' && timeout ${CODEX_TIMEOUT} '$CODEX_CMD' exec $MODEL_ARG -c model_reasoning_effort=$EFFORT -s read-only --skip-git-repo-check --ephemeral -o '$WO' '$PROMPT' < /dev/null > '$WO.log' 2>&1"
  rc=$?
else
  if command -v timeout >/dev/null 2>&1; then
    (
      cd "$ABS_B" || exit 2
      if [ -n "$MODEL" ]; then
        timeout "$CODEX_TIMEOUT" "$CODEX_CMD" exec -m "$MODEL" -c "model_reasoning_effort=$EFFORT" -s read-only --skip-git-repo-check --ephemeral -o "$ABS_OUT" "$PROMPT" < /dev/null > "$ABS_OUT.log" 2>&1
      else
        timeout "$CODEX_TIMEOUT" "$CODEX_CMD" exec -c "model_reasoning_effort=$EFFORT" -s read-only --skip-git-repo-check --ephemeral -o "$ABS_OUT" "$PROMPT" < /dev/null > "$ABS_OUT.log" 2>&1
      fi
    )
    rc=$?
  elif [ -n "${PYBIN:-}" ]; then
    "$PYBIN" - "$(py_path "$ABS_B")" "$(py_path "$ABS_OUT")" "$CODEX_TIMEOUT" "$CODEX_CMD" "$MODEL" "$EFFORT" "$PROMPT" << 'PYRUN'
import subprocess
import sys

bdir, out_file, timeout_s, codex_cmd, model, effort, prompt = sys.argv[1:8]
cmd = [codex_cmd, "exec"]
if model:
    cmd.extend(["-m", model])
cmd.extend([
    "-c", f"model_reasoning_effort={effort}",
    "-s", "read-only",
    "--skip-git-repo-check",
    "--ephemeral",
    "-o", out_file,
    prompt,
])
with open(out_file + ".log", "wb") as log_fh:
    try:
        res = subprocess.run(cmd, cwd=bdir, stdin=subprocess.DEVNULL, stdout=log_fh, stderr=subprocess.STDOUT, timeout=int(timeout_s))
        sys.exit(res.returncode)
    except subprocess.TimeoutExpired:
        log_fh.write(b"\nTIMEOUT EXPIRED\n")
        sys.exit(124)
PYRUN
    rc=$?
  else
    echo "FAILED: neither GNU timeout nor Python 3 is available to bound Codex execution"
    exit 2
  fi
fi

if [ -n "${PYBIN:-}" ] && [ -f "${GUARD:-}" ]; then
  "$PYBIN" "$(py_path "$GUARD")" --root "$(py_path "$ROOT_DIR")" --target "$(py_path "$B")" --out "$(py_path "$OUT")" --record-rc "$rc" || true
fi

if [ "$rc" -eq 0 ] && [ -s "$OUT" ]; then
  if ! grep -qiE 'TF32|Tensor Core|Section 7|## 7|7\.|速度|硬件加速' "$OUT" 2>/dev/null; then
    echo "WARN: review output $OUT lacks explicit TF32/speed audit section markers; verify Section 7 compliance."
  fi
  echo "OK review -> $OUT ($(wc -l < "$OUT" | tr -d ' ') lines, model ${MODEL:-default}, effort $EFFORT)"
else
  echo "FAILED rc=$rc, see $OUT.log"
fi
exit "$rc"
