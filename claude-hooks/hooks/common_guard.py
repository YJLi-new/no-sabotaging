"""Shared helpers and policy loader for Claude Code PreToolUse mechanical hooks."""
import json
import os
import sys


def resolve_project_root() -> str:
    env_root = os.environ.get("CLAUDE_PROJECT_DIR") or os.environ.get("AUDIT_PROJECT_ROOT")
    if env_root:
        return os.path.abspath(env_root)
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


PROJECT_ROOT = resolve_project_root()
STATE_DIR = os.path.join(PROJECT_ROOT, ".claude", "state")
POLICY_PATH = os.environ.get("AUDIT_POLICY_FILE") or os.path.join(PROJECT_ROOT, ".claude", "audit_policy.json")


def load_audit_policy() -> dict:
    defaults = {
        "project_name": "no-sabotaging",
        "enforce_gpu_allowlist": False,
        "allowed_gpus": [],
        "lane_dirs": ["_scratch", "src", "code", "scripts", "runs", "experiments", "lanes"],
        "protected_files": [],
        "hash_policy": "allow",
        "hash_exempt_paths": [],
        "effort_floor": "high",
        "blocked_chore_subagents": [
            "docs-sync",
            "tmp-cleanup",
            "format-only",
        ],
        "block_powershell_cmd": False,
        "review_burst_30m": 2,
        "review_burst_6h": 5,
        "waiver_lanes": ["infra", "ops"],
    }
    if os.path.isfile(POLICY_PATH):
        try:
            with open(POLICY_PATH, "r", encoding="utf-8") as fh:
                user_cfg = json.load(fh)
            if isinstance(user_cfg, dict):
                defaults.update(user_cfg)
        except Exception:
            pass
    return defaults


def read_hook_input() -> dict:
    try:
        raw = sys.stdin.read()
        return json.loads(raw) if raw.strip() else {}
    except Exception:
        return {}


def is_subagent(payload: dict) -> bool:
    if payload.get("agent_id") or payload.get("agent_type"):
        return True
    tp = str(payload.get("transcript_path") or "")
    return "subagents" in tp.replace("\\", "/")


def block(reason: str) -> None:
    policy = load_audit_policy()
    tag = policy.get("project_name") or "AUDIT GUARD"
    sys.stderr.write(f"[{tag} BLOCKED] {reason}\n")
    sys.exit(2)


def allow(context: str = "") -> None:
    if context:
        out = {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "additionalContext": context,
            }
        }
        sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
    sys.exit(0)


def load_json_state(name: str, default):
    os.makedirs(STATE_DIR, exist_ok=True)
    p = os.path.join(STATE_DIR, name)
    if not os.path.exists(p):
        return default
    try:
        with open(p, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return default


def save_json_state(name: str, obj) -> None:
    os.makedirs(STATE_DIR, exist_ok=True)
    p = os.path.join(STATE_DIR, name)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, p)
