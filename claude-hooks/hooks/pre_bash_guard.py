"""PreToolUse(Bash) guard for Claude Code enforcing the Codex adversarial review gate.

Blocks:
  - Direct `codex exec` invocations bypassing `handoff/codex_review.sh`
  - Suffix re-review loops (`r4b..r4z`, `review_4b..`) violating One-Review-Per-Round
  - `wsl.exe` calls passing Linux absolute paths without `MSYS_NO_PATHCONV=1` (Git Bash path mangling)
  - Optional GPU launches outside configured `allowed_gpus` (when `enforce_gpu_allowlist` is enabled)
  - Stale archive uploads when local source files were modified after the archive timestamp
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common_guard import PROJECT_ROOT, STATE_DIR, allow, block, load_audit_policy, load_json_state, read_hook_input


def strip_heredocs(command: str) -> str:
    """Strip heredoc bodies (<<'EOF'...EOF) so script writes never false-positive."""
    lines = command.splitlines()
    out = []
    delim = None
    for ln in lines:
        if delim is not None:
            if ln.strip() == delim:
                delim = None
            continue
        out.append(ln)
        m = re.search(r"<<-?\s*['\"]?([A-Za-z_][A-Za-z0-9_]*)['\"]?", ln)
        if m:
            delim = m.group(1)
    return "\n".join(out)


def strip_quoted_sed_grep(command: str) -> str:
    """Blank out single-quoted literals in sed/grep/rg/echo/printf so search patterns never trip shell guards."""
    return re.sub(r"(\b(?:sed|grep|egrep|fgrep|rg|echo|printf)\b[^\n;|&]*?)'[^']*'", r"\1''", command)


def to_native_path(p: str) -> str:
    p = p.strip().strip("'\"")
    if os.name == "nt":
        if p.startswith("/mnt/") and len(p) > 6 and p[6] == "/":
            return f"{p[5].upper()}:{p[6:]}".replace("/", os.sep)
        if len(p) > 2 and p[0] == "/" and p[1].isalpha() and p[2] == "/":
            return f"{p[1].upper()}:{p[2:]}".replace("/", os.sep)
        if re.match(r"^[A-Za-z]:[/\\]", p):
            return p.replace("/", os.sep)
    elif p.startswith("/"):
        return p
    return os.path.join(PROJECT_ROOT, p.replace("/", os.sep))


def main() -> None:
    payload = read_hook_input()
    cmd = str((payload.get("tool_input") or {}).get("command") or "")
    if not cmd.strip():
        allow()

    policy = load_audit_policy()
    exec_cmd = strip_heredocs(cmd)
    exec_clean = strip_quoted_sed_grep(exec_cmd)

    # 1. Enforce codex_review.sh wrapper (block raw `codex exec`)
    if re.search(r"\bcodex\s+exec\b", exec_clean) and "codex_review.sh" not in exec_clean:
        block(
            "Direct `codex exec` bypasses the adversarial constitution, credential check, and one-review ledger. "
            "Always invoke `bash handoff/codex_review.sh <bundle_dir> <out_file>`."
        )

    # 2. Block suffix re-reviews (r4b..r4z / review_4b..review_4z) in codex_review.sh invocations
    if "codex_review.sh" in exec_clean and not re.match(r"^\s*(?:cd\s+\S+\s*[;&]+\s*)?(cat|head|tail|grep|ls|sed)\b", exec_clean):
        m = re.search(r"\b(review_?\d+[b-z]|r\d+[b-z])\b", exec_clean, re.I)
        if m and "ALLOW_EXTRA_REVIEW=1" not in exec_cmd:
            block(
                f"Suffix re-review `{m.group(1)}` blocked by One-Review-Per-Round rule. "
                "Direct fixes to review findings are NOT new code; do not re-review the same round."
            )

    # 3. Require MSYS_NO_PATHCONV=1 whenever wsl.exe passes Linux absolute paths from Git Bash
    if re.search(r"\bwsl\.exe\b", exec_clean) and re.search(r"(?:^|\s|['\"])/(?:mnt|tmp|home|opt|var|usr|etc|root|srv|workspace|data|shared)/", exec_cmd):
        if "MSYS_NO_PATHCONV=1" not in exec_cmd:
            block(
                "Calling `wsl.exe` with Linux absolute paths without `MSYS_NO_PATHCONV=1` mangles paths in Git Bash "
                "(e.g. `C:/Program Files/Git/mnt/...`). Prefix the command with `MSYS_NO_PATHCONV=1`."
            )

    # 4. Optional GPU allowlist check (enabled via audit_policy.json or .claude/state/allowed_gpus.json)
    state_gpu_file = os.path.join(STATE_DIR, "allowed_gpus.json")
    enforce_gpus = bool(policy.get("enforce_gpu_allowlist")) or os.path.isfile(state_gpu_file)
    if enforce_gpus and "ALLOW_ANY_GPU=1" not in cmd:
        gpu_cfg = load_json_state("allowed_gpus.json", {}) or {}
        raw_allowed = gpu_cfg.get("allowed") if "allowed" in gpu_cfg else policy.get("allowed_gpus")
        allowed_gpus = {str(g) for g in (raw_allowed or [])}
        if allowed_gpus:
            is_read_or_kill = bool(
                re.match(r"^\s*(?:cd\s+\S+\s*[;&]+\s*)?(nvidia-smi|kill|pkill|ps|grep|cat|ls|echo)\b", exec_clean)
            )
            if not is_read_or_kill:
                bad_gpus = []
                for pat in (
                    r"\b(?:CUDA_VISIBLE_DEVICES|FORCE_GPU|GPU)=([0-9]+(?:,[0-9]+)*)\b",
                    r"--gpu\s+([0-9]+)\b",
                    r"--cards\s+([0-9]+(?:,[0-9]+)*)\b",
                ):
                    for m in re.finditer(pat, exec_clean):
                        for g in m.group(1).split(","):
                            if g not in allowed_gpus:
                                bad_gpus.append(g)
                if bad_gpus:
                    block(
                        f"GPU(s) {sorted(set(bad_gpus))} outside allowed set {sorted(allowed_gpus)}. "
                        "Update `.claude/audit_policy.json` only after explicit user approval."
                    )

    # 5. Stale archive guard: prevent deploying stale archives when local source files are newer
    if not re.search(r"\btar\s+[-]?[a-zA-Z]*c", exec_cmd):
        m_tgz = re.search(r"([^\s'\"]*_scratch/([A-Za-z0-9_-]+)/(?:src|code|bundle)[_-][A-Za-z0-9_.-]+\.(?:tgz|tar\.gz))", exec_cmd)
        if m_tgz:
            arch_path = to_native_path(m_tgz.group(1))
            scope_name = m_tgz.group(2)
            source_roots = [
                os.path.join(PROJECT_ROOT, d, scope_name)
                for d in ("src", "code", "scripts", "experiments")
                if os.path.isdir(os.path.join(PROJECT_ROOT, d, scope_name))
            ]
            if os.path.isfile(arch_path) and source_roots:
                arch_mt = os.path.getmtime(arch_path)
                newer = []
                for code_dir in source_roots:
                    for dp, dns, fns in os.walk(code_dir):
                        dns[:] = [d for d in dns if d not in ("__pycache__", ".git")]
                        for fn in fns:
                            if fn.endswith((".py", ".sh", ".cu", ".cpp", ".rs", ".ts", ".js")):
                                fp = os.path.join(dp, fn)
                                if os.path.getmtime(fp) > arch_mt + 0.5:
                                    newer.append(os.path.relpath(fp, PROJECT_ROOT).replace("\\", "/"))
                if newer:
                    block(
                        f"Stale archive `{os.path.basename(arch_path)}` — source files were edited more recently: {sorted(newer)[:6]}. "
                        "Rebuild the archive before deploying or running remote tests."
                    )

    allow()


if __name__ == "__main__":
    main()
