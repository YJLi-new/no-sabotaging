"""Atomic background-lane cancellation manager across Claude Code hooks and codex_review_guard.

Usage:
  python handoff/bin/lane_cancel.py [--root <project_root>] cancel <lane> "<reason>"
  python handoff/bin/lane_cancel.py [--root <project_root>] clear <lane>
  python handoff/bin/lane_cancel.py [--root <project_root>] list

When the main planner session cancels an experiment lane, marking it here immediately stops
any in-flight background subagent on its very next Bash, Edit, Write, or codex_review.sh call.
"""
import argparse
import json
import os
import sys
import time


def default_root() -> str:
    env_root = os.environ.get("CLAUDE_PROJECT_DIR") or os.environ.get("AUDIT_PROJECT_ROOT")
    if env_root:
        return os.path.abspath(env_root)
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def state_path(root: str) -> str:
    return os.path.join(root, ".claude", "state", "cancelled_lanes.json")


def load(path: str) -> dict:
    if not os.path.exists(path):
        return {"cancelled": {}}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            d = json.load(fh)
        if not isinstance(d, dict) or not isinstance(d.get("cancelled"), dict):
            return {"cancelled": {}}
        return d
    except Exception:
        return {"cancelled": {}}


def save(path: str, d: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(d, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def main() -> None:
    ap = argparse.ArgumentParser(description="Cancel or clear background subagent lanes atomically.")
    ap.add_argument("--root", default=default_root(), help="Project root directory")
    ap.add_argument("action", choices=["cancel", "clear", "list"], help="Operation to perform")
    ap.add_argument("lane", nargs="?", help="Lane identifier (e.g. exp_a)")
    ap.add_argument("reason", nargs="*", help="Cancellation reason")
    args = ap.parse_args()

    sp = state_path(os.path.abspath(args.root))
    d = load(sp)

    if args.action == "list":
        print(json.dumps(d, ensure_ascii=False, indent=2))
        return

    if not args.lane:
        sys.stderr.write("ERROR: lane name required for cancel/clear\n")
        sys.exit(2)

    lane = args.lane.strip().lower()
    if args.action == "cancel":
        reason = " ".join(args.reason).strip() or "cancelled by user"
        d["cancelled"][lane] = f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}: {reason}"
        save(sp, d)
        print(f"LANE_CANCELLED {lane}: {d['cancelled'][lane]}")
    elif args.action == "clear":
        d["cancelled"].pop(lane, None)
        save(sp, d)
        print(f"LANE_CLEARED {lane}")


if __name__ == "__main__":
    main()
