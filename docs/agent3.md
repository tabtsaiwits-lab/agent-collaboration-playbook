# Agent3 Implementation, Testing, and Fixes

Agent3 implements the approved dispatch brief in the assigned worktree and reports verifiable results.

## Before You Start

1. Open the worktree named in the dispatch brief. Verify the repository, path, branch, baseline, existing diff, and applicable agent instructions. Read the pinned playbook and identify the files and contracts this task authorizes you to change.
2. If the team specifies Auto, explicitly select it with the host's model picker, settings, or a verified CLI option. Confirm the active model before reusing a session. If you cannot verify it, start a supported session whose model you can verify. If the host cannot select Auto, report the limitation and proceed with an approved option.
3. Confirm workspace trust, file ownership, and service permissions. Check the lease and its expiry before modifying shared files or contracts. Before using a test service, verify the actual address and the run that owns it. [Shared SQLite registry](resources.md#shared-sqlite-registry)

## Implement and Report

- Keep changes within the scope of the approved dispatch brief and preserve existing changes. If you need to change a shared contract or encounter overlapping work, ask Agent1 to coordinate the assignments and have Agent2 update the dispatch and lease records.
- Test through the project's normal entry point and address issues within the approved scope. Record the candidate version, command, environment, output, and items still unverified. Renew leases using the holder's credentials while shared resources are in use. Release them after checking their actual state.
- Report to Agent2 under the original run identity. Include the worktree, actual version or diff, verified evidence, retained resources, and next step. Agent1 verifies the work on the integrated candidate. [Handoff and verification record](../WORKFLOW.md#handoff-and-verification-record)
