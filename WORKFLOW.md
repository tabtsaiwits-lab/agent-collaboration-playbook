# Collaboration Workflow

## 1. Single-Agent Work

1. Define observable success criteria from the user's request and read the target project's rules. Record the workspace, branch, and existing diff. Record the baseline commit when it matters.
2. Identify the file or component that owns the behavior and the callers, tests, documentation, or other consumers that need matching updates. Keep the approach proportional to the request. Make and read back a small, localized edit directly when appropriate.
3. Verify through the entry point the user actually uses. Record the command, result, and evidence location. Investigate failures and retry when it is safe. If a decision needs input from someone else, provide the information they need to make it.
4. Report the outcome for each success criterion. For read-only work, return findings and file locations. For work that spans sessions, record the current version, remaining work, known limits, and next step so the next session can resume.

## 2. Multi-Agent Work

| Role | Responsibility |
| --- | --- |
| Agent1 | Align requirements and authorization, set implementation scope, choose the order or integrator for shared contracts, independently verify the result, and report it |
| Agent2 | Select worktrees, check resources, send dispatch briefs, track actual sessions, and coordinate handoffs |
| Agent3 | Check the workspace, baseline, and claim, implement and test within the authorized scope, and return the diff and evidence |

1. Agent1 identifies independent work first. Assign one writer to a shared contract or sequence dependent changes. Agent2 isolates and checks each workspace and follows the [resource coordination process](docs/resources.md) to look up, reserve, and record resource ownership.
2. Agent2 sends the dispatch brief and saves the returned workspace and session, task, or run ID. Specify the deadline, expected reporting points, and when to check progress. When new instructions arrive, identify the affected assignments and notify the corresponding Agent3 workers.
3. Agent3 confirms the claim before implementing and testing. Return the actual diff, baseline, authorization, and verification output. If changes overlap or conflict on shared behavior, Agent1 assigns an integrator or adjusts the order. Preserve the patch or commit needed for integration during handoff.
4. Agent1 pins one integrated candidate and independently checks the affected behavior and supporting evidence. Identify the candidate by commit or file hash. If the candidate changes, rerun the relevant checks. Commit, merge, or push only with the corresponding authorization.
5. When a wait expires or a launch is uncertain, Agent2 checks the original assignment ID, latest progress, and workspace. Before redispatching, confirm whether the previous Agent3 can still write and isolate the replacement workspace if needed. At closeout, check ownership, resource usage, and undelivered work, then release resources as authorized.

### Dispatch Brief

```text
Task and observable result:
Baseline (repository, branch, commit, or candidate version):
Target workspace (path or host selector):
Allowed change scope and file ownership:
Dependencies and constraints:
Shared contract (project interface definition and revision, exact key assigned by Agent1):
Authorization (write, commit, merge, push, or external action):
Tool and model (if specified):
Success criteria and execution environment:
Shared resources, expected holders, reservation deadlines, and fallbacks:
Claim, renewal, and release record location (actual actor, time, and token-free evidence reference):
Reporting method, deadline, and when to flag a blocker:
```

Agent1 assigns one [canonical contract key](docs/resources.md#contract-keys) per shared contract from the project's authoritative interface definition and records its revision. Agent2 copies that exact key into every related dispatch. Agent3 uses it verbatim when claiming the contract from the assigned worktree. Record the actual claimant and each renewal and release actor with the operation time and a token-free evidence reference.

When dispatching across tools, include the applicable rules entry point, the project context needed for the work, and a task the worker can complete independently. Save the actual ID returned by the host.

### Handoff and Verification Record

```text
Task and status (complete, partial, or blocked):
Workspace, branch, baseline, and actual candidate version:
Changed files and behavior, including required related updates:
For each success criterion, method, environment, result, and evidence:
Remaining, failed, skipped, or unverified items:
Instances to retain (owner, ID, purpose, expiration, and recipient):
Claim, renewal, and release record (actual actor, time, and token-free evidence reference for each):
Resource handoff or release evidence:
Next step and owner:
```

## 3. Match Evidence to Success Criteria

| Success criterion | Evidence to collect |
| --- | --- |
| Documentation is usable | Read back the deliverable, check the entry points and links, and have a reader or agent unfamiliar with the work complete a representative scenario using the instructions |
| Behavior meets the requirement | Run a representative scenario through the supported entry point, including any affected existing behavior |
| Users can act through the interface | Interaction and observable results in a browser or actual client |
| The workflow runs in the specified environment | A real execution record, artifact, or observed state from that environment |
| Changes can be delivered together | Integrated version ID, diff, and verification results covering shared behavior |

List gaps in evidence as remaining work. If local tests pass and the target environment is unavailable, report the local results and identify the environment still awaiting verification.
