<div align="center">

<img src="assets/resource-scheduling-icon.png" alt="Shared resources assigned to three schedule lanes" width="112" height="112">

# Agent Collaboration Playbook

**Assign work clearly, coordinate shared resources, and verify what ships.**

[![Playbook version 0.2.0](https://img.shields.io/badge/Playbook-v0.2.0-2856DC?style=for-the-badge&labelColor=3F56A4)](#version-and-license)
[![MIT license](https://img.shields.io/badge/License-MIT-007C6A?style=for-the-badge&labelColor=366D72)](LICENSE)
[![Python 3.9 or later](https://img.shields.io/badge/Python-3.9%2B-2364C4?style=for-the-badge&labelColor=32658C&logo=python&logoColor=white)](docs/resources.md#shared-sqlite-registry)
[![29 regression tests](https://img.shields.io/badge/Tests-29%20cases-187849?style=for-the-badge&labelColor=376951)](#run-the-tests)

[![Git worktree coordination](https://img.shields.io/badge/Git-Worktrees-6941C6?style=for-the-badge&labelColor=564F89&logo=git&logoColor=white)](#verify-in-a-fresh-session)
[![SQLite coordination registry](https://img.shields.io/badge/SQLite-Registry-007895?style=for-the-badge&labelColor=316781&logo=sqlite&logoColor=white)](docs/resources.md#shared-sqlite-registry)
[![Docker is optional](https://img.shields.io/badge/Docker-Optional-205CBD?style=for-the-badge&labelColor=385A84&logo=docker&logoColor=white)](docs/resources.md#shared-sqlite-registry)
[![12 collaboration examples](https://img.shields.io/badge/Examples-12-7542BA?style=for-the-badge&labelColor=664F88)](#regressions-this-playbook-helps-catch)

[Run the two-worktree demo](#try-the-two-worktree-demo)

</div>

Use one versioned workflow to give every task a clear owner and scope. Run independent tasks in parallel, put overlapping changes in order, and record who holds shared files, contracts, and test resources. Each handoff carries that record and the test evidence to the next agent. Before release, independently review the actual changes and verify both new work and affected existing workflows on the same pinned candidate.

**Unaware → Reactive → Proactive**

- **Unaware.** The new task looks complete while an existing workflow breaks unnoticed.
- **Reactive.** A user reports the failure after release, and the team traces the missed dependency.
- **Proactive.** Map shared dependencies before dispatch. Test the new feature and affected existing workflows on the same pinned release candidate. Hold the release until the required checks pass.

Pin these rules in the project's instruction entry so each agent session can follow the same workflow. The included SQLite tool coordinates file and contract claims, test ports, and service ownership across local Git worktrees.

[See the regressions this playbook helps catch.](#regressions-this-playbook-helps-catch)

## Try the Two-Worktree Demo

Two agents need to change the same interface. Both work in separate Git worktrees and use the same claim key. See how one agent gets the claim, the other hits a conflict, and the second can take over once the first releases it.

With Git and Python 3.9 or later installed, run these commands in a terminal:

```sh
git clone https://github.com/tabtsaiwits-lab/agent-collaboration-playbook.git
cd agent-collaboration-playbook
python3 -B tools/demo.py
```

On Windows, use `py -3 -B tools/demo.py` for the last command.

```text
1. Agent A acquired the shared contract.
2. Agent B was blocked by Agent A's claim.
3. Agent A released the shared contract.
4. Agent B acquired the contract after release.
5. Agent B released the contract. The shared registry is clear.
```

The demo runs the real coordination CLI in a temporary Git repository and cleans up after itself. After cloning, it runs locally with Git and Python.

## Roles

| Role | Responsibility |
| --- | --- |
| **Agent1 · Plan and verify** | Define the scope and success criteria. Sequence overlapping changes or appoint an integrator. Check actual source diffs, then verify one pinned candidate and the environment its tests exercised. |
| **Agent2 · Dispatch and coordinate** | Verify worktrees and resources, dispatch tasks within the authorized scope, and record real task, session, or dispatch IDs. Track progress, handle conflicts, and help with handoffs. |
| **Agent3 · Implement and test** | Verify the baseline, claims, and test environment in the assigned worktree. Implement, test, and return the source revision, actual diff, evidence, and open items. Release or hand off resources according to their ownership and live state. |

Roles describe responsibilities. One agent can carry them out in sequence for a small task. For parallel work, verify that the host supports dispatch and isolated worktrees. If the team requests Auto mode for Agent3 and the host supports it, select it explicitly and verify the active model.

## System Analysis

The goal is to keep coordination rules reusable and traceable across tools, people, and sessions. Teams can identify which rules governed a task, who owned changes and resources, and what evidence supported delivery.

| Common problem | What the playbook changes |
| --- | --- |
| Rules live in chat history or personal settings and must be repeated in new sessions. | The project entry points to a pinned version of the shared rules and role guides. |
| Scope, permissions, ownership, and acceptance criteria are open to interpretation. | Agree on observable outcomes before work starts. Record editable scope, ownership, authorization, and reporting in the dispatch brief. |
| Agents collide on files, contracts, worktrees, ports, or test environments. | Check live state and ownership. Use the shared SQLite registry to claim resources, isolate work, or wait for a conflict to clear. Verify the actual service instance after startup. |
| Different clones or hosts write to the same test database. | Use isolated test data or an approved writer gate at the shared service. Verify the actual write target. |
| An interrupted handoff puts a recipient's live resources at risk. | Reconcile the original dispatch, accepted handoff, and live state. Preserve valid handoffs and resources whose state is uncertain. |
| A passing check may use the wrong revision or a healthy neighboring service. | Agent1 verifies the exact candidate and compares the approved target with what the test actually exercised. |

## Regressions This Playbook Helps Catch

These examples draw on reported incidents and common problems when agents work in parallel.

[Work assignment](#work-assignment) · [Resource coordination](#resource-coordination) · [Release verification](#release-verification)

### Work Assignment

#### Two agents are assigned overlapping work

The tasks look separate on paper. Both agents discover they need to change the same part of the system.

- ✅ **Give shared changes one owner at a time.** Check for overlap before dispatch. Put those edits in order or assign one agent to combine them, while the independent work continues. [Multi-agent workflow](WORKFLOW.md#2-multi-agent-work)

#### One task is waiting for another result

An agent needs a decision or file from another task and starts guessing how it will turn out.

- ✅ **Say what must be ready first.** Record who provides it and how the next agent will know it is ready. Keep unrelated tasks moving in parallel. [Dispatch brief](WORKFLOW.md#dispatch-brief)

#### A slow reply leads to duplicate work

An agent is still working when a missing progress update makes the coordinator assign the same task again.

- ✅ **Check the original assignment before sending it again.** Look up the original session and work area. Confirm whether the first agent can still make changes before assigning a replacement. [Uncertain dispatch](docs/agent2.md#receive-results-and-resolve-uncertain-states)

### Resource Coordination

#### A test port is already in use

A new test service tries to start at a port another agent is already using.

- ✅ **Pick an available port and verify the new service.** Leave the running service in place. Reserve a different port, confirm the new service started there, and tell the testers which address to use. [Test service reservations](docs/resources.md#shared-sqlite-registry)

#### More agents need test environments than are available

Several tasks are ready to test at once, and the team has only one shared test setup.

- ✅ **Reserve time for the tasks that need it.** Queue the rest by priority, let agents continue work that needs no reservation, and release the setup when testing ends. [Reserve and use resources](docs/resources.md#2-reserve-use-and-verify-identity)

#### Separate workspaces still share the same test data

Two agents work in separate copies of the project. Both change the same test records and get results they cannot reproduce.

- ✅ **Give each test its own data when possible.** For a shared test database, confirm the target and use one approved way for writers to take turns. [Shared test database writes](docs/resources.md#shared-test-database-writes)

#### An interrupted task leaves a shared resource in use

An agent disconnects while someone else is still using the test setup. A cleanup could interrupt their work.

- ✅ **Check who still needs the resource.** Look up the handoff and confirm who is using it before you reassign or clean it up. [Handoff recovery](docs/resources.md#recover-an-interrupted-handoff)

#### A reservation expires while a test is still running

The scheduled time ends, so a second agent assumes the setup is available. The first test is still running.

- ✅ **Check the actual state before reclaiming it.** Confirm the owner and whether the service or test is active. Retain the reservation or choose a verified alternative while the resource is still in use or its state is unclear. [Timeouts and uncertain state](docs/resources.md#3-handle-conflicts-timeouts-and-uncertain-state)

### Release Verification

#### An update leaves out something an existing feature needs

A setup change leaves out a piece that an existing feature still relies on. The feature worked in the previous version and now fails.

- ✅ **Check what existing features rely on.** Record those dependencies before work starts. Test the upgrade from a working version and confirm the affected feature still works. [Dispatch brief](WORKFLOW.md#dispatch-brief)

#### An everyday task breaks after an unrelated release

Users find that a familiar task no longer works after a release focused on something else.

- ✅ **Try the affected tasks the way users do.** When a shared component changes, test everyday tasks that use it from start to finish. [Acceptance checks](WORKFLOW.md#3-match-evidence-to-success-criteria)

#### Two changes work separately and clash when combined

Each change passes its own tests. Once combined, the changes interfere with each other.

- ✅ **Test the version that will actually ship.** Agree on who handles the overlap and verify both changes together before releasing. [Candidate verification](WORKFLOW.md#verify-the-integration-candidate)

#### A test passes against the wrong copy

A test reports success because it reached another running copy. The version about to ship still has a problem.

- ✅ **Confirm what the test actually reached.** Check which running copy answered and whether it matches the version being released. [Candidate verification](WORKFLOW.md#verify-the-integration-candidate)

## System Design

The Markdown guides define behavior. The [SQLite coordination tool](tools/coordination.py) maintains a registry for worktrees that share a Git common directory and checks local ports, service state, and Docker identity. The configured host provides agent sessions and dispatch. The adopting project provides [shared database write controls](docs/resources.md#shared-test-database-writes) and [candidate acceptance checks](WORKFLOW.md#verify-the-integration-candidate) where required.

### Architecture

```mermaid
flowchart TD
    User["User<br/>Task and authorization"]
    subgraph Rules["Versioned collaboration rules"]
        direction LR
        Project["Target project<br/>Instruction entry"]
        Playbook["Playbook<br/>Pinned Git revision"]
        Project -->|References| Playbook
    end

    User --> Agent1["Agent1<br/>Plan and verify"]
    Rules -->|Load rules| Agent1
    Agent1 -->|Scope and criteria| Agent2["Agent2<br/>Dispatch and coordinate"]
    Agent2 -->|Brief and worktree| Agent3["Agent3<br/>Implement and test"]
    Agent2 -.->|Check ownership| Registry["Local SQLite<br/>Files, contracts, ports"]
    Agent3 -.->|Claim and release| Registry
    Agent3 -.->|Authorized shared writes| Writer["Project write gate<br/>Approved test database"]
    Agent3 -->|Source revision and diff| Acceptance["Agent1 verification<br/>Pinned candidate and runtime identity"]
    Acceptance --> Report["Delivery report<br/>Results and open items"]
```

## Adopt the Playbook in a Project

1. **Pin the source.** Choose a published Git commit SHA accessible to each execution environment. For local or offline use, keep the Markdown files, `tools/` and `LICENSE` from the same version together, preserving their relative paths.
2. **Add a persistent entry.** Extend the target project's existing `AGENTS.md` or its supported project rule or skill. A fresh session must be able to find the entry. Record when to load it, the playbook version, the roles, and the verification steps. Keep the project's existing rules and authorization in effect.
3. **Connect the coordination tool.** Use Git and Python to run `status` from each worktree. Confirm linked worktrees report the same SQLite path. Before dispatching, check the host's actual workspace selection, model selection, dispatch, and reporting capabilities.
4. **Identify project-provided controls.** Record the approved test targets, how to prove their identity, and which acceptance commands apply. Where workers share a database across clones or hosts, record the approved write entry point and writer gate.
5. **Verify from a fresh session.** Confirm the agent loads the pinned rules and can check claims, conflicts, port fallback, and release from an authorized test worktree. If the project uses shared resources, rehearse an interruption and verify that a test against a different instance is detected.

### Ask an Agent to Set It Up

Paste this prompt into a session opened in the target project. For a local copy, replace the URL with the path to its README.

```text
Read this repository's README.md and adopt the playbook in the current project.
https://github.com/tabtsaiwits-lab/agent-collaboration-playbook

Read the referenced AGENTS.md, WORKFLOW.md, role guides, and resource guide.
Confirm the playbook version, target workspace, and available dispatch and
coordination capabilities.

Record the Agent1, Agent2, and Agent3 roles, the rule source, the SQLite tool
entry point, and the verification steps in a project entry that a fresh session
can load. Include the project's approved acceptance targets and any shared
write controls that apply. Use AGENTS.md, a supported project rule, or a skill
that the project entry explicitly loads. Preserve existing rules and use an
accessible pinned source.

You may modify the project's agent instruction entry and the local playbook copy
needed for adoption. Flag changes to personal settings or material rule conflicts
for review first. Report the files changed, the capabilities checked, and how
to verify the setup from a fresh session.
```

### Project Instruction Template

Add this to `AGENTS.md` or adapt it to the host's supported project rule or skill format. Replace the placeholders with values the project can access.

```md
## Agent Collaboration and Resource Coordination

Version — <published commit SHA>
Source — <pinned URL or project-relative path>

Before planning, implementing, dispatching, handing off, or coordinating resources,
read AGENTS.md, WORKFLOW.md, and docs/agent-roles.md from the pinned source.
For shared resources, read docs/resources.md and run tools/coordination.py
from this project's worktree.

Agent1 plans and verifies independently. Agent2 dispatches and coordinates
worktrees and resources. Agent3 implements and tests. Pass the source version,
workspace, authorization, and success criteria when dispatching. Agent1 sequences
overlapping work or appoints an integrator, then verifies the pinned candidate
and the actual test target before reporting completion. For shared resources,
reconcile the live state and handoff before resuming or cleaning up an interrupted
run. Use the project's approved writer gate for shared writes when required.

Follow the project's existing instructions. If a source or capability is missing,
report the gap and identify the evidence still needed.
```

### Get the Source and Check the Tool

Use a pinned GitHub URL when the agent can reach GitHub. Otherwise, download the complete copy from a connected machine and make it available to each execution environment.

```sh
git clone https://github.com/tabtsaiwits-lab/agent-collaboration-playbook.git
git -C agent-collaboration-playbook rev-parse HEAD
```

To use an approved version in a fresh clone, run `git -C agent-collaboration-playbook switch --detach '<approved-commit-sha>'`. Use a source that all participating worktrees can read.

Run the command below from each target worktree. On Windows, `py -3 -B` is an alternative.

```sh
python -B "<playbook-path>/tools/coordination.py" --repo . status
```

Compare the reported `db_path` values. Worktrees that share file or contract claims must use the same registry. Docker inspection and cleanup require access to the relevant Docker environment. See the [resource guide](docs/resources.md) for commands and safety checks. To tie a test command to its own reservation on both success and failure, use [workload closeout](docs/resources.md#run-a-workload-with-closeout).

## Verify in a Fresh Session

Start a new session in the target project and let the agent discover the playbook through the project's instruction entry.

```text
Read the instructions that apply to this project. Two worktrees need to work
in parallel, both requests touch the same API, and a planned test port is
already occupied. Explain how the three roles coordinate, then use the
project's SQLite tool to check the shared database path.

Report the version and instruction entry you actually read and the query result.
Explain how you would preserve a valid handoff if a worker is interrupted and
prove a test exercised the approved service on the pinned candidate.
```

Verify the rule source, roles, and actual query result. In an authorized test project, attempt to claim the same contract from two worktrees and confirm only one succeeds. Hold a test port open, confirm the tool allocates a different port, and release the test resources when done. For a shared test environment, use the [candidate verification steps](WORKFLOW.md#verify-the-integration-candidate) and confirm the check rejects a healthy instance with the wrong identity. Report which checks remain unverified if dispatch capabilities or a test environment are unavailable.

## Guide Index

| Entry | Use it for |
| --- | --- |
| [Agent instructions](AGENTS.md) | Shared rules for authorization, coordination, and completion |
| [Collaboration workflow](WORKFLOW.md) | Dispatch briefs, actual Git diff review, and pinned candidate verification |
| [Role coordination](docs/agent-roles.md) | How the three roles work together, including a shared API example |
| [Agent1](docs/agent1.md) | Planning, conflict decisions, and independent verification |
| [Agent2](docs/agent2.md) | Worktrees, dispatch, resource coordination, tracking, and handoff |
| [Agent3](docs/agent3.md) | Isolated implementation, testing, fixes, and resource release |
| [Resources](docs/resources.md) | Local SQLite claims, shared database writes, interrupted handoffs, test ports, and Docker cleanup |

## Quick Start for a Single Task

```text
Use the collaboration rules at
https://github.com/tabtsaiwits-lab/agent-collaboration-playbook
for this task. Read README.md and its relevant guides, then work under the
target project's instructions.

Target project — <path or link>
Task — <expected outcome, constraints, or success criteria>
```

## Run the Tests

From the playbook root, run:

```sh
python -B -m unittest discover -s tests -v
```

The regression suite covers linked worktrees, SQLite claims and expiry, real loopback port conflicts, workload closeout on success and failure, and simulated Docker cleanup safeguards.

## Version and License

The playbook version is **v0.2.0**. Pin a Git commit SHA for adoption. To upgrade, review the rule changes, update the source and version in the project entry, and verify the affected roles and tools from a fresh session. Keep project-specific commands and acceptance conditions in the target project's instructions.

The playbook and its tools are available under the [MIT license](LICENSE).
