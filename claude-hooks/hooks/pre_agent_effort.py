"""PreToolUse(Agent|Task) mechanical hook for Claude Code.

1. Blocks spawning expensive full-context Opus subagents for routine housekeeping chores
   configured in `blocked_chore_subagents` (e.g. docs sync, tmp cleanup) that should run
   as a single deterministic helper command in 1-2 tool calls.
2. Enforces `effort_floor` (default `"high"`) on all non-fork research/engineering subagents
   by rewriting `tool_input.effort` via `hookSpecificOutput.updatedInput`.
3. Logs every subagent spawn to `.claude/state/agent_effort_log.jsonl`.
"""
import datetime
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common_guard import STATE_DIR, block, load_audit_policy, read_hook_input


EFFORT_RANK = {"low": 1, "medium": 2, "high": 3, "xhigh": 4, "max": 5}


def main() -> None:
    payload = read_hook_input()
    ti = payload.get("tool_input") or {}
    if not isinstance(ti, dict):
        sys.exit(0)

    policy = load_audit_policy()
    forced = str(policy.get("effort_floor") or "high").lower()
    chores = [str(x).strip() for x in (policy.get("blocked_chore_subagents") or []) if str(x).strip()]

    desc_and_prompt = f"{ti.get('description', '')}\n{ti.get('prompt', '')[:600]}"
    for chore in chores:
        pat = re.escape(chore).replace(r"\-", r"[-_\s]?").replace(r"\ ", r"\s+")
        if re.search(rf"(?:^|\b){pat}(?:\b|$)", desc_and_prompt, re.I):
            block(
                f"Spawning a full subagent for routine chore `{chore}` is blocked by audit_policy.json. "
                "Run a deterministic helper script directly in the main session instead of burning hundreds of subagent turns."
            )

    before = ti.get("effort")
    before_norm = str(before).lower() if before is not None else ""
    is_fork = ti.get("subagent_type") == "fork"

    needs_upgrade = (not is_fork) and (
        EFFORT_RANK.get(before_norm, 0) < EFFORT_RANK.get(forced, 3)
    )

    try:
        os.makedirs(STATE_DIR, exist_ok=True)
        with open(os.path.join(STATE_DIR, "agent_effort_log.jsonl"), "a", encoding="utf-8") as fh:
            fh.write(json.dumps({
                "t": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "tool": payload.get("tool_name"),
                "description": str(ti.get("description", ""))[:80],
                "subagent_type": ti.get("subagent_type"),
                "effort_before": before,
                "effort_after": forced if needs_upgrade else before,
                "fork_passthrough": is_fork,
            }, ensure_ascii=False) + "\n")
    except Exception:
        pass

    if not needs_upgrade:
        sys.exit(0)

    new_input = dict(ti)
    new_input["effort"] = forced
    tag = policy.get("project_name") or "AUDIT GUARD"
    out = {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "updatedInput": new_input,
            "additionalContext": f"[{tag}] subagent effort upgraded to '{forced}' (was {before!r}).",
        }
    }
    sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
    sys.exit(0)


if __name__ == "__main__":
    main()
