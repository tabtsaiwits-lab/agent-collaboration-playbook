
from contextlib import redirect_stderr, redirect_stdout
import importlib
import importlib.util
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


MODULE_PATH = Path(__file__).resolve().parents[1] / "tools" / "coordination_docker.py"
CONTAINER = "a" * 64
NETWORK = "b" * 64
FOREIGN = "c" * 64
VOLUME = "agent-fixture-volume"
CREATED = "2026-01-01T00:00:00Z"
LABELS = {"io.agent-playbook.repo": "repo-id", "io.agent-playbook.run": "run-id"}
IDENTITY = {
    "context": "fixture",
    "endpoint": "npipe:////./pipe/dockerDesktopLinuxEngine",
    "engine": "fixture-engine",
}


class FakeDocker:
    def __init__(self):
        self.engine = IDENTITY["engine"]
        self.endpoint = IDENTITY["endpoint"]
        self.pinned_endpoint = IDENTITY["endpoint"]
        self.pinned_engine = IDENTITY["engine"]
        self.retarget_before_rm = False
        self.volume_inspections = 0
        self.replace_at_volume_inspection = None
        self.replacement = {
            "Name": VOLUME,
            "CreatedAt": "2026-01-02T00:00:00Z",
            "Scope": "local",
            "Labels": {"io.agent-playbook.repo": "other-repo", "io.agent-playbook.run": "other-run"},
        }
        self.foreign_removed = []
        self.removal_routes = []
        self.resources = {
            "container": {
                CONTAINER: {
                    "Id": CONTAINER,
                    "Created": CREATED,
                    "Config": {"Labels": dict(LABELS)},
                    "State": {"Running": False, "Status": "exited"},
                    "NetworkSettings": {"Networks": {"fixture": {"NetworkID": NETWORK}}},
                }
            },
            "network": {
                NETWORK: {
                    "Id": NETWORK,
                    "Created": CREATED,
                    "Scope": "local",
                    "Name": "fixture",
                    "Labels": dict(LABELS),
                    "Containers": {},
                }
            },
            "volume": {},
        }
        self.removed = []

    def add_volume(self, labels=LABELS):
        volume = {"Name": VOLUME, "CreatedAt": CREATED, "Scope": "local", "Labels": dict(labels)}
        self.resources["volume"][VOLUME] = volume
        return volume

    def run(self, args, **kwargs):
        route = args[1:3]
        named = route == ["--context", "fixture"]
        pinned = route == ["--host", self.pinned_endpoint]
        if args[0] != "docker" or not (named or pinned):
            raise AssertionError(args)
        if {"DOCKER_HOST", "DOCKER_CONTEXT"} & kwargs["env"].keys():
            raise AssertionError("Inherited Docker endpoint overrides")
        tail = args[3:]
        category = tail[0]
        if category == "context":
            result = json.dumps([{"Name": "fixture", "Endpoints": {"docker": {"Host": self.endpoint}}}])
        elif category == "info":
            result = self.pinned_engine if pinned else self.engine
        elif tail[1] == "ls":
            names = self.resources[category]
            if "--filter" in tail:
                key, value = tail[tail.index("--filter") + 1].removeprefix("label=").split("=", 1)
                names = {
                    name: item for name, item in names.items()
                    if item.get("Labels", item.get("Config", {}).get("Labels", {})).get(key) == value
                }
            result = "\n".join(names)
        elif tail[1] == "inspect":
            result = json.dumps([self.resources[category][name] for name in tail[tail.index("--") + 1:]])
            if category == "volume":
                self.volume_inspections += 1
                if self.volume_inspections == self.replace_at_volume_inspection:
                    self.resources["volume"][VOLUME] = self.replacement
        elif tail[1] == "rm":
            if tail[2] != "--" or len(tail) != 4:
                raise AssertionError("Expected one exact resource and no force flag")
            name = tail[3]
            if self.retarget_before_rm:
                self.endpoint = "npipe:////./pipe/other"
                self.engine = "other-engine"
                self.retarget_before_rm = False
            self.removal_routes.append(route)
            if named and self.endpoint != self.pinned_endpoint:
                self.foreign_removed.append((category, name))
            else:
                del self.resources[category][name]
                self.removed.append((category, name))
            result = name
        else:
            raise AssertionError(tail)
        return subprocess.CompletedProcess(args, 0, result + "\n", "")


class CleanupTests(unittest.TestCase):
    def setUp(self):
        self.fake = FakeDocker()
        self.assertTrue(MODULE_PATH.is_file(), "Docker coordination module is missing")
        spec = importlib.util.spec_from_file_location("coordination_docker", MODULE_PATH)
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)

    def cleanup(self, check_idle, identity=IDENTITY):
        with patch.object(self.module.subprocess, "run", self.fake.run):
            return self.module.docker_cleanup(identity, LABELS, check_idle)

    def test_volume_replacement_after_last_inspect_preserves_volume_and_run(self):
        with patch.object(sys, "path", [str(MODULE_PATH.parent), *sys.path]):
            coordination = importlib.import_module("coordination")
        real_run = subprocess.run
        git_env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}

        # A replacement immediately after the first inspect tests preflight. The second
        # inspect also covers a recheck followed by deletion in implementations that retry.
        for inspect_number in (1, 2):
            with self.subTest(inspect_number=inspect_number), tempfile.TemporaryDirectory() as worktree:
                init = real_run(["git", "init", "--quiet", worktree], capture_output=True, text=True, env=git_env)
                self.assertEqual(init.returncode, 0, init.stderr)
                store = coordination.Store(worktree)
                run = store.reserve_port("original owner", 0)
                bound = store.bind_run(run["token"], 123, IDENTITY)
                fake = FakeDocker()
                fake.resources["container"].clear()
                fake.resources["network"].clear()
                original_volume = fake.add_volume(coordination.run_labels(run, store.repo_id))
                fake.replace_at_volume_inspection = inspect_number

                def dispatch(command, **kwargs):
                    if command[0] == "docker":
                        return fake.run(command, **kwargs)
                    return real_run(command, **kwargs)

                argv = ["coordination.py", "--repo", worktree, "cleanup", "--id", run["id"],
                        "--token", "-", "--confirm"]
                stdout, stderr = StringIO(), StringIO()
                with (
                    patch.object(subprocess, "run", dispatch),
                    patch.object(coordination, "process_state", return_value="exited"),
                    patch.object(sys, "argv", argv),
                    patch.object(sys, "stdin", StringIO(run["token"] + "\n")),
                    redirect_stdout(stdout), redirect_stderr(stderr),
                ):
                    result = coordination.main()

                self.assertGreaterEqual(fake.volume_inspections, 1)
                expected_volume = fake.replacement if fake.volume_inspections >= inspect_number else original_volume
                self.assertEqual(fake.resources["volume"].get(VOLUME), expected_volume)
                self.assertEqual(fake.removed, [])
                self.assertEqual(result, 1)
                self.assertEqual(stdout.getvalue(), "")
                self.assertIn("original owner", stderr.getvalue())
                self.assertIn(VOLUME, stderr.getvalue())
                self.assertIn("run reservation was kept", stderr.getvalue())
                self.assertEqual(store.get_run(run["id"]), bound)

    def test_stopped_matching_resources_only(self):
        checks = []
        self.fake.resources["volume"][VOLUME] = self.fake.replacement
        with patch.dict(os.environ, {"DOCKER_HOST": "unexpected", "DOCKER_CONTEXT": "unexpected"}):
            result = self.cleanup(lambda: checks.append(True))
        self.assertEqual(result, {"containers": [], "networks": [], "volumes": [], "running": []})
        self.assertEqual(self.fake.removed, [("container", CONTAINER), ("network", NETWORK)])
        self.assertEqual(self.fake.removal_routes, [["--host", IDENTITY["endpoint"]]] * 2)
        self.assertEqual(self.fake.resources["volume"][VOLUME], self.fake.replacement)
        self.assertGreaterEqual(len(checks), 5)

    def test_context_retarget_at_remove_does_not_touch_foreign_engine(self):
        self.fake.retarget_before_rm = True
        with self.assertRaisesRegex(self.module.DockerError, "changed"):
            self.cleanup(lambda: None)
        self.assertEqual(self.fake.foreign_removed, [])
        self.assertEqual(self.fake.removed, [("container", CONTAINER)])
        self.assertEqual(self.fake.removal_routes, [["--host", IDENTITY["endpoint"]]])

    def test_pinned_host_engine_mismatch_preserves_everything(self):
        self.fake.pinned_engine = "other"
        with self.assertRaisesRegex(self.module.DockerError, "Pinned Docker engine changed"):
            self.cleanup(lambda: None)
        self.assertEqual(self.fake.removed, [])

    def test_unix_socket_is_a_supported_local_endpoint(self):
        endpoint = "unix:///var/run/docker.sock"
        self.fake.endpoint = self.fake.pinned_endpoint = endpoint
        result = self.cleanup(lambda: None, {**IDENTITY, "endpoint": endpoint})
        self.assertFalse(any(result.values()))
        self.assertEqual(self.fake.removal_routes, [["--host", endpoint]] * 2)

    def test_remote_cleanup_fails_closed(self):
        for endpoint in (
            "tcp://fixture.invalid:2376",
            "npipe:////other/pipe/docker_engine",
            "unix:////other/share/socket",
        ):
            with self.subTest(endpoint=endpoint):
                self.fake.endpoint = self.fake.pinned_endpoint = endpoint
                with self.assertRaisesRegex(self.module.DockerError, "pinned local"):
                    self.cleanup(lambda: None, {**IDENTITY, "endpoint": endpoint})
                self.assertEqual(self.fake.removed, [])

    def test_engine_mismatch_preserves_everything(self):
        self.fake.engine = "other"
        with self.assertRaisesRegex(self.module.DockerError, "changed"):
            self.cleanup(lambda: None)
        self.assertEqual(self.fake.removed, [])

    def test_matching_run_on_another_repo_preserves_everything(self):
        self.fake.resources["container"][CONTAINER]["Config"]["Labels"]["io.agent-playbook.repo"] = "other"
        with self.assertRaisesRegex(self.module.DockerError, "labels"):
            self.cleanup(lambda: None)
        self.assertEqual(self.fake.removed, [])

    def test_running_owned_container_preserves_everything(self):
        self.fake.resources["container"][CONTAINER]["State"] = {"Running": True, "Status": "running"}
        with self.assertRaisesRegex(self.module.DockerError, "running"):
            self.cleanup(lambda: None)
        self.assertEqual(self.fake.removed, [])

    def test_foreign_stopped_volume_user_preserves_everything(self):
        owned_volume = self.fake.add_volume()
        self.fake.resources["container"][FOREIGN] = {
            "Id": FOREIGN,
            "Config": {"Labels": {}},
            "Mounts": [{"Type": "volume", "Name": VOLUME}],
            "NetworkSettings": {"Networks": {}},
        }
        with self.assertRaisesRegex(self.module.DockerError, "original owner"):
            self.cleanup(lambda: None)
        self.assertEqual(self.fake.removed, [])
        self.assertEqual(self.fake.resources["volume"][VOLUME], owned_volume)

    def test_unknown_mount_metadata_preserves_everything(self):
        owned_volume = self.fake.add_volume()
        self.fake.resources["container"][FOREIGN] = {
            "Id": FOREIGN,
            "Config": {"Labels": {}},
            "Mounts": [{"Type": "volume"}],
            "NetworkSettings": {"Networks": {}},
        }
        with self.assertRaisesRegex(self.module.DockerError, "original owner"):
            self.cleanup(lambda: None)
        self.assertEqual(self.fake.removed, [])
        self.assertEqual(self.fake.resources["volume"][VOLUME], owned_volume)

    def test_foreign_network_user_preserves_everything(self):
        self.fake.resources["container"][FOREIGN] = {
            "Id": FOREIGN,
            "Config": {"Labels": {}},
            "NetworkSettings": {"Networks": {"fixture": {"NetworkID": NETWORK}}},
        }
        with self.assertRaisesRegex(self.module.DockerError, "network is used by another container"):
            self.cleanup(lambda: None)
        self.assertEqual(self.fake.removed, [])

    def test_supervisor_becomes_active_before_removal(self):
        checks = []

        def check_idle():
            checks.append(True)
            if len(checks) == 3:
                raise self.module.DockerError("Supervisor is active")

        with self.assertRaisesRegex(self.module.DockerError, "Supervisor is active"):
            self.cleanup(check_idle)
        self.assertEqual(self.fake.removed, [])

    def test_volume_name_reused_during_cleanup_preserves_everything(self):
        checks = []
        old_volume = self.fake.add_volume()
        del self.fake.resources["volume"][VOLUME]
        new_volume = {**old_volume, "CreatedAt": "2026-01-02T00:00:00Z"}

        def check_idle():
            checks.append(True)
            if len(checks) == 2:
                self.fake.resources["volume"][VOLUME] = new_volume

        with self.assertRaisesRegex(self.module.DockerError, "original owner"):
            self.cleanup(check_idle)
        self.assertEqual(self.fake.removed, [])
        self.assertEqual(self.fake.resources["volume"][VOLUME], new_volume)


if __name__ == "__main__":
    unittest.main()
