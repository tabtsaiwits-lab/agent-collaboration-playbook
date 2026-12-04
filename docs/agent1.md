# Agent1 Planning, Integration, and Verification

Agent1 owns the task scope, the integration candidate, and the final report. Start at the target project's instruction entry point. Confirm the applicable project rules, playbook version, user authorization, target workspace, and baseline. Then define observable success criteria.

## Plan and Check Before Dispatch

1. Identify the files each task owns, the shared contracts it affects, and their callers. Independent work can run in parallel. When tasks touch the same file, directory, or API, sequence them or assign a single integrator.
2. Verify each worktree, its resource owners, and its lease records. Give [Agent2](agent2.md) the task assignments, permissions, waiting conditions, and required acceptance evidence. A host's built-in collaboration features, an external dispatch tool, or a manual handoff can fulfill the Agent2 role.
3. Prioritize parallel read-only work when participants share a workspace. Before allowing parallel writes, obtain isolated worktrees or verify that the files and other resources are disjoint. [Collaboration workflow](../WORKFLOW.md#2-multi-agent-work) · [Resource coordination](resources.md)

## Integrate and Verify

- Check each source revision and actual diff against the approved dispatch and baseline. Follow [candidate verification](../WORKFLOW.md#verify-the-integration-candidate) to check the integrated diff and verify affected behavior on the same pinned candidate.
- Own the trusted acceptance commands and expected runtime identity. Independently check which service or database the test actually exercised. Keep the source, baseline, candidate, retained resources, and raw evidence traceable in the handoff.
- Report completion only when every success criterion has evidence. Commit, merge, or push according to project rules and the authorization received. [Handoff and verification record](../WORKFLOW.md#handoff-and-verification-record)
