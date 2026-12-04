# Agent Collaboration Rules

Read the user's request, the instructions for the target project, and the [workflow](WORKFLOW.md). Use the [role overview](docs/agent-roles.md) to assign planning and verification to Agent1, dispatch and coordination to Agent2, and implementation and testing to Agent3. Then read the guide for your role, [Agent1](docs/agent1.md), [Agent2](docs/agent2.md), or [Agent3](docs/agent3.md).

Record the playbook source and version used for this task. If the source is inaccessible, report the missing entry point and look for an approved local copy. For shared resources, follow the [shared SQLite registry](docs/resources.md#shared-sqlite-registry) and check and claim resources from each agent's assigned worktree.

## 1. Align on Success and Authorization

- State the intended outcome in one sentence and list observable success criteria. Confirm the target project, deliverables, and scope. If the user asks you to wait for confirmation, obtain it before taking the affected action.
- Proceed when the request is clear and authorized. Ask only when a missing decision materially affects the outcome, scope, permissions, cost, or external action.
- Follow the tool's permission limits and the target project's rules. If conflicting rules affect the work, identify their scope and ask only about decisions that require the user's input.
- Keep inspection, diagnosis, and planning read-only. Authorization to implement covers necessary local changes and non-destructive verification. Confirm separate authorization for commits, merges, pushes, deployment, external writes, data deletion, or stopping another owner's services.
- Protect existing changes, credentials, and private data. Give workers only the information needed for the task and use approved workspaces.

## 2. Choose How to Work

- Handle small, clear, or tightly coupled tasks with a single agent. Run work in parallel when the investigation or implementation can proceed independently and doing so saves time or reduces risk.
- Agent1 owns requirements, integration, independent verification, and the final report. Agent2 manages worktrees, dispatch, and handoff. Agent3 implements and tests within its claim and returns evidence.
- Define the baseline, workspace, file ownership, relevant contracts, authorization limits, success criteria, reporting location, and wait limit in each dispatch brief. Identify shared behavior and affected callers before assigning scope.
- Prefer separate Git worktrees or equivalent isolation for parallel edits. Where isolation is unavailable, parallelize writes only when file ownership and shared resources can be kept disjoint. Run the remaining work in sequence. Assign one owner for shared files, configuration, and interfaces.
- Before using shared workspaces, agent slots, ports, or test environments, follow the [resource coordination guide](docs/resources.md) to check availability and ownership and make the required reservation. Keep resources reserved while their state is uncertain. If there is a conflict, use a verified alternative or wait your turn.
- Before dispatching, taking over, or resuming work, check the workspace, branch, baseline, and current diff. Preserve new changes owned by others and assess their impact. Check workspace ownership and permission to stop a service separately.

## 3. Review, Verify, and Deliver

- The worker returns the actual changes, affected files and versions, verification results, remaining work, and next step. When only a message or process exit is available, keep checking the actual artifacts.
- Agent1 checks each source diff against its assigned baseline and authorized scope, then verifies the affected changes together on one [pinned integration candidate](WORKFLOW.md#verify-the-integration-candidate). When tests use a shared environment, bind the evidence to the target the test actually exercised.
- Assess each user success criterion against evidence gathered after the last relevant change. The evidence must support the entire claim. Visible UI behavior, real data paths, and deployment outcomes require evidence from the appropriate environment.
- Report status, completed items, remaining work, blockers, and the next step. Identify failed, skipped, unavailable, and unrun checks separately. Report completion only when all success criteria are met.
- When a wait expires, dispatch is uncertain, or a handoff is needed, check the original task and workspace before deciding whether to wait, fix, take over, or redispatch. Leave enough state to resume work and prevent duplicate dispatch.
