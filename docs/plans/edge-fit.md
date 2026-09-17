# Plan: edge fit for the wall scans

Status: complete. Phases B1 (#71) and B2 (#73) are merged. The acceptance with
scanner data (see the end of this plan) is still to do.

Goal: add the command `vb-edge-fit`. It reads the raw data files of one edge
scan across a phantom wall, one file for each step. It fits the edge-scan
signal that the `.seq` file predicts. It gives the wall position, the column
width and the edge width. Scanner tests 7, 9 and 11 use these numbers (see
[scanner-test-plan.md](../scanner-test-plan.md)). With the fit, the wall scans
of tests 9 and 11 can use coarse steps.

This plan has a companion plan: [wall-crossings.md](wall-crossings.md), on
branch `feature/wall-crossings`. Phase A1 of that plan makes the raw data
reader (`twix.py`) and the orientation module (`orientation.py`). Phase B2 of
this plan uses both.

Base: `origin/main` at `4808337` (PR #68).

## What the command does

Input:

- the raw data files (`.dat`, twix) of one edge scan, one file for each step;
- the `.seq` file of the version that was run;
- the part of the profile to sum (from and to, in mm along the readout,
  relative to the UI position). The scanner test plan uses −5 to +5 mm: the
  UI position is at Head 0 (ACR slice 7), so this is Head −5 to +5 mm of the
  uniform section. The region is symmetric, so the sum does not depend on the
  readout direction.

The command:

1. Reads the geometry of each file. Finds the step axis (R or S) from the
   logical shifts. Makes sure that the other logical shifts and the
   orientation do not change.
2. Sums the profile of each file over the given part. This is the signal of
   the step.
3. Predicts the edge-scan signal from the column profile of the `.seq` file
   along the step axis.
4. Fits four parameters: the wall position, a width scale, the amplitude and
   the baseline. It tries the phantom on each side of the wall and keeps the
   better fit.

Output:

1. The wall position along the step axis, with its standard deviation, in
   logical mm and as a console position (Head, Left, Anterior).
2. The width scale, and the FWHM and 10–90 % edge width of the scaled column
   profile.
3. The FWHM and 10–90 % edge width from the data only: the derivative of the
   signal against the step position.
4. The RMS residual of the fit.
5. With `--every N`: the fit of each coarse subset (every N-th step, for each
   start offset), and its difference from the fit of all steps.

## Facts that the plan uses

From [simulator-test-plan.md](../simulator-test-plan.md) and the code:

- The logical axes are P (the `.seq` x axis, the readout), R (the `.seq` y
  axis, the 180° select axis) and S (the `.seq` z axis, the 90° select axis).
- The logical shift is P/R/S = M · (dSag, −dCor, −dTra). The edge-fit plan
  uses `orientation.logical_shift` for this.
- `rf_profiles.pulse_profiles(seq)` gives the profile of each pulse on 401
  positions from −2W to +2W. The excitation pulse has `mxy_abs` and `phase`.
  The refocusing pulse has `beta_sq` (|β|²).
- `column.column_cross_section(seq)` gives the excitation profile on z and the
  refocusing profile on y, with FWHM and edge width.
- The spin-echo signal of the column is β² × conj(Mxy). It is separable: the
  signal is the product of an integral along S and an integral along R.
- Expected FWHM: 5.1 mm along S and 4.7 mm along R (5 mm version); 3.1 mm
  along S and 2.8 mm along R (3 mm version). S6 and `column.py` agree.
- Each run is 10 TRs of 5 s (50 s). A fine scan has 33 steps (5 mm) or 41
  steps (3 mm).
- A wall scan uses a sagittal orientation with the readout along the phantom
  axis. The other select slab is inside the phantom at every step.

From the scanner test plan (sections "Column placements", "Loading, alignment
and landmark" and "Reference images and measurements"):

- The patient position is head first supine. After the landmark, Head 0 is
  ACR slice 7.
- The wall scans are W1 and W2 (step Left across +95 and −95 mm, the slice
  axis S) and W3 and W4 (step Anterior across −95 and +95 mm, the phase-encode
  axis R). Head stays 0. Each scan is centred on the wall position from the
  reference images.
- The fine scans use W1 and W3. W4 is next to the bubble.
- The table does not move during a scan. All the files of one scan have the
  same table position.
- The phantom tilt is 0.5° or less. Over the 10 mm region, this moves the wall
  by 0.09 mm or less, so the model ignores the tilt.

## Terms

| Term | Meaning in this plan |
|---|---|
| Phase | One branch, one worktree and one pull request (PR). |
| Task | One unit of work that one agent does. A task owns a list of files. |
| Subtask | One step in a task. The agent of the task does all its subtasks, in order. |
| Main agent | The Claude session that owns the phase. It does all git writes, dependency syncs, reviews and checks. |
| M | The main agent does the task. |
| T1 | `haiku` sub-agent. Mechanical work with exact instructions or exact text. |
| T2 | `sonnet` sub-agent. A clear specification that needs some judgment. |
| T3 | `opus` sub-agent. Design or subtle correctness. |
| Group | Tasks in the same group run at the same time. Groups run in order: G0, G1, G2, G3. |
| Interface | The module names, function signatures and data classes that the main agent writes in the plan before G1. Code tasks and test tasks use the same interface. |
| Step position | The logical shift of a file along the step axis, in mm. |

## Rules for all phases

1. Start each phase with the `start-task` skill. Finish it with the `ship` skill. Use the branch type `feature`.
2. Run `nix develop --command uv sync --frozen` one time in each new worktree. Do this before a sub-agent starts.
3. Only the main agent changes `pyproject.toml` or `uv.lock`, or syncs dependencies.
4. Give each sub-agent the prompt template of the `parallel-agents` skill.
5. Name the forbidden git commands in each sub-agent prompt: `reset`, `restore`, `checkout`, `switch`, `clean`, `stash`, `add`, `commit`, `push`, `rebase`, `merge`, `worktree`.
6. Give each sub-agent its own scratch directory, `<scratchpad>/<phase>/<task>/`. Tell it to write nothing outside that directory and the worktree.
7. Two tasks in the same group must not own the same file.
8. A code task and its test task are different agents. Both agents get the interface. The test agent does not read the code. This gives an independent check of the math.
9. After each group, run `git status`. Make sure that each expected file is changed and that no earlier change is gone.
10. The main agent reads each sub-agent diff before it runs the checks.
11. Before each PR, run `nix develop --command scripts/check`. All checks must pass.
12. A PR that adds, removes or changes a test also updates `TESTS.md`.
13. Show the commit message to the user. Wait for approval before `git commit`.
14. Do not commit raw data (`.dat`), protocol files from the scanner, or the Siemens gradient file. Tests use synthetic data only.
15. Write docstrings, comments and documentation in the style of the repository: short sentences, one statement in each sentence.
16. Do not change `column.py`, `rf_profiles.py`, `rf_sim.py` or `profile_metrics.py`. The report and other tests use them. If a task needs a change, stop and tell the main agent.

## Decisions

The main agent asks the user (AskUserQuestion) before the phase that needs the answer.

| ID | Question | Needed by | Answer |
|---|---|---|---|
| D1 | How do the tools get scanner data? | Phase B2 | Read the twix files with `twixtools`, through `twix.py` of wall-crossings Phase A1. |
| D2 | Where does the code go? | Phase B1 | Modules in `src/vb_pulseq`, a console entry point, pytest tests, `TESTS.md` entries. |
| D3 | What is in scope? | All | The wall edge fit and the coarse-step check. No ramp fit. No model of the wider edge of an oblique wall: for test 11 the fit gives the position, with a free width. |
| D4 | Branch type? | All | `feature`: the phases add a new command. |
| D5 | Which fit library? | Phase B1 | `scipy.optimize.least_squares`. `scipy` is already in `uv.lock` through `sigpy`. Phase B1 adds it as a direct dependency, because the code imports it. |
| D6 | Where does the predicted shape come from? | Phase B1 | From the `.seq` file, with `rf_profiles.pulse_profiles`. Not from the IDEA simulator files, which the scanner does not make. |
| D7 | Does the model use the magnitude profile or the complex profile? | Task B1.2 | The complex profile (default `complex_profile=True`). Task B1.2: fitting the complex edge with the magnitude model moves the wall by 0.0007 mm or less, but along S gives a FWHM 0.048 mm (5 mm) and 0.030 mm (3 mm) too small, with a shape residual of 1.3 % of the amplitude. Along R the two agree. |
| D8 | Which phase carries this plan document? | Phase B1 | Phase B1, on branch `feature/edge-fit`. The plan goes to `main` with Phase B1. |

## Phase order and parallel work

```mermaid
flowchart LR
  A1[Wall-crossings Phase A1<br/>raw data and orientation] --> B2[Phase B2<br/>edge-fit command]
  B1[Phase B1<br/>edge model and fit] --> B2
  A1 --> A2[Wall-crossings Phase A2<br/>phantom crossings]
  A2 --> A3[Wall-crossings Phase A3<br/>wall measurement and command]
```

Phases B1 and B2 are in this plan. Phases A1, A2 and A3 are in
[wall-crossings.md](wall-crossings.md).

- Phase B1 can start now. It needs no other phase.
- Phase B1 can run at the same time as Phase A1 or Phase A2.
- Phase B2 starts after Phase A1 and Phase B1 are merged.
- Phase B2 can run at the same time as Phase A2 or Phase A3.

Deadline from the scanner test order: Phase B2 before scanner session 2.

### Files for each phase

| Phase | Branch | Files that the phase changes |
|---|---|---|
| B1 | `feature/edge-fit` | `docs/plans/edge-fit.md` (new), `pyproject.toml` (dependency `scipy`), `uv.lock`, `src/vb_pulseq/edge_model.py` (new), `src/vb_pulseq/edge_fit.py` (new), `tests/tools/test_edge_model.py` (new), `tests/tools/test_edge_fit.py` (new), `TESTS.md` (new sections 3.17 and 3.18, at the end) |
| B2 | `feature/edge-fit-command` | `src/vb_pulseq/edge_scan.py` (new), `tests/tools/test_edge_scan.py` (new), `pyproject.toml` (entry point `vb-edge-fit`), `uv.lock` (only if `uv sync` changes it), `README.md` (one row in "Scanner data analysis"), `TESTS.md` (new section 3.19, at the end), `docs/scanner-test-plan.md` (the second bullet of "Before the first session" only), `docs/plans/edge-fit.md` (status line only) |
| A1 | `feature/wall-crossings` | See [wall-crossings.md](wall-crossings.md). Shared with this plan: `pyproject.toml`, `uv.lock`, `TESTS.md` (sections 3.13 and 3.14) |
| A2 | `feature/wall-crossings-phantom` | See [wall-crossings.md](wall-crossings.md). Shared with this plan: `TESTS.md` (section 3.15) |
| A3 | `feature/wall-crossings-command` | See [wall-crossings.md](wall-crossings.md). Shared with this plan: `pyproject.toml`, `uv.lock`, `README.md`, `TESTS.md` (section 3.16), `docs/scanner-test-plan.md` (first bullet) |

Phase B2 reads, and does not change, `src/vb_pulseq/twix.py`,
`src/vb_pulseq/orientation.py` and `tests/tools/fake_twix.py` from Phase A1.
No phase changes `CLAUDE.md`, `scripts/`, `tests/conftest.py` or
`tests/tools/synthetic.py`. If a phase must change one of these files, stop and
tell the user.

`TESTS.md` section numbers are fixed in both plans. A phase adds its sections
at the end of the file. When sections are missing because a phase is not
merged, the numbers have a gap. This is correct.

`README.md` has no section for analysis commands yet. Phase A3 or Phase B2,
the one that merges first, adds the section "Scanner data analysis" after
"Review report", with a table of commands. The other phase adds its row to that
table.

### Phase pairs that can run at the same time

| Pair | Shared files | What to do |
|---|---|---|
| B1 and A1 | `pyproject.toml`, `uv.lock`, `TESTS.md` | B1 adds `scipy`. A1 adds `twixtools`. Both add sections at the end of `TESTS.md`. The phase that merges second rebases on `origin/main`. For `uv.lock`, take the version from `main` and run `uv add` for its own dependency again. Put the `TESTS.md` sections in number order. |
| B1 and A2 | `TESTS.md` | Different sections at the end of the file. The phase that merges second rebases and puts the sections in number order. |
| B2 and A2 | `TESTS.md` | The same as B1 and A2. |
| B2 and A3 | `pyproject.toml`, `uv.lock`, `README.md`, `TESTS.md`, `docs/scanner-test-plan.md` | Each phase adds one entry point, one README row, its own `TESTS.md` section and changes one bullet. The lines are next to each other, so git shows a conflict. The phase that merges second rebases and keeps both changes. It keeps one "Scanner data analysis" section with both rows. Run `uv lock --check` after the rebase. |

Pairs that must not run at the same time:

- B1 and B2: B2 uses the code of B1.
- A1 and B2: B2 uses the code of A1.

---

## Phase B1: edge model and fit (`feature/edge-fit`)

Goal: predict the edge-scan signal from a `.seq` file, and fit it to measured
signals.

Sub-agent use: yes. The model code is T3, because the complex-profile question
(D7) needs a careful analysis. The fit code and both test tasks are T2. One T2
sub-agent writes `TESTS.md`.

Commit prefix: `feat:`.

### Interface (M, G0)

`src/vb_pulseq/edge_model.py`:

```python
@dataclass(frozen=True)
class EdgeModel:
    axis: str  # "R" (refocusing, .seq y) or "S" (excitation, .seq z)
    x_mm: np.ndarray  # positions across the column, relative to its centre
    profile: np.ndarray  # complex or real; the model uses it as given
    fwhm_mm: float  # of |profile|, interpolated half-maximum crossings
    edge_width_mm: float  # 10-90 % of |profile|, mean of the two edges, interpolated
    nominal_mm: float  # W, from the SliceThickness definition


def edge_model(seq: pp.Sequence, axis: str, complex_profile: bool = False) -> EdgeModel: ...


def edge_signal(model: EdgeModel, u_mm, wall_mm: float, scale: float, side: int) -> np.ndarray:
    """Fraction of the column signal inside the phantom, 0 to 1, for column centres u_mm.
    side +1: the phantom is at positions above wall_mm. side -1: below.
    The profile is scaled in width by `scale`. The fraction is
    |integral of the profile over the part inside| / |integral of the whole profile|."""
```

`src/vb_pulseq/edge_fit.py`:

```python
@dataclass(frozen=True)
class EdgeFit:
    wall_mm: float
    wall_sd_mm: float
    scale: float
    scale_sd: float
    amplitude: float
    baseline: float
    side: int
    rms_residual: float
    fwhm_mm: float  # model.fwhm_mm * scale
    edge_width_mm: float  # model.edge_width_mm * scale
    steps: int


def fit_edge(model: EdgeModel, u_mm, signal) -> EdgeFit: ...


def data_profile(u_mm, signal) -> tuple[np.ndarray, np.ndarray]:
    """Midpoints and |d signal / d u| of the sorted steps."""


def data_widths(u_mm, signal) -> tuple[float, float]:
    """FWHM and 10-90 % edge width (mm) of data_profile, with interpolated crossings.
    NaN when a crossing is outside the steps."""


def coarse_fits(model: EdgeModel, u_mm, signal, every: int) -> list[EdgeFit]:
    """One fit for each start offset 0 to every - 1, with every `every`-th step."""
```

### Task B1.0: plan document and dependency (M, G0)

1. Copy this plan to `docs/plans/edge-fit.md` in the worktree. Set the status line to "Phase B1 in progress".
2. Add the dependency: `nix develop --command uv add scipy`. Make sure that `uv.lock` changes only in the project's dependency list. The `scipy` version must not change.

### Task B1.1: edge model code (T3, G1)

Tier reason: the model must use the right profile, sign and scale. The complex-profile question (D7) needs a careful analysis.

Owns: `src/vb_pulseq/edge_model.py`.

1. Read `rf_profiles.py`, `column.py` and `rf_sim.py`. Do not change them (Rule 16).
2. Implement `edge_model` with the magnitude profile: `beta_sq` of the refocusing pulse for "R", `mxy_abs` of the excitation pulse for "S". Use the same pulse choice as `column_cross_section`.
3. Implement the complex profile. For "S", use `mxy_abs * exp(1j * phase)`, conjugated (the echo is β² × conj(Mxy)). For "R", compute β² from the Cayley-Klein β of the refocusing pulse. If the module cannot get β without a change to `rf_profiles.py`, stop and report.
4. Implement `edge_signal`. Scale the positions by `scale`. Integrate with the trapezoid rule on a grid of 0.01 mm or finer. Interpolate the profile onto this grid.
5. Compute `fwhm_mm` and `edge_width_mm` with interpolated crossings. Do not use `profile_metrics.fwhm`, which uses the grid only.
6. Write a module docstring. Say that the other select slab must be inside the phantom at every step. Say that the model ignores relaxation and the receive coil sensitivity across the step range.

### Task B1.2: complex against magnitude (T3, G2, the same sub-agent as Task B1.1)

Tier reason: the result decides D7.

Owns: nothing in the worktree. Writes a report in its scratch directory.

1. Build `5mm_bw260` and `3mm_bw260` with `spin_echo.build_sequence`.
2. For each version and each axis, compute `edge_signal` with the magnitude and the complex profile, on 0.5 mm steps over ±8 mm.
3. Fit the complex-profile signal with the magnitude model (use `edge_fit.fit_edge` if Task B1.3 is finished; else a least-squares fit of the wall position and the scale only).
4. Report the difference in wall position and FWHM for each case, in a table.
5. The main agent shows the table to the user and asks D7. The main agent then sets the default of `complex_profile`.

### Task B1.3: fit code (T2, G1)

Tier reason: a clear specification. The start values and the bounds need some judgment.

Owns: `src/vb_pulseq/edge_fit.py`.

1. Implement `fit_edge` with `scipy.optimize.least_squares`. Fit `wall_mm`, `scale`, `amplitude` and `baseline`. The signal is `amplitude * edge_signal(...) + baseline`.
2. Start values: the wall at the step where the signal is nearest to the mean of the minimum and the maximum; scale 1; amplitude and baseline from the maximum and the minimum.
3. Bounds: scale from 0.5 to 2; amplitude above 0; the wall inside the step range.
4. Fit with `side` +1 and −1. Keep the fit with the smaller sum of squares.
5. Compute the standard deviations from the Jacobian: covariance = inverse(JᵀJ) × (sum of squares / (steps − 4)).
6. Raise `ValueError` when there are fewer than 6 steps or when two steps have the same position.
7. Implement `data_profile`, `data_widths` and `coarse_fits`. For `coarse_fits`, skip a subset with fewer than 6 steps.

### Task B1.4: model tests (T2, G1)

Tier reason: a clear specification. The test agent does not read the code (Rule 8).

Owns: `tests/tools/test_edge_model.py`.

Use a module fixture that builds `5mm_bw260` and `3mm_bw260`, as `tests/tools/test_column.py` does. Write these tests:

1. `test_edge_model_widths_match_column_cross_section`: with the magnitude profile, `fwhm_mm` agrees with `column_cross_section` within the grid step of `rf_profiles` (for "S" the excitation, for "R" the refocusing).
2. `test_edge_signal_is_zero_outside_and_one_inside`: at 3W outside the wall the fraction is below 0.01; at 3W inside it is above 0.99.
3. `test_edge_signal_is_half_at_the_wall_for_a_symmetric_profile`: the magnitude model gives 0.5 ± 0.01 with the column centre on the wall.
4. `test_edge_signal_side_mirrors_the_curve`: `side` −1 gives the mirror image of `side` +1 about the wall.
5. `test_scale_changes_the_width_of_the_edge`: the 10–90 % rise distance of the curve with scale 2 is twice the distance with scale 1, within 2 %.
6. `test_unknown_axis_raises`.

### Task B1.5: fit tests (T2, G2)

Tier reason: a clear specification. It needs the model of Task B1.1 to make synthetic data. The test agent does not read `edge_fit.py` (Rule 8).

Owns: `tests/tools/test_edge_fit.py`.

Make synthetic scans with `edge_model` and `edge_signal`: wall at +1.3 mm, scale 1.05, amplitude 100, baseline 5. Write these tests:

1. `test_fit_recovers_the_parameters_without_noise`: 0.5 mm steps over ±8 mm. The wall is within 0.01 mm and the scale within 0.005.
2. `test_fit_recovers_the_wall_with_noise`: seeded Gaussian noise with a standard deviation of 2. The wall is within 0.1 mm. The reported standard deviation is between 0.3 and 3 times the spread over 20 seeds.
3. `test_fit_finds_the_side`: data with `side` −1 gives `side` −1.
4. `test_data_widths_match_the_model`: noise-free 0.25 mm steps. The FWHM from the data agrees with `model.fwhm_mm * scale` within 0.25 mm.
5. `test_coarse_fits_agree_with_the_full_fit`: noise-free 0.5 mm steps, `every` 2. Each wall is within 0.02 mm of the full fit.
6. `test_too_few_steps_raises` and `test_repeated_positions_raise`.

### Task B1.6: TESTS.md sections (T2, G3)

Tier reason: a clear specification. The agent must read the tests and describe them in the house style.

Owns: `TESTS.md`.

1. Read sections 3.6 and 3.12 of `TESTS.md` for the style.
2. Add section 3.17 "Edge-scan model (`test_edge_model.py`)" and section 3.18 "Edge fit (`test_edge_fit.py`)" at the end of the file.
3. For each test, write **Checks**, **How** and **Assumptions**.
4. In the assumptions of 3.17, say that the model uses the ideal `.seq` waveforms, and ignores relaxation, gradient delays and coil sensitivity.

### Phase B1 check (M)

1. Read each diff.
2. Set the default of `complex_profile` from D7.
3. Run `nix develop --command scripts/check`. Record the pytest time of the new tests. If they add more than 10 s, tell the user.
4. Set the status line of the plan to "Phase B1 in review".
5. Ship with the `ship` skill.

---

## Phase B2: edge-fit command (`feature/edge-fit-command`)

Goal: add the command `vb-edge-fit`. It reads the raw data files of one edge
scan and prints the fit.

Starts after: wall-crossings Phase A1 and Phase B1 are merged.

Sub-agent use: yes. One T2 code task and one T2 test task (G1). One T1 task
adds the README row (G1). The main agent adds the entry point and changes the
scanner test plan (G2).

Commit prefix: `feat:`.

### Interface (M, G0)

`src/vb_pulseq/edge_scan.py`: `main(argv: list[str] | None = None) -> None`, and:

```python
@dataclass(frozen=True)
class EdgeScan:
    axis: str  # "R" or "S"
    u_mm: np.ndarray  # step positions, in file order
    signal: np.ndarray  # sum of the profile over the region, for each file
    matrix: np.ndarray  # rows eP, eR, eS
    first_position_mm: np.ndarray  # (dSag, dCor, dTra) of the first file


def read_edge_scan(
    paths: Sequence[Path], region_mm: tuple[float, float], readout_sign: int = 1
) -> EdgeScan: ...


def wall_console_position(scan: EdgeScan, wall_mm: float) -> tuple[float, float, float]:
    """Console Head, Left, Anterior of the column centre on the wall."""
```

Command line:

```
vb-edge-fit FILE.dat [FILE.dat ...] --seq SEQ.seq --region FROM TO
    [--readout-sign {1,-1}] [--every N] [--complex | --magnitude]
```

### Task B2.1: command code (T2, G1)

Tier reason: a clear specification that joins the modules of Phases A1 and B1.

Owns: `src/vb_pulseq/edge_scan.py`.

1. Implement `read_edge_scan`. Read each file with `twix.read_scan`. Compute the matrix with `orientation.logical_matrix` and the logical shift with `orientation.logical_shift`.
2. Raise `ValueError` when the matrix of a file differs from the first file by more than 1e-6, when the thickness differs, or when the table position differs.
3. Find the step axis: R or S, the axis with the larger range of shifts. Raise `ValueError` when the other two shifts change by more than 0.01 mm, or when the readout shift (P) changes.
4. For each file, compute `twix.profile` and sum it over `region_mm`. Raise `ValueError` when the region is outside the profile.
5. Implement `wall_console_position`. Move the first position along the row of the step axis by (wall − first step position). Scanner coordinates to (dSag, dCor, dTra) use the same diagonal as `orientation.scanner_position`. Then use `orientation.position_to_console`.
6. Implement `main`. Load the `.seq` file with `pypulseq`. Compare its `SliceThickness` definition with the protocol thickness, and print a warning when they differ.
7. Print the step table (file name, step position, signal), then the fit, the data widths and, with `--every`, the coarse fits. Use fixed-width columns.

### Task B2.2: command tests (T2, G1)

Tier reason: a clear specification. It uses `tests/tools/fake_twix.py` from Phase A1. The test agent does not read the code (Rule 8).

Owns: `tests/tools/test_edge_scan.py`.

Make a fake edge scan: sagittal geometry, 17 files with Left shifts from −4 to +4 mm in 0.5 mm steps, and a uniform profile along the readout whose amplitude follows `edge_signal` of the 5 mm model. Write these tests:

1. `test_read_edge_scan_finds_the_slice_axis_and_positions`: a sagittal Left shift is a shift along S. The positions agree with `logical_shift` within 0.001 mm.
2. `test_read_edge_scan_rejects_a_changed_orientation`.
3. `test_read_edge_scan_rejects_a_changed_readout_shift`.
4. `test_region_outside_the_profile_raises`.
5. `test_command_prints_the_fitted_wall`: `main` with a `.seq` file written to `tmp_path`. The printed wall is within 0.05 mm of the true wall.
6. `test_wall_console_position_for_a_sagittal_scan`: sagittal eS = −X, so S = −Left. With Head 0 and Anterior 0, the wall at S = +1.3 mm gives Head 0, Left −1.3, Anterior 0.
7. `test_read_edge_scan_rejects_different_table_positions`.

### Task B2.3: README row (T1, G1)

Tier reason: mechanical, with exact text from the main agent.

Owns: `README.md`.

1. If the section "Scanner data analysis" does not exist, add it after "Review report", with a table that has the columns "Command" and "What it does".
2. Add one row for `vb-edge-fit`. Use the text that the main agent gives.

### Task B2.4: entry point, TESTS.md and scanner plan (M, G2)

1. Add `vb-edge-fit = "vb_pulseq.edge_scan:main"` to `[project.scripts]`. Run `nix develop --command uv sync --frozen`. If `uv.lock` must change, run `uv lock` and read the diff.
2. Add section 3.19 "The `vb-edge-fit` command (`test_edge_scan.py`)" at the end of `TESTS.md`.
3. In `docs/scanner-test-plan.md`, change the second bullet of "Before the first session". Say that `vb-edge-fit` fits the wall scans, and that `--every 2` shows whether coarse steps are enough.
4. Set the status line of the plan to "Phase B1 merged, Phase B2 in review".

### Phase B2 check (M)

1. Read each diff.
2. Run `nix develop --command scripts/check`.
3. Ship with the `ship` skill.

---

## Acceptance with scanner data (M, after the first fine wall scan)

This is not a phase. It changes no file, unless a problem needs a fix. A fix is
a new phase with its own branch.

1. Put the raw data files in a git-ignored place outside the worktrees.
2. Run `vb-edge-fit` on the first fine wall scan of scanner session 2, with `--every 2`.
3. Compare the fitted FWHM with the data FWHM and with the expected value.
4. Examine the residuals. A pattern in the residuals means that the model shape is wrong for the scanner.
5. If the coarse fits agree with the full fit within 0.1 mm, tell the user that the other walls can use coarse steps (scanner test 7).
6. Record the results in the results log of the scanner test plan, in a docs PR.
