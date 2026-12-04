# How the Three Roles Work Together

Agent1, Agent2, and Agent3 identify responsibilities. Record each role's assignee, the playbook version, and allowed actions in the target project's instruction entry point. The roles can run in separate sessions. For a small task, one agent can perform each role's checks in sequence.

| Role | Responsibilities |
| --- | --- |
| [Agent1](agent1.md) | Align requirements, success criteria, and authorization. Sequence work on shared areas. Verify the actual diff and acceptance evidence, and own the integration candidate and delivery. |
| [Agent2](agent2.md) | Verify the target worktree and run identity. Dispatch, track, and hand off the work. Return the candidate version and evidence to the integrator. |
| [Agent3](agent3.md) | Verify the baseline and lease in the assigned worktree. Implement, test, and fix the change. Report the diff and evidence. Use Auto when the team specifies it and the host supports it. |

## Workflow

1. **Plan.** Agent1 defines acceptance criteria for each requirement and checks shared files, directories, and contracts such as APIs. Agent1 assigns the [canonical contract key](resources.md#contract-keys) from the project's authoritative interface definition and gives it to Agent2 for dispatch. Check for contract overlap even when worktrees are separate.
2. **Reserve.** Use the [shared SQLite registry](resources.md#shared-sqlite-registry) to claim files, contracts, and test ports in the same Git project. Agent1 sequences work on shared contracts or assigns a single integrator to claim them. Independent requirements can proceed in parallel.
3. **Dispatch.** Agent2 verifies the full worktree selector, execution environment, and model. The dispatch brief specifies the playbook version, baseline, scope, authorization, deadline, acceptance criteria, and reporting method. Agent2 copies the exact assigned contract key and its definition revision into each related brief. Use the actual host's supported commands or interface, or a manual handoff. Record an identifier that lets you trace that run.
4. **Implement and report.** Agent3 claims resources from the assigned worktree and uses the current lease credentials to renew or release them. Report the diff and acceptance evidence. If a run fails, times out, or has resources that cannot be verified, report its actual state, identifiers, and remaining work. Verify the actual holder and obtain authorization before cleaning up another participant's service or a shared resource.
5. **Verify.** Agent1 matches source revisions and actual diffs to their dispatches, then checks every affected requirement on the [same pinned integration candidate](../WORKFLOW.md#verify-the-integration-candidate). Check which instance shared-environment tests actually exercised. Report completion when every criterion has evidence, then advance the change to the mainline with the required authorization.

## Two Requirements That Share an API

Two Agent3 implementers work on adding filtering and pagination. Both changes affect `GET /api/items`, so Agent1 assigns one integrator to claim that contract. Independent files can still be changed in parallel. Agent2 tracks both deliverables and the shared integration candidate. Agent1 uses that candidate's API entry point to verify filtering, pagination, both features together, and existing behavior. List any missing evidence as remaining work. Advance the change to the mainline after verification and authorization.
