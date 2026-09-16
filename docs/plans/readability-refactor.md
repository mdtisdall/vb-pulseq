# Plan: readability refactor

Status: done. Every phase is merged, in PRs #26, #27, #29, #30, #31, #32, #33, #34
and #35. The deferred phase X1 needs D5. The deferred phase X2 is not planned yet.

This plan implements part 2 ("Simplification and readability") of the code
review on branch `docs/code-review-report`
(`docs/reviews/2026-09-15-code-review.md`). Section numbers such as "2.1 (a)"
refer to that report. The plan does not include part 1 (physics checks).

Base: `origin/main` at `7f29eb7`.

## Terms

| Term | Meaning in this plan |
|---|---|
| Phase | One branch, one worktree and one pull request (PR). |
| Task | One unit of work that one agent does. A task owns a list of files. |
| Subtask | One step in a task. The same agent does all subtasks of a task, in order. |
| Main agent | The Claude session that owns the phase. It does all git writes, dependency syncs, reviews and checks. |
| M | The main agent does the task itself. |
| T1 | `haiku` sub-agent. Mechanical work with exact instructions. |
| T2 | `sonnet` sub-agent. Clear specification, some judgment. |
| T3 | `opus` sub-agent. Design or subtle correctness. |
| Group | Tasks in the same group run at the same time. Groups run in order: G1, then G2. |
| Output check | The byte-for-byte comparison of `scripts/refactor-outputs` results. See "Output check for a phase" in Phase 0. |

## Rules for all phases

1. Start each phase with the `start-task` skill. Finish it with the `ship` skill.
   `start-task` accepts only the branch types `feature`, `fix`, `docs` and `chore`. Use `feature/<name>` for a refactor phase.
   Start the commit message and the PR title with `refactor:`, as in PR #11.
2. Run `nix develop --command uv sync --frozen` one time in each new worktree. Do this before any sub-agent starts.
3. Give each sub-agent the prompt template from the `parallel-agents` skill.
4. Two tasks in the same group must not own the same file.
5. Sub-agents do not run git commands that write. The main agent does `git mv`, `git add` and `git commit`.
6. These phases are refactors. The behavior must not change. Do not change a test assertion unless the task says so.
7. The main agent reads each sub-agent diff before it runs the checks.
8. Before each PR, the main agent runs `nix develop --command scripts/check` and the output check.
9. If the output check finds a difference, stop. Explain the difference or correct it before the PR.
10. Show the commit message to the user and wait for approval before `git commit`.
11. `ruff format` also formats Python code blocks in Markdown files. Format code blocks in documents before the check.
12. Give each sub-agent its own scratch directory, `<scratchpad>/<phase>/agent/`. Tell it to write nothing outside that directory and the worktree. In Phase 2 a sub-agent used the phase scratch directory for its own comparison and deleted the reference outputs of the output check.
13. Do not let a sub-agent run `scripts/refactor-outputs`. Two runs at the same time interfere. The main agent runs it.
14. Name the forbidden git commands in each sub-agent prompt: `reset`, `restore`, `checkout`, `clean`, `stash`, `add`, `commit`, `push`, `rebase`, `merge`, `worktree`. "Do not run git commands that write" is not enough. In Phase 4 a sub-agent ran `git reset` and discarded another task's finished work in the same worktree. To read an earlier version of a file, a sub-agent runs `git show HEAD:<path> > <its scratch directory>/<name>`.
15. After each group of sub-agents, run `git status` and check that every file you expect is changed, and that no earlier change is gone. A report that says "done" is not evidence that the work is still in the worktree.

## Decisions to make before the work starts

The main agent asks the user these questions (AskUserQuestion) before the phase that needs the answer.

| ID | Question | Needed by | Answer |
|---|---|---|---|
| D1 | Units: put the unit in the name (`te_s`, `column_width_m`) or in a comment, as `SpinEchoParams` does now? | Phase 4 | The unit in the name, for every field that has one. |
| D2 | Why does the 180° pulse have a phase offset of π/2? Give the text for the comment. | Phase 4 | The CPMG condition: 90° from the excitation, so a flip-angle or B1 error of the refocusing pulse partly cancels instead of adding phase to the echo. |
| D3 | Report layout: a package `vb_pulseq/report/` with one module for each card? Must `vb_pulseq.report` still export `_max_envelope`, `_active_samples` and `_PNS_MAX_POINTS` for the tests? | Phase 7 | A package with one module for each card. The tests import the three names from the card module that owns them. |
| D4 | Tests: split into `tests/physics/` and `tests/tools/`? | Phase 8 | Yes. `conftest.py` stays at the top of `tests/`. |
| D5 | "Result or reason" dataclasses (2.3): change them, or keep them? | Deferred phase X1 | Not answered yet. |
| D6 | Numbers in the docs (2.1 (i)): remove them from the `spin_echo.py` docstring only, or also generate the test plan tables from the tools? | Phase 4 and deferred phase X2 | Trim the docstring only. Deferred phase X2 stays deferred. |

## Phase order and parallel work

```mermaid
flowchart LR
  P0[Phase 0<br/>baseline] --> P1[Phase 1<br/>seq_utils]
  P1 --> P2[Phase 2<br/>spin_echo one TR]
  P2 --> P3[Phase 3<br/>bandwidths module]
  P3 --> P4[Phase 4<br/>names and units]
  P1 --> P5[Phase 5<br/>report assets]
  P1 --> P6[Phase 6<br/>report Lane]
  P5 --> P7[Phase 7<br/>report package]
  P6 --> P7
  P4 --> P8[Phase 8<br/>tests]
  P7 --> P8
```

- PR #26 (Phase 0, `scripts/refactor-outputs`) merges first. Every later phase uses the script.
- Phase 1 goes next. Phases 2 and 5 use its helpers.
- After Phase 1 merges, two tracks run at the same time in different worktrees and sessions:
  - Sequence track: Phase 2, then 3, then 4.
  - Report track: Phases 5 and 6 at the same time, then Phase 7.
- Phase 8 goes last. It changes most test files.

### File overlap between phases that run at the same time

| Phases | Shared file | What to do |
|---|---|---|
| 5 and 6 | `src/vb_pulseq/report.py` | Phase 5 changes lines 877–1668 (render and template). Phase 6 changes lines 65–800 (data functions). The hunks do not overlap. The phase that merges second rebases on `origin/main`. |
| 4 and 7 | `tests/test_report.py` | Phase 4 renames `slice_thickness`. Phase 7 changes the imports. The phase that merges second rebases. |

No other file is in two phases of different tracks.

---

## Phase 0: baseline and output check (`chore/refactor-outputs`)

Status: done on 2026-09-15, at `7f29eb7`. PR #26 adds the script for Task 0.2. It must merge before Phase 1 starts.

Goal: make the output check that each later phase uses.

### Task 0.1: baseline worktree (M, done)

Tier reason: git writes and dependency sync. Only the main agent can do these.

1. Create the baseline: `git -C /Users/dylan/dev/vb_pulseq worktree add --detach .worktrees/base origin/main`.
2. Sync its dependencies one time.

### Task 0.2: output script (M, done)

Tier reason: the script is short, and the main agent runs it in every phase.

The script is `scripts/refactor-outputs` in the repository. Each session and each track uses the same version from git. Run it in the devShell:

```bash
nix develop --command scripts/refactor-outputs <worktree> <out_dir>
```

It deletes `<out_dir>` first. Then it writes:

1. The six `.seq` files from `uv run vb-spin-echo <out>/seq`.
2. The standard output of `uv run vb-spin-echo-bandwidths` to `<out>/bandwidths.txt`.
3. The `.seq` file for `5mm_bw260` at `shortest_tr`, from a short Python command.
4. `seq-report` HTML for `vb-spin-echo-5mm-bw260` and `vb-spin-echo-3mm-bw100`. Each report takes about 30 s.

It does not keep the "Wrote ..." lines. They contain the path. One run takes about 100 s.

### Task 0.3: check that the outputs repeat (M, done)

1. Run the script two times in the baseline, to two directories.
2. Compare with `diff -r`.
3. If a file differs (for example a time stamp), find the cause. Remove that part before you compare, and record it in the script.

Result: the two runs at `7f29eb7` were identical. Nothing had to be removed. A one-byte change to a copied `.seq` file made `diff -r` fail.

### Output check for a phase (M)

The reference outputs are not kept between sessions. Make them again in each phase:

1. Refresh the baseline: `git -C /Users/dylan/dev/vb_pulseq/.worktrees/base checkout --detach origin/main`. Run `git fetch origin` first.
2. If `uv.lock` changed, sync the baseline dependencies.
3. Run the phase worktree's `scripts/refactor-outputs` for the baseline, to `<scratchpad>/base`.
4. Run it for the phase worktree, to `<scratchpad>/phase`.
5. Run `diff -r <scratchpad>/base <scratchpad>/phase`. The directories must be identical.

Use the script of the phase worktree for both runs. Then a change to the script in a phase applies to both sides.

Do not run two output checks at the same time on the same baseline worktree. The two tracks can refresh `.worktrees/base` to different commits.

---

## Phase 1: shared helpers (`feature/seq-utils`)

Status: done. PR #27, merged on 2026-09-15 as `88e9553`. The output check was identical to `7badd4d`.

Review items: 2.3 (block walk, `GAMMA`, `_hold_samples`, `SliceThickness` lookup, `moments.pathway` docstring), and the tolerance and sample-time helpers from 2.1 (d) and (e).

### Task 1.1: helper interface (M)

Tier reason: other phases depend on these names. The main agent fixes them before any sub-agent starts.

1. Write the signatures and docstrings for `src/vb_pulseq/seq_utils.py`:
   - `GAMMA` (Hz/T).
   - `TIME_TOLERANCE` (s).
   - `iter_blocks(seq)`, which yields `BlockTiming(block_id, start_s, duration_s, block)`. The end of a block is `start_s + duration_s`. `rf_exposure.py` and `report.py` need that end time.
   - `hold_samples(rf, raster)`, moved from `rf_profiles._hold_samples`.
   - `sample_time(adc, i)`, which gives `adc.delay + (i + 0.5) * adc.dwell`.
   - `slice_thickness(seq)`, which gives the `SliceThickness` definition as a float, or None.
2. Give these signatures to Tasks 1.2 to 1.6 as read-only context.

### Task 1.2: helper module and tests (T2, G1)

Owns: `src/vb_pulseq/seq_utils.py`, `tests/test_seq_utils.py`.

Tier reason: new code with tests. The specification is clear.

1. Write the tests first: a sequence of three blocks for `iter_blocks`, a block pulse for `hold_samples`, and an ADC for `sample_time`.
2. Write the module. Move the `_hold_samples` body without changes.
3. Run `uv run pytest -q tests/test_seq_utils.py`.

### Task 1.3: `moments.py` (T2, G2)

Owns: `src/vb_pulseq/moments.py`.

Tier reason: the docstring equation must be correct. This needs some judgment.

1. Use `iter_blocks` in `adc_moments`.
2. Use `sample_time` for `sample_times`.
3. Add a docstring to `pathway` with the equation from review 2.3. Check the equation against the code. If the equation and the code do not agree, do not change the code. Report it.
4. Run `uv run pytest -q tests/test_moments.py`.

### Task 1.4: `rf_profiles.py` and `column.py` (T1, G2)

Owns: `src/vb_pulseq/rf_profiles.py`, `src/vb_pulseq/column.py`, `tests/test_rf_profiles.py`.

Tier reason: replace names with imports. No design.

1. Import `GAMMA`, `TIME_TOLERANCE`, `hold_samples` and `slice_thickness` from `seq_utils`.
2. Delete the local definitions of `GAMMA`, `TIME_TOLERANCE` and `_hold_samples`.
3. Use `slice_thickness(seq)` in `pulse_profiles` and `column_cross_section`.
4. Run `uv run pytest -q tests/test_rf_profiles.py tests/test_column.py`.

### Task 1.5: `rf_exposure.py` (T1, G2)

Owns: `src/vb_pulseq/rf_exposure.py`, `tests/test_rf_exposure.py`.

Tier reason: replace names with imports. No design.

1. Import `GAMMA` and `hold_samples` from `seq_utils`, not from `rf_profiles`.
2. Use `iter_blocks` in `rf_exposure`.
3. In `tests/test_rf_exposure.py`, change `rf_profiles.GAMMA` to `seq_utils.GAMMA`.
4. Run `uv run pytest -q tests/test_rf_exposure.py`.

Note: Task 1.4 removes `_hold_samples` from `rf_profiles.py` at the same time. The test in step 4 can fail until both tasks are complete. Run it at the end of the task.

### Task 1.6: `report.py` (T1, G2)

Owns: `src/vb_pulseq/report.py`.

Tier reason: two small replacements.

1. Delete `GAMMA` at line 25 and import it from `seq_utils`.
2. Use `iter_blocks` in `sequence_data`. Keep `duration` for the block table.
3. Run `uv run pytest -q tests/test_report.py`.

### Phase 1 check (M)

1. Read the five diffs.
2. Run `scripts/check` and the output check. All outputs must be identical.

---

## Phase 2: one literal TR in `spin_echo.py` (`feature/spin-echo-one-tr`)

Status: done. PR #29, merged on 2026-09-15 as `d1a0604`. The output check was identical to `88e9553`.

Review items: 2.1 (a), (b), (c), (d), (e), (g). Test item: the hard-coded block numbers in 2.4.

### Task 2.1: event dataclasses and one TR (T3, G1)

Owns: `src/vb_pulseq/spin_echo.py`.

Tier reason: TE timing, raster rounding and the order of events in the `.seq` file are subtle. A mistake gives a file that passes the timing check but has a different echo time.

1. Replace the tuples from `_column_events` and `_readout_events` with frozen dataclasses that have named fields.
2. Write a function that returns one TR as a literal list of blocks, in play order, with two TE-fill delays.
3. Write `block_starts(blocks)` with `itertools.accumulate`.
4. Compute the two TE-fill delays and the shortest TE from the block start times. Delete `_echo_halves` and `_shortest_te`.
5. In `build_sequence`, add the blocks in the same order as now. Put the UI flag labels in the first block. Put the AVG label in the readout block. Remove the search for the ADC event and remove `blocks[-1]`.
6. Keep the order in which events and labels are made and added. The event IDs in the `.seq` file can depend on that order.
7. Keep `bandwidth_table` and `bandwidths_main` working with the new functions. Phase 3 moves them.
8. Run `uv run pytest -q tests/test_spin_echo.py`.

### Task 2.2: tests without block numbers (T1, G1)

Owns: `tests/test_spin_echo.py`.

Tier reason: mechanical. Each replacement has an example in the same file (`_readout_block`).

1. Replace `seq.get_block(2)` (line 163) with a search for the block that has `gz` and `gx` and no RF.
2. Replace `seq.get_block(1)` (lines 208 and 315) with a search for the excitation block.
3. Use `seq_utils.iter_blocks` in `_excitation_starts`.
4. Use `seq_utils.sample_time` at line 167.
5. Do not change any assertion.
6. Run `uv run pytest -q tests/test_spin_echo.py`.

Tasks 2.1 and 2.2 own different files, so they run at the same time.

### Task 2.3: constants, helpers and names (T1, G2)

Owns: `src/vb_pulseq/spin_echo.py`.

Tier reason: mechanical edits with exact instructions. It follows Task 2.1 because it changes the same file.

1. Add `ADC_DELAY_RASTER = 1e-6` with the comment "s, the .seq file stores ADC delays in µs". Use it at the two places where the code has `1e-6`.
2. Use `seq_utils.TIME_TOLERANCE` for each time tolerance of `1e-9`.
3. Use `seq_utils.sample_time` for each `(... + 0.5) * dwell`.
4. Add a docstring to `_ceil_to_raster`: "Round `t / raster` to 6 decimals before the ceiling, so that 3.0000000001 rasters gives 3."
5. Make `VARIANTS` with `variant_name`: `{variant_name(p): p for p in ...}`.
6. Split `_readout_events` in two functions: the ADC from the bandwidth, then the readout gradient and prephaser from the ADC. Do not change a calculation.
7. Run `uv run pytest -q tests/test_spin_echo.py`.

Note: step 6 is a small design change. If the T1 result is not clean, the main agent gives step 6 to a T2 sub-agent.

### Phase 2 check (M)

1. Read the diff of `spin_echo.py` against the TE formulas in the old `_echo_halves`.
2. Run `scripts/check` and the output check. The six `.seq` files, the shortest-TR file, the bandwidth table and the reports must be identical.

---

## Phase 3: bandwidth module (`feature/bandwidths-module`)

Status: done. PR #30, merged on 2026-09-15 as `188ec06`. The output check was identical to `d1a0604`.

Review item: 2.1 (h).

### Task 3.1: move the bandwidth table (T2, G1)

Owns: `src/vb_pulseq/bandwidths.py` (new), `src/vb_pulseq/spin_echo.py`, `tests/test_bandwidths.py` (new), `tests/test_spin_echo.py`, `pyproject.toml`.

Tier reason: a code move, but the moved code uses the new event dataclasses from Phase 2. The imports need some judgment.

1. Move `TABLE_BANDWIDTHS`, `FAT_SHIFT_PPM`, `bandwidth_table` and `bandwidths_main` (renamed to `main`) to `bandwidths.py`.
2. `bandwidth_table` uses `_column_events`, `_readout_events` and `_echo_timing`. Make the three public in `spin_echo.py` (`column_events`, `readout_events`, `echo_timing`), so that one module does not import the private names of another.
3. Move `test_bandwidth_table_limits`, `test_shortest_te_from_table_builds_and_one_step_shorter_does_not` and `test_bandwidths_main_prints_table` to `tests/test_bandwidths.py`. Do not change an assertion.
4. In `pyproject.toml`, change the script to `vb-spin-echo-bandwidths = "vb_pulseq.bandwidths:main"`.
5. Change the text "`vb-spin-echo-bandwidths` prints ..." in the `spin_echo.py` docstring so that it names the new module.
6. Run `uv run pytest -q` and check that the test count stays 278.

### Task 3.2: sync the entry point (M, after Task 3.1)

Tier reason: a dependency sync. Only the main agent syncs.

1. Run `nix develop --command uv sync --frozen`.
2. If `--frozen` fails because the lock is out of date, run `uv lock` and add `uv.lock` to the PR.
3. Run `uv run vb-spin-echo-bandwidths` and check that it prints the table.

### Phase 3 check (M)

Run `scripts/check` and the output check. `bandwidths.txt` must be identical.

---

## Phase 4: names, units and comments (`feature/spin-echo-names`)

Status: done. PR #33, merged on 2026-09-16 as `c386500`. The output check was identical to `e6703bb`.

Review items: 2.1 (f) and (i). Needs D1, D2 and D6.

### Task 4.1: rename and units (T1, G1)

Owns: `src/vb_pulseq/spin_echo.py`, `src/vb_pulseq/bandwidths.py`, `tests/test_spin_echo.py`, `tests/test_bandwidths.py`, `tests/test_column.py`, `tests/test_rf_profiles.py`, `tests/test_report.py`, `tests/test_moments.py`.

Tier reason: a rename with a list of exceptions. The exceptions are exact.

1. Rename the field `SpinEchoParams.slice_thickness` to `column_width` in all owned files.
2. Do not rename these:
   - the keyword argument `slice_thickness=` in calls to pypulseq (`sigpy_n_seq`, `make_sinc_pulse`)
   - the definition name `"SliceThickness"`
   - the `ColumnCrossSection` and `PulseProfile` fields.
3. If D1 is "unit in the name": rename the other `SpinEchoParams` fields with the names that the main agent gives. If D1 is "comment": make no change.
4. Run `uv run pytest -q`.

Note for the output check: `scripts/refactor-outputs` uses `SpinEchoParams.tr` in its shortest-TR command. The phase worktree's script also runs on the baseline, which keeps the old name. If D1 renames `tr`, the main agent changes the script in this phase so that it works with both names. Then the main agent runs the output check.

### Task 4.2: helper for the select axis (T1, G1)

Owns: `src/vb_pulseq/seq_utils.py`, `tests/test_seq_utils.py`.

Tier reason: a small function with a test. The main agent gives the signature.

1. Add `on_axis(trap, channel)`. It returns a copy of the trapezoid on the other channel.
2. Add a test.
3. Run `uv run pytest -q tests/test_seq_utils.py`.

Tasks 4.1 and 4.2 own different files, so they run at the same time.

### Task 4.3: comments and docstring (T1, G2)

Owns: `src/vb_pulseq/spin_echo.py`, `tests/test_column.py`, `tests/test_rf_profiles.py`.

Tier reason: edits with exact text from D2 and D6.

1. Replace `gy_ref.channel = "y"` with `on_axis(gy_ref, "y")`.
2. Replace `_trapezoid_on` in the two test files with `seq_utils.on_axis`.
3. Add the D2 comment at the 180° phase offset.
4. Apply D6 to the module docstring. Keep the design reasons. Remove the numbers that D6 says to remove.
5. Run `uv run pytest -q`.

### Phase 4 check (M)

1. Search the diff for `slice_thickness` and check each remaining use against the exception list in Task 4.1.
2. Run `scripts/check` and the output check.

---

## Phase 5: report template, style and script as files (`feature/report-assets`)

Status: done. PR #31, merged on 2026-09-15 as `2575c4e`. The output check was identical to `188ec06`.

Review items: 2.2 (package data, template substitution).

### Task 5.1: move the assets (T2, G1)

Owns: `src/vb_pulseq/report.py`, `src/vb_pulseq/report_assets/template.html`, `src/vb_pulseq/report_assets/report.css`, `src/vb_pulseq/report_assets/report.js` (all new except `report.py`), `tests/test_report.py`.

Tier reason: mostly a move, but string escapes and exact bytes need care.

1. Move `_SCRIPT` to `report.js`. The Python string has escapes such as `\\u2014` and `\\u2212`. In the `.js` file, write each one as the JavaScript source text (`—`). Do not write the character itself.
2. Move the `<style>` content of `_TEMPLATE` to `report.css`. Put a placeholder in the template where the style was.
3. Move the rest of `_TEMPLATE` to `template.html`.
4. Load the three files with `importlib.resources`.
5. Replace the chain of `.replace` calls with one dict of placeholders and one loop.
6. After the loop, raise an error if the page still contains a placeholder. Add a test for this error.
7. Run `uv run pytest -q tests/test_report.py`.

Note: hatchling puts non-Python files in the package directory into the wheel. This was checked with `uv build --wheel` on `7f29eb7`.

### Phase 5 check (M)

1. Run `scripts/check` and the output check. The HTML must be identical. A difference in the script part usually means an escape error from step 1.
2. Run `uv build --wheel -o <scratchpad>` and check that the wheel contains the three asset files.

---

## Phase 6: one Lane dataclass (`feature/report-lane`)

Status: done. PR #32, merged on 2026-09-15 as `e6703bb`. Rebased onto PR #31 first. The output check was identical to `2575c4e`.

Review items: 2.2 (Lane dataclass, `column_data`).

### Task 6.1: Lane dataclass (T2, G1)

Owns: `src/vb_pulseq/report.py`.

Tier reason: a small design (field order, defaults), with the JSON output as the specification.

1. Add a frozen dataclass `Lane`. Put the fields in the same order as the keys in the dicts now: id, title, unit, color, kind, segments, domain, ticks, tick_labels, empty, fill. The JSON key order must not change.
2. The ADC lane has `windows` and no `segments` or `fill`. Use a separate dataclass `GateLane` for it, or keep it as a dict. Do not change its JSON.
3. Use `Lane` in `_value_lane`, `_pulse_lane`, `_pns_lane` and `spectrum_data`. Convert with `dataclasses.asdict` where the data becomes JSON.
4. Replace the change of the RF phase lane after it is made (lines 172–186) with the `Lane` fields.
5. Make `column_data` with one helper that converts meters to millimeters, not field by field.
6. Run `uv run pytest -q tests/test_report.py`.

### Phase 6 check (M)

Run `scripts/check` and the output check. The HTML must be identical, including the JSON payload.

---

## Phase 7: report package (`feature/report-package`)

Status: done. PR #34, merged on 2026-09-16 as `655d48a`. Rebased onto PR #33 first. The output check was identical to `c386500`.

Review item: 2.2 (one module for each card). Needs D3. Starts after Phases 5 and 6 merge.

The layout below assumes D3 is "yes". Change the names if D3 gives other names.

| Module | Content |
|---|---|
| `report/__init__.py` | `SEQUENCES`, `timing_errors`, `render_report`, `write_report`, `main` |
| `report/markup.py` | `_table`, `_fmt`, `_sig`, `_blocks_cell`, `_points`, `Lane`, `_lanes_json`, `_AXIS_COLOR` |
| `report/diagram.py` | `_gradient_points`, `_points`, `sequence_data`, `_timing_html` |
| `report/pulses_card.py` | pulse profile data, table and charts |
| `report/column_card.py` | column data and HTML |
| `report/spectrum_card.py` | spectrum data and HTML |
| `report/exposure_card.py` | RF exposure data and HTML |
| `report/pns_card.py` | PNS data, `_max_envelope`, `_active_samples`, HTML |
| `report/assets/` | the three files from Phase 5 |

The names end in `_card` so that they do not look like `vb_pulseq.column` and `vb_pulseq.pns`.

### Task 7.1: move the files (M, G1)

Tier reason: git writes.

1. `git mv src/vb_pulseq/report.py src/vb_pulseq/report/__init__.py`.
2. `git mv src/vb_pulseq/report_assets src/vb_pulseq/report/assets`.
3. Change the resource path in `__init__.py`.
4. Run `uv run pytest -q tests/test_report.py`. The entry point `vb_pulseq.report:main` does not change.

### Task 7.2: make the card modules (T1, six sub-agents, G2)

Result: one `sonnet` sub-agent did the whole split, not six `haiku` agents. Every card module imports the shared module. Parallel agents would have needed two waves for that. They could also have disagreed on where each helper belongs.

The shared module is `markup.py`, not `html.py`. A submodule named `html` shadows the standard library `html` in the package. Importing the submodule binds its name on the package, and that namespace is the namespace of `__init__.py`. `render_report` there uses `html.escape`.

Each sub-agent owns one new module from the table, except `__init__.py`.

Tier reason: copy functions without changes. Six files, no shared file.

1. Copy the functions for the module from `report/__init__.py`, without changes.
2. Add the imports that the functions need.
3. Do not change `__init__.py`.
4. Run `uv run python -c "import vb_pulseq.report.<module>"`.

Dependency between modules: the card modules import `markup.py`. The sub-agents write against the function names in the table. The main agent checks the imports after G2.

### Task 7.3: change `__init__.py` and the tests (T1, G3)

Owns: `src/vb_pulseq/report/__init__.py`, `tests/test_report.py`.

Tier reason: delete the copied functions and add imports.

1. Delete the functions that Task 7.2 copied. Import them from the card modules.
2. Apply D3 for `_max_envelope`, `_active_samples` and `_PNS_MAX_POINTS`: keep the names importable from `vb_pulseq.report`, or change the tests to import them from `pns_card`.
3. Run `uv run pytest -q tests/test_report.py`.

### Phase 7 check (M)

1. For each moved function, compare the old and the new body with `diff`. They must be identical.
2. Run `scripts/check` and the output check.
3. Run `uv build --wheel` and check that the wheel contains `report/assets/`.

---

## Phase 8: tests (`feature/tests-layout`)

Status: done. PR #35, merged on 2026-09-16 as `b85bcf3`. The test count stayed 283, and no source file changed, so the output check did not apply.

Result: Task 8.1 listed all 142 test functions. It found no whole test worth deleting. Only one assertion was repeated: the simulated FWHM against the nominal column width, in five tests. It stays in the dedicated column test and goes from the other four. The residual-phase tests in `physics/test_spin_echo.py` and `tools/test_rf_profiles.py` look alike, but the first checks the design and the second checks four `rf_profiles` metrics. Both stay.

Review item: 2.4 (repeated checks, test layout). Needs D4. Starts after Phases 4 and 7 merge.

### Task 8.1: list the checks (T2, G1)

Owns: a file in the session scratchpad only.

Tier reason: read all test files and group the assertions by property. This needs judgment, but it changes no file.

1. For each test function, write one line with four items: the file, the function, the property that it checks, and the input.
   The input is the `vb-spin-echo` sequence or a small made-up sequence.
2. Mark each property that more than one test checks.
3. For each marked property, propose one test to keep. Keep sequence properties in the sequence tests. Keep analysis properties in the analysis tests, with made-up sequences.

### Task 8.2: decide (M, after Task 8.1)

1. Read the list from Task 8.1.
2. Show the proposed deletions to the user. Get approval.

### Task 8.3: move the test files (M, G2)

Tier reason: git writes. Only if D4 is "yes".

1. `git mv` the sequence tests (`test_spin_echo.py`, `test_bandwidths.py`) to `tests/physics/`.
2. `git mv` the other tests to `tests/tools/`.
3. Keep `tests/conftest.py` at the top. `test_pns.py` and `test_report.py` use its fixture.
4. Run `uv run pytest -q`. The number of tests must not change.

### Task 8.4: remove repeated checks (T1, one sub-agent for each file, G3)

Each sub-agent owns one test file from the approved list in Task 8.2.

Tier reason: delete or change the functions that the approved list names. Exact instructions.

1. Delete or change only the functions that the list names.
2. Run `uv run pytest -q <file>`.

### Phase 8 check (M)

1. Compare the test count before and after. The difference must equal the approved deletions.
2. Run `scripts/check`. The output check is not necessary, because no source file changes.

---

## Deferred phases

These need a decision before they are planned in detail.

### X1: "Result or reason" dataclasses (D5)

Change `ColumnCrossSection`, `GradientSpectrum` and `PnsPrediction` so that a result without a value is a separate type. This changes the public interface of three modules, the report and their tests. Tier: T3 for the design, then T2 for each module. Do it after Phase 7, because the card modules use these types.

### X2: generated documentation tables (D6)

Generate the "Sequences under test" tables in `docs/scanner-test-plan.md` from `bandwidth_table` and `pulse_profiles`. This is a new feature, not a refactor. Plan it as a feature task.

## Summary

| Phase | Branch | Tasks (tier, group) | Runs at the same time as | Waits for |
|---|---|---|---|---|
| 0 | `chore/refactor-outputs` (PR #26) | 0.1 M, 0.2 M, 0.3 M (all done) | none | none |
| 1 | `feature/seq-utils` | 1.1 M, 1.2 T2 G1, 1.3 T2 G2, 1.4 T1 G2, 1.5 T1 G2, 1.6 T1 G2 | none | 0 |
| 2 | `feature/spin-echo-one-tr` | 2.1 T3 G1, 2.2 T1 G1, 2.3 T1 G2 | 5, 6 | 1 |
| 3 | `feature/bandwidths-module` | 3.1 T2 G1, 3.2 M | 5, 6, 7 | 2 |
| 4 | `feature/spin-echo-names` | 4.1 T1 G1, 4.2 T1 G1, 4.3 T1 G2 | 5, 6, 7 | 3, D1, D2, D6 |
| 5 | `feature/report-assets` | 5.1 T2 G1 | 2, 3, 4, 6 | 1 |
| 6 | `feature/report-lane` | 6.1 T2 G1 | 2, 3, 4, 5 | 1 |
| 7 | `feature/report-package` | 7.1 M G1, 7.2 T1 ×6 G2, 7.3 T1 G3 | 2, 3, 4 | 5, 6, D3 |
| 8 | `feature/tests-layout` | 8.1 T2 G1, 8.2 M, 8.3 M G2, 8.4 T1 G3 | none | 4, 7, D4 |

Tier count: one T3 task (2.1). Six T2 tasks (1.2, 1.3, 3.1, 5.1, 6.1, 8.1). Most of the other sub-agent tasks are T1. The main agent keeps the interface design (1.1), all git writes, all syncs, all reviews and all output checks.

After the last phase merges, delete this plan file in the same PR, or in a separate documentation PR.
