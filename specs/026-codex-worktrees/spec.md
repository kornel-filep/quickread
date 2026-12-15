# Codex worktrees

As the owner, I want one project guide and a separate environment for each worktree.

- US1. Codex must find the project rules and existing skills through `AGENTS.md` and `.agents/skills/`.
- US2. Matt Pocock skills must use local Markdown tickets, the five default states and one domain.
  Git must ignore the tickets.
- US3. Setup must install locked Python and web dependencies in the worktree.
  It must not copy credentials, state or other worktree files.

Success requires valid skill paths, an ignored sample ticket and a successful setup in a clean directory.
