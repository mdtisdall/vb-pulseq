# Plan: zoom and pan in the seq-report charts

Status: done. All phases are merged: Phase 1 in PR #44, Phase 2 in PR #45, Phase 3 in
PR #46 and Phase 4 in PR #49 (`3fbbb14`), on 2026-09-16. Phase 4 went before the pathway
card's Phase 3 (user decision). That phase adds `_zoom_controls` to its chart.

Base: `origin/main` at `28010f0`.

This plan adds zoom and pan along the x axis to the four line charts of
`seq-report`. It also puts the PNS prediction into the report at full time
resolution, so that a zoomed PNS chart shows the real samples.

## Terms

| Term | Meaning in this plan |
|---|---|
| Phase | One branch, one worktree and one pull request (PR). |
| Task | One unit of work that one agent does. A task owns a list of files. |
| Subtask | One step in a task. The same agent does all subtasks of a task, in order. |
| Main agent | The Claude session that owns the phase. It does all git writes, dependency syncs, reviews, checks and browser checks. |
| M | The main agent does the task itself. |
| T1 | `haiku` sub-agent. Mechanical work with exact instructions. |
| T2 | `sonnet` sub-agent. Clear specification, some judgment. |
| T3 | `opus` sub-agent. Design or subtle correctness. |
| Group | Tasks in the same group run at the same time. Groups run in order: G1, then G2. |
| Line chart | A chart that `laneChart` in `report.js` draws: the sequence diagram, the PNS chart, the gradient spectrum and each RF pulse profile. |
| View | The x range that a line chart shows, as `[lo, hi]` in data units (ms, Hz or mm). |
| Extent | The largest view of a line chart. A zoom out or a pan does not go past the extent. |
| Initial view | The view when the page opens. Reset goes back to it. |
| Anchor | The x value of the zoom marker in a chart: a dashed line that a click in the plot puts down, and that the arrow keys move. Changed in review of PR #49. Before, it was the last crosshair position. |

## Measurements

Measured on 2026-09-16 at `b5969f7`. The report code is the same at `28010f0`.

| Item | Value |
|---|---|
| Report page for `vb-spin-echo-3mm-bw100` | 4.65 MB |
| Sequence diagram, RF points | 120,042 (\|B1\|) and 112,550 (phase) |
| PNS samples for each sequence | about 4.50 million, 10 µs apart |
| PNS points in each lane now | at most 4000 (`_PNS_MAX_POINTS`), about 11 ms apart over 45 s |
| PNS samples above 0.01 %, all six versions | all axes 39,194–40,366, Gx 32,936–34,108, Gy 23,034–24,325, Gz 15,670–17,300 |
| PNS JSON in the page now | 0.44 MB |
| Gradient spectrum | 301 points from 0 to 2000 Hz |
| RF pulse profile | 401 positions over ±2 W |
| Node.js in the pinned nixpkgs | 24.20.0 |

Measured in Phase 2: PNS at full resolution makes the 5mm-bw260 page 6.10 MB
(was 4.65 MB) and the 3mm-bw100 page 6.19 MB (was 4.65 MB). The report takes
2 to 4 s longer to write (35 s before).

## Decisions

The user answered D1 to D7. D8 to D15 are defaults that this plan sets. The
user can change them in the review of this plan.

| ID | Question | Answer |
|---|---|---|
| D1 | Which charts get zoom and pan? | All four line charts. The column cross-section does not. |
| D2 | Pan? | Yes. Shift+drag in the plot, and horizontal scroll (trackpad or wheel). |
| D3 | PNS resolution? | Put every PNS sample above 0.01 % into the page (proposal b). Remove the separate peak-TR lanes. |
| D4 | Fixed zoom steps? | ×2 and ×10 to zoom in. ×0.5 and ×0.1 to zoom out. The buttons are in order from the largest factor to the smallest: ×10, ×2, ×0.5, ×0.1, Reset (user, in review of PR #49). |
| D5 | Centre of a fixed zoom? | The anchor, if it is in the view. If not, the centre of the view. In review of PR #49 the user expected a visible mark: the anchor is now a dashed marker that a click puts down. Hover moves only the crosshair. |
| D6 | Tests for the page script? | Node.js unit tests (`node:test`) for pure functions, run by `scripts/check`. |
| D7 | Where is this plan? | `docs/plans/report-zoom.md` on branch `docs/report-zoom-plan`. |
| D8 | What does Reset do? | Reset goes to the initial view. For the sequence diagram, that is the first-ADC window. |
| D9 | Smallest view width? | Sequence diagram 0.01 ms. PNS 0.1 ms. Spectrum 50 Hz. Pulse profile: the extent width divided by 80 (about 20 points). |
| D10 | Largest number of PNS points in a lane? | 100,000. The largest measured lane has 40,366. Above the limit, the lane draws the maximum of each run of samples. |
| D11 | Keyboard? | With the chart focused: `+` or `=` zooms ×2, `-` zooms ×0.5, `0` resets. The arrow keys move the zoom marker, and the crosshair with it. |
| D12 | Keyboard pan? | No (not in D2). To pan with the keyboard, zoom out, move the marker with the arrow keys, then zoom in on it. |
| D13 | Touch? | A one-finger horizontal drag zooms. Touch has no Shift key, so touch has no pan. Vertical touch scroll moves the page. |
| D14 | Vertical scroll on a chart? | The page scrolls, as now. Only horizontal scroll pans. |
| D15 | Zoom and pan markup? | Python writes the buttons, as it writes the existing view buttons. `report.js` connects them. |
| D16 | Where are the zoom buttons? | On a row above the plot, small and right-aligned to the right edge of the plot, so they do not share the left side with the preset and scale buttons (user, in review of PR #49). |

## Rules for all phases

1. Start each phase with the `start-task` skill. Finish it with the `ship` skill.
2. Run `nix develop --command uv sync --frozen` one time in each new worktree, before any sub-agent starts.
3. Give each sub-agent the prompt template from the `parallel-agents` skill.
4. Two tasks in the same group must not own the same file.
5. Name the forbidden git commands in each sub-agent prompt: `reset`, `restore`, `checkout`, `clean`, `stash`, `add`, `commit`, `push`, `rebase`, `merge`, `worktree`.
6. A sub-agent that must read an earlier version of a file runs `git show HEAD:<path> > <its scratch directory>/<name>`.
7. Give each sub-agent its own scratch directory, `<scratchpad>/<phase>/<task>/`. It writes nothing outside that directory and the worktree.
8. When a task changes behavior, the sub-agent writes or changes the tests first.
9. A sub-agent runs only the tests for its files. Python: `nix develop --command uv run pytest -q <test file>`. JavaScript: `nix develop --command node --test <test file>`.
10. Do not let a sub-agent run `scripts/check`, `scripts/refactor-outputs` or `seq-report` for the full 10-average sequences. These take a long time and interfere when two run at the same time.
11. After each group, the main agent runs `git status`. It checks that each expected file changed, and that no earlier change is gone.
12. The main agent reads each sub-agent diff before it runs the checks.
13. Before each PR, the main agent runs `nix develop --command scripts/check`.
14. Each test that a phase adds, removes or changes gets its `TESTS.md` entry in the same phase. `scripts/check_tests_md.py` fails otherwise.
15. For a browser check, use the `browser-check-localhost` skill. The main agent does all browser checks.
16. Show the commit message to the user and wait for approval before `git commit`.
17. In each sub-agent prompt, give the decisions (D1–D15) that the task uses. The sub-agent cannot read this conversation.

## Phase order and parallel work

```mermaid
flowchart LR
  P0[Phase 0<br/>this plan] --> P1[Phase 1<br/>JS tests in CI]
  P0 --> P2[Phase 2<br/>PNS full resolution]
  P1 --> P3[Phase 3<br/>draw only what shows]
  P2 --> P4[Phase 4<br/>zoom and pan]
  P3 --> P4
```

- Phase 1 and Phase 2 can run at the same time, in different worktrees and sessions.
- Phase 3 starts after Phase 1 merges, because it adds tests to the Phase 1 test file. Phase 3 can run at the same time as Phase 2.
- Phase 4 starts after Phase 2 and Phase 3 merge. It changes most of the files of both phases.

### Files for each phase

| File | P1 | P2 | P3 | P4 |
|---|---|---|---|---|
| `flake.nix` | ✓ | | | |
| `scripts/check` | ✓ | | | |
| `scripts/check_tests_md.py` | ✓ | | | |
| `src/vb_pulseq/report/__init__.py` | ✓ | | | |
| `src/vb_pulseq/report/assets/chart_math.js` (new in P1) | ✓ | | ✓ | ✓ |
| `tests/js/test_chart_math.js` (new in P1) | ✓ | | ✓ | ✓ |
| `src/vb_pulseq/report/assets/report.js` | ✓ lines 15–48 | ✓ lines 287–308 | ✓ lines 68–130 | ✓ |
| `src/vb_pulseq/report/assets/report.css` | | | | ✓ |
| `src/vb_pulseq/report/assets/template.html` | | | | ✓ |
| `src/vb_pulseq/report/markup.py` | | | | ✓ |
| `src/vb_pulseq/report/pns_card.py` | | ✓ | | ✓ |
| `src/vb_pulseq/report/spectrum_card.py` | | | | ✓ |
| `src/vb_pulseq/report/pulses_card.py` | | | | ✓ |
| `tests/tools/test_report.py` | | ✓ | | ✓ |
| `TESTS.md` | ✓ section 1, 3.10 intro, new 3.11 | ✓ PNS entries in 3.10 | ✓ 3.11 | ✓ 3.10, 3.11 |
| `README.md` | | | | ✓ |

Line numbers are for `report.js` at `28010f0`.

### File overlap between phases that run at the same time

| Phases | Shared file | What to do |
|---|---|---|
| 1 and 2 | `report.js` | Phase 1 moves the helpers at lines 15–48. Phase 2 changes the PNS buttons at lines 287–308. The hunks do not overlap. The phase that merges second rebases on `origin/main`. |
| 1 and 2 | `TESTS.md` | Phase 1 changes section 1, the 3.10 intro and adds 3.11. Phase 2 changes PNS entries in 3.10. The phase that merges second rebases. |
| 2 and 3 | `report.js` | Phase 3 changes `render` at lines 68–130. Phase 2 changes lines 287–308. The phase that merges second rebases. |
| 2 and 3 | `TESTS.md` | Phase 3 changes 3.11. Phase 2 changes PNS entries in 3.10. The phase that merges second rebases. |

No other file is in two phases that run at the same time.

### Other branches

- `feature/pathway-card` has a plan for a new card. Its implementation changes `report/__init__.py`, `template.html`, `report.js`, `test_report.py`, `TESTS.md` and `README.md`.
- Do not run that implementation at the same time as Phase 4.
- If the pathway card merges before Phase 4, Task 4.2 adds zoom controls to its chart.
- If it merges after Phase 4, its chart uses `_zoom_controls` from Phase 4.
- `feature/nifti-recon` and `docs/readability-plan` change only documents. They do not overlap with this plan.

---

## Phase 0: this plan (`docs/report-zoom-plan`)

Status: done. The plan is committed on this branch in `d2749ef`.

### Task 0.1: write and review the plan (M)

Tier reason: the plan records decisions from the user.

1. Write this file.
2. Show the commit message to the user. Commit after approval.
3. Keep this plan on its branch, as the readability plan is. Record the status of each phase here.

---

## Phase 1: JavaScript unit tests in CI (`chore/js-tests`)

Status: done. Merged in PR #44 (`f7d9893`).

Goal: CI runs Node.js unit tests for pure functions of the page script. The
page does not change its behavior.

Phase tier: M owns the phase. Tasks 1.2, 1.3 and 1.4 can go to sub-agents.

### Task 1.1: Node.js in the devShell and in `scripts/check` (M, G1)

Tier reason: the task changes the dev environment and CI. The main agent must run and verify it.

Owns: `flake.nix`, `scripts/check`.

1. Add `pkgs.nodejs` to the devShell packages in `flake.nix`. Do not change the `nixpkgs` input.
2. Check that `flake.lock` does not change.
3. Check that `nix develop --command node --version` gives the nixpkgs version (24.20.0 at the pinned revision). A different version means that a system `node` came first in `PATH`.
4. In `scripts/check`, add a `# node` step after pytest. Let bash expand `tests/js/test_*.js` into a list. If the list is empty, print an error and exit 1. Then run `node --test` with the list. Node.js 24 exits 0 when a quoted pattern matches no file, so the step must not depend on Node.js for this.
5. Check that the step fails when a test fails. Check that it fails when no file matches the pattern.

### Task 1.2: move the pure helpers to `chart_math.js` and test them (T2, G1)

Tier reason: a clear move of existing code, with new tests. There is no design choice.

Owns: `src/vb_pulseq/report/assets/chart_math.js` (new), `src/vb_pulseq/report/assets/report.js`, `src/vb_pulseq/report/__init__.py`, `tests/js/test_chart_math.js` (new).

1. Create `chart_math.js` in this form:
   ```js
   const ChartMath = (() => {
     // functions
     return {fmt, niceTicks, valueAt};
   })();
   if (typeof module !== "undefined") module.exports = ChartMath;
   ```
2. Move `fmt`, `niceTicks` and `valueAt` from `report.js` into it without change.
3. In `report.js`, use `ChartMath.fmt`, `ChartMath.niceTicks` and `ChartMath.valueAt`.
4. In `report/__init__.py`, read `chart_math.js` and put its text before `report.js` in `_SCRIPT`. The page keeps one script element.
5. Write `tests/js/test_chart_math.js` with `node:test` and `node:assert/strict`. Load the module with `require`.
6. Each test is one top-level `test("test_<name>", ...)` call. The name is a string literal in snake case. Do not use `describe`. Task 1.3 finds the tests with this pattern.
7. Test at least these behaviors:
   - `niceTicks` uses a step of 1, 2 or 5 times a power of 10.
   - `niceTicks` gives ticks from the first multiple of the step at or above `lo`, to `hi`.
   - `valueAt` interpolates between two points of a segment.
   - `valueAt` gives `"on"` in a gate window and `"off"` outside it.
   - `valueAt` gives `lane.fill` outside all segments.
   - `fmt` gives three significant figures, `"0"` near zero, and the minus sign U+2212.

### Task 1.3: `check_tests_md.py` reads the JavaScript tests (T2, G1)

Tier reason: a small change to a script, with a clear specification.

Owns: `scripts/check_tests_md.py`.

1. Collect the JavaScript tests from each `tests/js/test_*.js` file. A test is a line that matches `^test\("(test_\w+)"`.
2. Add them to the set of tests, as (file name, test name).
3. Change `FILE_HEADING` so that a `###` heading can name a `.py` or a `.js` file.
4. Update the module docstring. Say that JavaScript tests are found by text, not by running Node.js.

### Task 1.4: `TESTS.md` (T2, G2)

Tier reason: the entries need judgment about assumptions. The text must follow the style of the file.

Owns: `TESTS.md`.

1. In section 1, add a "JavaScript unit tests" check. Say what it runs and that it is in `scripts/check`.
2. In "TESTS.md coverage", say that the check also reads the JavaScript tests, and how. Add the assumption: a test that is not a top-level `test("test_…")` call is not found.
3. In the 3.10 intro, change the assumption "The page's script is not run". Pytest does not run the script. Section 3.11 tests the pure functions. No test checks that the charts draw or that the controls work.
4. Add section `### 3.11 Chart math (`test_chart_math.js`)` with one entry for each test from Task 1.2.

### Task 1.5: review and checks (M)

1. Read the diffs of Tasks 1.2, 1.3 and 1.4.
2. Run `nix develop --command scripts/check`.
3. Make one JavaScript test fail on purpose. Check that `scripts/check` fails. Undo the change.
4. Remove one entry from `TESTS.md` on purpose. Check that the coverage check fails. Undo the change.
5. Output check: run `scripts/refactor-outputs` for the baseline and for the phase. The report HTML differs only in the script element. Remove the script element from both, then compare byte-for-byte.
6. Browser check one report: every chart draws, and hover values show.

---

## Phase 2: PNS at full time resolution (`feature/pns-full-resolution`)

Status: done. Merged in PR #45 (`3f544b6`).

Goal: each PNS lane has every sample above 0.01 %, up to 100,000 points
(D3, D10). The "TR with the highest PNS" button only changes the view.

Phase tier: M owns the phase. Tasks 2.1, 2.2 and 2.3 can go to sub-agents.

### Task 2.1: PNS data and tests (T2, G1)

Tier reason: a clear change to one data function, with tests first.

Owns: `src/vb_pulseq/report/pns_card.py`, `tests/tools/test_report.py`.

1. Change the tests first:
   - `test_pns_data_for_spin_echo`: check that `"peak_tr_lanes"` is not in the data.
   - `test_pns_data_zooms_to_the_tr_with_the_highest_pns`: remove the checks of `peak_tr_lanes`. Keep the checks of `peak_tr_ms` and `peak_time_ms`.
   - `test_pns_data_without_a_tr_definition_has_no_zoom`: remove the check of `peak_tr_lanes`.
   - `test_report_at_tr_zooms_to_the_whole_tr_with_the_pns_peak`: remove the loop over `peak_tr_lanes`. Check that the points of the full "All axes" lane between `lo` and `hi` have the maximum `peak_percent`, within 0.01.
2. Add `test_pns_lanes_keep_every_sample_above_the_floor`. For `_three_trs(1)`, get `pns.pns_prediction`. Check that each sample above `_PNS_ZERO_PERCENT` is a point of its lane, at its rounded time and value.
3. Set `_PNS_MAX_POINTS = 100_000`.
4. In `pns_data`, make each lane from `_active_samples` over the whole sequence, then `_max_envelope` with `_PNS_MAX_POINTS`.
5. Remove `peak_tr_lanes` from the data. Keep `peak_tr_ms`.
6. In `_pns_html`, change the note. Say that each lane leaves out the inside of each run at or below 0.01 %. Say that a lane with more than 100,000 samples draws the maximum of each run. Remove the sentence about the TR lanes from `zoom_note`.
7. Run `nix develop --command uv run pytest -q tests/tools/test_report.py -k "(pns or peak_tr or max_envelope or active_samples) and not report_at_tr"`. The main agent runs the `report_at_tr` tests, because each one builds the full 10-average sequence.

### Task 2.2: PNS buttons change only the view (T1, G1)

Tier reason: a mechanical edit with the exact text given.

Owns: `src/vb_pulseq/report/assets/report.js`.

1. In the `data-pns-view` click handler, remove the line `pnsChart.setLanes(peakTr ? DATA.pns.peak_tr_lanes : DATA.pns.lanes);`.
2. Change no other line.

### Task 2.3: `TESTS.md` (T2, G2)

Tier reason: the entries need judgment about what each test checks.

Owns: `TESTS.md`.

1. Update the entries of the four tests changed in Task 2.1.
2. Add the entry for `test_pns_lanes_keep_every_sample_above_the_floor`.

### Task 2.4: review, checks and measurements (M)

1. Read the diffs. Run `nix develop --command scripts/check`.
2. Write the reports for `vb-spin-echo-5mm-bw260` and `vb-spin-echo-3mm-bw100`. Record the page size and the time to write each report, before and after the phase. Put the numbers in the PR description and in the Measurements table of this plan.
3. Browser check: the PNS chart draws in "Full sequence" and in "TR with the highest PNS". The peak TR view shows the same peak value as the table.

---

## Phase 3: draw only the points in the view (`feature/chart-render-window`)

Status: done. Merged in PR #46 (`b345e6b`). The median redraw of the 3mm-bw100
sequence diagram went from 70 ms to 25 ms ("Full sequence") and from 79 ms to
3 ms ("First ADC"). The main agent did Task 3.2 itself (three lines).

Goal: a line chart draws only the points in its view, with at most about
6500 points for each segment. Each zoom step in Phase 4 redraws the chart,
so a redraw must be fast.

Phase tier: M owns the phase. Tasks 3.1, 3.2 and 3.3 can go to sub-agents.

### Task 3.1: `visiblePoints` in `chart_math.js` (T2, G1)

Tier reason: a known algorithm (min-max decimation) with an exact specification and required tests.

Owns: `src/vb_pulseq/report/assets/chart_math.js`, `tests/js/test_chart_math.js`.

1. Add `visiblePoints(points, lo, hi, buckets)`. `points` is a list of `[x, value]` in increasing `x`. It returns a list in the same form and order.
2. Find `i0`, the last index with `x <= lo`, or 0. Find `i1`, the first index with `x >= hi`, or the last index. The line to the first and last point outside the view still draws.
3. Return `[]` if all points are below `lo` or above `hi`.
4. If the slice `i0..i1` has at most `4 * buckets` points, return the slice unchanged.
5. If not, divide `[lo, hi]` into `buckets` bins of equal width. In each bin, keep the first point, the point with the smallest value, the point with the largest value and the last point. Keep each point one time, in `x` order. Always keep `i0` and `i1`.
6. Write the tests first:
   - The largest and the smallest value in the view are in the result.
   - The result is in increasing `x`.
   - A short slice returns unchanged.
   - A segment fully outside the view returns `[]`.
   - The points just outside `lo` and `hi` are in the result.
   - The number of points is at most `4 * buckets + 2`.

### Task 3.2: `render` uses `visiblePoints` (T2, G2)

Tier reason: a local change to one function, with the specification in Task 3.1.

Owns: `src/vb_pulseq/report/assets/report.js`.

1. In `laneChart`, set `BUCKETS = 2 * PLOT_W`.
2. In `render`, give each line segment to `ChartMath.visiblePoints(seg, view[0], view[1], BUCKETS)` before it makes the path. Skip a result with fewer than 2 points.
3. Do not change the gate lanes, the bands or `valueAt`. The hover values still use all points.

### Task 3.3: `TESTS.md` (T2, G2)

Tier reason: new entries in the style of the file.

Owns: `TESTS.md`.

1. Add a 3.11 entry for each test from Task 3.1.

### Task 3.4: review, checks and measurements (M)

1. Read the diffs. Run `nix develop --command scripts/check`.
2. Browser check on the `vb-spin-echo-3mm-bw100` report, before and after the phase:
   - Record the time of `setView` for "Full sequence" on the sequence diagram, with `performance.now()`. Put both numbers in the PR.
   - Take a screenshot of the sequence diagram in "Full sequence" and in "First ADC". Compare them. The RF pulse heights must be the same.
   - In the PNS chart, the peak must show at the same height as before.

---

## Phase 4: zoom and pan (`feature/chart-zoom-pan`)

Status: done. Merged in PR #49 (`3fbbb14`). Changes after the first review, on the same branch:

- The buttons are in the order ×10, ×2, ×0.5, ×0.1, Reset (D4).
- The buttons are small and right-aligned above the plot (D16).
- A click puts a dashed zoom marker, and the fixed zooms centre on it (D5, D11). Before, the zoom centre was the last hover position. It was not visible after the pointer left the chart, and with the buttons at the right it was usually near the right edge.
- The main agent changed Task 4.3: a drag that ends back within 4 px of its start does not zoom.
- Safari drew a blue focus outline around a chart after a click. A chart that a click or tap focuses now has no outline. Keyboard focus (Tab) keeps it.

The main agent checked the interaction in the Browser pane (Chromium). The user confirmed the focus outline fix in Safari. No result for Firefox, a real trackpad or touch was recorded before the merge.

Goal: each line chart has drag to zoom, fixed zoom buttons, Reset, Shift+drag
pan and horizontal scroll pan (D1, D2, D4, D5, D8–D15).

Phase tier: M owns the phase. Task 4.3 is T3. The other tasks can go to T2 sub-agents.

### Task 4.1: view math in `chart_math.js` (T2, G1)

Tier reason: pure functions with an exact specification and required tests.

Owns: `src/vb_pulseq/report/assets/chart_math.js`, `tests/js/test_chart_math.js`.

1. Add `clampView(view, extent, minSpan)`:
   - If the width is larger than the extent width, return the extent.
   - If the width is smaller than `minSpan`, make it `minSpan` about the same centre. If `minSpan` is larger than the extent width, return the extent.
   - Then move the view, without a change in width, so that it is inside the extent.
2. Add `zoomView(view, factor, anchor, extent, minSpan)`:
   - The new width is the old width divided by `factor`. A factor of 2 halves the width. A factor of 0.1 makes it 10 times wider.
   - The centre is `anchor` if it is not null and is inside `view`. If not, the centre is the centre of `view`.
   - Return the result of `clampView`.
3. Add `panView(view, delta, extent)`. Add `delta` to both ends. Then move the view inside the extent, without a change in width.
4. Add `dragView(x0, x1, extent, minSpan)`. The argument order is the same as in `clampView`. Return `null` when `x0` and `x1` are equal. If not, return `clampView([min, max], extent, minSpan)`. The caller applies the 4 px threshold.
5. Write the tests first. Include:
   - ×2 about an anchor gives half the width, centred on the anchor.
   - An anchor outside the view is not used.
   - ×0.1 from a view near an end moves the view inside the extent.
   - ×10 below `minSpan` gives `minSpan`.
   - A pan past an end stops at the end and keeps the width.
   - A drag from right to left gives the same view as from left to right.

### Task 4.2: zoom controls in the markup, with tests (T2, G1)

Tier reason: markup in four card modules, with exact HTML given.

Owns: `src/vb_pulseq/report/markup.py`, `src/vb_pulseq/report/assets/template.html`, `src/vb_pulseq/report/pns_card.py`, `src/vb_pulseq/report/spectrum_card.py`, `src/vb_pulseq/report/pulses_card.py`, `tests/tools/test_report.py`.

1. Write the tests first:
   - `test_zoom_controls_markup`: `_zoom_controls("diagram")` gives the exact HTML of subtask 2.
   - `test_report_has_zoom_controls_on_each_line_chart`: for the default vb-spin-echo, the page has the text of `_zoom_controls(id)` one time for `diagram`, `spectrum-diagram`, `pns-diagram` and each `pulse-diagram-<i>`. Each group is directly before its chart div. The column cross-section card has no `data-zoom-for`.
2. Add `_zoom_controls(svg_id: str) -> str` to `markup.py`. It returns this HTML, on one line, with `{svg_id}` escaped:
   ```html
   <div class="controls" role="group" aria-label="Zoom" data-zoom-for="{svg_id}"><button type="button" data-zoom="10" aria-label="Zoom in 10 times">×10</button><button type="button" data-zoom="2" aria-label="Zoom in 2 times">×2</button><button type="button" data-zoom="0.5" aria-label="Zoom out 2 times">×0.5</button><button type="button" data-zoom="0.1" aria-label="Zoom out 10 times">×0.1</button><button type="button" data-zoom="reset">Reset</button></div>
   ```
3. Put the group directly before the `<div class="chart" ...>` of each line chart:
   - `template.html`: after the time window group of the sequence diagram, write the HTML of subtask 2 with `diagram` as the id. Do not add a placeholder. The second test checks that this text is the same as `_zoom_controls("diagram")`.
   - `pns_card._pns_html`, `spectrum_card._spectrum_html` and `pulses_card._pulse_chart_html`: call `_zoom_controls`.
4. Add this sentence to the help text of each line chart, word for word: "Drag across the chart to zoom to that range. Hold Shift and drag, or scroll sideways, to pan."
   - Sequence diagram: the muted paragraph in `template.html`.
   - RF pulse profiles: the muted paragraph in `template.html`.
   - PNS and gradient spectrum: the note in the card module.
5. Run the tests of existing cards that check exact strings. Fix only what the new markup breaks.
6. If the pathway card is on `main`, add a zoom group to its chart too.

### Task 4.3: interaction in `laneChart` (T3, G2)

Tier reason: pointer capture, redraws during a drag, and the interplay of hover, drag, pan, keys and preset buttons. A plausible implementation can fail in ways the unit tests do not catch.

Owns: `src/vb_pulseq/report/assets/report.js`, `src/vb_pulseq/report/assets/report.css`.

1. New `laneChart` options:
   - `extent`: the largest view. The default is `xDomain`.
   - `minSpan`: the smallest view width (D9).
   - `onViewChange(view, isInitial)`: called after each view change that the chart makes itself.
   - `xDomain` stays the initial view.
2. Put all pointer and wheel listeners on the `svg` element, not on the hit rectangle. `render` replaces the hit rectangle, and a replaced element loses pointer capture.
3. Keep `anchor`. Set it on a click in the plot (a pointer up without a drag) and on the arrow keys. Show it as a dashed line (class `anchor`) when it is in the view. Clear it on Escape, Reset, a preset button, and a drag zoom. Do not clear it on pointer leave or blur. Hover moves only the crosshair. (Changed in review of PR #49. The first version set it on each crosshair move.)
4. Drag to zoom:
   - Start on `pointerdown` with button 0, without Shift, inside the plot area. Call `setPointerCapture`.
   - After 4 CSS px of horizontal movement, show a selection rectangle (class `select`). Do not call `render` during the drag.
   - On `pointerup`, apply `ChartMath.dragView`. Below 4 px, do nothing.
   - Escape during a drag cancels it.
5. Shift+drag to pan:
   - Start on `pointerdown` with Shift. Call `setPointerCapture`. Hide the crosshair and the tooltip.
   - On each move, apply `ChartMath.panView` so that the data follows the pointer.
   - Redraw at most one time for each animation frame (`requestAnimationFrame`).
6. Horizontal scroll to pan:
   - Add a `wheel` listener with `{passive: false}`.
   - When `abs(deltaX) > abs(deltaY)`, call `preventDefault` and pan by `deltaX` converted to data units. For `deltaMode` 1, multiply by 16 px. For `deltaMode` 2, multiply by the plot width in px.
   - When not, do nothing, so that the page scrolls.
7. Buttons: find the group with `data-zoom-for` equal to the svg id. A number in `data-zoom` calls `ChartMath.zoomView` with the anchor. `reset` sets the initial view.
8. Keys on the focused svg (D11): `+` or `=` zooms ×2, `-` zooms ×0.5, `0` resets.
9. After each change from subtasks 4 to 8, call `onViewChange`. `isInitial` is true only for Reset.
10. Callers:
    - Sequence diagram: `extent` `[0, DATA.duration_ms]`, `minSpan` 0.01. In `onViewChange`, clear `aria-pressed` on all `data-view` buttons. For Reset, set "first-adc" to pressed.
    - PNS: `extent` `[0, DATA.pns.end_ms]`, `minSpan` 0.1. In `onViewChange`, clear `aria-pressed` on all `data-pns-view` buttons. For Reset, set "full" to pressed.
    - Spectrum: `minSpan` 50.
    - Pulse profiles: `minSpan` equal to the extent width divided by 80.
11. `report.css`:
    - `.chart .select`: fill `var(--ink)` at opacity 0.08, stroke `var(--ink-2)`.
    - `.chart .anchor`: stroke `var(--ink)`, dashed (added in review of PR #49).
    - `.controls[data-zoom-for]`: small buttons, right-aligned to the plot's right edge (added in review of PR #49).
    - `touch-action: pan-y` on each line chart svg (D13).
    - `cursor: grabbing` on the svg during a pan.
12. Do not change `columnChart`.

### Task 4.4: `TESTS.md` and `README.md` (T2, G2)

Tier reason: documentation from a clear specification.

Owns: `TESTS.md`, `README.md`.

1. Add a 3.11 entry for each test from Task 4.1.
2. Add a 3.10 entry for each test from Task 4.2.
3. In `README.md`, "Review report": add one short paragraph. Say that each line chart zooms by drag and with the ×10, ×2, ×0.5 and ×0.1 buttons, and pans by Shift+drag or sideways scroll. Say that Reset goes back to the first view.
4. In the PNS paragraph of `README.md`, say that the PNS lanes have the samples at full resolution, up to 100,000 points for each lane.

### Task 4.5: review, checks and browser check (M)

1. Read each diff. Read the Task 4.3 diff line by line. It has no automatic test.
2. Run `nix develop --command scripts/check`.
3. Browser check on the `vb-spin-echo-3mm-bw100` report. Do each step on the sequence diagram, then on one other line chart:
   1. A drag from left to right zooms to that range.
   2. A drag from right to left gives the same range.
   3. A click without a drag does not zoom.
   4. Escape during a drag cancels it.
   5. Hover, then ×2: the view is centred on the crosshair position.
   6. ×2 with no hover since the last Reset: the view is centred on the old centre.
   7. ×10 repeatedly stops at the smallest width (D9).
   8. ×0.1 repeatedly stops at the extent.
   9. Shift+drag pans. The pan stops at each end. The width does not change.
   10. A horizontal trackpad scroll pans. A vertical scroll moves the page.
   11. A horizontal trackpad scroll does not go back in the browser history.
   12. Reset goes to the initial view. For the sequence diagram, "First ADC" is pressed again.
   13. After a drag zoom, no preset button is pressed.
   14. `+`, `-` and `0` work when the chart has focus. The arrow keys still move the crosshair.
   15. The hover values still show after each zoom and pan.
   16. In the PNS chart, zoom to about 1 ms around the peak. The samples show 10 µs apart.
   17. Dark theme: the selection rectangle shows.
4. Record the time of one redraw during a Shift+drag pan in "Full sequence". Put it in the PR.
5. The browser pane is one browser engine. Ask the user to check steps 9 to 11 in Safari and Firefox.

---

## Out of scope

- Zoom or pan of the y axis.
- Zoom or pan in the column cross-section.
- Zoom with the vertical scroll wheel.
- One zoom shared by several charts (for example, the sequence diagram and the PNS chart).
- Browser tests that click and drag in CI (for example, Playwright).
