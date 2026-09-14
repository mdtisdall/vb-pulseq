# vb-pulseq

Pulseq sequences written with pypulseq. Python 3.12 and uv come from the Nix
devShell. uv uses the Nix python and does not download one.

## Branch and PR workflow

Every change to a tracked file gets to `main` through its own
branch and a reviewed pull request. There are no exceptions for documentation
or process changes: `CLAUDE.md`, `README.md`, `.envrc`, `flake.nix`,
`.gitignore`, CI configuration, and hooks also go through a branch and a PR.

One branch, one concern. Do not add an unrelated fix, chore, or doc edit to a
branch that already has work in progress. Start a new branch from
`main` for it.

The dev-workflow Claude Code plugin has the procedures: `start-task`, `ship`,
`finish-task`, `parallel-agents`, `github-token`, `project-setup`. Specific to
this project:

- Default branch: `main`. Merge method: squash.
- Checks, before each PR (CI runs the same checks):
  `nix develop --command scripts/check`
- Dependency sync, one time in each new worktree, before sub-agents start:
  `nix develop --command uv sync --frozen`
- Worktrees: in `.worktrees/<short-name>` inside the main checkout (git-ignored),
  not next to it. Run from the main checkout, with an absolute directory:
  `bash ${CLAUDE_PLUGIN_ROOT}/skills/start-task/scripts/new-worktree.sh <type>/<short-name> "$PWD/.worktrees/<short-name>"`.
  A relative directory is unsafe: the script checks it from the shell's
  directory, but `git worktree add` resolves it from the main checkout.
  Start each commit or push command with a literal `cd <worktree> &&` so that
  the hook sees the task branch, not `main`.
- GitHub CLI: `direnv exec . gh ...`. It uses this repository's own
  fine-grained token in the git-ignored `.envrc.local`. The permissions that
  the token needs are in `.claude/gh-token-permissions`. `git` uses SSH.
- CI status: the Actions API (`ci-status.sh`, `gh run list`), not
  `gh pr checks`.
- `git commit` and `git push` to `main` are blocked for Claude
  Code by `.claude/hooks/block-main-writes.sh`. To run the git command
  yourself in a terminal is a break-glass action for a stuck state, not a
  shortcut for routine edits.
- Show the commit message and wait for approval before `git commit`. Merge
  only when told to.
