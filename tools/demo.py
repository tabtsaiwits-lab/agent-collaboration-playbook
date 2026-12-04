"""Try contract coordination with two linked worktrees in a temporary repository."""

import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


COORDINATION = Path(__file__).resolve().with_name("coordination.py")
CONTRACT = "GET /api/items/{id}"


class DemoError(RuntimeError):
    """A demo step could not verify its expected outcome."""


def run(command, cwd, env, action, *, stdin=None):
    try:
        return subprocess.run(
            command, cwd=cwd, env=env, input=stdin, capture_output=True,
            encoding="utf-8", errors="replace", timeout=30,
        )
    except FileNotFoundError:
        raise DemoError(f"{action} could not start. Check that Git and Python are available.") from None
    except (OSError, subprocess.TimeoutExpired):
        raise DemoError(f"{action} could not complete.") from None


def git(repo, env, *args):
    result = run(["git", *args], repo, env, f"Git {args[0]}")
    if result.returncode:
        raise DemoError(f"Git {args[0]} failed (exit {result.returncode}).")


def coordinate(worktree, env, *args, stdin=None):
    command = [sys.executable, "-B", str(COORDINATION), "--repo", str(worktree), *args]
    return run(command, worktree, env, f"Coordination {args[0]}", stdin=stdin)


def read_result(result, action):
    if result.returncode:
        raise DemoError(f"{action} failed (exit {result.returncode}).")
    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError:
        raise DemoError(f"{action} returned invalid JSON.") from None
    if not isinstance(data, dict):
        raise DemoError(f"{action} returned an unexpected result.")
    return data


def status(worktree, env, expected_db):
    data = read_result(coordinate(worktree, env, "status"), "Read the shared registry")
    db_path = data.get("db_path")
    if not isinstance(db_path, str) or Path(db_path).resolve() != expected_db:
        raise DemoError("A worktree did not use the temporary shared registry.")
    return data


def claim(worktree, env, owner):
    return coordinate(worktree, env, "claim", "--owner", owner, "--contract", CONTRACT)


def confirm_claim(result, worktree, owner):
    data = read_result(result, f"{owner} claim")
    location = data.get("worktree")
    token = data.get("token")
    if (data.get("owner") != owner or not isinstance(location, str) or Path(location) != worktree
            or data.get("contracts") != [CONTRACT.lower()] or not data.get("id")
            or not isinstance(token, str) or not token):
        raise DemoError(f"{owner} did not receive the expected contract claim.")
    return data


def release(worktree, env, held_claim):
    result = coordinate(worktree, env, "release", "--token", "-", stdin=held_claim["token"] + "\n")
    data = read_result(result, f"{held_claim['owner']} release")
    if data.get("released") is not True or data.get("id") != held_claim["id"]:
        raise DemoError("The release did not confirm the expected claim.")


def demonstrate(workspace):
    git_config = workspace / "empty-git-config"
    git_config.touch()
    # Keep this run independent of inherited repository paths, Git configuration, and hooks.
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith("GIT_")}
    env.update(
        GIT_CONFIG_GLOBAL=str(git_config),
        GIT_CONFIG_NOSYSTEM="1",
        GIT_AUTHOR_NAME="Playbook Demo",
        GIT_AUTHOR_EMAIL="demo@example.invalid",
        GIT_COMMITTER_NAME="Playbook Demo",
        GIT_COMMITTER_EMAIL="demo@example.invalid",
    )

    repo = workspace / "project"
    repo.mkdir()
    git(repo, env, "init", "--quiet", "--template=")
    git(repo, env, "commit", "--quiet", "--allow-empty", "-m", "Initialize the demo")

    first, second = workspace / "agent-a", workspace / "agent-b"
    for worktree in (first, second):
        git(repo, env, "worktree", "add", "--quiet", "--detach", str(worktree), "HEAD")

    expected_db = repo / ".git" / "agent-playbook-coordination.sqlite"
    for worktree in (first, second):
        status(worktree, env, expected_db)

    first_claim = confirm_claim(claim(first, env, "Agent A"), first, "Agent A")
    print("1. Agent A acquired the shared contract.", flush=True)

    blocked = claim(second, env, "Agent B")
    expected_error = f"coordination: resource already held by Agent A: {CONTRACT.lower()}"
    if (blocked.returncode != 1 or blocked.stdout.strip()
            or blocked.stderr.splitlines()[-1:] != [expected_error]):
        raise DemoError("Agent B did not receive the expected conflict with Agent A.")
    print("2. Agent B was blocked by Agent A's claim.", flush=True)

    release(first, env, first_claim)
    print("3. Agent A released the shared contract.", flush=True)

    second_claim = confirm_claim(claim(second, env, "Agent B"), second, "Agent B")
    print("4. Agent B acquired the contract after release.", flush=True)

    release(second, env, second_claim)
    final = status(second, env, expected_db)
    if final.get("claims") != [] or final.get("runs") != []:
        raise DemoError("The temporary registry is not empty after release.")


def main():
    try:
        with TemporaryDirectory(prefix="playbook-demo-") as directory:
            demonstrate(Path(directory).resolve())
    except DemoError as error:
        print(f"Demo: {error}", file=sys.stderr)
        return 1
    except OSError:
        print("Demo: Could not create or remove the temporary workspace.", file=sys.stderr)
        return 1
    print("5. Agent B released the contract. The shared registry is clear.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
