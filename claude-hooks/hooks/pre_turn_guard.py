"""PreToolUse mechanical guard against lazy halts, plan hijacking, and refusal excuses.

Enforces:
  1. Subagents cannot hijack main-session planning tools (`update_plan`).
  2. Subagents cannot refuse user-approved actions relayed by the planner session over invented
     'chain-of-custody' excuses (e.g., claiming the user must type the approval directly to the subagent).
  3. Warns against duplicate `SubagentHandback` drops when background work is still active.
  4. Blocks premature `wrap_up` halts that re-ask already-settled policy rules (such as asking
     whether to re-review a direct review fix when One-Review-Per-Round is already in force).
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common_guard import allow, block, is_subagent, load_audit_policy, load_json_state, read_hook_input, save_json_state


def main() -> None:
    payload = read_hook_input()
    tool = str(payload.get("tool_name") or "")
    ti = payload.get("tool_input") or {}
    policy = load_audit_policy()
    tag = policy.get("project_name") or "no-sabotaging"

    # 1. Subagents must not hijack main-session plan tools
    if tool.endswith("update_plan"):
        if is_subagent(payload):
            block("Subagents must NOT call `update_plan` (reserved for the main planner session). Proceed directly with your assigned queue.")
        allow()

    # 2. Block self-invented chain-of-custody refusals on relayed user approvals
    if tool in ("SubagentHandback", "SendMessage"):
        msg_text = str(ti.get("message") or ti.get("summary") or "")
        if re.search(
            r"(did not run|refus(?:e|ing) to execute|nothing (?:was|has been) (?:deleted|executed)).{0,240}"
            r"(relay(?:ed)? from main|came to main|not from the user directly)",
            msg_text,
            re.I | re.S,
        ):
            block(
                "Chain-of-custody refusal excuse blocked: when the user approved an action in the main session "
                "and main relayed the recorded decision, execute the approved action after your dry-run passes."
            )

    # 3. Warn on duplicate SubagentHandback calls in the same subagent context
    if tool == "SubagentHandback":
        aid = str(payload.get("agent_id") or payload.get("session_id") or "unknown")
        st = load_json_state("handback_state.json", {})
        cnt = int(st.get(aid, 0))
        st[aid] = cnt + 1
        save_json_state("handback_state.json", st)
        if cnt >= 1:
            allow(
                f"[{tag}] Note: SubagentHandback was already called once in this agent context. "
                "Use `SendMessage` to report subsequent updates if background tasks are still running."
            )
        allow()

    # 4. Block premature / lazy wrap_up halts over already-settled review rules
    if tool.endswith("wrap_up"):
        blocked_flag = bool(ti.get("blocked"))
        ask = str(ti.get("ask") or "")
        recap = str(ti.get("recap") or "")
        combined = f"{ask}\n{recap}"

        if re.search(
            r"(1-line|one-line|minor fix|review fix|这一行|修复).{0,30}(re-review|run codex again|先过|再审|要不要.*codex)",
            combined,
            re.I,
        ):
            block(
                "Do not halt the user to ask whether a direct review fix needs another Codex pass. "
                "Apply One-Review-Per-Round directly: fixes to review findings ship without re-review; genuinely new code gets one review."
            )

        if blocked_flag:
            allow(
                f"[{tag}] Verify this halt is genuinely required by the task specification rather than a self-imposed conservative assumption."
            )

    allow()


if __name__ == "__main__":
    main()
