# Resource Coordination and Conflict Resolution

When multiple agents are working or when an environment is shared, the coordinator identifies the resources and capacity the task needs, then decides whether to run work in parallel, isolate it, or queue it. The same process applies to a single-agent task that uses shared resources.

## Shared SQLite Registry

The repository includes a [SQLite coordination tool](../tools/coordination.py) that uses the Python standard library and requires Git and Python 3.9 or later. Docker inspection and cleanup also require a configured Docker CLI. Set `--repo` to the current linked worktree. Each worktree resolves the same Git common directory, where the tool stores its SQLite database locally, apart from source files.

Run these commands from a worktree in the project adopting the playbook. Replace `<playbook-path>` with the local playbook path. On Windows, you can use `py -3 -B` in place of `python -B`.

```sh
python -B "<playbook-path>/tools/coordination.py" --repo . status
python -B "<playbook-path>/tools/coordination.py" --repo . claim --owner feature-a --path src/items.py --contract "GET /api/items" --ttl 1800
python -B "<playbook-path>/tools/coordination.py" --repo . reserve-port --owner feature-a --preferred-port 8080
```

- **Files and contracts.** A claim succeeds or fails as a unit for all listed paths and contracts. All workers use consistent repository-relative paths and contract keys. A successful claim returns a token. Use `renew --token <token> --ttl <seconds>` to extend a valid claim and `release --token <token>` to let it go at closeout. When a claim expires, its token becomes invalid and another agent can claim it. Before taking over, inspect the original worktree and its uncommitted changes, and coordinate with the previous worker if it may still be active. The registry tracks ownership. Each agent is responsible for honoring it.
- **Test services.** `reserve-port` checks local IPv4 loopback TCP listeners and existing registrations. If the preferred port is taken, the command returns an available alternative and a new run ID. Launch the service on the returned port and verify the actual instance. If another process binds to it in the meantime, first check whether your own service started, then resolve the reservation or have the coordinator investigate. For a standalone service, register the live supervisor with `bind-run --token <token> --pid <local-supervisor-pid>`.
- **Interruptions and release.** Use `inspect-run --id <run-id>` to check the actual supervisor, port, and bound Docker resources. Retain the record while the process is running, the port is occupied, or a check is inconclusive. Once the service has exited and no objects remain, actively release it with `release-port --token <token>`. Service reservations are independent of file-claim expiration.
- **Docker cleanup.** For a Docker run, start the supervisor and record the context in the first binding with `bind-run --token <token> --pid <local-supervisor-pid> --docker-context <name>`. Do this before creating disposable resources. Apply both returned repo and run labels to all containers, networks, and volumes eligible for cleanup in this run. After an interruption, run `inspect-run` first. Only the original owner holding the token for that run may explicitly initiate cleanup with `cleanup --id <run-id> --token <token> --confirm`. The tool rechecks the Docker endpoint, engine, run labels, supervisor, and port, and performs cleanup through the pinned local Unix socket or Windows named pipe. Remote Docker contexts are available for inspection. The original owner must follow the remote environment's local rules for cleanup. Keep resources in place if the instance is still active or if labels or dependencies are unclear. The tool releases the run only after cleanup succeeds and the inventory is empty.
- **Proof of ownership.** The token authorizes operations on the associated resource. Status queries omit it. Use `--token -` to pass it through standard input and keep tokens out of public logs and dispatch records.

## 1. Identify Needs and Check Current State

| Resource | What to check before claiming it |
| --- | --- |
| Files, Git worktrees, branches | Repository, actual path, branch, baseline, existing changes, and writer. Assign one writer for shared contracts or files. |
| Agents, terminals, runners, quotas | Host, workspace, current session or run, available slots, concurrency limit, and approved cost. Dispatch only work that can be completed independently. |
| Ports, development services, test stacks | Host or runtime environment, address and port, process or service instance, workspace, owner, and run ID. Query actual usage on the host. |
| Containers, networks, databases, test data, external environments | Exact endpoint and environment, project or namespace, resource ID, data ownership, and allowed read, write, and cleanup scope. |

Keep the check timestamp and evidence with the dispatch brief. Check the coordination record first and the actual resource second. Mark the resource available only after verifying both. If permissions are missing, results conflict, or the instance identity is unclear, mark it as pending verification and work on an independent task or choose a verified alternative.

## 2. Reserve, Use, and Verify Identity

1. Use the existing worktree manager, scheduler, lock, or shared coordination record. A small team can have one coordinator approve its shared resources in sequence. If multiple coordinators are involved or writes span machines, use a shared mechanism everyone can consult and that prevents duplicate claims.
2. Record the proof of ownership or reservation ID, task and owner, complete resource identity, allowed use and access mode, deadline, resource limit, and current evidence. Confirm the target and allowed use for read-only or shared access as well. Claim exclusive resources before the worker starts any action that changes their state.
3. Recheck after reserving and immediately before use to catch races between reservation and startup. For ports and similar resources, let the actual service obtain an available resource from the system and report its binding, or verify that its binding succeeded. An unused port is a point-in-time observation.
4. Verify the instance identity after startup. Use process, container, or host records to confirm it belongs to the expected repository, workspace, and run. Use the actual URL or endpoint for verification. Confirm the instance identity in addition to checking its port or health response.
5. Reserve only the resources currently needed. When concurrency limits are reached, dependencies remain, or checks are incomplete, queue the task or work on something unaffected. If continued use is needed, renew before expiration with the same resource identity and proof of ownership, and update the record.

## 3. Handle Conflicts, Timeouts, and Uncertain State

- If a resource is occupied or reserved, prefer a different port, worktree, or isolated namespace, or queue the work. Update the dispatch brief and verification endpoint. Give shared write access to one owner while others continue independent work.
- If a reservation expired, a process lost contact, or a check failed, confirm the original owner, session, actual process, resources, and current users. Verify that the service has exited and the resources are free independently of the expiration time. Keep the reservation while the state is uncertain. Have the coordinator confirm an alternative if needed.
- To stop another owner's service, delete a shared resource, or take over a workspace, obtain the applicable authorization for the exact instance and scope. Record a concrete fallback and wait limit so other tasks can proceed.

## 4. Hand Off, Clean Up, and Release

1. Record the recipient, exact resource or run, reason, expiration, current state, and how to verify it. The recipient reads back the record, checks identity and authorization, then updates the shared record. Verify use, shutdown, and deletion permissions separately.
2. Before closeout, preserve verification evidence and confirm that no users or valid reservations remain. Stop or clean up reclaimable resources from this run as authorized. Check the endpoint, ID, owner, and live state again before cleanup, then verify the actual result.
3. Update the coordination record and release capacity after the resource is stopped or verified absent. If a resource is still running or its state cannot be verified, retain its record and set the next check. Confirm physical resources are free before closing their records. Tasks that claim only shared access may close their own claim once their use has ended. Keep the host service and its owner's resource record.

### Resource Record Template

```text
Resource and purpose (read-only, shared, or exclusive):
Resource identity (environment, target workspace, endpoint, or instance ID):
Task, owner, coordination method, and reservation ID:
Limit, start and expiration times, or next check:
Pre-use check (time, observed state, and evidence):
Identity after startup (run and actual endpoint):
Conflict and fallback:
Handoff (recipient, reason, expiration, permissions, and acceptance):
Release (proof of shutdown or absence, operator, and time):
```

### Example

Two agents need to run integration tests. One finds that a service is already listening on the planned port. The owner checks the existing service's run and owner, claims a separate service slot, and starts their own service on a new port. They confirm the new instance belongs to their worktree and run, then execute the tests. After testing, they stop their own run as authorized and release the slot once the new port has no listener. The other team can continue using the original service.
