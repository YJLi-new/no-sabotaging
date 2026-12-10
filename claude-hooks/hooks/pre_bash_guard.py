"""PreToolUse(Bash) mechanical guard for Claude Code.

Blocks:
  - In-flight commands from cancelled background subagent lanes
  - Direct `codex exec` invocations bypassing `handoff/codex_review.sh`
  - Suffix re-review loops (`r4b..r4z`, `review_4b..`) violating One-Review-Per-Round
  - Live `sleep >= 15` + poll (`cat`/`tail`/`ssh`/`squeue`) chains (heredoc- and quote-safe)
  - `wsl.exe` calls passing `/mnt/`, `/shared/`, or `/tmp/` without `MSYS_NO_PATHCONV=1`
  - Detached background server watchers (`nohup`/`setsid` + `wait_*.sh`) missing `flock`
  - Drifting lane-local copies of `flock_watcher.sh`
  - GPU launches outside configured `allowed_gpus` (when `enforce_gpu_allowlist` is enabled or `allowed_gpus.json` exists)
  - Stale test tarballs (`_scratch/<lane>/src_r*.tgz`) older than `code/<lane>/*.py`
  - Optional checksum/hash-verification theater (when `hash_policy == "block_verification"`)
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common_guard import PROJECT_ROOT, STATE_DIR, allow, block, load_audit_policy, load_json_state, read_hook_input


def strip_heredocs(command: str) -> str:
    """Strip heredoc bodies (<<'EOF'...EOF) so script writes and markdown appends never false-positive."""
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
    """Blank out single-quoted regex literals in sed/grep/rg/echo/printf so search patterns never trip shell guards."""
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

    # 0. Immediate stop for cancelled lanes
    cancel_data = (load_json_state("cancelled_lanes.json", {}) or {}).get("cancelled") or {}
    if cancel_data and "lane_cancel.py" not in exec_cmd:
        is_cleanup = bool(re.search(r"\b(kill|pkill)\b", exec_cmd))
        if not is_cleanup:
            lane_dirs = [re.escape(str(d).strip("/\\")) for d in (policy.get("lane_dirs") or ["_scratch", "src", "code", "scripts", "runs", "experiments", "lanes"]) if str(d).strip("/\\")]
            dir_alt = "|".join(lane_dirs) or "_scratch|src|code|runs"
            for lane, reason in cancel_data.items():
                if re.search(rf"(?:^|[/\\\s])(?:{dir_alt})[/\\]{re.escape(lane)}(?:[/\\\s]|$)", cmd, re.I):
                    block(
                        f"Lane `{lane}` is CANCELLED ({reason}). Stop work immediately; only process cleanup (`kill`/`pkill`) is allowed."
                    )

    # 1. Optional hash-verification theater block
    if str(policy.get("hash_policy") or "allow").lower() == "block_verification":
        exempt_paths = [str(x) for x in (policy.get("hash_exempt_paths") or [])]
        is_exempt_path = any(ep and ep in exec_cmd for ep in exempt_paths) and "check" not in exec_cmd.lower()
        if not is_exempt_path and "HASH_EXEMPT" not in cmd:
            if re.search(r"\b(sha256sum|md5sum|sha1sum|shasum|cksum)\b", exec_clean, re.I):
                block(
                    "Hash-verification commands (sha256sum/md5sum/shasum) are blocked by audit_policy.json (`hash_policy: block_verification`). "
                    "Verify file identity via `diff`, byte size (`wc -c`), or file listing."
                )
            if re.search(r"hashlib\.(sha256|md5|sha1)\b", exec_cmd, re.I):
                block(
                    "Inline `hashlib` checksum verification is blocked by audit_policy.json (`hash_policy: block_verification`). "
                    "Use `diff` or byte size (`os.path.getsize`), or mark approved bucketing with `HASH_EXEMPT`."
                )

    # 2. Block live sleep >= 15 polling chains (only on executable shell statements, never inside heredocs)
    if re.search(r"(^|[;&|\n])\s*sleep\s+(1[5-9]|[2-9]\d|\d{3,})\b", exec_clean) and re.search(
        r"(^|[;&|\n])\s*(?:timeout\s+\d+\s+)?(?:cat|tail|head|ssh|squeue|ls)\b", exec_clean
    ):
        block(
            "Sleep-and-poll loop (`sleep N; cat/tail/ssh`) is blocked. Use a single server-side blocking wait wrapped with `handoff/bin/flock_watcher.sh` instead."
        )

    # 3. Enforce codex_review.sh wrapper (block raw `codex exec`)
    if re.search(r"\bcodex\s+exec\b", exec_clean) and "codex_review.sh" not in exec_clean:
        block(
            "Direct `codex exec` bypasses the one-review-per-round ledger and speed-sabotage preflight. "
            "Always invoke `bash handoff/codex_review.sh <bundle_dir> <out_file>`."
        )

    # 4. Block suffix re-reviews (r4b..r4z / review_4b..review_4z) in codex_review.sh invocations
    if "codex_review.sh" in exec_clean and not re.match(r"^\s*(?:cd\s+\S+\s*[;&]+\s*)?(cat|head|tail|grep|ls|sed)\b", exec_clean):
        m = re.search(r"\b(review_?\d+[b-z]|r\d+[b-z])\b", exec_clean, re.I)
        if m and "ALLOW_EXTRA_REVIEW=1" not in exec_cmd:
            block(
                f"Suffix re-review `{m.group(1)}` blocked by One-Review-Per-Round rule. "
                "Direct fixes to review findings are NOT new code; do not re-review the same round."
            )

    # 5. Optional PowerShell / cmd.exe block
    if policy.get("block_powershell_cmd") and re.search(r"\b(cmd\.exe|powershell\.exe|pwsh\.exe)\b", exec_clean, re.I):
        block("Policy `block_powershell_cmd` is enabled: run commands in Bash / WSL instead of cmd.exe or PowerShell.")

    # 6. Require MSYS_NO_PATHCONV=1 whenever wsl.exe passes Linux absolute paths from Git Bash
    if re.search(r"\bwsl\.exe\b", exec_clean) and re.search(r"(?:^|\s|['\"])/(?:mnt|tmp|home|opt|var|usr|etc|root|srv|workspace|data|shared)/", exec_cmd):
        if "MSYS_NO_PATHCONV=1" not in exec_cmd:
            block(
                "Calling `wsl.exe` with Linux absolute paths without `MSYS_NO_PATHCONV=1` mangles paths in Git Bash "
                "(e.g. `C:/Program Files/Git/mnt/...`). Prefix the command with `MSYS_NO_PATHCONV=1`."
            )

    # 7. Block launching detached server watchers without flock guard
    if re.search(r"wait_[^\s'\"]+\.sh", cmd) and re.search(r"\b(nohup|setsid)\b", cmd):
        if "flock" not in cmd and "flock_watcher.sh" not in cmd:
            block(
                "Launching a detached watcher without `flock` is blocked (prevents duplicate runaway watcher leaks). "
                "Wrap the wait command with `handoff/bin/flock_watcher.sh <lock_file> <cmd...>`."
            )

    # 8. Block creating drifting lane-local copies of flock_watcher.sh
    if re.search(r"(?:>|cp\s+[^\n]*?)\s*\S*scripts/\S*/flock_watcher\.sh", cmd):
        block(
            "Do NOT create lane-local copies of `flock_watcher.sh`. Reference the single canonical `handoff/bin/flock_watcher.sh`."
        )

    # 9. Enforce active ALLOWED_GPUS when configured in audit_policy.json or .claude/state/allowed_gpus.json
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
                        "Update `.claude/audit_policy.json` or `.claude/state/allowed_gpus.json` only after explicit user approval."
                    )

    # 10. Stale archive guard: prevent deploying stale _scratch/<lane>/*.tgz when local source files are newer
    if not re.search(r"\btar\s+[-]?[a-zA-Z]*c", exec_cmd):
        m_tgz = re.search(r"([^\s'\"]*_scratch/([A-Za-z0-9_-]+)/(?:src|code|bundle)[_-][A-Za-z0-9_.-]+\.(?:tgz|tar\.gz))", exec_cmd)
        if m_tgz:
            arch_path = to_native_path(m_tgz.group(1))
            lane_name = m_tgz.group(2)
            source_roots = [
                os.path.join(PROJECT_ROOT, d, lane_name)
                for d in ("src", "code", "scripts", "experiments", "lanes")
                if os.path.isdir(os.path.join(PROJECT_ROOT, d, lane_name))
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
                        f"Stale archive `{os.path.basename(arch_path)}` for lane `{lane_name}` — source files were edited more recently: {sorted(newer)[:6]}. "
                        "Rebuild the archive before deploying or running remote tests."
                    )

    allow()


if __name__ == "__main__":
    main()
