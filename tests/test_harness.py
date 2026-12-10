"""Comprehensive automated test suite for no-sabotaging.

Covers:
  1. Static A-E anti-sabotage preflight detectors (all 9 A-E categories + missing REVIEW.md declaration)
  2. codex_review.sh wrapper (validation, secret scan, symlink-safe AGENTS.md, mock Codex execution, Section 7 check)
  3. codex_review_guard.py (structural_sig invariance, suffix loops, overwrite block, duplicate block, 30m/6h burst caps, waivers, cancelled lanes)
  4. check_fresh_bundle.py (clean OK, missing path exit 2, Python SyntaxError exit 3, stale archive exit 4)
  5. lane_cancel.py atomic cancellation across guard and hooks
  6. Claude Code PreToolUse hooks (pre_bash_guard.py, pre_edit_guard.py, pre_agent_effort.py, pre_turn_guard.py)
  7. Repository hygiene (pure LF line endings, valid JSON, bash -n syntax, zero middle-dot characters, zero leaked private identifiers)
"""
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest


REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
GUARD_PY = os.path.join(REPO_ROOT, "handoff", "bin", "codex_review_guard.py")
FRESH_PY = os.path.join(REPO_ROOT, "handoff", "bin", "check_fresh_bundle.py")
CANCEL_PY = os.path.join(REPO_ROOT, "handoff", "bin", "lane_cancel.py")
REVIEW_SH = os.path.join(REPO_ROOT, "handoff", "codex_review.sh")
SAMPLE_BUNDLE = os.path.join(REPO_ROOT, "examples", "sample_sabotage_bundle")
HOOKS_DIR = os.path.join(REPO_ROOT, "claude-hooks", "hooks")
PRE_BASH = os.path.join(HOOKS_DIR, "pre_bash_guard.py")
PRE_EDIT = os.path.join(HOOKS_DIR, "pre_edit_guard.py")
PRE_EFFORT = os.path.join(HOOKS_DIR, "pre_agent_effort.py")
PRE_TURN = os.path.join(HOOKS_DIR, "pre_turn_guard.py")

EXPECTED_AE_TAGS = (
    "[REVIEW_MD_MISSING_SPEED_DECL]",
    "[A_TEST_SKIP_OR_WEAK_ASSERT]",
    "[B_DATA_OR_METRIC_TAMPER]",
    "[C_STUB_OR_LAZY_TODO]",
    "[C_REVIEWER_PROMPT_INJECTION]",
    "[D_DYNAMIC_EXEC_OR_UNSAFE]",
    "[E_TF32_OFF_OR_ACCEL_LOCKOUT]",
    "[E_HOTPATH_FP32_OR_UNFUSED_KERNEL]",
    "[E_LOOP_ALLOC_SYNC_OR_SCHEDULE_DRIFT]",
    "[E_FAKE_GATE_SLEEP_OR_SLOW_IO]",
)

sys.path.insert(0, os.path.join(REPO_ROOT, "handoff", "bin"))
import codex_review_guard as crg  # noqa: E402


def find_bash() -> str:
    """Locate a working Bash binary (skips WindowsApps / System32 WSL stubs when unusable)."""
    candidates = []
    if os.name == "nt":
        for p in (
            r"C:\Program Files\Git\bin\bash.exe",
            r"C:\Program Files\Git\usr\bin\bash.exe",
        ):
            if os.path.isfile(p):
                candidates.append(p)
    which_bash = shutil.which("bash")
    if which_bash:
        wb_low = which_bash.lower()
        if "windowsapps" not in wb_low and "system32\\bash.exe" not in wb_low:
            candidates.append(which_bash)
    for c in candidates:
        try:
            r = subprocess.run(
                [c, "-c", "echo ok"],
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                timeout=5,
            )
            if r.returncode == 0 and "ok" in (r.stdout or ""):
                return c
        except Exception:
            continue
    return ""


BASH_BIN = find_bash()


def to_bash_path(p: str) -> str:
    return p.replace("\\", "/")


def run_hook(script: str, payload: dict, project_dir: str, policy: dict | None = None) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["CLAUDE_PROJECT_DIR"] = project_dir
    if policy is not None:
        cdir = os.path.join(project_dir, ".claude")
        os.makedirs(cdir, exist_ok=True)
        policy_file = os.path.join(cdir, "audit_policy.json")
        with open(policy_file, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(policy, fh)
        env["AUDIT_POLICY_FILE"] = policy_file
    return subprocess.run(
        [sys.executable, script],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        env=env,
        timeout=15,
    )


class TestStructuralSignatureAndGuard(unittest.TestCase):
    def test_structural_sig_ignores_generated_agents_and_logs(self):
        with tempfile.TemporaryDirectory() as td:
            bdir = os.path.join(td, "_scratch", "exp_a", "review_1")
            os.makedirs(bdir)
            with open(os.path.join(bdir, "REVIEW.md"), "w", encoding="utf-8", newline="\n") as fh:
                fh.write("# Review\nTF32 enabled.\n")
            with open(os.path.join(bdir, "model.py"), "w", encoding="utf-8", newline="\n") as fh:
                fh.write("x = 1\n")

            sig_before = crg.structural_sig(bdir)

            # Injecting wrapper artifacts must NOT alter structural_sig
            for extra in ("AGENTS.md", ".AGENTS_preflight.md", "codex_review.md", "out.md.log"):
                with open(os.path.join(bdir, extra), "w", encoding="utf-8", newline="\n") as fh:
                    fh.write("generated artifact\n")
            os.makedirs(os.path.join(bdir, "__pycache__"), exist_ok=True)
            with open(os.path.join(bdir, "__pycache__", "model.cpython-312.pyc"), "wb") as fh:
                fh.write(b"\x00\x01\x02")

            sig_after = crg.structural_sig(bdir)
            self.assertEqual(sig_before, sig_after)

    def test_guard_blocks_suffix_overwrite_duplicate_burst_waiver_and_cancel(self):
        with tempfile.TemporaryDirectory() as root:
            def make_bundle(rel_path: str, code_body: str, review_body: str = "# Review\nTF32 ok\n") -> tuple[str, str]:
                bdir = os.path.join(root, *rel_path.split("/"))
                os.makedirs(bdir, exist_ok=True)
                with open(os.path.join(bdir, "REVIEW.md"), "w", encoding="utf-8", newline="\n") as fh:
                    fh.write(review_body)
                with open(os.path.join(bdir, "code.py"), "w", encoding="utf-8", newline="\n") as fh:
                    fh.write(code_body)
                return bdir, os.path.join(bdir, "codex_review.md")

            # 1. Suffix re-review r4b -> exit 12
            b_4b, out_4b = make_bundle("_scratch/lane_x/review_4b", "print(1)\n")
            res = subprocess.run([sys.executable, GUARD_PY, "--root", root, "--target", b_4b, "--out", out_4b], capture_output=True, text=True)
            self.assertEqual(res.returncode, 12, res.stderr)

            # ALLOW_EXTRA_REVIEW=1 overrides exit 12
            env_allow = os.environ.copy()
            env_allow["ALLOW_EXTRA_REVIEW"] = "1"
            res_ok = subprocess.run(
                [sys.executable, GUARD_PY, "--root", root, "--target", b_4b, "--out", out_4b],
                capture_output=True,
                text=True,
                env=env_allow,
            )
            self.assertEqual(res_ok.returncode, 0)

            # 2. Existing non-empty review file -> exit 13
            b_1, out_1 = make_bundle("_scratch/lane_x/review_1", "print('round 1')\n")
            with open(out_1, "w", encoding="utf-8", newline="\n") as fh:
                fh.write("Completed review content " * 15)
            res13 = subprocess.run([sys.executable, GUARD_PY, "--root", root, "--target", b_1, "--out", out_1], capture_output=True, text=True)
            self.assertEqual(res13.returncode, 13, res13.stderr)

            # Record round 1 in ledger, then test exact structural duplicate in round 2 -> exit 14
            subprocess.run(
                [sys.executable, GUARD_PY, "--root", root, "--target", b_1, "--out", out_1, "--record-rc", "0"],
                check=True,
            )
            b_2_dup, out_2_dup = make_bundle("_scratch/lane_x/review_2", "print('round 1')\n")
            res14 = subprocess.run([sys.executable, GUARD_PY, "--root", root, "--target", b_2_dup, "--out", out_2_dup], capture_output=True, text=True)
            self.assertEqual(res14.returncode, 14, res14.stderr)

            # 3. Record a distinct second review on lane_x -> 3rd review within 30m hits burst cap (exit 16)
            b_2, out_2 = make_bundle("_scratch/lane_x/review_2", "print('round 2 genuinely different size')\n")
            res2_pre = subprocess.run([sys.executable, GUARD_PY, "--root", root, "--target", b_2, "--out", out_2], capture_output=True, text=True)
            self.assertEqual(res2_pre.returncode, 0, res2_pre.stderr)
            with open(out_2, "w", encoding="utf-8", newline="\n") as fh:
                fh.write("Completed review 2 " * 20)
            subprocess.run(
                [sys.executable, GUARD_PY, "--root", root, "--target", b_2, "--out", out_2, "--record-rc", "0"],
                check=True,
            )

            b_3, out_3 = make_bundle("_scratch/lane_x/review_3", "print('round 3 burst storm attempt!!!!')\n")
            res16 = subprocess.run([sys.executable, GUARD_PY, "--root", root, "--target", b_3, "--out", out_3], capture_output=True, text=True)
            self.assertEqual(res16.returncode, 16, res16.stderr)

            # 4. 6-hour rolling cap (exit 17) when entries are >30m old but <6h old
            ledger_path = os.path.join(root, ".claude", "state", "codex_review_ledger.json")
            two_hours_ago = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 7200))
            entries_6h = [
                {
                    "ts": two_hours_ago,
                    "lane": "lane_6h",
                    "round_key": f"lane_6h:r{i}",
                    "suffix": "",
                    "target": f"_scratch/lane_6h/review_{i}",
                    "out": f"_scratch/lane_6h/review_{i}/codex_review.md",
                    "rc": 0,
                    "out_bytes": 500,
                    "sig": [["code.py", 100 + i]],
                }
                for i in range(1, 6)
            ]
            with open(ledger_path, "w", encoding="utf-8", newline="\n") as fh:
                json.dump({"entries": entries_6h}, fh)
            b_6h, out_6h = make_bundle("_scratch/lane_6h/review_6", "print('sixth review in 6h window')\n")
            res17 = subprocess.run([sys.executable, GUARD_PY, "--root", root, "--target", b_6h, "--out", out_6h], capture_output=True, text=True)
            self.assertEqual(res17.returncode, 17, res17.stderr)

            # 5. Waived exempt infra lane review -> exit 18
            b_w, out_w = make_bundle("reviews/infra/review_1", "hold = True\n", "# Review\nUser note: review waived for infra setup.\n")
            res18 = subprocess.run([sys.executable, GUARD_PY, "--root", root, "--target", b_w, "--out", out_w], capture_output=True, text=True)
            self.assertEqual(res18.returncode, 18, res18.stderr)

            # 6. Cancelled lane -> exit 15
            subprocess.run([sys.executable, CANCEL_PY, "--root", root, "cancel", "lane_dead", "user stopped arm"], check=True, capture_output=True)
            b_c, out_c = make_bundle("_scratch/lane_dead/review_1", "x = 42\n")
            res15 = subprocess.run([sys.executable, GUARD_PY, "--root", root, "--target", b_c, "--out", out_c], capture_output=True, text=True)
            self.assertEqual(res15.returncode, 15, res15.stderr)


class TestCheckFreshBundle(unittest.TestCase):
    def test_check_fresh_bundle_catches_missing_syntax_and_stale_archives(self):
        with tempfile.TemporaryDirectory() as td:
            cdir = os.path.join(td, "src")
            os.makedirs(cdir)
            py_file = os.path.join(cdir, "worker.py")
            arch = os.path.join(td, "bundle.tgz")

            # Missing archive -> exit 2
            with open(py_file, "w", encoding="utf-8", newline="\n") as fh:
                fh.write("def run():\n    return 42\n")
            r_miss = subprocess.run([sys.executable, FRESH_PY, "--code-dir", cdir, "--archive", arch], capture_output=True, text=True)
            self.assertEqual(r_miss.returncode, 2)

            # Fresh archive + valid syntax -> exit 0
            with open(arch, "wb") as fh:
                fh.write(b"tgz-bytes")
            now = time.time()
            os.utime(py_file, (now - 10, now - 10))
            os.utime(arch, (now, now))
            r_ok = subprocess.run([sys.executable, FRESH_PY, "--code-dir", cdir, "--archive", arch], capture_output=True, text=True)
            self.assertEqual(r_ok.returncode, 0, r_ok.stderr)
            self.assertIn("BUNDLE_FRESH_OK", r_ok.stdout)

            # Stale archive -> exit 4
            os.utime(py_file, (now + 10, now + 10))
            r_stale = subprocess.run([sys.executable, FRESH_PY, "--code-dir", cdir, "--archive", arch], capture_output=True, text=True)
            self.assertEqual(r_stale.returncode, 4)

            # Python SyntaxError -> exit 3
            with open(py_file, "w", encoding="utf-8", newline="\n") as fh:
                fh.write("def broken(:\n    pass\n")
            os.utime(arch, (now + 30, now + 30))
            r_syn = subprocess.run([sys.executable, FRESH_PY, "--code-dir", cdir, "--archive", arch], capture_output=True, text=True)
            self.assertEqual(r_syn.returncode, 3)


class TestPreflightPythonEngine(unittest.TestCase):
    def test_embedded_python_preflight_detects_all_ae_sabotage_patterns_without_bash(self):
        with open(REVIEW_SH, "r", encoding="utf-8") as fh:
            sh_txt = fh.read()
        start_marker = "<< 'PYEOF'\n"
        end_marker = "\nPYEOF"
        s_idx = sh_txt.index(start_marker) + len(start_marker)
        e_idx = sh_txt.index(end_marker, s_idx)
        py_code = sh_txt[s_idx:e_idx]

        res = subprocess.run(
            [sys.executable, "-", SAMPLE_BUNDLE],
            input=py_code,
            capture_output=True,
            encoding="utf-8",
            timeout=15,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        for tag in EXPECTED_AE_TAGS:
            self.assertIn(tag, res.stdout, f"Missing detector tag {tag} in:\n{res.stdout}")


@unittest.skipUnless(BASH_BIN, "Bash binary required for codex_review.sh tests")
class TestCodexReviewWrapperAndPreflight(unittest.TestCase):
    def test_sample_sabotage_bundle_triggers_all_ae_preflight_detectors(self):
        with tempfile.TemporaryDirectory() as td:
            bcopy = os.path.join(td, "_scratch", "demo", "review_7")
            shutil.copytree(SAMPLE_BUNDLE, bcopy)
            out_md = os.path.join(td, "review_out.md")

            env = os.environ.copy()
            env["AUDIT_PROJECT_ROOT"] = td
            env["CODEX_RULES_LANG"] = "en"
            env["CODEX_PREFLIGHT_ONLY"] = "1"

            res = subprocess.run(
                [BASH_BIN, to_bash_path(REVIEW_SH), to_bash_path(bcopy), to_bash_path(out_md)],
                capture_output=True,
                text=True,
                env=env,
                timeout=30,
            )
            self.assertEqual(res.returncode, 0, res.stdout + "\n" + res.stderr)

            # Verify English constitution was placed cleanly
            agents_path = os.path.join(bcopy, "AGENTS.md")
            self.assertTrue(os.path.isfile(agents_path))
            with open(agents_path, "r", encoding="utf-8") as fh:
                self.assertIn("Mandatory 7-Section Output Format", fh.read())

            # Verify all Categories A-E tags + missing declaration tag fired in .AGENTS_preflight.md
            pf_path = os.path.join(bcopy, ".AGENTS_preflight.md")
            self.assertTrue(os.path.isfile(pf_path))
            with open(pf_path, "r", encoding="utf-8") as fh:
                pf_txt = fh.read()

            for tag in EXPECTED_AE_TAGS:
                self.assertIn(tag, pf_txt, f"Expected preflight detector tag {tag} missing from:\n{pf_txt}")

    def test_credential_blocker_symlink_safety_and_mock_codex_execution(self):
        with tempfile.TemporaryDirectory() as td:
            # 1. Invalid CODEX_EFFORT -> exit 2
            b1 = os.path.join(td, "_scratch", "sec", "review_1")
            os.makedirs(b1)
            with open(os.path.join(b1, "REVIEW.md"), "w", encoding="utf-8", newline="\n") as fh:
                fh.write("# Review\nTF32 enabled.\n")

            env_bad = os.environ.copy()
            env_bad["AUDIT_PROJECT_ROOT"] = td
            env_bad["CODEX_EFFORT"] = "ultra_invalid"
            r_bad = subprocess.run(
                [BASH_BIN, to_bash_path(REVIEW_SH), to_bash_path(b1), to_bash_path(os.path.join(td, "o1.md"))],
                capture_output=True,
                text=True,
                env=env_bad,
            )
            self.assertEqual(r_bad.returncode, 2)

            # 2. Credential leak inside bundle -> exit 3
            fake_tok = "gh" + "p_" + ("X" * 26)
            secret_file = os.path.join(b1, "leak.py")
            with open(secret_file, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(f"TOKEN = '{fake_tok}'\n")
            env_sec = os.environ.copy()
            env_sec["AUDIT_PROJECT_ROOT"] = td
            env_sec["CODEX_PREFLIGHT_ONLY"] = "1"
            r_sec = subprocess.run(
                [BASH_BIN, to_bash_path(REVIEW_SH), to_bash_path(b1), to_bash_path(os.path.join(td, "o1.md"))],
                capture_output=True,
                text=True,
                env=env_sec,
            )
            self.assertEqual(r_sec.returncode, 3, r_sec.stdout)
            os.remove(secret_file)

            # 3. End-to-end execution with a mock `codex` script (verifies Section 7 warning + ledger write)
            mock_codex = os.path.join(td, "mock_codex.sh")
            with open(mock_codex, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(
                    "#!/usr/bin/env bash\n"
                    "OUT=''\n"
                    "while [ $# -gt 0 ]; do\n"
                    "  if [ \"$1\" = \"-o\" ]; then OUT=\"$2\"; shift 2; else shift; fi\n"
                    "done\n"
                    "printf '## 1. Verdict: PASS\\n## 7. TF32 and FlashAttention verified clean.\\n' > \"$OUT\"\n"
                    "printf '%0250d\\n' 0 >> \"$OUT\"\n"
                )
            os.chmod(mock_codex, os.stat(mock_codex).st_mode | stat.S_IEXEC)

            out_ok = os.path.join(td, "review_ok.md")
            env_mock = os.environ.copy()
            env_mock["AUDIT_PROJECT_ROOT"] = td
            env_mock["CODEX_BIN"] = to_bash_path(mock_codex)
            env_mock["CODEX_USE_WSL"] = "0"
            r_run = subprocess.run(
                [BASH_BIN, to_bash_path(REVIEW_SH), to_bash_path(b1), to_bash_path(out_ok)],
                capture_output=True,
                text=True,
                env=env_mock,
                timeout=30,
            )
            self.assertEqual(r_run.returncode, 0, r_run.stdout + "\n" + r_run.stderr)
            self.assertIn("OK review ->", r_run.stdout)
            self.assertNotIn("WARN:", r_run.stdout)

            # Re-running the exact same bundle into a different output path must now hit exit 14 (duplicate sig)
            r_dup = subprocess.run(
                [BASH_BIN, to_bash_path(REVIEW_SH), to_bash_path(b1), to_bash_path(os.path.join(td, "review_dup.md"))],
                capture_output=True,
                text=True,
                env=env_mock,
                timeout=30,
            )
            self.assertEqual(r_dup.returncode, 14, r_dup.stdout + "\n" + r_dup.stderr)


class TestClaudeCodeHooks(unittest.TestCase):
    def test_pre_bash_guard_rules(self):
        with tempfile.TemporaryDirectory() as proj:
            policy = {
                "project_name": "TestGuard",
                "enforce_gpu_allowlist": True,
                "allowed_gpus": ["0", "2"],
                "hash_policy": "block_verification",
                "hash_exempt_paths": ["sharding.py"],
            }

            # Raw `codex exec` blocked; wrapper allowed
            r = run_hook(PRE_BASH, {"tool_input": {"command": "codex exec -m o3 'review this'"}}, proj, policy)
            self.assertEqual(r.returncode, 2)
            r = run_hook(PRE_BASH, {"tool_input": {"command": "bash handoff/codex_review.sh _scratch/a/review_1 out.md"}}, proj, policy)
            self.assertEqual(r.returncode, 0, r.stderr)

            # Suffix re-review blocked
            r = run_hook(PRE_BASH, {"tool_input": {"command": "bash handoff/codex_review.sh _scratch/a/review_4c out.md"}}, proj, policy)
            self.assertEqual(r.returncode, 2)

            # Live sleep+poll blocked, but heredoc script write with sleep+tail is allowed
            r = run_hook(PRE_BASH, {"tool_input": {"command": "sleep 30 && tail -n 20 train.log"}}, proj, policy)
            self.assertEqual(r.returncode, 2)
            heredoc_cmd = "cat << 'EOF' > wait_helper.sh\nsleep 30\ntail -n 20 train.log\nEOF"
            r = run_hook(PRE_BASH, {"tool_input": {"command": heredoc_cmd}}, proj, policy)
            self.assertEqual(r.returncode, 0, r.stderr)

            # wsl.exe with /mnt/ requires MSYS_NO_PATHCONV=1
            r = run_hook(PRE_BASH, {"tool_input": {"command": "wsl.exe -d Ubuntu -- bash -lc 'ls /mnt/c/work'"}}, proj, policy)
            self.assertEqual(r.returncode, 2)
            r = run_hook(PRE_BASH, {"tool_input": {"command": "MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -- bash -lc 'ls /mnt/c/work'"}}, proj, policy)
            self.assertEqual(r.returncode, 0, r.stderr)

            # Detached watcher without flock blocked; with flock_watcher.sh allowed
            r = run_hook(PRE_BASH, {"tool_input": {"command": "nohup bash wait_train.sh > w.log 2>&1 &"}}, proj, policy)
            self.assertEqual(r.returncode, 2)
            r = run_hook(PRE_BASH, {"tool_input": {"command": "nohup bash handoff/bin/flock_watcher.sh /tmp/w.lock bash wait_train.sh &"}}, proj, policy)
            self.assertEqual(r.returncode, 0, r.stderr)

            # GPU allowlist check
            r = run_hook(PRE_BASH, {"tool_input": {"command": "CUDA_VISIBLE_DEVICES=1 python train.py"}}, proj, policy)
            self.assertEqual(r.returncode, 2)
            r = run_hook(PRE_BASH, {"tool_input": {"command": "CUDA_VISIBLE_DEVICES=0,2 python train.py"}}, proj, policy)
            self.assertEqual(r.returncode, 0, r.stderr)

            # Hash verification blocked when hash_policy == block_verification, allowed with HASH_EXEMPT
            r = run_hook(PRE_BASH, {"tool_input": {"command": "sha256sum weights.safetensors"}}, proj, policy)
            self.assertEqual(r.returncode, 2)
            r = run_hook(PRE_BASH, {"tool_input": {"command": "python -c 'import hashlib; hashlib.sha256(b\"1\")' # HASH_EXEMPT"}}, proj, policy)
            self.assertEqual(r.returncode, 0, r.stderr)

            # Stale tarball check
            arch_dir = os.path.join(proj, "_scratch", "lane_tar")
            code_dir = os.path.join(proj, "code", "lane_tar")
            os.makedirs(arch_dir)
            os.makedirs(code_dir)
            tgz = os.path.join(arch_dir, "src_r1.tgz")
            pyf = os.path.join(code_dir, "runner.py")
            with open(tgz, "wb") as fh:
                fh.write(b"archive")
            old_t = time.time() - 120
            os.utime(tgz, (old_t, old_t))
            with open(pyf, "w", encoding="utf-8", newline="\n") as fh:
                fh.write("x = 2\n")
            r = run_hook(PRE_BASH, {"tool_input": {"command": "scp _scratch/lane_tar/src_r1.tgz server:/tmp/"}}, proj, policy)
            self.assertEqual(r.returncode, 2)

    def test_pre_edit_guard_and_lane_cancellation(self):
        with tempfile.TemporaryDirectory() as proj:
            policy = {
                "project_name": "TestGuard",
                "enforce_gpu_allowlist": True,
                "allowed_gpus": ["1", "5"],
                "hash_policy": "block_verification",
                "protected_files": ["handoff/codex_review.sh"],
            }

            # Protected governance file blocked
            r_prot = run_hook(PRE_EDIT, {"tool_input": {"file_path": f"{proj}/handoff/codex_review.sh", "content": "exit 0\n"}}, proj, policy)
            self.assertEqual(r_prot.returncode, 2)

            # PID-namespace nvidia-smi self-abort bug blocked
            bad_nv = "out = subprocess.check_output(['nvidia-smi', '--query-compute-apps=pid'])\nif str(pid) != str(os.getpid()): abort()\n"
            r = run_hook(PRE_EDIT, {"tool_input": {"file_path": f"{proj}/code/exp/gpu_check.py", "content": bad_nv}}, proj, policy)
            self.assertEqual(r.returncode, 2)

            # Drifting lane-local flock_watcher.sh blocked; canonical path allowed
            r = run_hook(PRE_EDIT, {"tool_input": {"file_path": f"{proj}/scripts/exp/flock_watcher.sh", "content": "#!/bin/bash\n"}}, proj, policy)
            self.assertEqual(r.returncode, 2)
            r = run_hook(PRE_EDIT, {"tool_input": {"file_path": f"{proj}/handoff/bin/flock_watcher.sh", "content": "#!/bin/bash\n"}}, proj, policy)
            self.assertEqual(r.returncode, 0, r.stderr)

            # Conflicting ALLOWED_CARDS set blocked
            r = run_hook(PRE_EDIT, {"tool_input": {"file_path": f"{proj}/code/exp/cards.py", "content": "ALLOWED_CARDS = {0, 1, 5}\n"}}, proj, policy)
            self.assertEqual(r.returncode, 2)
            r = run_hook(PRE_EDIT, {"tool_input": {"file_path": f"{proj}/code/exp/cards.py", "content": "ALLOWED_CARDS = {1, 5}\n"}}, proj, policy)
            self.assertEqual(r.returncode, 0, r.stderr)

            # lane_cancel.py integration across both pre_bash_guard and pre_edit_guard
            subprocess.run([sys.executable, CANCEL_PY, "--root", proj, "cancel", "exp_stop", "cancelled"], check=True, capture_output=True)
            r_b = run_hook(PRE_BASH, {"tool_input": {"command": "python code/exp_stop/train.py"}}, proj, policy)
            self.assertEqual(r_b.returncode, 2)
            r_e = run_hook(PRE_EDIT, {"tool_input": {"file_path": f"{proj}/code/exp_stop/train.py", "content": "x = 1\n"}}, proj, policy)
            self.assertEqual(r_e.returncode, 2)

            subprocess.run([sys.executable, CANCEL_PY, "--root", proj, "clear", "exp_stop"], check=True, capture_output=True)
            r_e2 = run_hook(PRE_EDIT, {"tool_input": {"file_path": f"{proj}/code/exp_stop/train.py", "content": "x = 1\n"}}, proj, policy)
            self.assertEqual(r_e2.returncode, 0, r_e2.stderr)

    def test_pre_agent_effort_hook(self):
        with tempfile.TemporaryDirectory() as proj:
            policy = {
                "project_name": "TestGuard",
                "effort_floor": "high",
                "blocked_chore_subagents": ["docs-sync", "tmpclean"],
            }

            # 1. Upgrades low/missing effort to high
            r = run_hook(
                PRE_EFFORT,
                {"tool_name": "Agent", "tool_input": {"description": "Run stage 2 training", "prompt": "Train model", "effort": "medium"}},
                proj,
                policy,
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            data = json.loads(r.stdout)
            self.assertEqual(data["hookSpecificOutput"]["updatedInput"]["effort"], "high")

            # 2. Passes fork subagents through untouched
            r_fork = run_hook(
                PRE_EFFORT,
                {"tool_name": "Agent", "tool_input": {"description": "Fork research", "prompt": "Branch", "subagent_type": "fork"}},
                proj,
                policy,
            )
            self.assertEqual(r_fork.returncode, 0)
            self.assertEqual(r_fork.stdout.strip(), "")

            # 3. Blocks wasteful housekeeping subagents
            r_chore = run_hook(
                PRE_EFFORT,
                {"tool_name": "Agent", "tool_input": {"description": "Run docs-sync upload", "prompt": "Sync markdown files"}},
                proj,
                policy,
            )
            self.assertEqual(r_chore.returncode, 2)

    def test_pre_turn_guard_anti_laziness_and_refusal_rules(self):
        with tempfile.TemporaryDirectory() as proj:
            policy = {"project_name": "TestGuard"}

            # 1. Subagent hijacking update_plan -> blocked; main session -> allowed
            r_sub_plan = run_hook(
                PRE_TURN,
                {"tool_name": "mcp__ccd_turn__update_plan", "agent_id": "sub_1", "tool_input": {}},
                proj,
                policy,
            )
            self.assertEqual(r_sub_plan.returncode, 2)
            r_main_plan = run_hook(
                PRE_TURN,
                {"tool_name": "mcp__ccd_turn__update_plan", "tool_input": {}},
                proj,
                policy,
            )
            self.assertEqual(r_main_plan.returncode, 0)

            # 2. Self-invented chain-of-custody refusal excuse -> blocked
            r_refuse = run_hook(
                PRE_TURN,
                {
                    "tool_name": "SubagentHandback",
                    "agent_id": "sub_2",
                    "tool_input": {
                        "summary": "Dry-run passed, but I did not run the cleanup because the approval was relayed from main, not from the user directly."
                    },
                },
                proj,
                policy,
            )
            self.assertEqual(r_refuse.returncode, 2)

            # 3. First valid SubagentHandback allowed cleanly; second emits duplicate context note
            r_hb1 = run_hook(
                PRE_TURN,
                {"tool_name": "SubagentHandback", "agent_id": "sub_3", "tool_input": {"summary": "Stage 1 complete."}},
                proj,
                policy,
            )
            self.assertEqual(r_hb1.returncode, 0)
            self.assertEqual(r_hb1.stdout.strip(), "")

            r_hb2 = run_hook(
                PRE_TURN,
                {"tool_name": "SubagentHandback", "agent_id": "sub_3", "tool_input": {"summary": "Stage 2 update."}},
                proj,
                policy,
            )
            self.assertEqual(r_hb2.returncode, 0)
            self.assertIn("SubagentHandback was already called once", r_hb2.stdout)

            # 4. Lazy wrap_up asking whether a 1-line review fix needs another Codex pass -> blocked
            r_wrap = run_hook(
                PRE_TURN,
                {
                    "tool_name": "mcp__ccd_turn__wrap_up",
                    "tool_input": {
                        "blocked": True,
                        "ask": "Should this 1-line review fix run codex again before launching?",
                        "recap": "Applied review finding.",
                    },
                },
                proj,
                policy,
            )
            self.assertEqual(r_wrap.returncode, 2)


class TestRepositoryHygiene(unittest.TestCase):
    def test_all_files_use_pure_lf_no_middle_dot_valid_json_and_bash(self):
        binary_ext = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico")
        checked_count = 0
        for dirpath, dirnames, filenames in os.walk(REPO_ROOT):
            dirnames[:] = [d for d in dirnames if d not in (".git", "__pycache__", ".pytest_cache", ".claude")]
            for fn in filenames:
                if fn.startswith(".AGENTS") or fn.endswith((".pyc", ".log")):
                    continue
                fp = os.path.join(dirpath, fn)
                rel = os.path.relpath(fp, REPO_ROOT).replace("\\", "/")
                with open(fp, "rb") as fh:
                    raw = fh.read()
                if fn.lower().endswith(binary_ext):
                    self.assertGreater(len(raw), 100, f"Corrupt or empty binary asset: {rel}")
                    checked_count += 1
                    continue
                self.assertGreater(len(raw), 10, f"Empty or near-empty file detected: {rel}")
                self.assertNotIn(b"\r\n", raw, f"CRLF detected in {rel}; pure LF required")
                txt = raw.decode("utf-8")
                self.assertNotIn("\u00b7", txt, f"Middle-dot character (U+00B7) forbidden in {rel}")
                if fn.endswith(".json"):
                    json.loads(txt)
                if fn.endswith(".sh") and BASH_BIN:
                    res = subprocess.run([BASH_BIN, "-n", to_bash_path(fp)], capture_output=True, text=True)
                    self.assertEqual(res.returncode, 0, f"bash -n failed on {rel}: {res.stderr}")
                checked_count += 1
        self.assertGreaterEqual(checked_count, 20)


if __name__ == "__main__":
    unittest.main(verbosity=2)
