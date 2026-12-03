# Agent1 Planning, Integration, and Verification

Agent1 owns the task scope, the integration candidate, and the final report. Start at the target project's instruction entry point. Confirm the applicable project rules, playbook version, user authorization, target workspace, and baseline. Then define observable success criteria.

## Plan and Check Before Dispatch

1. Identify the files each task owns, the shared contracts it affects, and their callers. Independent work can run in parallel. When tasks touch the same file, directory, or API, sequence them or assign a single integrator.
2. Verify each worktree, its resource owners, and its lease records. Give [Agent2](agent2.md) the task assignments, permissions, waiting conditions, and required acceptance evidence. A host's built-in collaboration features, an external dispatch tool, or a manual handoff can fulfill the Agent2 role.
3. Prioritize parallel read-only work when participants share a workspace. Before allowing parallel writes, obtain isolated worktrees or verify that the files and other resources are disjoint. [Collaboration workflow](../WORKFLOW.md#2-multi-agent-work) · [Resource coordination](resources.md)

## Integrate and Verify

- Independently check the implementer's actual diff, baseline, authorization, test results, and remaining work. Recheck every affected behavior on the same integration candidate. Pin that candidate to a commit, file hashes, or an exact diff.
- Include the playbook version, actual workspace, baseline, candidate version, authorization, retained resources, evidence location, and next step in the handoff. Confirm the recipient can access the same information.
- Report completion only when every success criterion has evidence. Commit, merge, or push according to project rules and the authorization received. [Handoff and verification record](../WORKFLOW.md#handoff-and-verification-record)
