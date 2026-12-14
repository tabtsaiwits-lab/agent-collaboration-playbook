"""End-to-end checks for the local coordination CLI."""

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from tools.coordination_store import CoordinationError, Store

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "tools" / "coordination.py"


class CoordinationTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="playbook-coordination-")
        self.addCleanup(temp.cleanup)
        self.main = Path(temp.name) / "main"
        self.linked = Path(temp.name) / "linked"
        self.git("clone", "--quiet", "--no-hardlinks", "--", ROOT, self.main)
        self.git("-C", self.main, "worktree", "add", "--quiet", "--detach", self.linked, "HEAD")

    def git(self, *args):
        result = subprocess.run(
            ["git", *map(str, args)],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.rstrip()

    def invoke(self, worktree, *args, env=None, input=None):
        return subprocess.run(
            [sys.executable, "-B", str(CLI), "--repo", str(worktree), *map(str, args)],
            capture_output=True,
            text=True,
            env=env,
            input=input,
            encoding="utf-8",
            errors="replace",
            timeout=20,
        )

    def cli(self, worktree, *args, env=None):
        result = self.invoke(worktree, *args, env=env)
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        return json.loads(result.stdout)

    def reject(self, worktree, *args):
        result = self.invoke(worktree, *args)
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertNotIn("Traceback", result.stderr)
        self.assertNotIn("can't open file", result.stderr)
        self.assertTrue(result.stderr.strip() or result.stdout.strip())
        return result

    def test_git_common_directory_is_shared_and_repository_stays_clean(self):
        first = self.cli(self.main, "status")
        second = self.cli(self.linked, "status")
        self.assertEqual(first["repo_id"], second["repo_id"])
        self.assertEqual(first["db_path"], second["db_path"])
        common_dir = Path(
            self.git("-C", self.linked, "rev-parse", "--path-format=absolute", "--git-common-dir")
        )
        self.assertEqual(Path(first["db_path"]).resolve().parent, common_dir.resolve())
        self.assertEqual(self.git("-C", self.main, "status", "--porcelain"), "")
        self.assertEqual(self.git("-C", self.linked, "status", "--porcelain"), "")

    def test_explicit_repo_ignores_inherited_git_repository_selection(self):
        foreign = self.main.parent / "foreign"
        self.git("init", "--quiet", foreign)
        foreign_git = str(foreign / ".git")
        expected = self.cli(self.main, "status")
        cases = {
            "common": {"GIT_COMMON_DIR": foreign_git},
            "all": {
                "GIT_COMMON_DIR": foreign_git,
                "GIT_DIR": foreign_git,
                "GIT_WORK_TREE": str(foreign),
            },
        }
        for tag, overrides in cases.items():
            with self.subTest(overrides=tag):
                env = {**os.environ, **overrides}
                overridden = self.cli(self.linked, "status", env=env)
                self.assertEqual(overridden["db_path"], expected["db_path"])
                self.assertEqual(overridden["repo_id"], expected["repo_id"])
                self.cli(
                    self.linked, "claim", "--owner", tag, "--path", "src/" + tag,
                    env=env,
                )

        status = self.cli(self.main, "status")
        self.assertEqual({record["owner"] for record in status["claims"]}, set(cases))
        self.assertFalse((foreign / ".git" / Path(expected["db_path"]).name).exists())

    def test_path_and_contract_conflicts_are_atomic(self):
        first = self.cli(
            self.main, "claim", "--owner", "planner", "--path", "src/api.py",
            "--contract", "GET /api/items",
        )
        self.reject(
            self.linked, "claim", "--owner", "worker", "--path", "src/new.py",
            "--path", "src/api.py",
        )
        self.reject(
            self.linked, "claim", "--owner", "worker", "--path", "src/new.py",
            "--contract", "GET /api/items",
        )
        separate = self.cli(
            self.linked, "claim", "--owner", "worker", "--path", "src/new.py",
            "--contract", "POST /api/items",
        )

        status = self.cli(self.main, "status")
        self.assertEqual(len(status["claims"]), 2)
        self.assertNotIn(first["token"], json.dumps(status))
        self.assertNotIn(separate["token"], json.dumps(status))
        self.cli(self.main, "release", "--token", first["token"])
        self.cli(
            self.linked, "claim", "--owner", "next", "--path", "src/api.py",
            "--contract", "GET /api/items",
        )

    def test_concurrent_claimers_cannot_both_obtain_one_path(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [
                pool.submit(self.invoke, tree, "claim", "--owner", who, "--path", "src/shared.py")
                for tree, who in [(self.main, "planner"), (self.linked, "worker")]
            ]
            attempts = [job.result() for job in jobs]
        self.assertEqual(sum(result.returncode == 0 for result in attempts), 1, attempts)
        self.assertEqual(len(self.cli(self.main, "status")["claims"]), 1)

    def test_dispatched_canonical_contract_key_excludes_parallel_worktrees(self):
        # The coordinator copies the API definition's key into both briefs.
        # A framework spelling such as /api/items/:id does not define a second claim.
        canonical_key = "GET /api/items/{id}"
        workers = [
            (self.main, "framework-worker", "src/framework_route.py"),
            (self.linked, "definition-worker", "api/spec.yaml"),
        ]
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(
                lambda entry: self.invoke(
                    entry[0], "claim", "--owner", entry[1], "--path", entry[2],
                    "--contract", canonical_key, "--ttl", 120,
                ),
                workers,
            ))

        self.assertEqual(sorted(result.returncode for result in results), [0, 1])
        winner = next(index for index, result in enumerate(results) if result.returncode == 0)
        loser = 1 - winner
        winning_tree, owner, _ = workers[winner]
        claim = json.loads(results[winner].stdout)
        self.assertIn("resource already held", results[loser].stderr)

        for tree, _, _ in workers:
            active, = self.cli(tree, "status")["claims"]
            self.assertEqual(active["id"], claim["id"])
            self.assertEqual(active["owner"], owner)
            self.assertEqual(active["contracts"], [canonical_key.lower()])

        renewed = self.cli(winning_tree, "renew", "--token", claim["token"], "--ttl", 240)
        self.assertEqual(renewed["owner"], owner)
        self.assertGreater(renewed["expires_at"], claim["expires_at"])
        self.cli(winning_tree, "release", "--token", claim["token"])
        self.assertEqual(self.cli(self.linked, "status")["claims"], [])

    def test_directory_and_escaping_paths_apply_to_all_worktrees(self):
        self.cli(self.main, "claim", "--owner", "planner", "--path", "src/data")
        self.reject(self.linked, "claim", "--owner", "worker", "--path", "src/data/model.py")
        self.reject(self.linked, "claim", "--owner", "worker", "--path", "../escape.py")
        self.cli(self.linked, "claim", "--owner", "worker", "--path", "src/database.py")

    def test_expired_claim_can_be_reacquired_and_previous_proof_is_rejected(self):
        first = self.cli(
            self.main, "claim", "--owner", "planner", "--path", "README.md", "--ttl", 1,
        )
        time.sleep(1.1)
        next_claim = self.cli(
            self.linked, "claim", "--owner", "worker", "--path", "README.md", "--ttl", 60,
        )
        self.assertNotEqual(first["token"], next_claim["token"])
        self.reject(self.main, "renew", "--token", first["token"], "--ttl", 60)
        self.reject(self.main, "release", "--token", first["token"])
        self.cli(self.linked, "renew", "--token", next_claim["token"], "--ttl", 60)
        self.reject(self.main, "claim", "--owner", "third", "--path", "README.md")
        self.cli(self.linked, "release", "--token", next_claim["token"])
        self.assertEqual(self.cli(self.main, "status")["claims"], [])

    def test_generated_tokens_can_be_passed_as_cli_arguments(self):
        store = Store(self.main)
        with patch("tools.coordination_store.secrets.token_urlsafe", side_effect=[
            "-file-entropy", "-port-entropy",
        ]):
            claim = store.claim("planner", ["README.md"], [], 60)
            run = store.reserve_port("planner", 0)

        self.cli(self.main, "release", "--token", claim["token"])
        self.cli(self.main, "release-port", "--token", run["token"])

    def test_service_port_avoids_live_and_reserved_ports(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as live:
            live.bind(("127.0.0.1", 0))
            live.listen()
            busy_port = live.getsockname()[1]
            first = self.cli(
                self.main, "reserve-port", "--owner", "planner", "--preferred-port", busy_port,
            )
            self.assertNotEqual(first["port"], busy_port)
            second = self.cli(
                self.linked, "reserve-port", "--owner", "worker",
                "--preferred-port", first["port"],
            )
            self.assertNotIn(second["port"], {busy_port, first["port"]})
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as now_running:
                now_running.bind(("127.0.0.1", first["port"]))
                now_running.listen()
                self.reject(self.main, "release-port", "--token", first["token"])
                self.assertEqual(
                    self.cli(self.linked, "inspect-run", "--id", first["id"])["id"], first["id"],
                )

            self.cli(self.main, "release-port", "--token", first["token"])
            self.cli(self.linked, "release-port", "--token", second["token"])
            reuse = self.cli(
                self.linked, "reserve-port", "--owner", "worker",
                "--preferred-port", first["port"],
            )
            self.assertEqual(reuse["port"], first["port"])
            self.cli(self.linked, "release-port", "--token", reuse["token"])
        self.assertEqual(self.cli(self.main, "status")["runs"], [])

    def test_release_rechecks_snapshot_if_another_worktree_binds_the_run(self):
        store = Store(self.main)
        reservation = store.reserve_port("planner", 0)
        token = reservation["token"]
        inspected = store.owned_run(token)
        Store(self.linked).bind_run(token, os.getpid(), None)

        with self.assertRaises(CoordinationError):
            store.release_run(token, inspected)

        self.assertIsNone(inspected["pid"])
        self.assertEqual(store.owned_run(token)["pid"], os.getpid())

    def test_live_supervisor_and_missing_owner_proof_preserve_the_run(self):
        run = self.cli(self.main, "reserve-port", "--owner", "planner", "--preferred-port", 0)
        other = self.cli(self.linked, "reserve-port", "--owner", "worker", "--preferred-port", 0)
        child = subprocess.Popen(
            [sys.executable, "-B", "-c", "import sys; sys.stdin.read()"],
            stdin=subprocess.PIPE,
        )
        try:
            self.cli(self.main, "bind-run", "--token", run["token"], "--pid", child.pid)
            self.reject(self.main, "release-port", "--token", run["token"])
            self.reject(
                self.linked, "cleanup", "--id", run["id"], "--token", other["token"], "--confirm",
            )
            self.reject(self.main, "cleanup", "--id", run["id"], "--token", run["token"])
            self.reject(
                self.main, "cleanup", "--id", run["id"], "--token", run["token"], "--confirm",
            )
            self.assertIsNone(child.poll())
        finally:
            try:
                child.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                child.communicate(timeout=5)
        self.assertEqual(child.returncode, 0)
        self.cli(self.main, "release-port", "--token", run["token"])
        self.cli(self.linked, "release-port", "--token", other["token"])
        self.assertEqual(self.cli(self.main, "status")["runs"], [])

    def test_run_with_closeout_uses_worktree_and_port_and_preserves_exit(self):
        keep = self.cli(self.linked, "reserve-port", "--owner", "unrelated-worker")
        workload = (
            "import json, socket, sys; from pathlib import Path; "
            "s = socket.socket(); s.bind(('127.0.0.1', int(sys.argv[2]))); s.listen(); "
            "Path(sys.argv[1]).write_text(json.dumps([str(Path.cwd()), s.getsockname()[1], "
            "sys.argv[3], sys.stdin.read()]), encoding='utf-8'); "
            "print(sys.argv[3]); sys.exit(int(sys.argv[4]))"
        )
        for worktree, owner, marker, status in (
            (self.main, "test-owner", "first result.json", 0),
            (self.linked, "build-owner", "second result.json", 7),
        ):
            with self.subTest(owner=owner, status=status):
                run = self.cli(worktree, "reserve-port", "--owner", owner)
                result = self.invoke(
                    worktree, "run-with-closeout", "--id", run["id"], "--token", "-", "--",
                    sys.executable, "-B", "-c", workload, marker, run["port"], owner, status,
                    input=run["token"] + "\nprivate stdin\n",
                )
                self.assertEqual(result.returncode, status, result.stderr)
                report = json.loads(result.stdout)
                self.assertEqual(report["run_id"], run["id"])
                self.assertEqual(report["workload"]["exit_code"], status)
                self.assertTrue(report["closeout"]["released"])
                self.assertIn(owner, result.stderr)
                self.assertNotIn(run["token"], result.stdout + result.stderr)
                self.assertEqual(
                    json.loads((worktree / marker).read_text(encoding="utf-8")),
                    [str(worktree.resolve()), run["port"], owner, ""],
                )
                self.assertEqual(
                    [row["id"] for row in self.cli(self.linked, "status")["runs"]],
                    [keep["id"]],
                )
        self.cli(self.linked, "release-port", "--token", keep["token"])

    def test_run_with_closeout_rejects_invalid_ownership_or_flags_before_work(self):
        first = self.cli(self.main, "reserve-port", "--owner", "first")
        second = self.cli(self.linked, "reserve-port", "--owner", "second")
        marker = self.linked / "must not run"
        argv = ("--", sys.executable, "-B", "-c", "from pathlib import Path; Path('must not run').touch()")
        for run_id, token, flags, suffix in (
            (first["id"], second["token"], (), argv),
            (first["id"], first["token"], ("--cleanup-docker",), argv),
            (first["id"], first["token"], ("--confirm",), argv),
            (first["id"], first["token"], ("--cleanup-docker", "--confirm"), argv),
            (first["id"], first["token"], (), argv[1:]),
        ):
            with self.subTest(run_id=run_id, flags=flags):
                result = self.invoke(
                    self.linked, "run-with-closeout", "--id", run_id, "--token", "-", *flags, *suffix,
                    input=token + "\n",
                )
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertNotIn(token, result.stdout + result.stderr)
                self.assertFalse(marker.exists())
        self.assertEqual(
            {row["id"] for row in self.cli(self.main, "status")["runs"]},
            {first["id"], second["id"]},
        )

    def test_run_with_closeout_reports_launch_failure_and_releases_idle_run(self):
        run = self.cli(self.main, "reserve-port", "--owner", "launch-owner")
        result = self.invoke(
            self.linked, "run-with-closeout", "--id", run["id"], "--token", "-", "--",
            self.linked / "nonexistent-workload",
            input=run["token"] + "\n",
        )
        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(result.stdout)
        self.assertIsNone(report["workload"]["exit_code"])
        self.assertTrue(report["workload"]["error"])
        self.assertTrue(report["closeout"]["released"])
        self.assertEqual(self.cli(self.main, "status")["runs"], [])

    def test_run_with_closeout_reports_blocked_release_and_keeps_original_exit(self):
        run = self.cli(self.linked, "reserve-port", "--owner", "occupied-owner")
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as occupying:
            occupying.bind(("127.0.0.1", run["port"]))
            occupying.listen()
            for code in (0, 9):
                with self.subTest(code=code):
                    result = self.invoke(
                        self.main, "run-with-closeout", "--id", run["id"], "--token", "-", "--",
                        sys.executable, "-B", "-c", f"raise SystemExit({code})",
                        input=run["token"] + "\n",
                    )
                    self.assertEqual(result.returncode, code or 1, result.stderr)
                    report = json.loads(result.stdout)
                    self.assertEqual(report["workload"]["exit_code"], code)
                    self.assertFalse(report["closeout"]["released"])
                    self.assertTrue(report["closeout"]["error"])
                    self.assertFalse(self.cli(self.linked, "inspect-run", "--id", run["id"])["port_available"])
        self.cli(self.main, "release-port", "--token", run["token"])
        self.assertEqual(self.cli(self.linked, "status")["runs"], [])
