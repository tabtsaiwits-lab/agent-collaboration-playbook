
"""Inspect and remove exact, disposable Docker resources for a recorded run."""

import json
import os
import re
import subprocess


class DockerError(RuntimeError):
    """Docker did not establish that the operation was safe to continue."""


_REPO_LABEL = "io.agent-playbook.repo"
_RUN_LABEL = "io.agent-playbook.run"
_KINDS = {"container": "containers", "network": "networks", "volume": "volumes"}
_CONTEXT_OVERRIDES = {
    "DOCKER_HOST",
    "DOCKER_CONTEXT",
    "DOCKER_TLS",
    "DOCKER_TLS_VERIFY",
    "DOCKER_CERT_PATH",
    "DOCKER_API_VERSION",
}


def _docker(context, *args, host=None):
    route = ["--context", context] if host is None else ["--host", host]
    env = {key: value for key, value in os.environ.items() if key.upper() not in _CONTEXT_OVERRIDES}
    command = " ".join(args[:2])
    try:
        result = subprocess.run(
            ["docker", *route, *args],
            capture_output=True,
            encoding="utf-8",
            env=env,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired, UnicodeError) as exc:
        raise DockerError(f"Cannot verify Docker {command}: {exc}") from exc
    if result.returncode:
        detail = result.stderr.strip().splitlines()
        message = detail[0][:400] if detail else f"exit {result.returncode}"
        raise DockerError(f"Docker {command} failed: {message}")
    return result.stdout.strip()


def _one_object(output):
    try:
        data = json.loads(output)
    except json.JSONDecodeError as exc:
        raise DockerError("Docker did not return valid inspect JSON") from exc
    if not isinstance(data, list) or len(data) != 1 or not isinstance(data[0], dict):
        raise DockerError("Docker inspect did not identify exactly one object")
    return data[0]


def _verified_text(value):
    return isinstance(value, str) and bool(value) and not any(c.isspace() or c == "\0" for c in value)


def docker_identity(context):
    """Return the explicit context, its resolved endpoint and the live engine ID."""
    if not isinstance(context, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.+-]*", context):
        raise DockerError("An explicit Docker context is required")
    data = _one_object(_docker(context, "context", "inspect", "--", context))
    try:
        endpoint = data["Endpoints"]["docker"]["Host"]
    except (KeyError, TypeError) as exc:
        raise DockerError("Docker context endpoint is unknown") from exc
    if data.get("Name") != context or not _verified_text(endpoint):
        raise DockerError("Docker context endpoint is unknown")
    engine = _docker(context, "info", "--format", "{{.ID}}")
    if not _verified_text(engine) or engine == "<no value>":
        raise DockerError("Docker engine ID is unknown")
    return {"context": context, "endpoint": endpoint, "engine": engine}


def _local_cleanup_host(identity):
    endpoint = identity.get("endpoint") if isinstance(identity, dict) else None
    if _verified_text(endpoint) and (
        re.fullmatch(r"unix:///(?!/)[^\\%?#]+", endpoint)
        or re.fullmatch(r"npipe:////\./pipe/[A-Za-z0-9_.-]+", endpoint)
    ):
        return endpoint
    raise DockerError("Docker cleanup requires a pinned local Unix socket or Windows named pipe")


def _check_identity(identity, *, host=None):
    if not isinstance(identity, dict) or set(identity) != {"context", "endpoint", "engine"}:
        raise DockerError("Recorded Docker identity is incomplete")
    context = identity["context"]
    if docker_identity(context) != identity:
        raise DockerError("Docker context, endpoint or engine changed")
    if host is not None:
        if host != identity["endpoint"]:
            raise DockerError("Pinned Docker endpoint changed")
        engine = _docker(context, "info", "--format", "{{.ID}}", host=host)
        if engine != identity["engine"]:
            raise DockerError("Pinned Docker engine changed")
    return context


def _resource_names(context, kind, run=None, *, host=None):
    args = ["--quiet"]
    if kind == "container":
        args.append("--all")
    if kind != "volume":
        args.append("--no-trunc")
    if run is not None:
        args.extend(["--filter", f"label={_RUN_LABEL}={run}"])
    names = _docker(context, kind, "ls", *args, host=host).splitlines()
    pattern = r"[A-Za-z0-9][A-Za-z0-9_.-]*" if kind == "volume" else r"[a-f0-9]{64}"
    if len(set(names)) != len(names) or any(not re.fullmatch(pattern, name) for name in names):
        raise DockerError(f"Docker returned ambiguous {kind} identifiers")
    return names


def _inspect(context, kind, name, *, host=None):
    resource = _one_object(_docker(context, kind, "inspect", "--", name, host=host))
    if resource.get("Name" if kind == "volume" else "Id") != name:
        raise DockerError(f"Docker {kind} identity changed")
    return resource


def _container_active(container):
    state = container.get("State")
    if not isinstance(state, dict) or not isinstance(state.get("Running"), bool):
        raise DockerError("Docker container running state is unknown")
    return (
        state["Running"]
        or state.get("Paused", False)
        or state.get("Restarting", False)
        or state.get("Status") not in ("created", "exited", "dead")
    )


def _snapshot(identity, labels, *, host=None):
    if (
        not isinstance(labels, dict)
        or set(labels) != {_REPO_LABEL, _RUN_LABEL}
        or not all(_verified_text(value) for value in labels.values())
    ):
        raise DockerError("Exact repository and run labels are required")
    context = _check_identity(identity, host=host)
    resources = {kind: {} for kind in _KINDS}
    for kind in resources:
        for name in _resource_names(context, kind, labels[_RUN_LABEL], host=host):
            resource = _inspect(context, kind, name, host=host)
            source = resource.get("Config") if kind == "container" else resource
            actual = source.get("Labels") if isinstance(source, dict) else None
            if not isinstance(actual, dict) or any(actual.get(key) != value for key, value in labels.items()):
                raise DockerError(f"Docker {kind} labels do not match the recorded run")
            resources[kind][name] = resource
    _check_identity(identity, host=host)
    return resources


def _status(resources):
    result = {plural: list(resources[kind]) for kind, plural in _KINDS.items()}
    result["running"] = [
        name for name, container in resources["container"].items() if _container_active(container)
    ]
    return result


def docker_status(identity, labels):
    """Return inspected run resources. An unavailable check raises instead of reporting empty."""
    return _status(_snapshot(identity, labels))


def _check_dependencies(context, resources, *, host):
    owned = set(resources["container"])
    networks = resources["network"]
    volumes = resources["volume"]
    if any(_container_active(item) for item in resources["container"].values()):
        raise DockerError("The run has a running or unsettled Docker container")
    network_names = set()
    for network in networks.values():
        endpoints = network.get("Containers")
        name = network.get("Name")
        if network.get("Scope") != "local" or not isinstance(endpoints, dict) or not _verified_text(name):
            raise DockerError("Docker network attachment state or ownership scope is unknown")
        if set(endpoints) - owned:
            raise DockerError("The run Docker network has an endpoint from another container")
        network_names.add(name)
    if any(item.get("Scope") != "local" or not _verified_text(item.get("CreatedAt")) for item in volumes.values()):
        raise DockerError("The Docker volume's scope or creation identity is unknown")
    if not (networks or volumes):
        return
    for container_id in _resource_names(context, "container", host=host):
        if container_id in owned:
            continue
        container = _inspect(context, "container", container_id, host=host)
        mounts = container.get("Mounts")
        settings = container.get("NetworkSettings")
        attached = settings.get("Networks") if isinstance(settings, dict) else None
        if volumes:
            if not isinstance(mounts, list) or any(
                not isinstance(mount, dict)
                or not _verified_text(mount.get("Type"))
                or (mount["Type"] == "volume" and not _verified_text(mount.get("Name")))
                for mount in mounts
            ):
                raise DockerError("Docker volume usage is unknown")
            if any(mount.get("Type") == "volume" and mount.get("Name") in volumes for mount in mounts):
                raise DockerError("The run Docker volume is used by another container")
        if networks:
            if not isinstance(attached, dict) or any(not isinstance(item, dict) for item in attached.values()):
                raise DockerError("Docker network usage is unknown")
            if any(name in network_names or item.get("NetworkID") in networks for name, item in attached.items()):
                raise DockerError("The run Docker network is used by another container")


def _check_remaining(before, after):
    for kind in _KINDS:
        if before[kind].keys() != after[kind].keys():
            raise DockerError("Docker run inventory changed during cleanup")
    for name, volume in before["volume"].items():
        current = after["volume"][name]
        if any(volume.get(key) != current.get(key) for key in ("CreatedAt", "Driver", "Mountpoint", "Scope")):
            raise DockerError("Docker volume identity changed during cleanup")


def docker_cleanup(identity, labels, check_idle):
    """Remove exact disposable resources through the recorded local endpoint."""
    host = _local_cleanup_host(identity)
    check_idle()
    remaining = _snapshot(identity, labels, host=host)
    context = identity["context"]
    _check_dependencies(context, remaining, host=host)
    for kind in _KINDS:
        for name in list(remaining[kind]):
            check_idle()
            current = _snapshot(identity, labels, host=host)
            _check_remaining(remaining, current)
            _check_dependencies(context, current, host=host)
            check_idle()
            _check_identity(identity, host=host)
            _docker(context, kind, "rm", "--", name, host=host)
            del remaining[kind][name]
    check_idle()
    result = _status(_snapshot(identity, labels, host=host))
    if any(result.values()):
        raise DockerError("Docker run still has resources after cleanup")
    return result
