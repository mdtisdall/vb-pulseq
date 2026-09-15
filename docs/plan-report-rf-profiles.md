# Plan: RF pulse profiles and column cross-section in `seq-report`

Status: Phase 1 is done (#11). Phase 2 is done (#12). Phase 3 is done (PR 3, not
merged). Task 4.1 is in progress on
`feature/report-column`. D3 uses the user's choice after its gate failed (see
the table). The other decisions use the recommendations.

This is a planning document. It stays in `docs/` while Phases 2 to 4 are not
done. Each PR updates the status line above. Each PR also moves the lasting
content of its phase into the permanent documentation (`README.md`,
docstrings). The PR for Phase 4 deletes this file and its `TODO.md` item.

## Scope

In scope:

- Point 1: the RF pulse profile for each pulse, with numbers for each profile
  and each pulse.
- The residual phase after the rephaser.
- Point 2: the column cross-section map and its numbers.

Not in scope:

- B1 scale.
- Fat and off-resonance.
- Simulation of the full sequence.
- Replacing the local simulation with sigpy. That was decided against.

## Terms

- **PR:** pull request.
- **Select gradient:** the gradient that is on during an RF pulse.
- **Unique pulse:** one combination of RF event ID and gradient event IDs.
  These are columns 1 to 4 (rf, gx, gy, gz) of `seq.block_events`. A sequence
  with 2 repetitions uses the same IDs again.
- **Nominal thickness (W):** the value of the `SliceThickness` definition of
  the sequence (D3). The same W applies to each pulse.
- **Tiers:** from the `parallel-agents` skill.
  - T1 is `haiku`, for mechanical work.
  - T2 is `sonnet`, for features that have a clear specification.
  - T3 is `opus`, for subtle correctness.
- **Group:** sub-agents in one group run at the same time. Groups run in order.

## Decisions

Each row gives the recommendation.

| ID | Decision | Recommendation |
|---|---|---|
| D1 | Module names | `rf_sim.py` holds the Cayley-Klein simulation. `profile_metrics.py` holds the numbers from a 1D profile. `rf_profiles.py` finds the pulses in a sequence and simulates them. `column.py` holds the column cross-section. |
| D2 | Signature of the simulation | `cayley_klein(signal, dt, gradient, x)`. The inputs are arrays in SI units: signal in Hz, dt in s, gradient in Hz/m, x in m. Tests can then use synthetic pulses without pypulseq events. The output must stay equal to the current function. |
| D3 | Nominal thickness and range | W is the `SliceThickness` definition. If the sequence has no `SliceThickness` definition, each pulse gets its profiles, FWHM and edge width, but no numbers that use W (passband ripple, stopband level, residual phase). The reason is "no SliceThickness definition". Simulate from −2W to +2W at 401 points. Without W, simulate over ±2 × the thickness from the RF spectrum (the spectrum FWHM divided by the select gradient amplitude). |
| D4 | Pulses that get a profile | A pulse gets a profile only if two conditions are true: the gradient is on one axis only, and the RF is fully inside the flat top of the trapezoid. Each other pulse gets a table row with flip angle, peak B1, RF energy and the reason for no profile. |
| D5 | Profiles for each `rf.use` | `excitation`: \|Mxy\|, Mz and the phase of Mxy after the rephaser. `refocusing`: \|β\|². Other values: \|Mxy\| and Mz. |
| D6 | Metric definitions | FWHM: the width where the profile is at or above 50% of its maximum. Edge width: the distance from 10% to 90% of the maximum, as the mean of the two edges. Passband ripple: (max − min) / max for \|x\| ≤ 0.4W. Stopband level: the maximum for \|x\| ≥ W, divided by the profile maximum. Residual phase: the peak-to-peak phase of Mxy for \|x\| ≤ 0.4W, in rad. Rephaser area: the gradient area on the select axis from the RF end to the end of the next block. |
| D7 | Repeated pulses | Show one profile for each unique pulse. List the block numbers in the table. |
| D8 | Column map drawing | The map is the product of two 1D profiles. The browser calculates the product, so the JSON data holds only two vectors. A canvas shows the pixels. SVG shows the axes and the nominal rectangle. |
| D9 | Column signal fraction | The signal inside the nominal rectangle, divided by the signal in the simulated area (±2W on each axis). The report shows the simulated area next to the number. |

**D3 gate result (Phase 2):** the first recommendation calculated W from the
FWHM of the RF spectrum. For vb-spin-echo, the error was −0.5% for the 90°
pulses and +39.1% for the 180° pulses (6.95 mm for a 5 mm pulse). The user
chose the `SliceThickness` definition instead. One definition cannot give a
different W to each pulse.

**Residual phase finding (Phase 2):** with the vb-spin-echo rephaser (exactly
−0.5 of the flat-top area), the residual phase of the 90° pulse is 0.696 rad
peak-to-peak for |x| ≤ 0.4W, for 5 mm and 3 mm. The cause is the
minimum-phase α of the sigpy SLR `ex` design: Mxy = 2·conj(α)·β carries its
phase. With `cancel_alpha_phs=True`, the residual is 0.140 rad. No rephaser
area gives less than 0.1165 rad for the current pulse. The planned 0.1 rad
limit was wrong. A change to the sequence is a separate task.

**Update (#13):** the 90° pulse now uses `cancel_alpha_phs=True`. The residual
phase is 0.1404 rad for 5 mm and 3 mm. The FWHMs did not change. The
`rf_profiles` test limit is still 1 rad and can be lowered in a later PR.

## Order of phases

1. **Phase 1**, then **Phase 2**. Each phase is one PR. Each phase starts when
   the PR before it merges.
2. When PR 2 merges, start **Phase 3** and **Phase 4 task 4.1** at the same
   time, in two worktrees.
3. When PR 3 merges, rebase the Phase 4 branch on `main`. Then do Phase 4
   tasks 4.2 to 4.5.

Phases 3 and 4 cannot run fully in parallel. Both change the template and
script in `report.py`, `tests/test_report.py` and `README.md`.

## Procedure for each phase (main agent)

1. Use the `start-task` skill to make the branch and the worktree in
   `.worktrees/<short-name>`.
2. Run `nix develop --command uv sync --frozen` one time.
3. Start the sub-agents of one group in one message. Use the prompt template
   from the `parallel-agents` skill. It prohibits git writes and dependency
   changes by sub-agents.
4. Read each diff. Run `nix develop --command scripts/check`.
5. Use the `ship` skill. Show the commit message and wait for approval. Push,
   open the PR, and check CI through the Actions API.
6. Merge only when the user says to.

---

## Phase 1: Move the simulation into the package

**Branch:** `feature/rf-sim-module`. The behavior does not change.

**Files:**

- New: `src/vb_pulseq/rf_sim.py`, `src/vb_pulseq/profile_metrics.py`,
  `tests/test_rf_sim.py`.
- Changed: `tests/test_spin_echo.py`, `TODO.md`.

### Task 1.1: Move the code (T1, group A)

Owns: `rf_sim.py`, `profile_metrics.py`, `tests/test_spin_echo.py`, `TODO.md`.

1. Make `rf_sim.py` with `cayley_klein(signal, dt, gradient, x)` (D2). Copy
   the loop body without changes.
2. Make `profile_metrics.py` with `fwhm(x, profile)`.
3. Remove `_cayley_klein` and `_fwhm` from `tests/test_spin_echo.py`. Import
   the new functions. Change the two calls to send arrays.
4. In `TODO.md`, replace the reference to the test file with
   `vb_pulseq.rf_sim.cayley_klein` and `vb_pulseq.profile_metrics.fwhm`.

### Task 1.2: Write tests that do not depend on the design code (T2, group B)

Owns: `tests/test_rf_sim.py`.

1. **Hard pulse, zero gradient:** check that Mz at x = 0 equals
   cos(2π·Σsignal·dt) for 30°, 90° and 180°.
2. **Hard pulse, x ≠ 0:** compare α and β with the closed-form rotation about
   the effective field.
3. **Small flip angle (5°):** use a sinc pulse. Compare the |Mxy| profile with
   the magnitude of the RF spectrum, where frequency f maps to
   x = f / gradient. The tolerance is 2% of the maximum.

### Task 1.3: Check that the output stays the same (main agent, group C)

1. Make a baseline worktree from `origin/main` in `.worktrees/base`.
2. Save α, β and the FWHM for both pulses and both widths, from the baseline
   and from the branch.
3. Compare the arrays. They must be equal. Explain each difference.

**Complete when:** the checks pass, the arrays are equal, and `TODO.md` has no
reference to functions in the test files.

Group A contains only one agent. Task 1.2 waits for 1.1 because its tests
import the new module. There is no parallel work in this phase.

---

## Phase 2: Profile analysis for any sequence

**Branch:** `feature/rf-profiles`. The report does not change.

### Group A (two sub-agents in parallel)

**Task 2.1: Magnetization and rephasing (T3)**

Owns: `rf_sim.py`, `tests/test_rf_sim.py`. The sign convention is the subtle
part.

1. Add `magnetization(a, b)`. It returns Mxy and Mz for Mz0 = 1.
2. Add `crushed_echo(b)`. It returns |β|².
3. Add `precess(mxy, area, x)`. It applies the phase from a gradient area, in
   pypulseq units (1/m).
4. **Sign test:** simulate a pulse, then zero RF under the same gradient.
   The result must equal `precess` with the same area, and must not equal it
   with the opposite area. The test with the vb-spin-echo rephaser moves to
   task 2.3 (see the residual phase finding).
5. **Test:** |Mxy|² + Mz² = 1 for random pulses.

**Task 2.2: Profile metrics (T2)**

Owns: `profile_metrics.py`, `tests/test_profile_metrics.py`.

1. Add `edge_width`, `passband_ripple`, `stopband_level` and
   `phase_peak_to_peak` (D6). Each function takes `x`, the profile, and W.
2. Test each function on synthetic profiles with known values: a rectangle, a
   trapezoid with known edges, and a profile with known ripple.

### Group B (after the main agent reads the group A diffs)

**Task 2.3: Pulses in a sequence (T3)**

Owns: `rf_profiles.py`, `tests/test_rf_profiles.py`. The event timing is the
subtle part.

1. Add `unique_pulses(seq)`. Group the RF blocks by columns 1 to 4 of
   `seq.block_events`. Keep the block numbers.
2. Find the select axis (D4). The RF is inside the flat top if both
   conditions are true:
   - the gradient delay plus rise time is at or before the RF delay;
   - the RF end is at or before the end of the flat top.
3. Calculate the flip angle (2π·|Σsignal·dt|, in degrees), peak B1 (µT) and RF
   energy (∫B1² dt, in µT²·ms).
4. Get W from the `SliceThickness` definition (D3). If the definition is
   missing, calculate the simulation range from the RF spectrum.
5. Calculate the rephaser area for excitation pulses (D6).
6. Simulate the profiles (D5). Calculate the metrics (D6).
7. Return one `PulseProfile` dataclass for each unique pulse. The dataclass
   has these fields:
   - `blocks`, `use`, `axis`, `reason`
   - `flip_deg`, `peak_b1_ut`, `energy_ut2_ms`, `nominal_m`
   - `x_m`, `profiles` (a dict of name → array), `metrics` (a dict of
     name → float)
8. Tests:
   - vb-spin-echo at 5 mm and at 3 mm gives 2 unique pulses. With
     `num_repetitions=2`, each pulse lists 2 blocks.
   - W equals the `SliceThickness` definition.
   - A sequence without a `SliceThickness` definition gets profiles, FWHM and
     edge width, and the reason "no SliceThickness definition" for the other
     numbers.
   - Each FWHM is within 10% of the slice thickness.
   - The residual phase of the excitation pulse is below 1 rad (measured
     0.696 rad). With the opposite rephaser sign, it is above 10 rad
     (measured 30.9 rad).
   - A block pulse with no gradient gets the reason "no select gradient".
   - A pulse with gradients on two axes gets a reason.

**As built (differences from the steps above):**

- `PulseProfile` also has `notes` (for example "no SliceThickness
  definition") and `rephaser_area` (1/m, excitation pulses only).
- The pulse numbers and the simulation use the RF samples as they are when
  the samples are uniform and fill `shape_dur`. Other shapes are
  interpolated at the centers of RF raster intervals. For example, a
  pypulseq block pulse has samples only at its start and end.
- A gradient with zero amplitude is not a select gradient.
- `axis` is set when exactly one axis has a gradient. This is also true for
  the reasons "select gradient is not a trapezoid" and "RF is not inside
  the flat top of the select gradient".
- The profiles are relative to the slice center. RF frequency and phase
  offsets are not simulated.

**Complete when:** the checks pass.

---

## Phase 3: Card for RF pulse profiles

**Branch:** `feature/report-pulse-profiles`.

### Task 3.0: Define the data contract (main agent, before group A)

Write this contract into both sub-agent prompts:

- **JSON key:** `pulses` in the `seq-data` data. It has one item for each
  unique pulse, in the order of `rf_profiles.pulse_profiles`. Each item has:
  - `blocks` (list of int), `use` (str), `axis` ("x", "y", "z" or null),
    `reason` (str or null), `notes` (list of str);
  - `flip_deg`, `peak_b1_ut`, `energy_ut2_ms` (numbers) and `nominal_mm`
    (number or null);
  - `lanes`: a list in the same format as the lanes of the sequence diagram
    (`id`, `title`, `unit`, `color`, `kind` "line", `segments`, `domain`,
    `ticks`, `tick_labels`, `empty`, `fill`). The list is empty when there is
    a reason. Lane IDs and titles: `mxy_abs` "|Mxy|", `mz` "Mz", `phase`
    "Phase after rephaser" (unit "rad"), `beta_sq` "|β|²". `segments` holds one
    segment of [x_mm, value] points, rounded to 4 decimals. The `phase` lane
    is different: it holds only the points where |Mxy| is at least 10% of its
    maximum, split into continuous segments. Outside the slice, the phase is
    noise. `color` is the
    token of the select axis: "gx", "gy" or "gz";
  - `metrics`: `fwhm_mm` and `edge_width_mm`, and `passband_ripple`,
    `stopband_level` and `residual_phase_rad` when they exist. The dict is
    empty when there is a reason.
- **HTML:** a card `<section class="card" id="pulse-profiles">` with the
  heading "RF pulse profiles", after the "Sequence diagram" card.
  - Table headers: Blocks, Use, Axis, Flip (°), Peak B1 (µT), RF energy
    (µT²·ms), W (mm), FWHM (mm), Edge 10–90% (mm), Passband ripple, Stopband
    level, Residual phase (rad), Notes.
  - A number that does not exist shows "—". The Notes cell holds the reason
    and the notes, with the exact text from `rf_profiles`.
  - The Blocks cell shows up to 4 block IDs, then "… (N blocks)".
  - Each pulse that has lanes gets one chart, in an element with
    `id="pulse-chart-<index>"`. The index is the position in `pulses`.

### Group A (two sub-agents in parallel)

**Task 3.1: Report code (T2)**

Owns: `src/vb_pulseq/report.py`. The sub-agent loads the `dataviz` skill
first.

1. Add `pulse_profile_data(seq)`. Get the data from `rf_profiles`. Round
   values to 4 digits. Give x in mm.
2. Add the table. It has one row for each unique pulse:
   - blocks, use, axis
   - flip angle, peak B1, RF energy, W
   - FWHM, edge width, ripple, stopband level, residual phase
   - or the reason for no profile
3. Change the JS lane chart so that it takes the x-axis label and domain as
   arguments. The sequence diagram must not change.
4. Draw one small chart for each pulse, with lanes as D5 specifies. Shade the
   nominal thickness band. Draw the traces in the color of the select axis
   (`--gx`, `--gy`, `--gz`). Add the hover crosshair.
5. For a pulse with a reason, show the reason text and no chart.

**Task 3.2: Report tests (T2)**

Owns: `tests/test_report.py`. Write the tests from the contract.

1. vb-spin-echo data: 2 pulses, uses `excitation` and `refocusing`, axes z
   and y, each FWHM within 10%.
2. The page contains the card and the table, and has no placeholders.
3. A block pulse with no gradient: its row shows the reason, and the data has
   no lanes for it.

### Group B (main agent)

- **3.3:** Read the diffs. Run the checks.
- **3.4:** Use the `browser-check-localhost` skill. Check the pages for
  `5mm-bw260` and `3mm-bw260` in light and dark themes. Check the hover.
  Compare the sequence diagram with the page from `main`.
- **3.5:** Add the new card to the "Review report" section of `README.md`.

**As built:**

- The phase lane is drawn only where |Mxy| is at least 10% of its maximum.
  Outside the slice, the phase is noise.
- The sequence diagram and the pulse charts use one JS function,
  `laneChart`. The sequence diagram SVG is the same as on `main` in both
  views (SHA-256 comparison). Its clip path ID is now `diagram-clip`.
- The HTML holds the chart elements: `pulse-chart-<index>`,
  `pulse-diagram-<index>` and `pulse-tip-<index>`.
- The browser check used the DOM only, because the Browser pane was
  hidden. It did not include a visual check of the light and dark themes.

**Complete when:** the checks pass and the browser checks are done.

---

## Phase 4: Card for the column cross-section

**Branch:** `feature/report-column`.

### Task 4.1: Column analysis (T2)

Start this task when PR 2 merges, at the same time as Phase 3.

Owns: `src/vb_pulseq/column.py`, `tests/test_column.py`,
`tests/test_spin_echo.py`.

1. Add `column_cross_section(seq)`. Select the first excitation pulse and the
   first refocusing pulse that have different select axes. If no pair exists,
   return a reason. If the sequence has no `SliceThickness` definition,
   return a reason.
2. Return, for each axis:
   - the name, `x_mm` and the profile (|Mxy| or |β|²);
   - W, the FWHM and the edge width.
3. Calculate the signal fraction inside the nominal rectangle (D9). Use the
   product of the two 1D fractions.
4. Calculate the signal at the column center.
5. Tests:
   - At 5 mm and at 3 mm, each FWHM is within 10%.
   - The fraction equals a direct 2D sum over the outer product.
   - A sequence with one pulse gets a reason.
6. Change `test_column_cross_section_is_roughly_square` so that it uses
   `column.py`.

### Task 4.1b: Rebase (main agent)

When PR 3 merges, rebase the branch on `main`. Run the checks.

### Group B (two sub-agents in parallel, after the rebase)

**Task 4.2: Report code (T2)**

Owns: `src/vb_pulseq/report.py`. The sub-agent loads the `dataviz` skill
first.

1. Add the `column` key to the data, as the contract specifies. The main
   agent writes that contract, as in task 3.0.
2. Add a sequential color scale as tokens for light and dark themes. Validate
   the colors with the dataviz validator. Copy `validate_palette.js` with that
   exact name into a scratch folder that also has `package.json` with
   `{"type":"module"}`. If the validator gives no output, it did not run. It
   did not pass.
3. Draw the map on a canvas. Each pixel value is the product of the two
   profiles. Add SVG axes in mm, the outline of the nominal rectangle, and a
   color legend.
4. On hover, show the position on both axes and the signal.
5. Add the table: FWHM and edge width for each axis, the fraction inside the
   rectangle, the simulated area, and the signal at the center.
6. If there is no column, show the reason.

**Task 4.3: Report tests (T2)**

Owns: `tests/test_report.py`. Write the tests from the contract.

1. vb-spin-echo data has both profiles and a fraction between 0 and 1.
2. The page contains the card.
3. A sequence with one pulse shows the reason.

### Group C (main agent)

- **4.4:** Read the diffs. Run the checks. Do the browser checks in both
  themes.
- **4.5:** Add the new card to `README.md`.

---

## Summary

| Phase | PR | Sub-agents (tier) | Parallel work |
|---|---|---|---|
| 1 | Move the simulation | 1.1 (T1), then 1.2 (T2) | None. The phase is small. |
| 2 | Profile analysis | 2.1 (T3) and 2.2 (T2), then 2.3 (T3) | 2.1 and 2.2 |
| 3 | Profile card | 3.1 (T2) and 3.2 (T2) | 3.1 and 3.2. The whole phase runs at the same time as task 4.1. |
| 4 | Column card | 4.1 (T2), then 4.2 (T2) and 4.3 (T2) | 4.1 runs with Phase 3. 4.2 and 4.3 run together. |

The main agent does these tasks and gives them to no sub-agent:

- the contracts;
- the baseline comparison;
- the diff reviews;
- the browser checks;
- the README text;
- the rebase.
