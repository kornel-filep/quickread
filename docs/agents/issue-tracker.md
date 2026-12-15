# Local Markdown issues

Use `.scratch/<feature>/spec.md` for a draft. Keep approved Spec Kit files in `specs/`.
Git ignores these local tickets. Save any work you need before you remove a worktree.
To publish a ticket, create `.scratch/<feature>/issues/NN-<slug>.md`. Start at 01.
To read a ticket, use its path or number within the feature.
Put `Status:` near the top. Use `triage-labels.md`. Add comments under `## Comments`.

## Wayfinder

Use `.scratch/<feature>/map.md` and one issue file per question.
Set `Type:` to `research`, `prototype`, `grilling`, or `task`.
List dependencies under `Blocked by: NN, NN`. Each dependency must be resolved.
Take the first open, unclaimed ticket in number order that has no open dependencies.
Save `Status: claimed` before work. Add the result under `## Answer`.
Set `Status: resolved`. Add a summary and link under `## Decisions so far` in the map.
