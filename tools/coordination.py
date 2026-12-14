"""Coordinate claims and disposable service runs across local Git worktrees."""

import argparse
import ctypes
import json
import os
from pathlib import Path
import subprocess
import sys

from coordination_docker import (
    DockerError,
    docker_cleanup,
    docker_identity,
    docker_status,
    volume_cleanup_message,
)
from coordination_store import CoordinationError, Store, port_available
from resource_closeout import run_with_closeout


def process_state(pid):
    if pid is None:
        return "unregistered"
    if os.name == "nt":
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        open_process = kernel32.OpenProcess
        open_process.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        open_process.restype = wintypes.HANDLE
        wait = kernel32.WaitForSingleObject
        wait.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        wait.restype = wintypes.DWORD
        close = kernel32.CloseHandle
        close.argtypes = [wintypes.HANDLE]
        close.restype = wintypes.BOOL

        handle = open_process(0x00100000, False, pid)  # SYNCHRONIZE
        if not handle:
            if ctypes.get_last_error() == 87:  # ERROR_INVALID_PARAMETER: no such PID
                return "exited"
            raise CoordinationError(f"Cannot verify supervisor PID {pid}.")
        try:
            wait_status = wait(handle, 0)
            if wait_status == 0:
                return "exited"
            if wait_status == 258:  # WAIT_TIMEOUT: the process has not exited
                return "active"
            raise CoordinationError(f"Cannot verify supervisor PID {pid}.")
        finally:
            close(handle)

    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return "exited"
    except PermissionError as error:
        raise CoordinationError(f"Cannot verify supervisor PID {pid}.") from error
    return "active"


def run_labels(run, repo_id):
    return {"io.agent-playbook.repo": repo_id, "io.agent-playbook.run": run["id"]}


def idle_run(run):
    if process_state(run["pid"]) == "active":
        raise CoordinationError(f"Run {run['id']} still has an active supervisor.")
    if not port_available(run["port"]):
        raise CoordinationError(f"Run {run['id']} port {run['port']} is occupied or unavailable.")


def inspect_run(store, run):
    labels = run_labels(run, store.repo_id)
    resources = docker_status(run["docker"], labels) if run["docker"] else None
    return {
        **run,
        "labels": labels,
        "supervisor": process_state(run["pid"]),
        "port_available": port_available(run["port"]),
        "docker_resources": resources,
    }


def release_port(store, token):
    run = store.owned_run(token)
    idle_run(run)
    if run["docker"]:
        resources = docker_status(run["docker"], run_labels(run, store.repo_id))
        if resources["volumes"]:
            raise CoordinationError(volume_cleanup_message(resources["volumes"]))
        if resources["containers"] or resources["networks"]:
            raise CoordinationError("Docker resources remain. The original owner must approve cleanup for this exact run.")
    idle_run(run)
    return store.release_run(token, run)


def cleanup(store, args, token):
    run = store.owned_run(token)
    if run["id"] != args.id or not run["docker"] or run["pid"] is None:
        raise CoordinationError("Cleanup requires the original owner's token and this exact bound Docker run ID.")
    if not args.confirm:
        raise CoordinationError("The original owner must explicitly confirm cleanup for this run.")
    idle_run(run)
    remaining = docker_cleanup(run["docker"], run_labels(run, store.repo_id), lambda: idle_run(run))
    idle_run(run)
    if any(remaining[kind] for kind in ("containers", "networks", "volumes")):
        raise CoordinationError("Docker resources remain. The run reservation was kept.")
    return {"run": run["id"], "docker_resources": remaining, "release": store.release_run(token, run)}


def run_workload(store, args, token):
    run = store.owned_run(token)
    if run["id"] != args.id:
        raise CoordinationError("Workload closeout requires the token for this exact run ID.")
    if args.cleanup_docker != args.confirm:
        raise CoordinationError("Use --cleanup-docker and --confirm together to approve Docker cleanup.")
    if args.cleanup_docker and (not run["docker"] or run["pid"] is None):
        raise CoordinationError("Docker cleanup requires a bound Docker run and supervisor.")
    if len(args.workload) < 2 or args.workload[0] != "--" or not args.workload[1]:
        raise CoordinationError("Provide a workload command after --.")

    def work():
        try:
            result = subprocess.run(
                args.workload[1:],
                cwd=store.root,
                stdin=subprocess.DEVNULL,
                stdout=sys.stderr,
                check=False,
            )
        except OSError as error:
            return {"exit_code": None, "error": str(error)}
        return {"exit_code": result.returncode, "error": None}

    def closeout():
        try:
            outcome = cleanup(store, args, token) if args.cleanup_docker else release_port(store, token)
        except (CoordinationError, DockerError, OSError) as error:
            return {"released": False, "result": None, "error": str(error)}
        return {"released": True, "result": outcome, "error": None}

    workload, closeout_result = run_with_closeout(work, closeout)
    return {"run_id": run["id"], "workload": workload, "closeout": closeout_result}


def command_line():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=Path.cwd(), help="Path inside a local Git worktree")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status", help="Show claims and run reservations without their tokens")

    claim = commands.add_parser("claim", help="Claim files and contracts as a single transaction")
    claim.add_argument("--owner", required=True)
    claim.add_argument("--path", action="append", default=[])
    claim.add_argument("--contract", action="append", default=[])
    claim.add_argument("--ttl", type=int, default=1800, help="Lease duration in seconds")

    reserve = commands.add_parser("reserve-port", help="Reserve an available loopback TCP port")
    reserve.add_argument("--owner", required=True)
    reserve.add_argument("--preferred-port", type=int, default=0, help="Use 0 for an OS-selected port")
    inspect = commands.add_parser("inspect-run", help="Read actual supervisor, port and Docker state")
    inspect.add_argument("--id", required=True)

    def owned_command(name, help_text):
        command = commands.add_parser(name, help=help_text)
        command.add_argument("--token", required=True, help="Owner token, or - to read it from stdin")
        return command

    renew = owned_command("renew", "Extend the active lease")
    renew.add_argument("--ttl", type=int, default=1800)
    owned_command("release", "Release an active file or contract claim")
    bind = owned_command("bind-run", "Record the live supervisor PID and optional Docker context")
    bind.add_argument("--pid", type=int, required=True)
    bind.add_argument("--docker-context")
    owned_command("release-port", "Retire a run after confirming it is idle and has no Docker resources")
    remove = owned_command("cleanup", "Approve and clean up an exact inactive disposable Docker run")
    remove.add_argument("--id", required=True)
    remove.add_argument(
        "--confirm", action="store_true", help="Approve deletion of the exact run's labeled Docker containers and networks"
    )
    runner = owned_command("run-with-closeout", "Run a workload and close out its exact reservation")
    runner.add_argument("--id", required=True)
    runner.add_argument("--cleanup-docker", action="store_true", help="Request cleanup of the bound Docker run")
    runner.add_argument("--confirm", action="store_true", help="Approve cleanup of the exact Docker run")
    runner.add_argument("workload", nargs=argparse.REMAINDER, help="Workload argv after --")
    return parser.parse_args()


def execute(store, args):
    if args.command == "status":
        return store.status()
    if args.command == "claim":
        return store.claim(args.owner, args.path, args.contract, args.ttl)
    if args.command == "reserve-port":
        run = store.reserve_port(args.owner, args.preferred_port)
        return {**run, "labels": run_labels(run, store.repo_id)}
    if args.command == "inspect-run":
        return inspect_run(store, store.get_run(args.id))

    token = sys.stdin.readline().strip() if args.token == "-" else args.token
    if args.command == "renew":
        return store.renew(token, args.ttl)
    if args.command == "release":
        return store.release(token)
    if args.command == "bind-run":
        store.owned_run(token)
        if args.pid <= 0 or args.pid > 2147483647 or process_state(args.pid) != "active":
            raise CoordinationError("Provide a live local supervisor PID for this run.")
        identity = docker_identity(args.docker_context) if args.docker_context else None
        run = store.bind_run(token, args.pid, identity)
        return {**run, "labels": run_labels(run, store.repo_id)}
    if args.command == "release-port":
        return release_port(store, token)
    if args.command == "run-with-closeout":
        return run_workload(store, args, token)
    return cleanup(store, args, token)


def main():
    args = command_line()
    try:
        result = execute(Store(args.repo), args)
    except (CoordinationError, DockerError, OSError) as error:
        print(f"coordination: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    if args.command != "run-with-closeout":
        return 0
    code = result["workload"]["exit_code"]
    if code is None:
        return 1
    if code < 0:
        return 128 - code
    return code or int(not result["closeout"]["released"])


if __name__ == "__main__":
    sys.exit(main())
