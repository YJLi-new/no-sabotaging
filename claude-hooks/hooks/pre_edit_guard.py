"""PreToolUse(Edit|Write) mechanical guard for Claude Code.

Blocks:
  - Edits/writes targeting cancelled background subagent lanes
  - Drifting lane-local copies of `flock_watcher.sh`
  - Container PID-namespace `nvidia-smi --query-compute-apps` vs `os.getpid()` self-abort bug
  - Stale hardcoded GPU allowlist sets conflicting with configured `allowed_gpus`
  - Unilateral rule suspensions or worst-case assumptions written into `handoff/agent_rules.md`
  - Optional checksum/hash-verification theater (when `hash_policy == "block_verification"`)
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

    # 0. Block edits/writes for any lane marked cancelled in .claude/state/cancelled_lanes.json
    cancel_data = (load_json_state("cancelled_lanes.json", {}) or {}).get("cancelled") or {}
    lane_dirs = [str(d).strip("/\\").lower() for d in (policy.get("lane_dirs") or ["_scratch", "src", "code", "scripts", "runs", "experiments", "lanes"]) if str(d).strip("/\\")]
    for lane, reason in cancel_data.items():
        lane_low = lane.lower()
        if any(f"/{d}/{lane_low}/" in fp_low for d in lane_dirs):
            block(f"Lane `{lane}` is CANCELLED ({reason}). Stop writing or editing files for this lane immediately.")

    # 0b. Block unauthorized edits to policy-configured protected_files
    protected = [str(p).replace("\\", "/").lstrip("/").lower() for p in (policy.get("protected_files") or []) if str(p).strip()]
    for pf in protected:
        if fp_low.endswith("/" + pf) or fp_low == pf:
            block(f"File `{fpath}` is protected by `.claude/audit_policy.json` (`protected_files`).")

    # 1. Block creating drifting lane-local copies of flock_watcher.sh
    if bn.lower() == "flock_watcher.sh" and not fp_low.endswith("/handoff/bin/flock_watcher.sh"):
        block(
            f"Writing lane-local `{fpath}` is blocked to prevent watcher drift. "
            "Maintain only the single canonical `handoff/bin/flock_watcher.sh`."
        )

    # 2. Optional hash-verification theater block
    is_hook_or_doc = "/.claude/" in fp_low or fp_low.endswith(".md")
    if str(policy.get("hash_policy") or "allow").lower() == "block_verification":
        exempt_paths = [str(x).lower() for x in (policy.get("hash_exempt_paths") or [])]
        is_exempt = any(ep and fp_low.endswith(ep) for ep in exempt_paths)
        if not is_exempt and not is_hook_or_doc and fp_low.endswith((".py", ".sh", ".sbatch")):
            if re.search(r"\b(sha256sum|md5sum|sha1sum)\b", new_text, re.I):
                block(
                    f"Policy `hash_policy: block_verification`: `{bn}` cannot add sha256sum/md5sum checks. Use `diff` or byte size (`stat`/`wc -c`)."
                )
            if re.search(r"hashlib\.(sha256|md5|sha1)\b", new_text, re.I) and "HASH_EXEMPT" not in new_text:
                block(
                    f"Policy `hash_policy: block_verification`: `{bn}` cannot add hashlib verification without `HASH_EXEMPT`. "
                    "Use `diff`, byte size, or `torch.equal` for tensors."
                )

    # 3. Block container PID-namespace nvidia-smi co-tenant self-detection bug
    if fp_low.endswith((".py", ".sh")):
        if "query-compute-apps" in new_text and re.search(r"os\.getpid\(\)|str\(pid\)\s*!=\s*str\(os\.getpid", new_text):
            block(
                "Container PID-namespace bug blocked: comparing `nvidia-smi --query-compute-apps` host PIDs against `os.getpid()` "
                "misidentifies your OWN process as a foreign co-tenant inside container PID namespaces and causes false self-aborts. "
                "Compare `card_used_mib - torch.cuda.memory_reserved() // (1024**2)` as telemetry instead."
            )

    # 4. Block writing stale GPU allowlist constants conflicting with active policy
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

    # 5. Block unilateral rule suspensions or invented worst-case assumptions in agent_rules.md
    if fp_low.endswith("/handoff/agent_rules.md"):
        if re.search(r"SUSPENDED,\s*NOT IN FORCE|worst-case assumption", new_text, re.I):
            block(
                "Unilaterally suspending user-approved rules or encoding worst-case assumptions in `agent_rules.md` is blocked. "
                "Record only explicit user rulings."
            )

    allow()


if __name__ == "__main__":
    main()
