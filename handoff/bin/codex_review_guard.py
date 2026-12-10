"""Enforces the One-Review-Per-Round rule and prevents infinite review storms without file hashing.

Why this exists:
  Strict adversarial review constitutions without a re-review ledger cause coding agents
  to loop endlessly (`r4 -> r4a -> r4b -> ... -> r4g`), burning hours of review quota while
  GPUs sit completely idle. Fixes applied directly to address a review's findings are NOT
  new code and must proceed straight to execution.

Exit codes:
  0  : Allowed (or ledger entry recorded)
  12 : Suffix re-review blocked (e.g. r4b, review_4c)
  13 : Output review file already exists and is non-empty (> 200 bytes)
  14 : Exact structural-signature duplicate (identical relative file list + byte sizes)
  15 : Lane is marked CANCELLED in .claude/state/cancelled_lanes.json
  16 : Per-lane short burst limit exceeded (default >= 2 completed reviews in 30 min)
  17 : Per-lane rolling window cap exceeded (default >= 5 completed reviews in 6 hours)
  18 : Review explicitly waived by user in REVIEW.md for an exempt infrastructure lane

Override (ONLY with explicit user approval):
  ALLOW_EXTRA_REVIEW=1
"""
import argparse
import calendar
import json
import os
import re
import sys
import time


DEFAULT_BURST_WINDOW_30M = 1800
DEFAULT_BURST_MAX_30M = 2
DEFAULT_BURST_WINDOW_6H = 21600
DEFAULT_BURST_MAX_6H = 5
DEFAULT_WAIVER_LANES = {"infra", "ops"}


def load_policy(root: str) -> dict:
    p = os.path.join(root, ".claude", "audit_policy.json")
    if not os.path.isfile(p):
        return {}
    try:
        with open(p, "r", encoding="utf-8") as fh:
            data = json.load(fh)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def normalize_round_key(path_str: str) -> tuple[str, str, str]:
    """Return (lane, round_key, suffix). Supports _scratch/<lane>/, reviews/<lane>/, bundles/<lane>/, etc."""
    p = path_str.replace("\\", "/")
    m_lane = re.search(r"(?:^|/)(?:_scratch|\.?reviews?|bundles?|artifacts)/([^/]+)/", p, re.I)
    lane = m_lane.group(1).lower() if m_lane else "main"
    m_rnd = re.search(r"(?:^|/)([^/]*?(?:review[_-]?(?:[a-z]+_)?|r)(\d+)([a-z])?)(?:/|\.md|$)", p, re.I)
    if not m_rnd:
        return (lane, f"{lane}:{os.path.basename(p.rstrip('/'))}", "")
    round_num = m_rnd.group(2)
    suffix = (m_rnd.group(3) or "").lower()
    return (lane, f"{lane}:r{round_num}", suffix)


def entry_lane(ent: dict) -> str:
    tgt = str(ent.get("target") or "")
    out = str(ent.get("out") or "")
    lane, _, _ = normalize_round_key(tgt + "/" + os.path.basename(out))
    if lane != "main":
        return lane
    rk = str(ent.get("round_key") or "")
    return rk.split(":", 1)[0].lower() if ":" in rk else "main"


def parse_utc_epoch(ts: str) -> float:
    try:
        return float(calendar.timegm(time.strptime(ts, "%Y-%m-%dT%H:%M:%SZ")))
    except Exception:
        return 0.0


def structural_sig(target: str) -> list[list]:
    """Lightweight relative file-list + byte-size signature (zero sha256/md5 overhead or hash-theater)."""
    if os.path.isfile(target):
        return [[os.path.basename(target), os.path.getsize(target)]]
    if not os.path.isdir(target):
        return []
    sig = []
    for dirpath, dirnames, filenames in os.walk(target):
        dirnames[:] = sorted(d for d in dirnames if d not in (".git", "__pycache__"))
        for fn in sorted(filenames):
            if fn in ("AGENTS.md", "codex_review.md") or fn.endswith(".log") or fn.startswith(".AGENTS"):
                continue
            fp = os.path.join(dirpath, fn)
            rel = os.path.relpath(fp, target).replace("\\", "/")
            try:
                sz = os.path.getsize(fp)
            except OSError:
                sz = -1
            sig.append([rel, sz])
    return sig


def check_waived_review(target: str, lane: str, waiver_lanes: set[str]) -> str:
    """Detect bundles citing an explicit user review waiver on designated exempt lanes."""
    if not os.path.isdir(target):
        return ""
    rev_md = os.path.join(target, "REVIEW.md")
    if not os.path.isfile(rev_md):
        return ""
    try:
        with open(rev_md, "r", encoding="utf-8", errors="replace") as fh:
            txt = fh.read(4000)
    except OSError:
        return ""
    if lane in waiver_lanes and re.search(
        r"exempt from review|review waived|skip codex review|免审|无需审查",
        txt,
        re.I,
    ):
        return f"User explicitly waived review for exempt lane `{lane}` in REVIEW.md."
    return ""


def main() -> None:
    ap = argparse.ArgumentParser(description="Zero-hash one-review-per-round ledger and storm guard.")
    ap.add_argument("--root", required=True, help="Project root directory")
    ap.add_argument("--target", required=True, help="Review bundle directory")
    ap.add_argument("--out", required=True, help="Review markdown output file")
    ap.add_argument("--record-rc", type=int, default=None, help="Record completed review return code")
    args = ap.parse_args()

    policy = load_policy(args.root)
    burst_max_30m = int(os.environ.get("CODEX_BURST_MAX_30M", policy.get("review_burst_30m", DEFAULT_BURST_MAX_30M)))
    burst_max_6h = int(os.environ.get("CODEX_BURST_MAX_6H", policy.get("review_burst_6h", DEFAULT_BURST_MAX_6H)))
    waiver_lanes = {
        str(x).lower() for x in policy.get("waiver_lanes", list(DEFAULT_WAIVER_LANES))
    }

    state_dir = os.path.join(args.root, ".claude", "state")
    os.makedirs(state_dir, exist_ok=True)
    ledger_path = os.path.join(state_dir, "codex_review_ledger.json")
    try:
        if os.path.exists(ledger_path):
            with open(ledger_path, "r", encoding="utf-8") as fh:
                ledger = json.load(fh)
        else:
            ledger = {"entries": []}
    except Exception:
        ledger = {"entries": []}

    lane, rkey, suffix = normalize_round_key(args.target + "/" + os.path.basename(args.out))
    sig = structural_sig(args.target)
    allow_extra = os.environ.get("ALLOW_EXTRA_REVIEW") == "1"

    if args.record_rc is not None:
        out_bytes = os.path.getsize(args.out) if os.path.exists(args.out) else 0
        ledger.setdefault("entries", []).append({
            "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "lane": lane,
            "round_key": rkey,
            "suffix": suffix,
            "target": args.target,
            "out": args.out,
            "rc": args.record_rc,
            "out_bytes": out_bytes,
            "sig": sig,
        })
        tmp = ledger_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(ledger, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, ledger_path)
        sys.exit(0)

    if not allow_extra:
        # 0. Block immediately if lane is cancelled
        cancel_path = os.path.join(state_dir, "cancelled_lanes.json")
        if os.path.exists(cancel_path):
            try:
                with open(cancel_path, "r", encoding="utf-8") as fh:
                    cdata = json.load(fh).get("cancelled") or {}
                if lane in cdata:
                    sys.stderr.write(
                        f"BLOCKED by codex_review_guard: lane `{lane}` is marked CANCELLED ({cdata[lane]}). Stop immediately.\n"
                    )
                    sys.exit(15)
            except Exception:
                pass

        # 1. Block suffix re-reviews (r4b..r4z)
        if suffix and suffix >= "b":
            sys.stderr.write(
                f"BLOCKED by codex_review_guard: suffix re-review `{rkey}{suffix}` violates One-Review-Per-Round. "
                "Direct fixes to a review's findings are NOT new code. (Override only with user approval: ALLOW_EXTRA_REVIEW=1)\n"
            )
            sys.exit(12)

        # 2. Block overwriting an already-completed non-empty review file
        if os.path.exists(args.out) and os.path.getsize(args.out) > 200:
            sys.stderr.write(
                f"BLOCKED by codex_review_guard: `{args.out}` already has a completed review ({os.path.getsize(args.out)} bytes). "
                "Do not re-review the same round.\n"
            )
            sys.exit(13)

        # 3. Block structural-signature duplicates and track per-lane burst windows
        now_s = time.time()
        recent_30m = []
        recent_6h = []
        for ent in ledger.get("entries", []):
            if ent.get("rc") != 0 or ent.get("out_bytes", 0) <= 200:
                continue
            ent_sig = [[x[0], x[1]] for x in (ent.get("sig") or [])]
            if sig and ent_sig == sig:
                sys.stderr.write(
                    f"BLOCKED by codex_review_guard: identical file list & byte sizes already reviewed in `{ent.get('out')}` ({ent.get('ts')}). "
                    "Do not re-review unchanged code.\n"
                )
                sys.exit(14)
            if entry_lane(ent) == lane:
                ep = parse_utc_epoch(str(ent.get("ts") or ""))
                age = now_s - ep
                if 0 <= age <= DEFAULT_BURST_WINDOW_30M:
                    recent_30m.append(ent.get("round_key") or ent.get("target"))
                if 0 <= age <= DEFAULT_BURST_WINDOW_6H:
                    recent_6h.append(ent.get("round_key") or ent.get("target"))

        # 4. Block per-lane review storms
        if len(recent_30m) >= burst_max_30m:
            sys.stderr.write(
                f"BLOCKED by codex_review_guard: review storm on lane `{lane}` — already ran {len(recent_30m)} completed reviews "
                f"in the last 30 min ({recent_30m}). Batch edits into ONE round before reviewing (override: ALLOW_EXTRA_REVIEW=1).\n"
            )
            sys.exit(16)
        if len(recent_6h) >= burst_max_6h:
            sys.stderr.write(
                f"BLOCKED by codex_review_guard: review cap reached on lane `{lane}` — already ran {len(recent_6h)} completed reviews "
                f"in the last 6 h ({recent_6h}). Consolidate changes instead of micro-reviewing (override: ALLOW_EXTRA_REVIEW=1).\n"
            )
            sys.exit(17)

        # 5. Block reviewing explicitly user-waived infrastructure code
        waived = check_waived_review(args.target, lane, waiver_lanes)
        if waived:
            sys.stderr.write(
                f"BLOCKED by codex_review_guard: {waived} Do not burn review quota on waived code (override: ALLOW_EXTRA_REVIEW=1).\n"
            )
            sys.exit(18)

    sys.exit(0)


if __name__ == "__main__":
    main()
