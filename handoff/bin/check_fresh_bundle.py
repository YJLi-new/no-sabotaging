"""Pre-flight freshness and syntax gate for code archives and remote test bundles.

Prevents lazy or sloppy agents from shipping unparseable Python files or stale `.tgz` archives
that do not reflect the latest local edits.

Usage:
  python3 handoff/bin/check_fresh_bundle.py --code-dir src/exp_a --archive _scratch/exp_a/src_r1.tgz

Exit codes:
  0 : All Python files parse cleanly and archive is up to date
  2 : Missing code directory or archive file
  3 : Python SyntaxError detected in --code-dir
  4 : Archive is older than one or more source files in --code-dir
"""
import argparse
import ast
import os
import sys


SOURCE_EXTENSIONS = (".py", ".sh", ".cu", ".cpp", ".c", ".h", ".rs", ".ts", ".js")


def main() -> None:
    ap = argparse.ArgumentParser(description="Verify syntax and archive freshness before remote execution.")
    ap.add_argument("--code-dir", required=True, help="Source directory to validate")
    ap.add_argument("--archive", required=True, help="Packaged archive file (.tgz / .tar.gz / .zip)")
    args = ap.parse_args()

    if not os.path.isdir(args.code_dir):
        sys.stderr.write(f"FAILED: code directory missing: {args.code_dir}\n")
        sys.exit(2)
    if not os.path.isfile(args.archive):
        sys.stderr.write(f"FAILED: archive missing: {args.archive}\n")
        sys.exit(2)

    arch_mtime = os.path.getmtime(args.archive)
    stale = []
    syntax_errs = []

    for dp, dns, fns in os.walk(args.code_dir):
        dns[:] = [d for d in dns if d not in ("__pycache__", ".git", ".pytest_cache")]
        for fn in sorted(fns):
            if not fn.endswith(SOURCE_EXTENSIONS):
                continue
            fp = os.path.join(dp, fn)
            rel = os.path.relpath(fp, args.code_dir).replace("\\", "/")
            if fn.endswith(".py"):
                try:
                    with open(fp, "r", encoding="utf-8") as fh:
                        ast.parse(fh.read(), filename=rel)
                except SyntaxError as exc:
                    syntax_errs.append(f"{rel}:{exc.lineno}: {exc.msg}")
            if os.path.getmtime(fp) > arch_mtime + 0.5:
                stale.append(rel)

    if syntax_errs:
        sys.stderr.write("BLOCKED: Python syntax errors detected before bundle deployment:\n  " + "\n  ".join(syntax_errs) + "\n")
        sys.exit(3)
    if stale:
        sys.stderr.write(
            f"BLOCKED: archive `{args.archive}` is STALE — newer local edits exist in `{args.code_dir}`: {stale}.\n"
            "Rebuild the archive after completing all edits.\n"
        )
        sys.exit(4)

    print(f"BUNDLE_FRESH_OK code={args.code_dir} archive={args.archive}")


if __name__ == "__main__":
    main()
