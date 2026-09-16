# Plan: faster CI

Status: not started. No phase is merged.

Goal: make the GitHub Actions `check` job faster. This plan implements the
five recommendations of the CI timing analysis of 2026-09-16, in the same
order:

1. Design each SLR pulse one time in the tests.
2. Make the Nix setup cheaper.
3. Collect the tests one time.
4. Cache the uv downloads.
5. Run the tests in parallel, if the numbers after Phases 1–4 justify it.

Base: `origin/main` at `26fea6d` (PR #48).

## Baseline

The numbers come from CI run 35125484551 (PR #48, head `55cbd6b`). The
workflow has one job, `check`, on the GitHub-hosted `ubuntu-24.04` runner.
The repository is private. GitHub gives private repositories a standard Linux
runner with 2 vCPUs. Task 5.1 checks the worker count.

| Part of the job | CI time |
|---|---|
| Job start to the `scripts/check` step (checkout, Nix install) | 10 s |
| Nix devShell download | 22 s |
| `uv sync` | 5 s |
| `check_tests_md.py` | 7 s |
| pytest | 83 s |
| ruff, JavaScript tests, shellcheck | 1 s |
| **Job total** | **2 min 10 s** |

Facts that the phases use:

- pytest calls sigpy's `dzrf` 132 times with 2 different argument sets. These
  calls take 26.3 s of the 42.4 s of local pytest time. A counting pytest
  plugin measured this on 2026-09-16.
- Local pytest is about 1.9 times faster than pytest in CI.
- The Nix log copies 157 store paths. The first path is `source`, most likely
  the nixpkgs flake input. 13 s pass between the first path and the second
  path. That time includes the download of `source` and the evaluation of the
  devShell. The other 156 paths take about 6 s. They include `git`, `gh`,
  `jq`, `python3-3.14.7` and about 40 perl paths.
- The project token has `actions=read`. It cannot re-run a workflow. When a
  phase needs a second CI run of the same commit, the main agent asks the user
  to select "Re-run jobs" on the GitHub run page.

## Expected savings

These numbers are estimates. Each phase measures the real saving.

| Phase | Expected saving in the job total |
|---|---|
| 1. SLR design cache | 40–50 s |
| 2. Nix setup | 5–15 s. A smaller devShell alone saves 6 s or less. |
| 3. One test collection | about 5 s |
| 4. uv download cache | 0–3 s. It can save nothing (see Phase 4). |
| 5. Parallel tests | about 10 s, if the phase starts |

## Terms

| Term | Meaning in this plan |
|---|---|
| Phase | One branch, one worktree and one pull request (PR). |
| Task | One unit of work that one agent does. A task owns a list of files. |
| Subtask | One step in a task. The agent of the task does all its subtasks, in order. |
| Main agent | The Claude session that owns the phase. It does all git writes, dependency syncs, reviews, checks and CI measurements. |
| M | The main agent does the task. |
| T1 | `haiku` sub-agent. Mechanical work with exact instructions or exact text. |
| T2 | `sonnet` sub-agent. A clear specification that needs some judgment. |
| T3 | `opus` sub-agent. Design or subtle correctness. |
| Group | Tasks in the same group run at the same time. Groups run in order: G1, then G2. |
| Track | A sequence of phases. Two tracks run at the same time, in different worktrees and sessions. |
| Job time | The time from the job start to the job end, from the Actions API. |

## Rules for all phases

1. Start each phase with the `start-task` skill. Finish it with the `ship` skill. Use the branch type `chore`.
2. Run `nix develop --command uv sync --frozen` one time in each new worktree. Do this before a sub-agent starts.
3. Only the main agent changes `pyproject.toml` or `uv.lock`, or syncs dependencies.
4. Give each sub-agent the prompt template of the `parallel-agents` skill.
5. Name the forbidden git commands in each sub-agent prompt: `reset`, `restore`, `checkout`, `switch`, `clean`, `stash`, `add`, `commit`, `push`, `rebase`, `merge`, `worktree`.
6. Give each sub-agent its own scratch directory, `<scratchpad>/<phase>/<task>/`. Tell it to write nothing outside that directory and the worktree.
7. Two tasks in the same group must not own the same file.
8. After each group, run `git status`. Check that each expected file is changed and that no earlier change is gone.
9. The main agent reads each sub-agent diff before it runs the checks.
10. Before each PR, run `nix develop --command scripts/check`. All checks must pass.
11. A PR that adds, removes or changes a test also updates `TESTS.md`.
12. Show the commit message to the user. Wait for approval before `git commit`.
13. Measure CI for each phase with the procedure in "CI timing measurement". Put the numbers in the PR body.
14. When a decision depends on a CI time, use at least two CI runs for each state. CI times change from run to run.

## Decisions

The main agent asks the user (AskUserQuestion) before the phase that needs the answer.

| ID | Question | Needed by | Answer |
|---|---|---|---|
| D1 | Where does the SLR design cache go: in the tests only, or in the source code? | Phase 1 | In the tests only. A session fixture in `tests/conftest.py`. |
| D2 | Nix setup: a store cache, a smaller CI devShell, or both? | Phase 2 | Both. First the smaller devShell, then the store cache. Keep the cache only if the measurement shows a saving. |
| D3 | How does the TESTS.md check get the test list without a second collection? | Phase 3 | A conftest hook writes the collected test IDs during the main pytest run. `scripts/check` runs pytest before the TESTS.md check. |
| D4 | Where does this plan go? | This plan | `docs/plans/ci-speed.md` on branch `docs/ci-speed-plan`. |
| D5 | Keep the Nix store cache? | Task 2.7 | Not answered. The main agent shows the numbers of Task 2.7 and asks. |
| D6 | Merge the uv download cache? | Task 4.3 | Not answered. The main agent shows the numbers of Task 4.3 and asks. |
| D7 | Parallel tests: pytest-xdist (5A), two CI jobs (5B), or no Phase 5? | Task 5.1 | Not answered. The main agent shows the numbers of Task 5.1 and asks. |

## CI timing measurement (M)

The main agent does this. It needs the project token and `direnv`.

1. Find the run: `direnv exec . gh run list --branch <branch> --workflow check --limit 5 --json databaseId,headSha,conclusion`.
2. Get the step times:
   ```bash
   direnv exec . gh api repos/mdtisdall/vb-pulseq/actions/runs/<run-id>/jobs --jq '.jobs[] | .started_at, .completed_at, (.steps[] | "\(.name)\t\(.started_at)\t\(.completed_at)")'
   ```
3. Get the section times inside `scripts/check`:
   ```bash
   direnv exec . gh run view <run-id> --log | awk -F'\t' '$2 ~ /scripts\/check/ {print $3}' | grep -E 'copying path|# |Prepared|Installed|[0-9]+ passed' | sed -n '1p;2p;/copying path/!p'
   ```
4. Record these values in a table in the PR body:
   - job time
   - the time of each cache step, if the job has one
   - the time from the first `copying path` line to `# uv sync`
   - the `Prepared` and `Installed` times of `uv sync`
   - the time from `# TESTS.md` to the next section
   - the pytest time from the `passed` line
5. Write which phases were in the base of the run. Two tracks merge at different times.

## Phase order and parallel work

```mermaid
flowchart LR
  P1[Phase 1<br/>SLR design cache] --> P3[Phase 3<br/>one test collection]
  P2[Phase 2<br/>Nix setup] --> P4[Phase 4<br/>uv download cache]
  P3 --> P5[Phase 5<br/>parallel tests]
  P4 --> P5
```

- Test track: Phase 1, then Phase 3. Both phases change `tests/conftest.py`.
- CI track: Phase 2, then Phase 4. Both phases change `.github/workflows/check.yml`.
- The two tracks run at the same time.
- Phase 5 starts after Phases 1–4 are merged. Its decision (D7) needs the CI times after all four.

### Files for each phase

| Phase | Branch | Files that the phase changes |
|---|---|---|
| 1 | `chore/slr-design-cache` | `tests/conftest.py`, `tests/tools/test_slr_cache.py` (new), `TESTS.md` (new section 3.12 only) |
| 2 | `chore/ci-nix-setup` | `flake.nix`, `.github/workflows/check.yml`, `TESTS.md` (top paragraph only) |
| 3 | `chore/tests-md-collection` | `tests/conftest.py`, `scripts/check`, `scripts/check_tests_md.py`, `TESTS.md` (section "TESTS.md coverage" only) |
| 4 | `chore/ci-uv-cache` | `.github/workflows/check.yml`, `TESTS.md` (section "Dependency install" only) |
| 5A | `chore/parallel-tests` | `pyproject.toml`, `uv.lock`, `tests/conftest.py`, `scripts/check`, `TESTS.md` (top paragraph only) |
| 5B | `chore/parallel-tests` | `.github/workflows/check.yml`, `scripts/check`, `TESTS.md` (top paragraph only) |

No phase changes `flake.lock`, `CLAUDE.md` or `README.md`. If a phase must change one of these files, stop and tell the user.

### Phase pairs that can run at the same time

| Pair | Shared file | What to do |
|---|---|---|
| 1 and 2 | `TESTS.md` | Phase 1 adds section 3.12. Phase 2 changes the top paragraph. The hunks do not overlap. The phase that merges second rebases on `origin/main`. |
| 1 and 4 | `TESTS.md` | Phase 1 adds section 3.12. Phase 4 changes "Dependency install". The phase that merges second rebases. |
| 3 and 2 | `TESTS.md` | Phase 3 changes "TESTS.md coverage". Phase 2 changes the top paragraph. The phase that merges second rebases. |
| 3 and 4 | `TESTS.md` | Different sections. The phase that merges second rebases. |

Pairs that must not run at the same time:

- Phases 1 and 3: both change `tests/conftest.py`.
- Phases 2 and 4: both change `.github/workflows/check.yml`.
- Phase 5 and any other phase: Phase 5 changes files of both tracks.

---

## Phase 1: SLR design cache (`chore/slr-design-cache`)

Goal: design each SLR pulse one time for each pytest session. The tests design the same 2 pulses 132 times now.

Sub-agent use: yes. One T2 sub-agent does the code and the tests. The main agent writes `TESTS.md`.

Commit prefix: `test:`.

### Task 1.1: cache fixture (T2, G1)

Tier reason: a clear specification. The copy and hashing rules need some judgment.

Owns: `tests/conftest.py`.

1. Read `.venv/lib/python3.12/site-packages/pypulseq/make_sigpy_pulse.py`. Check that pypulseq calls `rf.slr.dzrf(...)` when the pulse is made, not at import time. A patch of the module attribute `sigpy.mri.rf.slr.dzrf` then takes effect.
2. Add a session-scoped, autouse fixture. Use `pytest.MonkeyPatch.context()` to replace `sigpy.mri.rf.slr.dzrf` with a caching wrapper. The fixture undoes the patch at the end of the session.
3. The wrapper makes a key from the positional arguments and the sorted keyword arguments.
4. If the key is not hashable, the wrapper calls the real function and stores nothing.
5. The wrapper stores the returned array. It returns a copy on every call, also on the first call.
6. The wrapper keeps the real function in `__wrapped__` (use `functools.wraps`).
7. Cache only `dzrf`. Do not cache other functions.
8. Write a docstring. It says why the cache exists and that `dzrf` gives the same result for the same arguments.

### Task 1.2: cache tests (T2, G1, the same sub-agent as Task 1.1)

Tier reason: the tests depend on the fixture design of Task 1.1.

Owns: `tests/tools/test_slr_cache.py` (new).

1. `test_slr_design_cache_matches_sigpy`: call the patched `dzrf` two times with the arguments of the excitation pulse. Call `dzrf.__wrapped__` one time with the same arguments. The three arrays must be equal.
2. `test_slr_design_cache_returns_a_copy`: change a value in a returned array. The next call must return the original values.
3. Run: `nix develop --command uv run pytest -q tests/tools/test_slr_cache.py tests/physics/test_spin_echo.py`.

### Task 1.3: TESTS.md (M, G2)

Tier reason: the text must describe the reviewed code. The main agent has the reviewed diff.

Owns: `TESTS.md`.

1. Add section `### 3.12 SLR design cache (`test_slr_cache.py`)` after section 3.11.
2. Write a short introduction: the session fixture, the key, and the copy rule.
3. Write one entry for each test of Task 1.2, with Checks, How and Assumptions.
4. Add an assumption: all tests in one session share one design for each argument set.

### Phase 1 check (M)

1. Run `nix develop --command scripts/check`.
2. Run pytest with the counting plugin from the timing analysis. Expected result: 2 real `dzrf` calls. If the plugin is not available, compare the local pytest time with the baseline (42.4 s).
3. Measure CI (see "CI timing measurement"). Expected result: pytest about 30–40 s.

---

## Phase 2: Nix setup (`chore/ci-nix-setup`)

Goal: make the Nix part of the job shorter. First use a smaller devShell for CI. Then add a Nix store cache, and keep it only if it saves time (D5).

Sub-agent use: yes for Tasks 2.2, 2.3 and 2.6. The CI measurements and the decision are M.

Commit prefix: `chore:`.

### Task 2.1: base measurement (M)

1. Measure the latest two `main` runs. Record the time from the first `copying path` line to `# uv sync`.

### Task 2.2: CI devShell (T2, G1)

Tier reason: a Nix change with a clear specification. The shared attributes need some judgment.

Owns: `flake.nix`.

1. Put the shared attributes in one function: `UV_PYTHON`, `UV_PYTHON_DOWNLOADS` and the Linux `LD_LIBRARY_PATH`. Both devShells use this function.
2. Keep `devShells.default` with its current packages: `python312`, `uv`, `gh`, `git`, `jq`, `nodejs`, `shellcheck`.
3. Add `devShells.ci` with `python312`, `uv`, `nodejs` and `shellcheck` only.
4. Read `scripts/check` and `scripts/check_tests_md.py`. List each external command that they run. Each command must be in `ci` or in the standard environment of `mkShellNoCC`. Report the list.
5. Run `nix develop .#ci --command scripts/check` and `nix develop --command scripts/check`. Both must pass.
6. Do not change `flake.lock`. After the runs, `git diff flake.lock` must be empty. Report it if it is not.

Note: macOS has its own `git`. A local run cannot show that the CI devShell works without `git`. The CI run of Task 2.5 is the real check.

### Task 2.3: workflow command (T1, G1)

Tier reason: one exact line change.

Owns: `.github/workflows/check.yml`.

1. Change the step name to `scripts/check in the CI devShell`.
2. Change the command to `nix develop .#ci --command scripts/check`.

### Task 2.4: TESTS.md top paragraph (T1, G1)

Tier reason: exact replacement text.

Owns: `TESTS.md`.

1. Replace the sentence "CI runs `scripts/check` in the Nix devShell on every pull request and on every push to `main`." with this text: "CI runs `scripts/check` in the `ci` Nix devShell on every pull request and on every push to `main`. The `ci` devShell has only the tools that `scripts/check` uses."
2. Do not change other text.

### Task 2.5: first CI result (M)

1. Run `nix develop --command scripts/check`.
2. Commit Tasks 2.2–2.4 (approval first). Push. Open the PR.
3. Measure the CI run. Record the Nix time.

### Task 2.6: Nix store cache (T2, G2)

Tier reason: the sub-agent must read the action documentation and choose input values.

Owns: `.github/workflows/check.yml`.

1. Read the README of `nix-community/cache-nix-action` at its latest release. Use its current major version. Report the version.
2. Add the cache step after `cachix/install-nix-action` and before the `scripts/check` step.
3. Use a primary key from `runner.os` and `hashFiles('flake.nix', 'flake.lock')`.
4. Use a restore prefix from `runner.os`, so that a changed `flake.nix` can restore an older cache.
5. Set a maximum store size for the Linux garbage collection. Use the input name from the README.
6. Do not turn on the purge of old caches. Purge needs `actions: write`. The workflow has `contents: read` only. Do not change `permissions`.
7. Report each input that you set and the README text that supports it.

### Task 2.7: cache measurement and decision (M)

1. Commit Task 2.6 (approval first). Push.
2. CI run 1 does not find a cache. It saves one.
3. Ask the user to select "Re-run jobs" for that run. CI run 2 restores the cache.
4. Measure both runs. Compare the Nix time plus the cache step time with the result of Task 2.5.
5. Show the numbers to the user and ask D5.
6. If the answer is "remove the cache", run `git revert` for the Task 2.6 commit (approval first). Push.

Note: a cache that a PR saves is available only to that PR branch. After the merge, the first push run on `main` saves a cache for `main`. Later PRs restore it.

### Phase 2 check (M)

1. The CI run of the last commit passes.
2. The PR body has the measurements of Tasks 2.1, 2.5 and 2.7.

---

## Phase 3: one test collection (`chore/tests-md-collection`)

Goal: the TESTS.md check uses the test list of the main pytest run. It does not start its own `pytest --collect-only` in `scripts/check`.

Starts after: Phase 1 is merged. Rebase is not necessary if the worktree starts from `origin/main` after that merge.

Sub-agent use: yes for Tasks 3.1–3.3. They own different files and run at the same time.

Commit prefix: `chore:`.

### Interface (M, before G1)

The main agent gives these names to all three sub-agents:

- pytest option: `--collected-tests-file PATH`. When it is given, pytest writes one test node ID on each line to `PATH`, after the collection.
- checker option: `scripts/check_tests_md.py --collected PATH`. When it is given, the checker reads the node IDs from `PATH`. Without it, the checker runs `pytest --collect-only` as it does now.
- The node ID format is the format of `pytest --collect-only -q`. The checker already parses that format.

### Task 3.1: collection hook (T2, G1)

Tier reason: pytest hooks with a clear specification.

Owns: `tests/conftest.py`.

1. Add `pytest_addoption`. It adds `--collected-tests-file`, default `None`.
2. Add `pytest_collection_finish(session)`. If the option is set, write `item.nodeid` of each item in `session.items`, one on each line.
3. Do not change the fixtures of Phase 1.
4. Run `nix develop --command uv run pytest -q --collected-tests-file <scratch>/ids.txt tests/tools/test_pns.py`. Check that the file has one line for each test that ran.

### Task 3.2: checker option (T2, G1)

Tier reason: a change to argument parsing and the collection function, with the old path kept.

Owns: `scripts/check_tests_md.py`.

1. Add the `--collected PATH` option with `argparse`.
2. With the option, read the node IDs from the file. Keep the lines that contain `::`, as the current code does.
3. Without the option, keep the current behavior.
4. Keep the duplicate-name check for both paths.
5. Update the module docstring for both paths.
6. Run `nix develop --command uv run python scripts/check_tests_md.py`. It must pass.

### Task 3.3: check script order (T1, G1)

Tier reason: exact text.

Owns: `scripts/check`.

1. After `cd "$(dirname "$0")/.."`, add:
   ```bash
   collected_tests="$(mktemp)"
   trap 'rm -f "$collected_tests"' EXIT
   ```
2. Remove the `# TESTS.md` section from its current position.
3. In the `# pytest` section, change the pytest command to `uv run pytest -q --collected-tests-file "$collected_tests"`.
4. After the `# pytest` section, add a `# TESTS.md` section. If `tests` is a directory, run `uv run python scripts/check_tests_md.py --collected "$collected_tests"`. Else run `uv run python scripts/check_tests_md.py`.
5. Run `nix develop --command shellcheck --severity=warning scripts/check`.

### Task 3.4: TESTS.md (M, G2)

Tier reason: the text must describe the reviewed code.

Owns: `TESTS.md`.

1. In "TESTS.md coverage", change the How text: in `scripts/check`, the check reads the test list that the pytest run wrote. When the checker runs alone, it runs `pytest --collect-only`.
2. Add an assumption: the check runs after pytest. When a test fails, `scripts/check` stops, and the TESTS.md check does not run.

### Phase 3 check (M)

1. Run `nix develop --command scripts/check`. It must pass.
2. Remove one entry from `TESTS.md`. Run `scripts/check`. The TESTS.md check must fail and name the test. Restore the entry.
3. Run the checker alone, without `--collected`. It must pass.
4. Measure CI. Expected result: the TESTS.md section takes less than 1 s.

---

## Phase 4: uv download cache (`chore/ci-uv-cache`)

Goal: CI restores the uv download cache and does not download the 25 wheels again.

Risk: the saving can be zero. All 25 packages are pre-built wheels, and uv downloads them in about 4 s. The cache restore also takes time. The uv documentation recommends `uv cache prune --ci` for CI because of this. That command removes pre-built wheels, so this phase does not use it.

Starts after: Phase 2 is merged.

Sub-agent use: yes for Tasks 4.1 and 4.2. They own different files.

Commit prefix: `chore:`.

### Task 4.1: cache step (T1, G1)

Tier reason: exact values.

Owns: `.github/workflows/check.yml`.

1. Read the README of `actions/cache` at its latest release. Use its current major version.
2. At the job level, add `env:` with `UV_CACHE_DIR: ${{ runner.temp }}/uv-cache`.
3. Before the `scripts/check` step, add an `actions/cache` step:
   - `path: ${{ runner.temp }}/uv-cache`
   - `key: uv-${{ runner.os }}-${{ hashFiles('uv.lock') }}`
   - `restore-keys: uv-${{ runner.os }}-`
4. Do not add `uv cache prune`.

### Task 4.2: TESTS.md (T1, G1)

Tier reason: exact text.

Owns: `TESTS.md`.

1. In "Dependency install", add this assumption: "In CI, uv can take the wheels from a cache that is keyed on `uv.lock`. The versions are the same as in `uv.lock`."

### Task 4.3: measurement and decision (M)

1. Run `nix develop --command scripts/check`. Commit (approval first). Push. Open the PR.
2. CI run 1 does not find a cache. It saves one.
3. Ask the user to select "Re-run jobs". CI run 2 restores the cache.
4. Compare the cache step time plus the `uv sync` time in run 2 with the `uv sync` time of the base runs.
5. Show the numbers to the user and ask D6.
6. If the answer is "no", close the PR without a merge. Remove the worktree and the branch with the user's approval.

---

## Phase 5: parallel tests (`chore/parallel-tests`)

Goal: run the tests on both vCPUs, if D7 says so.

Starts after: Phases 1–4 are merged or closed.

Sub-agent use: 5A has one T3 task. The other tasks are T1 or M.

### Task 5.1: measurement and decision (M)

1. Measure the latest two `main` runs. Record the pytest time and the job time.
2. Show the numbers to the user and ask D7. Give this guide. On 2 vCPUs, parallel tests save at most about half of the pytest time. Each worker also needs a few seconds to start. If pytest takes 30 s or less, the saving is about 10 s or less.
3. If the answer is "no Phase 5", stop. Update the plan status.

### Option 5A: pytest-xdist

#### Task 5A.1: dependency (M)

Tier reason: only the main agent changes the lockfile.

1. Run `nix develop --command uv add --dev pytest-xdist`.
2. Run `nix develop --command uv lock --check`.

#### Task 5A.2: collection hook under xdist (T3, G1)

Tier reason: subtle correctness. With xdist, the controller process does not collect tests, and each worker runs the conftest hooks.

Owns: `tests/conftest.py`.

1. Read `xdist/newhooks.py` and `xdist/dsession.py` at the locked version.
2. In the controller, write the test node IDs from `pytest_xdist_node_collection_finished(node, ids)`. Write them one time only. Mark the hook `@pytest.hookimpl(optionalhook=True)`, so that pytest without xdist does not reject it.
3. In a worker (`hasattr(config, "workerinput")`), do not write the file.
4. Without `-n`, keep the Phase 3 behavior.
5. Keep the Phase 1 cache. Each worker has its own cache. Each worker designs each pulse one time.
6. Test both modes: `uv run pytest -q -n 2 --collected-tests-file <scratch>/a.txt` and `uv run pytest -q --collected-tests-file <scratch>/b.txt`. The two files must have the same lines after `sort`.

#### Task 5A.3: check script (T1, G1)

Tier reason: exact text.

Owns: `scripts/check`.

1. Change the pytest command to `uv run pytest -q -n auto --dist loadscope --collected-tests-file "$collected_tests"`.

#### Task 5A.4: TESTS.md (M, G2)

Owns: `TESTS.md`.

1. In the top paragraph, add: "`scripts/check` runs pytest with one worker process for each CPU (pytest-xdist)."

#### Task 5A.5: distribution mode (M)

1. Commit (approval first). Push. Open the PR. Measure the run with `--dist loadscope`.
2. Push a commit with `--dist load` (approval first). Measure.
3. Keep the faster mode. Record both numbers in the PR body.

### Option 5B: two CI jobs

#### Task 5B.1: check script parts (T2, G1)

Tier reason: a script interface with a default that must not change local use.

Owns: `scripts/check`.

1. Add an optional argument: `all` (default), `static-and-tools` or `physics`.
2. `all` runs the current checks.
3. `static-and-tools` runs `uv sync`, ruff, pytest on `tests/tools`, the TESTS.md check without `--collected`, the JavaScript tests and shellcheck.
4. `physics` runs `uv sync` and pytest on `tests/physics`.

#### Task 5B.2: workflow jobs (T2, G1)

Tier reason: workflow structure with caches from Phases 2 and 4.

Owns: `.github/workflows/check.yml`.

1. Use a matrix with the two parts. Each job keeps the Nix and uv cache steps.
2. Keep the job name `check` in the matrix job names, so that the PR checks stay readable.

#### Task 5B.3: TESTS.md (M, G2)

Owns: `TESTS.md`.

1. In the top paragraph, say that CI runs `scripts/check` in two parallel jobs, and name the parts.

#### Task 5B.4: measurement (M)

1. Measure the wall time of the workflow run (first job start to last job end).
2. Record the billed minutes for the two jobs. Two jobs use more billed minutes than one job.

### Phase 5 check (M)

1. Run `nix develop --command scripts/check`.
2. For 5A: remove one TESTS.md entry. `scripts/check` must fail at the TESTS.md check. Restore the entry.
3. Measure CI. Put the numbers of Task 5.1 and this phase in the PR body.

---

## After all phases

1. Measure the latest two `main` runs. Add a "Result" table to this plan, with the baseline and the new times.
2. Move lasting facts into `TESTS.md`. Delete this plan file before its branch merges, or merge it with status "done", as the user decides.
