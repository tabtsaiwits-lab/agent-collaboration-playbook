# Agent2 Dispatch, Tracking, and Handoff

Agent2 delivers the dispatch brief approved by Agent1 to the correct runtime and worktree, keeps the run traceable, and returns the results to Agent1 for verification.

## Before Dispatch

1. Confirm the host, execution environment, coordinator identity, and existing session. Use the installed version's built-in help or CLI `--help` to verify how it lists worktrees, starts work, retrieves results, and retries operations.
2. Use the full selector from the worktree listing returned by the host. Verify the repository, worktree path, branch, and baseline. Check the Agent3 assignment, model, write permissions, and workspace trust settings.
3. Use the [dispatch brief](../WORKFLOW.md#dispatch-brief) to pass the pinned playbook version, authorization, writable files, shared contracts, lease requirements, waiting limit, and acceptance criteria. When the team specifies Auto, confirm host support and select Auto explicitly. If the tool lacks support, report the limitation and proceed using an option approved by the user. [Agent3 model verification](agent3.md#before-you-start)
4. For an independent launch, use the host's supported session isolation if inherited settings would route the worker into the wrong session or workspace. Scope overrides to the conflicting session or workspace selectors in the launch environment. Preserve the approved tool configuration, access, and workspace trust settings. Confirm the returned session belongs to the selected worktree and have Agent3 read back the actual test target before writes.

## Direct and Managed Dispatch

| Environment | Procedure |
| --- | --- |
| Direct launch | Select the verified worktree and implementer, send the dispatch brief, and save the session ID returned by the host. If the host returns a terminal handle, use its documentation to find the corresponding session or read that terminal. |
| Managed collaboration session | Use the active coordinator identity for this run. Attach the dispatch brief to the specified task and save the actual run ID, dispatch ID, session ID, and worktree identifier. Follow the receipt to wait, receive completion notifications, or retrieve results. |
| Manual handoff | Use the same dispatch brief to specify the workspace, recipient, and reporting location. Ask the recipient to confirm access to the task and required resources, then record a traceable handoff identifier. |

If a direct launch needs built-in run tracking or completion notifications, use a managed session that supports those features. Dispatch work and retrieve results under the coordinator identity for that session.

## Receive Results and Resolve Uncertain States

- If the outcome of a launch or retry is unclear, first check the original session, dispatch, worktree, and live resources. If the tool returns a retry identifier, follow the receipt and reuse the same operation and identifier to check or resend it. Confirm that the original run has stopped writing or use an isolated environment before dispatching again.
- Collect Agent3's original run identity, assigned baseline, actual source revision or patch, diff, verification evidence, remaining work, and retained resources. Compare the results with the original dispatch brief and forward them to Agent1. A completed subtask or exited process is the signal to begin checking the deliverables.
- Preserve each necessary resource ID, original owner, recipient, purpose, deadline, and verification method in the handoff. Record the recipient's acceptance. Use the [interruption recovery procedure](resources.md#recover-an-interrupted-handoff) before reassigning or cleaning up. Share lease credentials that grant control only through an approved private channel. Confirm original-owner authorization for the specific run before stopping or cleaning up a handed-off service.
