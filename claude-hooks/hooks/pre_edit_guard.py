"""PreToolUse(Edit|Write) guard for Claude Code protecting audit rules and integrity invariants.

Blocks:
  - Unauthorized edits to policy-configured `protected_files` (e.g. `handoff/codex_review.sh`,
    `handoff/codex_AGENTS*.md`, sealed evaluation datasets/manifests)
  - Container PID-namespace `nvidia-smi --query-compute-apps` vs `os.getpid()` false self-abort bug
  - Hardcoded GPU allowlist constants conflicting with active `allowed_gpus` (when enabled)
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common_guard import STATE_DIR, allow, block, load_audit_policy, load_json_state, read_hook_input


def main() -> None:
    payload = read_hook_input()
    ti = payload.get("tool_input") or {}
    fpath = str(ti.get("file_path") or "").replace("\\", "/")
    new_text = str(ti.get("content") if "content" in ti else ti.get("new_string") or "")

    if not fpath:
        allow()

    policy = load_audit_policy()
    bn = os.path.basename(fpath)
    fp_low = fpath.lower()
    is_hook_or_doc = "/.claude/" in fp_low or fp_low.endswith(".md")

    # 1. Block unauthorized edits to policy-configured protected_files
    protected = [str(p).replace("\\", "/").lstrip("/").lower() for p in (policy.get("protected_files") or []) if str(p).strip()]
    for pf in protected:
        if fp_low.endswith("/" + pf) or fp_low == pf:
            block(f"File `{fpath}` is protected by `.claude/audit_policy.json` (`protected_files`).")

    # 2. Block container PID-namespace nvidia-smi co-tenant self-detection bug
    if fp_low.endswith((".py", ".sh")):
        if "query-compute-apps" in new_text and re.search(r"os\.getpid\(\)|str\(pid\)\s*!=\s*str\(os\.getpid", new_text):
            block(
                "Container PID-namespace bug blocked: comparing `nvidia-smi --query-compute-apps` host PIDs against `os.getpid()` "
                "misidentifies your OWN process as a foreign co-tenant inside container PID namespaces and causes false self-aborts."
            )

    # 3. Optional GPU allowlist mismatch check in Python files
    state_gpu_file = os.path.join(STATE_DIR, "allowed_gpus.json")
    enforce_gpus = bool(policy.get("enforce_gpu_allowlist")) or os.path.isfile(state_gpu_file)
    if enforce_gpus and fp_low.endswith(".py") and not is_hook_or_doc:
        gpu_cfg = load_json_state("allowed_gpus.json", {}) or {}
        raw_allowed = gpu_cfg.get("allowed") if "allowed" in gpu_cfg else policy.get("allowed_gpus")
        allowed_set = {str(g) for g in (raw_allowed or [])}
        m_al = re.search(r"\bALLOWED(?:_CARDS|_GPUS)?\s*=\s*\{([^}]+)\}", new_text)
        if m_al and allowed_set:
            found = set(re.findall(r"['\"]?([0-9]+)['\"]?", m_al.group(1)))
            if found and not found.issubset(allowed_set):
                block(
                    f"GPU allowlist mismatch in `{bn}`: writes {sorted(found)} which conflicts with allowed GPUs {sorted(allowed_set)}."
                )

    allow()


if __name__ == "__main__":
    main()
