# Plan: wall crossings of the column in the ACR phantom

Status: complete. Phases A1 (#70), A2 (#72) and A3 (#74) are merged. The
acceptance with scanner data (see the end of this plan) is still to do.

Goal: add the command `vb-wall-crossings`. For each run, the command computes
where the column line crosses the walls and end faces of the ACR phantom. For a
raw data file, it also measures the walls in the profile and gives the
difference. Scanner tests 8 to 11 use these numbers (see
[scanner-test-plan.md](../scanner-test-plan.md)).

This plan has a companion plan: [edge-fit.md](edge-fit.md), on branch
`feature/edge-fit`. Phase A1 of this plan makes the raw data reader and the
orientation module. The edge-fit plan uses both.

Base: `origin/main` at `4808337` (PR #68).

## What the command does

Input for each run:

- a raw data file (`.dat`, twix) from the scanner, or
- a protocol file (`.pro`) from POET or the console, to plan shifts before a
  session. A protocol file gives predictions only.

Input for all runs: the phantom centre (Head, Left, Anterior, in mm, as the
console shows it) and the phantom tilt (sagittal and coronal, in degrees). The
user measures both on the reference images of the scanner test plan (section
"Reference images and measurements"), at the same landmark as the runs.

Output for each run:

1. The orientation, the UI position and the logical shift.
2. Each crossing of the column line with the phantom: the surface (wall, head
   end, feet end), the position along the readout in mm and in pixels of the
   512-pixel profile, and the length of the column inside the phantom.
3. The sensitivity of each crossing: mm for each mm of shift along R and
   along S, and mm for each degree of in-plane rotation.
4. For a raw data file: the measured 50 % point of each wall, its 10–90 %
   width, and the difference from the prediction.

## Facts that the plan uses

From [simulator-test-plan.md](../simulator-test-plan.md) (S2, S3, S4):

- The logical axes are P (the `.seq` x axis, the readout and the column
  direction), R (the `.seq` y axis, the 180° select axis and the phase
  encode) and S (the `.seq` z axis, the 90° select axis).
- The matrix M has the rows eP, eR and eS. Each row is the physical direction
  of one logical axis, in scanner coordinates, head first supine.
- Scanner coordinates, head first supine: (x, y, z) = (dSag, −dCor, −dTra).
- The logical shift is P/R/S = M · (dSag, −dCor, −dTra).
- eS = −(dSag, −dCor, −dTra) of the slice normal `sNormal`.
- The phase-encode swap is `dInPlaneRot` = 90°.
- The console shows Head, Left and Anterior. Siemens stores +dSag = Left,
  +dCor = Posterior and +dTra = Head.
- The S3 table gives M for 8 orientations. S4 case 1 gives M for a
  double-oblique orientation with in-plane 30°.
- These facts come from the IDEA simulator. The scanner can be different.
  Scanner tests 8 and 9 check the readout direction and the shifts.

From the ACR Large Phantom Guidance: the inside diameter is 190 mm and the
inside length is 148 mm. The wall is 95 mm from the axis. The end faces are
74 mm from the centre.

From the sequence: 512 samples, 2× oversampling, 128 mm readout FOV, so one
pixel of the full profile is 0.5 mm. Sample 256 (0-based) is k = 0.

From the scanner test plan (sections "Loading, alignment and landmark" and
"Reference images and measurements"):

- The patient position is head first supine.
- After the landmark, Head 0 is ACR slice 7. The phantom centre is a few mm
  from isocenter. The user measures it for each landmark.
- Sagittal tilt: the angle of the phantom axis in the sagittal plane. It is
  positive when the head end of the axis is more anterior.
- Coronal tilt: the angle of the phantom axis in the coronal plane. It is
  positive when the head end of the axis is more to the left.
- The table does not move between the reference images and the runs that use
  them. After a table move, the user measures the phantom again.
- The bubble is at the anterior wall. Internal structures (the slice 1 insert
  and the sheets of slices 8 to 11) are inside the end faces, so the plateau
  next to an end face can include them.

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

## Decisions

The main agent asks the user (AskUserQuestion) before the phase that needs the answer.

| ID | Question | Needed by | Answer |
|---|---|---|---|
| D1 | How do the tools get scanner data? | Phase A1 | Read the twix files with `twixtools` (PyPI, MIT). |
| D2 | Where does the code go? | Phase A1 | Modules in `src/vb_pulseq`, console entry points, pytest tests, `TESTS.md` entries. |
| D3 | How does the tool get the phantom position? | Phase A2 | The user enters the centre (Head, Left, Anterior) and the tilt (sagittal, coronal), measured on the reference images with the sign rules of the scanner test plan. |
| D4 | What is in scope? | All | Predictions, sensitivities and the wall measurement in the profile. No DICOM image fit. |
| D5 | Branch type? | All | `feature`: the phases add new commands. |
| D6 | Where does the raw data reader go? | Phase A1 | In this plan, Phase A1. The edge-fit plan uses it and waits for it. |
| D7 | Which phase carries this plan document? | Phase A1 | Phase A1, on branch `feature/wall-crossings`. The plan goes to `main` with Phase A1. |
| D8 | Which readout direction does the profile have on the scanner: +eP or −eP for increasing pixel index? | Acceptance | Not answered. The default is +eP. Scanner test 9 step 3 (readout shift) gives the answer. The option `--readout-sign` changes it. |
| D9 | If `twixtools` cannot write a twix file, how do the tests make one? | Task A1.2 | Not answered. The main agent shows the result of Task A1.2 Subtask 1 and asks. The proposed answer is an in-memory object with the same attributes. |

## Phase order and parallel work

```mermaid
flowchart LR
  A1[Phase A1<br/>raw data and orientation] --> A2[Phase A2<br/>phantom crossings]
  A2 --> A3[Phase A3<br/>wall measurement and command]
  A1 --> B2[Edge-fit Phase B2<br/>edge-fit command]
  B1[Edge-fit Phase B1<br/>edge model and fit] --> B2
```

Phases A1, A2 and A3 are in this plan. Phases B1 and B2 are in
[edge-fit.md](edge-fit.md).

- Phase A1 and Phase B1 can run at the same time.
- Phase A2 starts after Phase A1 is merged. It uses `orientation.py`.
- Phase A2 and Phase B1 can run at the same time.
- Phase A2 and Phase B2 can run at the same time.
- Phase A3 starts after Phase A2 is merged.
- Phase A3 and Phase B2 can run at the same time.

Deadlines from the scanner test order:

- Phase A3 before the analysis after scanner session 1 (tests 8 and 9).
- Phase B2 before scanner session 2 (coarse wall scans).

### Files for each phase

| Phase | Branch | Files that the phase changes |
|---|---|---|
| A1 | `feature/wall-crossings` | `docs/plans/wall-crossings.md` (new), `pyproject.toml` (dependency `twixtools`), `uv.lock`, `src/vb_pulseq/orientation.py` (new), `src/vb_pulseq/twix.py` (new), `tests/tools/idea_orientations.py` (new), `tests/tools/fake_twix.py` (new), `tests/tools/test_orientation.py` (new), `tests/tools/test_twix.py` (new), `TESTS.md` (new sections 3.13 and 3.14, at the end) |
| A2 | `feature/wall-crossings-phantom` | `src/vb_pulseq/acr_phantom.py` (new), `tests/tools/test_acr_phantom.py` (new), `TESTS.md` (new section 3.15, at the end), `docs/plans/wall-crossings.md` (status line only) |
| A3 | `feature/wall-crossings-command` | `src/vb_pulseq/wall_positions.py` (new), `src/vb_pulseq/wall_crossings.py` (new), `tests/tools/test_wall_positions.py` (new), `tests/tools/test_wall_crossings.py` (new), `pyproject.toml` (entry point `vb-wall-crossings`), `uv.lock` (only if `uv sync` changes it), `README.md` (one row in "Scanner data analysis"), `TESTS.md` (new section 3.16, at the end), `docs/scanner-test-plan.md` (the first bullet of "Before the first session" only), `docs/plans/wall-crossings.md` (status line only) |
| B1 | `feature/edge-fit` | See [edge-fit.md](edge-fit.md). Shared with this plan: `pyproject.toml`, `uv.lock`, `TESTS.md` (sections 3.17 and 3.18) |
| B2 | `feature/edge-fit-command` | See [edge-fit.md](edge-fit.md). Shared with this plan: `pyproject.toml`, `README.md`, `TESTS.md` (section 3.19), `docs/scanner-test-plan.md` (second bullet only) |

No phase changes `src/vb_pulseq/column.py`, `rf_profiles.py`, `rf_sim.py`,
`profile_metrics.py`, `tests/tools/synthetic.py`, `tests/conftest.py`,
`CLAUDE.md` or `scripts/`. If a phase must change one of these files, stop and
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
| A1 and B1 | `pyproject.toml`, `uv.lock`, `TESTS.md` | A1 adds `twixtools`. B1 adds `scipy`. Both add sections at the end of `TESTS.md`. The phase that merges second rebases on `origin/main`. For `uv.lock`, take the version from `main` and run `uv add` for its own dependency again. Put the `TESTS.md` sections in number order. |
| A2 and B1 | `TESTS.md` | Different sections at the end of the file. The phase that merges second rebases and puts the sections in number order. |
| A2 and B2 | `TESTS.md` | The same as A2 and B1. |
| A3 and B2 | `pyproject.toml`, `uv.lock`, `README.md`, `TESTS.md`, `docs/scanner-test-plan.md` | Each phase adds one entry point, one README row, its own `TESTS.md` section and changes one bullet. The lines are next to each other, so git shows a conflict. The phase that merges second rebases and keeps both changes. It keeps one "Scanner data analysis" section with both rows. Run `uv lock --check` after the rebase. |

Pairs that must not run at the same time:

- A1 and A2, A2 and A3: each phase uses the code of the phase before it.
- A1 and B2: B2 uses `twix.py` and `orientation.py`.

---

## Phase A1: raw data and orientation (`feature/wall-crossings`)

Goal: read the slice geometry and the ADC data of a scanner run, and compute
the logical axes and the logical shift.

Sub-agent use: yes. Two code tasks and the orientation tests run at the same
time (G1). The reader tests use the fake-file helper of Task A1.2, so they run
after it (G2). One T2 sub-agent writes `TESTS.md` (G3). The orientation code is
T3, because the Siemens conventions are subtle.

Commit prefix: `feat:`.

### Interface (M, G0)

The main agent writes this interface in the prompt of each G1 task. Units:
mm for positions, radians for angles in the code, degrees only in the
command-line options.

`src/vb_pulseq/orientation.py`:

```python
def scanner_position(position_mm) -> np.ndarray:
    """(dSag, dCor, dTra) in mm to scanner (x, y, z) in mm, head first supine."""


def console_to_position(head_mm, left_mm, anterior_mm) -> np.ndarray:
    """Console Head, Left, Anterior to (dSag, dCor, dTra) = (left, -anterior, head)."""


def position_to_console(position_mm) -> tuple[float, float, float]:
    """(dSag, dCor, dTra) to console (Head, Left, Anterior)."""


def logical_matrix(normal, inplane_rot_rad) -> np.ndarray:
    """3 x 3 matrix with rows eP, eR, eS in scanner coordinates, head first supine."""


def logical_shift(matrix, position_mm) -> np.ndarray:
    """P/R/S shift in mm: matrix @ scanner_position(position_mm)."""
```

`src/vb_pulseq/twix.py`:

```python
@dataclass(frozen=True)
class SliceGeometry:
    normal: np.ndarray  # (dSag, dCor, dTra), unit vector
    position_mm: np.ndarray  # (dSag, dCor, dTra)
    inplane_rot_rad: float
    thickness_mm: float
    readout_fov_mm: float
    phase_fov_mm: float
    patient_position: str  # for example "HFS"; "" when the file has no value
    table_position_mm: float  # table position along z; 0 when the file has no value


@dataclass(frozen=True)
class Scan:
    path: Path
    geometry: SliceGeometry
    data: np.ndarray  # complex, shape (averages, channels, samples)


def geometry_from_protocol(values: Mapping[str, float | str]) -> SliceGeometry: ...
def read_protocol_file(path: Path) -> dict[str, float | str]: ...
def read_scan(path: Path) -> Scan: ...
def profile(
    scan: Scan, readout_sign: int = 1, oversampling: int = 2
) -> tuple[np.ndarray, np.ndarray]:
    """Positions along the readout (mm, relative to the UI position) and the magnitude profile
    of all samples: average the ADCs, Fourier transform with sample N/2 as k = 0,
    root-sum-of-squares over the channels."""
```

Keys of `values` are the flat MrProt names, for example
`sSliceArray.asSlice[0].sNormal.dTra`. A missing numeric key is 0, because
MrProt does not write zero values.

### Task A1.0: plan document and reference values (M, G0)

1. Copy this plan to `docs/plans/wall-crossings.md` in the worktree. Set the status line to "Phase A1 in progress".
2. Unzip or open the S3 and S4 runs in `simulator_results/` of the main checkout. Read them. Do not copy them into the worktree.
3. For each S3 orientation and S4 case 1, read `sNormal`, `dInPlaneRot` and `sPosition` from `SimulationProtocol.pro`. Read the most common matrix of the event blocks and the P/R/S shift from `SimulationProtocol_INF.dsv`. Use all the digits in the files.
4. For S2 cases 1, 2, 3, 4a and 4b, read the same values.
5. Write the values as Python constants in `tests/tools/idea_orientations.py`. Give each constant the name of the run folder in a comment. Write no file names from the scanner site.
6. Add the dependency: `nix develop --command uv add twixtools`. Make sure that `uv.lock` changes only for `twixtools` and its new dependencies.

### Task A1.1: orientation code (T3, G1)

Tier reason: the Siemens rotation conventions are subtle. A sign error gives a
wrong prediction that looks plausible.

Owns: `src/vb_pulseq/orientation.py`.

1. Implement the interface functions.
2. For `logical_matrix`, find the main orientation from the largest component of the normal. Use the Siemens rule for the first phase-encode direction of each main orientation. Rotate the in-plane axes by `inplane_rot_rad` about the normal. Use eS from the fact list.
3. Make sure that the matrix is orthonormal and that its determinant is +1.
4. Compare the result with every matrix in `tests/tools/idea_orientations.py`. Each element must agree within 1e-4. If one orientation does not agree, stop and report the orientation and both matrices. Do not change the reference values.
5. When two components of the normal are equal, Siemens chooses one main orientation. Write the rule that the code uses in the docstring. Say that the IDEA runs do not test this case.
6. Write a module docstring. Say that the conventions come from the IDEA simulator (S2, S3, S4) and that scanner tests 8 and 9 check them.

### Task A1.2: raw data reader (T2, G1)

Tier reason: a clear specification. The `twixtools` API needs some exploration.

Owns: `src/vb_pulseq/twix.py`, `tests/tools/fake_twix.py`.

1. Read the `twixtools` package in `.venv`. Find how it reads a multi-measurement file, how it gives the protocol (`MeasYaps`) and how it marks image scans. Find if it can write a twix file. Write the findings in a short note in the scratch directory.
2. If `twixtools` cannot write a file, stop and report. The main agent asks D9.
3. Implement `read_protocol_file` for ASCCONV text (`### ASCCONV BEGIN ###` to `### ASCCONV END ###`). Keep strings as strings. Convert numbers to float.
4. Implement `geometry_from_protocol`. Normalize the normal. Take the patient position and the table position from the keys that `twixtools` gives. Write the key names in comments.
5. Implement `read_scan`. Use the last measurement of the file. Use only the image scans. Put the ADCs in acquisition order. Raise `ValueError` when the ADCs do not have the same number of samples or channels.
6. Implement `profile`. Average the complex ADCs over the first axis. Use `ifftshift` so that sample N/2 is at index 0. Use `fftshift` on the result. The pixel size is `readout_fov_mm * oversampling / N`. Position 0 is pixel N/2. Multiply the positions by `readout_sign`.
7. Write `tests/tools/fake_twix.py`: a function that makes a twix file (or the D9 object) with a given geometry and given ADC data.

### Task A1.3: orientation tests (T2, G1)

Tier reason: the reference values and the rules are exact. The test agent does not read the code (Rule 8).

Owns: `tests/tools/test_orientation.py`.

Use the constants in `tests/tools/idea_orientations.py`. Write these tests:

1. `test_logical_matrix_matches_idea_simulator`: parametrized over the S3 orientations and S4 case 1. Each element agrees within 1e-4.
2. `test_logical_matrix_is_a_rotation`: 50 random normals and in-plane angles from a seeded generator. The matrix is orthonormal within 1e-12, with determinant +1, and eS follows the fact list.
3. `test_logical_shift_matches_idea_prs_shift`: parametrized over S2 cases 1, 2, 3, 4a, 4b and S4 case 1. The shift agrees within 0.001 mm.
4. `test_console_position_round_trip`: Head 1, Left 2, Anterior 3 gives (dSag, dCor, dTra) = (2, −3, 1), and the reverse function gives the input again.
5. `test_phase_encode_swap_is_inplane_90_degrees`: transverse with `dInPlaneRot` π/2 gives eP = Y and eR = −X.

### Task A1.4: reader tests (T2, G2)

Tier reason: a clear specification. It depends on the `fake_twix.py` interface only.

Owns: `tests/tools/test_twix.py`.

The main agent gives the signature of the fake-file function from Task A1.2. Write these tests:

1. `test_read_protocol_file_parses_ascconv`: a short ASCCONV text in `tmp_path` with a normal, a position, a string and a missing value.
2. `test_geometry_from_protocol_defaults_missing_values_to_zero`.
3. `test_read_scan_keeps_image_adcs_in_order`: 10 ADCs, 2 channels, 512 samples. The data shape and the order are correct.
4. `test_profile_puts_a_point_at_its_position`: k-space of one point at +20 mm along the readout. The peak is at +20 mm with `readout_sign` 1, and at −20 mm with −1. The pixel size is 0.5 mm.
5. `test_profile_averages_before_the_magnitude`: 10 ADCs with the same signal and independent noise. The noise level in an empty part of the profile goes down by about √10 (within 20 %).
6. `test_profile_combines_channels_by_root_sum_of_squares`.

### Task A1.5: TESTS.md sections (T2, G3)

Tier reason: a clear specification. The agent must read the tests and describe them in the house style.

Owns: `TESTS.md`.

1. Read sections 3.2 and 3.12 of `TESTS.md` for the style.
2. Add section 3.13 "Slice orientation (`test_orientation.py`)" and section 3.14 "Scanner raw data (`test_twix.py`)" at the end of the file.
3. For each test, write **Checks**, **How** and **Assumptions**.
4. In the assumptions of 3.13, say that the reference values come from the IDEA simulator and that the scanner can use other conventions.

### Phase A1 check (M)

1. Read each diff.
2. Run `nix develop --command scripts/check`.
3. Set the status line of the plan to "Phase A1 in review".
4. Ship with the `ship` skill.

---

## Phase A2: phantom crossings (`feature/wall-crossings-phantom`)

Goal: compute where a column line crosses the walls and end faces of the ACR
phantom, and how the crossings change with a shift or a rotation.

Starts after: Phase A1 is merged.

Sub-agent use: yes. One T2 code task and one T2 test task (G1). One T1 task
writes `TESTS.md` from exact instructions (G2).

Commit prefix: `feat:`.

### Interface (M, G0)

`src/vb_pulseq/acr_phantom.py`:

```python
RADIUS_MM = 95.0
HALF_LENGTH_MM = 74.0


@dataclass(frozen=True)
class Phantom:
    centre_console_mm: tuple[float, float, float]  # Head, Left, Anterior
    tilt_deg: tuple[float, float] = (
        0.0,
        0.0,
    )  # sagittal (+: head end anterior), coronal (+: head end left)
    radius_mm: float = RADIUS_MM
    half_length_mm: float = HALF_LENGTH_MM

    def centre_scanner_mm(self) -> np.ndarray: ...
    # Unit vector toward the head end; (0, 0, -1) with no tilt.
    def axis_scanner(self) -> np.ndarray: ...


@dataclass(frozen=True)
class Crossing:
    s_mm: float  # along +eP from the UI position
    surface: str  # "wall", "head end" or "feet end"
    entering: bool  # True where the line goes into the phantom as s increases
    incidence_deg: float  # angle between the line and the surface normal


def line_crossings(phantom, point_scanner_mm, direction) -> list[Crossing]:
    """The 0 or 2 crossings of the line, in order of s."""


@dataclass(frozen=True)
class Sensitivity:
    per_mm_r: float  # change of s_mm for 1 mm of shift along eR
    per_mm_s: float  # change of s_mm for 1 mm of shift along eS
    per_deg_inplane: float
    note: str  # "" or why a value is NaN


def crossing_sensitivities(
    phantom, geometry: SliceGeometry
) -> list[tuple[Crossing, Sensitivity]]: ...
```

### Task A2.1: phantom code (T2, G1)

Tier reason: standard line and cylinder geometry, with some judgment for the edge cases.

Owns: `src/vb_pulseq/acr_phantom.py`.

1. Implement the interface. Use `orientation.scanner_position` and `orientation.console_to_position` for the centre.
2. Make the axis from the tilts. In console directions, the axis toward the head end is (Head 1, Left tan(coronal tilt), Anterior tan(sagittal tilt)), normalized. Convert it to scanner coordinates with `orientation`.
3. Intersect the line with the infinite cylinder. Then clip the result with the two end planes. Return no crossing when the line misses the phantom.
4. When the line is parallel to the axis, use the end planes only.
5. Name the end at larger Head "head end". Remember that scanner +z is feet, head first supine.
6. For the sensitivities, use central differences of 0.5 mm and 0.5°. Match the crossings by `entering`. When the surface of a crossing changes inside the difference, set the value to NaN and write the reason in `note`.
7. Write a module docstring with the phantom dimensions and their source.

### Task A2.2: phantom tests (T2, G1)

Tier reason: the expected values below are exact. The test agent does not read the code (Rule 8).

Owns: `tests/tools/test_acr_phantom.py`.

Build the geometries with `orientation.logical_matrix`. Write these tests:

1. `test_centred_transverse_column_crosses_both_walls`: crossings at −95 and +95 mm, surface "wall".
2. `test_centred_sagittal_column_crosses_both_end_faces`: crossings at −74 and +74 mm. The head end is at the crossing with larger Head.
3. `test_offset_column_length_and_sensitivity`: transverse, column 60 mm from the axis along eR. The length inside is 147.31 mm (±0.01). The length changes by −1.629 mm (±0.005) for each mm of further shift.
4. `test_sagittal_inplane_rotation_length_and_sensitivity`: sagittal, in-plane 20°. The length is 157.50 mm (±0.01). The length changes by 1.00 mm (±0.01) for each degree.
5. `test_line_outside_the_phantom_has_no_crossing`: sagittal, Left 110, Anterior 110.
6. `test_tilted_phantom_lengthens_the_axial_line`: sagittal tilt 5°, centred sagittal column. The length is 148.56 mm (±0.01).
7. `test_phantom_centre_moves_the_crossings`: centre at Left 10. A centred transverse column (eP = X) gives crossings at −85 and +105 mm.
8. `test_surface_change_gives_nan_sensitivity`: a line that meets the edge of an end face.
9. `test_sagittal_tilt_moves_the_head_end_anterior`: sagittal tilt +2°, a transverse column with the phase-encode direction swapped (readout A/P, eP = Y) at Head +50. The ellipse of the section is centred at Anterior +1.746 mm and has a half-axis of 95.058 mm along A/P. The crossings are at Anterior −93.31 and +96.80 mm (±0.01).
10. `test_coronal_tilt_moves_the_head_end_left`: the same with coronal tilt +2° and a transverse column along L/R at Head +50. The crossings are at Left −93.31 and +96.80 mm (±0.01).

### Task A2.3: TESTS.md section (T1, G2)

Tier reason: mechanical. The main agent gives the list of tests and the facts for each test.

Owns: `TESTS.md`.

1. Add section 3.15 "ACR phantom crossings (`test_acr_phantom.py`)" at the end of the file.
2. Use the structure of section 3.12. Use the text that the main agent gives. Do not add facts.

### Phase A2 check (M)

1. Read each diff.
2. Run `nix develop --command scripts/check`.
3. Set the status line of the plan to "Phase A1 merged, Phase A2 in review".
4. Ship with the `ship` skill.

---

## Phase A3: wall measurement and command (`feature/wall-crossings-command`)

Goal: measure the walls in the profile and add the command
`vb-wall-crossings`.

Starts after: Phase A2 is merged.

Sub-agent use: yes. Two T2 code tasks and two T2 test tasks (G1). One T1 task
adds the README row (G1). The main agent adds the entry point and changes the
scanner test plan (G2).

Commit prefix: `feat:`.

### Interface (M, G0)

`src/vb_pulseq/wall_positions.py`:

```python
@dataclass(frozen=True)
class WallEdge:
    predicted_mm: float
    measured_mm: float  # 50 % point, NaN if not found
    edge_width_mm: float  # 10-90 %, NaN if not found
    plateau: float
    background: float
    note: str


def filter_response(noise_scans: Sequence[Scan], oversampling: int = 2) -> np.ndarray:
    """Relative amplitude response for each profile pixel, 1 at the centre:
    the square root of the mean noise power spectrum."""


def measure_walls(
    x_mm,
    profile,
    crossings: Sequence[Crossing],
    window_mm: float = 10.0,
    plateau_mm: tuple[float, float] = (3.0, 15.0),
) -> list[WallEdge]: ...
```

`src/vb_pulseq/wall_crossings.py`: `main(argv: list[str] | None = None) -> None`.

Command line:

```
vb-wall-crossings RUN [RUN ...] --phantom-centre HEAD LEFT ANTERIOR
    [--phantom-tilt SAGITTAL CORONAL] [--readout-sign {1,-1}]
    [--window-mm MM] [--plateau-mm FROM TO] [--noise NOISE.dat [NOISE.dat ...]]
```

### Task A3.1: wall measurement code (T2, G1)

Tier reason: a clear specification. The plateau and background windows need some judgment.

Owns: `src/vb_pulseq/wall_positions.py`.

1. Implement `filter_response`. Use the Fourier transform of each noise ADC, as in `twix.profile`. Average the power over the ADCs and channels. Smooth it over 9 pixels. Normalize it to the mean of the central 32 pixels.
2. Implement `measure_walls`. For each crossing, take the plateau as the median of the profile from `plateau_mm[0]` to `plateau_mm[1]` inside the phantom.
3. Take the background as the median over the same distances outside the phantom. When that range is outside the profile, use 0 and write this in `note`.
4. Find the 50 % point between background and plateau nearest to the prediction, inside `window_mm`. Interpolate linearly.
5. Find the 10 % and 90 % points on the same edge. The edge width is the distance between them.
6. When a point is not found, set NaN and write the reason in `note`.

### Task A3.2: command code (T2, G1)

Tier reason: a clear specification that joins the modules of Phases A1 and A2.

Owns: `src/vb_pulseq/wall_crossings.py`.

1. Parse the options with `argparse`. Use the first line of the module docstring as the description.
2. For each run, read a `.dat` file with `twix.read_scan` or a `.pro` file with `twix.read_protocol_file` and `geometry_from_protocol`.
3. Stop with an error when the patient position is not "HFS" and not empty. For an empty value, print a warning.
4. Print the table position of each run. When the runs have different table positions, print a warning: the phantom centre is valid for one table position only.
5. Compute the matrix, the logical shift, the crossings and the sensitivities.
6. For a `.dat` file, compute the profile. When `--noise` is given, divide the profile by the filter response. Measure the walls with `--window-mm` and `--plateau-mm` (defaults 10 mm and 3 to 15 mm). Print a note that the plateau of an end face can include internal structures.
7. Print one block for each run. Use fixed-width columns, as `scripts/idea_sim_s6.py` does. Print positions in mm and in pixels (pixel = 256 + s / 0.5).
8. Print the console position (Head, Left, Anterior) of the UI position, from `orientation.position_to_console`.

### Task A3.3: wall measurement tests (T2, G1)

Tier reason: a clear specification. The test agent does not read the code (Rule 8).

Owns: `tests/tools/test_wall_positions.py`.

1. `test_measure_walls_finds_the_50_percent_points`: a 190 mm rectangle profile on a 0.5 mm grid, blurred with a Gaussian of 0.8 mm FWHM. Both points are within 0.05 mm.
2. `test_measure_walls_gives_the_edge_width`: the 10–90 % width of the blurred rectangle agrees with the analytic value within 0.1 mm.
3. `test_measure_walls_with_noise`: seeded noise at 2 % of the plateau. The points are within 0.2 mm.
4. `test_background_outside_the_profile_is_zero_with_a_note`.
5. `test_missing_edge_gives_nan_with_a_note`.
6. `test_filter_response_is_one_at_the_centre`: white noise with a known roll-off in the outer half. The response follows the roll-off within 10 %.

### Task A3.4: command tests (T2, G1)

Tier reason: a clear specification. It uses `tests/tools/fake_twix.py` from Phase A1.

Owns: `tests/tools/test_wall_crossings.py`.

1. `test_protocol_file_prints_predictions_only`: a transverse `.pro` text in `tmp_path`. The output has the crossings at ±95 mm and no measured column.
2. `test_raw_data_file_prints_measured_walls`: a fake twix file of a centred transverse column, with k-space data of a 190 mm rectangle. The measured walls are within 0.1 mm of ±95 mm.
3. `test_other_patient_position_stops`: "FFS" gives an error.
4. `test_different_table_positions_warn`.
5. `test_readout_sign_mirrors_the_profile`: a phantom centre at Left 20 gives crossings that change sign with `--readout-sign -1`.

### Task A3.5: README row (T1, G1)

Tier reason: mechanical, with exact text from the main agent.

Owns: `README.md`.

1. If the section "Scanner data analysis" does not exist, add it after "Review report", with a table that has the columns "Command" and "What it does".
2. Add one row for `vb-wall-crossings`. Use the text that the main agent gives.

### Task A3.6: entry point, TESTS.md and scanner plan (M, G2)

1. Add `vb-wall-crossings = "vb_pulseq.wall_crossings:main"` to `[project.scripts]`. Run `nix develop --command uv sync --frozen`. If `uv.lock` must change, run `uv lock` and read the diff.
2. Add section 3.16 "Wall positions and the `vb-wall-crossings` command (`test_wall_positions.py`, `test_wall_crossings.py`)" at the end of `TESTS.md`.
3. In `docs/scanner-test-plan.md`, change the first bullet of "Before the first session". Say that `vb-wall-crossings` computes the crossings and measures the walls, and that the readout sign needs scanner test 9 step 3 (D8).
4. Set the status line of the plan to "Phases A1 and A2 merged, Phase A3 in review".

### Phase A3 check (M)

1. Read each diff.
2. Run `nix develop --command scripts/check`.
3. Run `vb-wall-crossings` on one S3 simulator protocol file (`.pro`) from `simulator_results/`. Make sure that the output is plausible. Do not commit the file or the output.
4. Ship with the `ship` skill.

---

## Acceptance with scanner data (M, after scanner session 1)

This is not a phase. It changes no file, unless a problem needs a fix. A fix is
a new phase with its own branch.

1. Put the raw data files in a git-ignored place outside the worktrees.
2. Run `vb-wall-crossings` on the uniform-section runs, the readout-shift runs and the noise runs.
3. Use the readout-shift runs (scanner test 9 step 3) to find the readout sign. Ask the user to record the answer to D8.
4. Compare the predicted and measured walls. A difference that grows with the shift points to the offsets. A constant difference points to the phantom centre.
5. Record the results in the results log of the scanner test plan, in a docs PR.
