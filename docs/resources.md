# Resource Coordination and Conflict Resolution

When multiple agents are working or when an environment is shared, the coordinator identifies the resources and capacity the task needs, then decides whether to run work in parallel, isolate it, or queue it. The same process applies to a single-agent task that uses shared resources.

## Shared SQLite Registry

The repository includes a [SQLite coordination tool](../tools/coordination.py) that uses the Python standard library and requires Git and Python 3.9 or later. Docker inspection and cleanup also require a configured Docker CLI. Set `--repo` to the current linked worktree. Each worktree resolves the same Git common directory, where the tool stores its SQLite database locally, apart from source files. Independent clones and machines use separate registries. Coordinate [shared test database writes](#shared-test-database-writes) through a common writer control.

Run these commands from a worktree in the project adopting the playbook. Replace `<playbook-path>` with the local playbook path. On Windows, you can use `py -3 -B` in place of `python -B`.

```sh
python -B "<playbook-path>/tools/coordination.py" --repo . status
python -B "<playbook-path>/tools/coordination.py" --repo . claim --owner feature-a --path src/items.py --contract "GET /api/items/{id}" --ttl 1800
python -B "<playbook-path>/tools/coordination.py" --repo . reserve-port --owner feature-a --preferred-port 8080
```

- **Files and contracts.** A claim succeeds or fails as a unit for all listed paths and contracts. Use consistent repository-relative paths and the [exact contract key assigned by Agent1](#contract-keys). A successful claim returns a token. Use `renew --token <token> --ttl <seconds>` to extend a valid claim and `release --token <token>` to let it go at closeout. When a claim expires, its token becomes invalid and another agent can claim it. Before taking over, inspect the original worktree and its uncommitted changes, and coordinate with the previous worker if it may still be active. The registry tracks ownership. Each agent is responsible for honoring it.
- **Test services.** `reserve-port` checks local IPv4 loopback TCP listeners and existing registrations. If the preferred port is taken, the command returns an available alternative and a new run ID. Launch the service on the returned port and verify the actual instance. If another process binds to it in the meantime, first check whether your own service started, then resolve the reservation or have the coordinator investigate. For a standalone service, register the live supervisor with `bind-run --token <token> --pid <local-supervisor-pid>`.
- **Interruptions and release.** Use `inspect-run --id <run-id>` to check the actual supervisor, port, and bound Docker resources. Retain the record while the process is running, the port is occupied, a [handoff is valid](#recover-an-interrupted-handoff), or a check is inconclusive. After the handoff ends, the service has exited, and no objects remain, actively release the run with `release-port --token <token>`. Service reservations are independent of file-claim expiration.
- **Docker cleanup.** For a Docker run, start the supervisor and record the context in the first binding with `bind-run --token <token> --pid <local-supervisor-pid> --docker-context <name>`. Do this before creating disposable resources. Apply both returned repo and run labels to all disposable containers, networks, and volumes created by the run. After an interruption, run `inspect-run` first. Only the original owner holding the token for that run may explicitly initiate cleanup with `cleanup --id <run-id> --token <token> --confirm`. The tool rechecks the Docker endpoint, engine, run labels, supervisor, and port. It removes eligible containers and networks by full ID through the pinned local Unix socket or Windows named pipe. Remote Docker contexts are available for inspection. Keep resources in place if the instance is still active or if labels or dependencies are unclear.
- **Volumes require original-owner action.** Docker's volume removal interface identifies volumes by name. A name can be reused after inspection, and this tool has no deletion-time identity check or exclusive control that prevents reuse. If preflight finds a run volume, cleanup leaves all resources and the run registration in place and reports the volume name for the original owner. If a run volume appears after preflight, cleanup stops further removals and keeps the run registration. The cleanup command leaves all volumes for the original owner. The original owner handles the volume under their environment's approved procedure after confirming ownership and ensuring exclusive control for any removal. After the owner resolves the volume, run `inspect-run --id <run-id>` again. Retry cleanup for eligible remaining containers and networks. Use `release-port --token <token>` once the service is stopped, the port is free, and the bound Docker inventory is empty. For runs cleaned up by the tool, it releases the registration only after cleanup succeeds and the inventory is empty.
- **Proof of ownership.** The token authorizes operations on the associated resource. Status queries omit it. Use `--token -` to pass it through standard input and keep tokens out of public logs and dispatch records.

### Run a Workload With Closeout

Reserve a run for the test work and record the run ID. Keep the owner token private. If the work needs to leave a shared test site running, give temporary test resources their own run. Before launching a Docker workload, bind its actual supervisor and Docker context, then label each disposable resource with the returned repo and run labels. Arrange for the work to stop its own supervisor or release its listeners when it ends.

Pass the token on standard input and put the workload program and its arguments after `--`. The next example runs the test command from the worktree selected by `--repo`, with the workload's standard input closed.

```sh
printf '%s\n' "$RUN_TOKEN" | python -B "<playbook-path>/tools/coordination.py" --repo . run-with-closeout --id "$RUN_ID" --token - -- python -B -m unittest discover -s tests
```

The tool checks the run ID and owner token before starting the work. After successful exit, nonzero exit, or launch failure, the tool attempts to release the reservation through `release-port`. To request removal of eligible Docker containers and networks from an already-bound run, add `--cleanup-docker --confirm` before `--`. This calls the same `cleanup` checks, including the pinned Docker identity, the active supervisor and port checks, and the original owner's responsibility for volumes.

Read the JSON on standard output for the work result in `workload` and the release result in `closeout`. Workload output goes to standard error. A nonzero workload exit code remains the command exit code for ordinary exits. If the workload exits successfully but closeout fails, the command exits nonzero and reports why. A failed or uncertain cleanup leaves the run registered. If the wrapper is stopped abruptly, use `inspect-run` to check what remains before retrying through the original owner's authorized closeout command.

### Contract Keys

Agent1 assigns a single key for each shared interface from the project's authoritative interface definition, such as its versioned API specification. Record the source and revision in the [dispatch brief](../WORKFLOW.md#dispatch-brief). Agent2 passes the assigned key verbatim to every affected worker, including a worker queued to take over. If the definition specifies `GET /api/items/{id}` and a framework declares the same route as `GET /api/items/:id`, assign `GET /api/items/{id}`. Every worker uses that exact value with `--contract` from their worktree. The registry folds case and normalizes whitespace. Different route parameter spellings can create independent claims on the same interface.

Record the actual claimant named by `--owner` and the actual worker who renews or releases the claim. Include each operation's timestamp and a token-free evidence reference, such as the worktree and a redacted command result. Keep the token private.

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

### Shared Test Database Writes

Prefer a separate database or data namespace for each worktree. When multiple workers must write to the same test data, have the environment owner approve the exact write target, permitted changes, and a common writer control. Record the expected service identity and database or namespace. Each worker verifies these against the actual write connection before making changes.

Route every writer through the same approved write entry point or gate. When using a database session lock, acquire it on the verified connection and use that same live session for the transaction through commit or rollback. Recheck the target and lock before committing. Record the observed target and transaction outcome in the test evidence, keeping credentials private. After a disconnection with an unknown outcome, check the actual data and transaction state before retrying. If the target, access, or writer control cannot be verified, keep writes queued or use an approved isolated database. Set up this writer control in the target project or environment.

For example, two workers in independent clones need to seed records in the same approved test database. One takes the database's writer lock, applies its changes, and commits using that connection. The other waits for the lock or runs against its own isolated database. The workers record the database they actually used with their [candidate evidence](../WORKFLOW.md#verify-the-integration-candidate).

## 3. Handle Conflicts, Timeouts, and Uncertain State

- If a resource is occupied or reserved, prefer a different port, worktree, or isolated namespace, or queue the work. Update the dispatch brief and verification endpoint. Give shared write access to one owner while others continue independent work.
- If a reservation expired, a process lost contact, or a check failed, confirm the original owner, session, actual process, resources, and current users. Verify that the service has exited and the resources are free independently of the expiration time. Keep the reservation while the state is uncertain. Have the coordinator confirm an alternative if needed.
- To stop another owner's service, delete a shared resource, or take over a workspace, obtain the applicable authorization for the exact instance and scope. Record a concrete fallback and wait limit so other tasks can proceed.

## 4. Hand Off, Clean Up, and Release

1. Record the sender, recipient, exact resource or run, reason, expiration, current state, and how to verify it. The recipient reads back the record, checks identity and authorization, then records acceptance. Keep the original owner's authorization for shutdown or cleanup separate from permission to use the service.
2. Before closeout, preserve verification evidence and confirm that no users or valid reservations remain. Stop or clean up reclaimable resources from this run as authorized. Check the endpoint, ID, owner, and live state again before cleanup, then verify the actual result.
3. Update the coordination record and release capacity after the resource is stopped or verified absent. If a resource is still running or its state cannot be verified, retain its record and set the next check. Confirm physical resources are free before closing their records. Tasks that claim only shared access may close their own claim once their use has ended. Keep the host service and its owner's resource record.

### Recover an Interrupted Handoff

Look up the original dispatch, worktree, run ID, owner, recipient, and expiration in the project or host handoff record. For a locally registered run, use `inspect-run --id <run-id>` and check the live service against that record. If the handed-off service is still reserved, keep the resource and run registration for the named recipient. Confirm who can still write before resuming or reassigning the task. Preserve the worktree and any undelivered changes while checking.

When the handoff expires or the recipient returns the resource, recheck live state and require the original owner's authorization for the exact run before stopping or cleaning it up. If ownership, authorization, or live state is uncertain, retain the resource and choose a verified alternative. Record acceptance, use, and closeout in the project's handoff system. The bundled CLI provides run inspection and authorized release.

### Resource Record Template

```text
Resource and purpose (read-only, shared, or exclusive):
Resource identity (environment, target workspace, endpoint, or instance ID):
Task, owner, coordination method, and reservation ID:
Assigned contract key and interface source revision (if applicable):
Claim (actual claimant, time, and token-free evidence reference):
Renewals (actual actor, time, and token-free evidence reference):
Limit, start and expiration times, or next check:
Pre-use check (time, observed state, and evidence):
Identity after startup (run and actual endpoint):
Conflict and fallback:
Handoff (sender, recipient, run ID, reason, expiration, permissions, and acceptance):
Release (actual actor, time, and token-free evidence reference, including proof of shutdown or absence for a service):
```

### Example

Two agents need to run integration tests. One finds that a service is already listening on the planned port. The owner checks the existing service's run and owner, claims a separate service slot, and starts their own service on a new port. They confirm the new instance belongs to their worktree and run, then execute the tests. After testing, they stop their own run as authorized and release the slot once the new port has no listener. The other team can continue using the original service.
