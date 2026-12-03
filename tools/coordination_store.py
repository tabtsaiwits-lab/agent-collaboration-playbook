"""SQLite claims for local worktrees that share a Git common directory."""

import hashlib
import json
import os
import secrets
import socket
import sqlite3
import subprocess
import sys
import time
import unicodedata
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath


class CoordinationError(RuntimeError):
    """The requested coordination operation could not be completed safely."""


def _digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _text(value, label):
    if not isinstance(value, str) or not value.strip() or "\0" in value:
        raise CoordinationError(f"{label} must be nonempty text")
    return value.strip()


def _proof(token):
    return _digest(_text(token, "token"))


def _expiry(now, ttl):
    if type(ttl) is not int or ttl <= 0:
        raise CoordinationError("lease duration must be a positive number of seconds")
    try:
        value = now + ttl
        _utc(value)
    except (OverflowError, OSError, ValueError) as exc:
        raise CoordinationError("lease duration is too large") from exc
    return value


def _utc(timestamp):
    return datetime.fromtimestamp(timestamp, timezone.utc).isoformat()


def _git_locations(worktree_path):
    try:
        requested = Path(worktree_path).resolve(strict=True)
        env = os.environ.copy()
        for name in (
            "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_IMPLICIT_WORK_TREE",
            "GIT_CONFIG", "GIT_CONFIG_COUNT", "GIT_CONFIG_PARAMETERS",
        ):
            env.pop(name, None)
        result = subprocess.run(
            ["git", "-C", str(requested), "rev-parse", "--path-format=absolute",
             "--show-toplevel", "--git-common-dir"],
            capture_output=True, encoding="utf-8", check=False, env=env, timeout=15,
        )
        lines = result.stdout.splitlines()
        if result.returncode or len(lines) != 2:
            raise CoordinationError(f"cannot locate the Git worktree at {requested}")
        root, common = (Path(line).resolve(strict=True) for line in lines)
        if not requested.is_relative_to(root) or not common.is_dir():
            raise CoordinationError("Git reported a worktree outside the requested location")
        return root, common
    except (OSError, RuntimeError, UnicodeError, subprocess.TimeoutExpired) as exc:
        if isinstance(exc, CoordinationError):
            raise
        raise CoordinationError(f"cannot resolve Git worktree: {exc}") from exc


def _bind(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        if os.name == "nt":
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        listener.bind(("127.0.0.1", port))
        return listener.getsockname()[1]


def port_available(port):
    """Probe this loopback TCP port without starting or stopping another process."""
    if type(port) is not int or not 1 <= port <= 65535:
        return False
    try:
        _bind(port)
    except OSError:
        return False
    return True


def _claim_dict(row):
    return {
        "id": row["id"], "owner": row["owner"], "worktree": row["worktree"],
        "paths": json.loads(row["paths"]), "contracts": json.loads(row["contracts"]),
        "expires_at": _utc(row["expires_at"]),
    }


def _paths_overlap(left, right):
    return left == right or left.startswith(right + "/") or right.startswith(left + "/")


class Store:
    """The shared registry for one local Git project."""

    def __init__(self, worktree_path):
        self.root, common = _git_locations(worktree_path)
        self.repo_id = _digest(os.path.normcase(str(common)))
        self.db_path = common / "agent-playbook-coordination.sqlite"

    @contextmanager
    def _db(self, *, write):
        if not write and not self.db_path.exists():
            yield None
            return
        location = str(self.db_path) if write else self.db_path.as_uri() + "?mode=ro"
        try:
            with closing(sqlite3.connect(location, uri=not write, timeout=15)) as database:
                database.row_factory = sqlite3.Row
                database.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                if write:
                    database.execute("""
                        CREATE TABLE IF NOT EXISTS claims (
                            id TEXT PRIMARY KEY, proof TEXT NOT NULL UNIQUE,
                            owner TEXT NOT NULL, worktree TEXT NOT NULL,
                            paths TEXT NOT NULL, contracts TEXT NOT NULL, expires_at REAL NOT NULL
                        )
                    """)
                    database.execute("""
                        CREATE TABLE IF NOT EXISTS runs (
                            id TEXT PRIMARY KEY, proof TEXT NOT NULL UNIQUE,
                            owner TEXT NOT NULL, worktree TEXT NOT NULL, created_at REAL NOT NULL,
                            port INTEGER NOT NULL UNIQUE, pid INTEGER, docker TEXT
                        )
                    """)
                elif not database.execute(
                    "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'runs'"
                ).fetchone():
                    yield None
                    return
                yield database
                database.commit()
        except (sqlite3.Error, OSError) as exc:
            raise CoordinationError(f"cannot use the coordination database: {exc}") from exc

    def _path(self, value):
        value = _text(value, "path").replace("\\", "/")
        parts = Path(value).parts
        if (not parts or value.startswith("/") or PureWindowsPath(value).drive
                or ".." in parts or parts[0].casefold() == ".git"
                or (os.name == "nt" and any(":" in part or part.endswith((" ", ".")) for part in parts))):
            raise CoordinationError(f"expected a Git-relative file or directory: {value}")
        target = self.root.joinpath(*parts)
        try:
            resolved = target.resolve()
            if not resolved.is_relative_to(self.root) or resolved != target:
                raise CoordinationError(f"claim path uses a symlink or junction: {value}")
        except (OSError, RuntimeError) as exc:
            if isinstance(exc, CoordinationError):
                raise
            raise CoordinationError(f"cannot resolve claim path: {value}") from exc
        key = os.path.normcase(Path(*parts).as_posix()).replace("\\", "/")
        if sys.platform == "darwin":
            return unicodedata.normalize("NFC", key).casefold()
        return key

    @staticmethod
    def _owned_row(database, table, token):
        if database is None:
            raise CoordinationError("unknown or inactive coordination token")
        row = database.execute(f"SELECT * FROM {table} WHERE proof = ?", (_proof(token),)).fetchone()
        if row is None:
            raise CoordinationError("unknown or inactive coordination token")
        return row

    def status(self):
        with self._db(write=False) as database:
            claims, runs = [], []
            if database is not None:
                claims = [_claim_dict(row) for row in database.execute(
                    "SELECT * FROM claims WHERE expires_at > ? ORDER BY owner, id", (time.time(),)
                )]
                runs = [self._run_dict(row) for row in database.execute("SELECT * FROM runs ORDER BY port")]
        return {"db_path": str(self.db_path), "repo_id": self.repo_id, "claims": claims, "runs": runs}

    def claim(self, owner, paths, contracts, ttl):
        owner = _text(owner, "owner")
        paths = sorted(set(map(self._path, paths)))
        contracts = sorted({" ".join(_text(key, "contract").casefold().split()) for key in contracts})
        if not paths and not contracts:
            raise CoordinationError("claim at least one path or contract")
        token, claim_id = "coord-" + secrets.token_urlsafe(32), secrets.token_hex(16)
        with self._db(write=True) as database:
            now = time.time()
            expires = _expiry(now, ttl)
            database.execute("DELETE FROM claims WHERE expires_at <= ?", (now,))
            for row in database.execute("SELECT * FROM claims"):
                other_paths = json.loads(row["paths"])
                path_hits = [path for path in paths if any(_paths_overlap(path, other) for other in other_paths)]
                contract_hits = set(contracts).intersection(json.loads(row["contracts"]))
                hits = path_hits + sorted(contract_hits)
                if hits:
                    raise CoordinationError(f"resource already held by {row['owner']}: {', '.join(hits)}")
            database.execute(
                "INSERT INTO claims VALUES (?, ?, ?, ?, ?, ?, ?)",
                (claim_id, _proof(token), owner, str(self.root), json.dumps(paths), json.dumps(contracts), expires),
            )
        return {
            "id": claim_id, "token": token, "owner": owner, "worktree": str(self.root),
            "paths": paths, "contracts": contracts, "expires_at": _utc(expires),
        }

    def _active_claim(self, database, token, now):
        row = self._owned_row(database, "claims", token)
        if row["expires_at"] <= now:
            raise CoordinationError("claim expired; acquire a new claim before editing")
        return row

    def renew(self, token, ttl):
        with self._db(write=True) as database:
            now = time.time()
            row = self._active_claim(database, token, now)
            expires = _expiry(now, ttl)
            database.execute("UPDATE claims SET expires_at = ? WHERE id = ?", (expires, row["id"]))
            return {**_claim_dict(row), "expires_at": _utc(expires)}

    def release(self, token):
        with self._db(write=True) as database:
            row = self._active_claim(database, token, time.time())
            database.execute("DELETE FROM claims WHERE id = ?", (row["id"],))
            return {**_claim_dict(row), "released": True}

    def _run_dict(self, row):
        return {
            "id": row["id"], "owner": row["owner"], "worktree": row["worktree"],
            "repo_id": self.repo_id, "port": row["port"], "pid": row["pid"],
            "docker": json.loads(row["docker"]) if row["docker"] is not None else None,
            "created_at": _utc(row["created_at"]),
        }

    @staticmethod
    def _choose_port(database, preferred_port):
        reserved = {row[0] for row in database.execute("SELECT port FROM runs")}
        if preferred_port not in reserved and port_available(preferred_port):
            return preferred_port
        try:
            for _ in range(64):
                port = _bind(0)
                if port not in reserved:
                    return port
        except OSError as exc:
            raise CoordinationError(f"cannot probe a free loopback TCP port: {exc}") from exc
        raise CoordinationError("no unreserved loopback TCP port found")

    def reserve_port(self, owner, preferred_port):
        owner = _text(owner, "owner")
        if type(preferred_port) is not int or not 0 <= preferred_port <= 65535:
            raise CoordinationError("preferred port must be from 0 through 65535")
        token, run_id = "coord-" + secrets.token_urlsafe(32), secrets.token_hex(16)
        with self._db(write=True) as database:
            port = self._choose_port(database, preferred_port)
            database.execute(
                "INSERT INTO runs VALUES (?, ?, ?, ?, ?, ?, NULL, NULL)",
                (run_id, _proof(token), owner, str(self.root), time.time(), port),
            )
            row = self._owned_row(database, "runs", token)
            return {**self._run_dict(row), "token": token}

    def get_run(self, run_id):
        with self._db(write=False) as database:
            row = None if database is None else database.execute(
                "SELECT * FROM runs WHERE id = ?", (run_id,)
            ).fetchone()
            if row is None:
                raise CoordinationError("unknown active run")
            return self._run_dict(row)

    def owned_run(self, token):
        with self._db(write=False) as database:
            return self._run_dict(self._owned_row(database, "runs", token))

    def bind_run(self, token, pid, docker_identity):
        if type(pid) is not int or pid <= 0:
            raise CoordinationError("supervisor PID must be a positive integer")
        try:
            docker = json.dumps(docker_identity, sort_keys=True) if docker_identity is not None else None
        except (TypeError, ValueError) as exc:
            raise CoordinationError("invalid Docker identity") from exc
        with self._db(write=True) as database:
            row = self._owned_row(database, "runs", token)
            if row["pid"] is not None and (row["pid"], row["docker"]) != (pid, docker):
                raise CoordinationError("run already bound to a different supervisor or Docker identity")
            database.execute("UPDATE runs SET pid = ?, docker = ? WHERE id = ?", (pid, docker, row["id"]))
            return self._run_dict(self._owned_row(database, "runs", token))

    def release_run(self, token, expected):
        """Retire only the exact run snapshot the caller verified."""
        with self._db(write=True) as database:
            row = self._owned_row(database, "runs", token)
            current = self._run_dict(row)
            if current != expected:
                raise CoordinationError("run changed during verification; recheck before releasing")
            database.execute("DELETE FROM runs WHERE id = ?", (row["id"],))
            return {**current, "released": True}
