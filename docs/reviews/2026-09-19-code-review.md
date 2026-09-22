# Code review: vb-pulseq, 2026-09-19

Reviewed at `3a1c7dd` (main). Scope: the sequence generator (`spin_echo.py`,
`bandwidths.py`), the helpers that the physics tests depend on, every CI test
under `tests/`, and the CI tooling. The HTML report package
(`src/vb_pulseq/report/`, `tests/tools/test_report.py`, `tests/js/`) was left
out on request. No code was changed.

The numbers come from short probe scripts that built the sequence with
`spin_echo.build_sequence` and used `moments`, `rf_profiles` and
`seq.waveforms()`. The scripts are not in this branch. The method is given with
each number so that a test can reproduce it. All 160 physics tests passed at
this commit.

Each item has a confidence:

- **confirmed**: reproduced by running code, or read in the source at the
  lines given;
- **plausible**: read in the source, not triggered;
- **decision**: the code is consistent, and the owner has to choose.

## Summary

The physics tests are strong and the refactor that the
[2026-09-15 review](2026-09-15-code-review.md) proposed (items 2.1a–h, 2.2 and
most of 2.3) is done. The remaining problems are smaller and of three kinds:

- **The generator accepts a TE that it cannot build.** A TE that is not a
  multiple of 20 µs gives unequal TE halves, and the `TE` and `TR` definitions
  record the requested value, not the built one (A1, A2).
- **Several tests cannot fail for the property their name gives.** The
  complex-average test in `test_twix.py`, the region selection in
  `test_edge_scan.py`, the header-centre check in `test_spin_echo.py`, and a
  few loops with no length assertion (B1, B3, D1–D3, D12).
- **The safety items of the last review are still open**: no vector-norm
  gradient check, no signal gate for the 180° FID, no safety gates, no
  golden files (section G).

Two things outside the code need attention first: `simulator_results/` (45 MB)
and the raw-data inputs are not git-ignored (E2), and the `.venv` in the main
checkout is out of date (E7).

---

## A. Sequence generator

### A1. Unequal TE halves for a TE off the 20 µs raster (confirmed)

[spin_echo.py:350–354](../../src/vb_pulseq/spin_echo.py#L350). The two TE
fills are rounded to the 10 µs block raster independently. `shortest_te` is
ceiled to 2 × the raster, but a TE that the caller supplies is never checked.

| Requested TE | Excitation → refocusing | Refocusing → echo sample | Built TE |
|---|---|---|---|
| 20.000 ms | 10.000 ms | 9.9998 ms | 19.9998 ms |
| 20.005 ms | 10.000 ms | 9.9998 ms | 19.9998 ms |
| 20.010 ms | 10.000 ms | 10.0098 ms | 20.0098 ms |
| 20.012 ms | 10.010 ms | 10.0098 ms | 20.0198 ms |

At TE 20.010 ms the RF spin echo and the k = 0 sample are 10 µs apart. The
timing check passes in every case. The default TE of 20 ms is on the raster,
so the shipped variants are not affected.

**Fix to consider.** Round TE to 2 × the block raster in `_repetition_blocks`
(or reject an off-raster TE), and assert in `test_spin_echo.py` that the two
halves agree within the ADC delay raster for a TE such as 20.01 ms.

### A2. The TE and TR definitions record the requested value (confirmed)

[spin_echo.py:410–411](../../src/vb_pulseq/spin_echo.py#L410). TR 5.000004 s
builds a 5.0 s repetition, and the `TR` definition says 5.000004. The TE case
is A1. The interpreter and the reconstruction read these definitions.

**Fix to consider.** Set the definitions from the built block durations
(`_block_starts`) rather than from `params`.

### A3. `SpinEchoParams` has no validation (confirmed)

[spin_echo.py:88–100](../../src/vb_pulseq/spin_echo.py#L88),
[:219–223](../../src/vb_pulseq/spin_echo.py#L219). These build with no error:

- `num_averages=0`: an empty sequence with no blocks.
- `crusher_cycles=0`: no crushers.
- `crusher_cycles=-3`: crushers that oppose the 180° select gradient. Derived,
  not simulated: the select gradient after the pulse centre is about
  3.0 cycles/W, so the "refocusing FID 1" pathway ends near 0 cycles/W on y
  and the "not refocused" pathway near 0.1. Neither is crushed.

**Fix to consider.** A `__post_init__` that requires `num_averages >= 1`,
`crusher_cycles > 0`, `readout_matrix >= 1`, `readout_oversampling >= 1` and
positive times and lengths.

### A4. Every readout error prints as "exceeds the system limit" (plausible)

[bandwidths.py:45–49](../../src/vb_pulseq/bandwidths.py#L45) catches every
`ValueError` from `readout_events`, and
[:96](../../src/vb_pulseq/bandwidths.py#L96) prints all of them as a readout
gradient over the limit. A failure in the prephaser or the ADC would be
reported with the wrong cause. Print `row["error"]`.

### A5. The gradient cap is per logical axis, and the README says "every gradient" (confirmed; decision)

[README.md:9](../../README.md) and the `design_system` docstring
([spin_echo.py:84](../../src/vb_pulseq/spin_echo.py#L84)) say the gradients
are "capped at 20 mT/m and 50 T/m/s". `docs/scanner-test-plan.md` lines 32 and
445 say "on each logical axis", which is what the test checks.

Measured (`seq.waveforms()` sampled at 10 µs, vector norm of the three logical
axes):

| Variant | Largest single axis | Largest vector norm | Slew norm |
|---|---|---|---|
| 5mm_bw100 | 19.90 mT/m | 28.10 mT/m | 70.2 T/m/s |
| 5mm_bw260 | 19.95 mT/m | 28.18 mT/m | 70.4 T/m/s |
| 5mm_bw400 | 19.96 mT/m | 28.19 mT/m | 70.5 T/m/s |
| 3mm_bw100 | 19.93 mT/m | 28.12 mT/m | 70.3 T/m/s |
| 3mm_bw260 | 19.95 mT/m | 28.20 mT/m | 70.5 T/m/s |
| 3mm_bw400 | 19.96 mT/m | 28.21 mT/m | 70.5 T/m/s |

The norm is below the Prisma limits of 32 mT/m and 130 T/m/s, and no CI test
asserts that. `prisma_system()` is used only as a system for synthetic test
sequences. This is item 1.1 of the last review; the test plan was updated and
the README was not.

**Decision.** Add a test that the vector norm stays under `prisma_system()`,
and say "on each logical axis" in the README and the docstring; or stagger the
slice rephaser and the readout prephaser so that the per-axis cap holds in
every orientation.

### A6. The module docstring describes the bandwidth tool twice (confirmed)

[spin_echo.py:22–32](../../src/vb_pulseq/spin_echo.py#L22): lines 22–24 and
30–32 say the same thing.

## B. Physics tests

### B1. The TE test has no length assertion and does not run on the file (confirmed)

[test_spin_echo.py:127](../../tests/physics/test_spin_echo.py#L127) loops
over `zip(t_ex, t_ref, t_adc)`. If `calculate_kspace` returned no refocusing
times the loop would be empty and the test would pass. Assert
`len(t_ex) == len(t_ref) == params.num_averages`. The test also runs on the
in-memory sequence only, so the TE halves are never checked on
`seq_from_file`, which is what the scanner runs.

### B2. `test_tr` is looser than TESTS.md says (confirmed)

[test_spin_echo.py:63](../../tests/physics/test_spin_echo.py#L63) uses the
default `pytest.approx`, a relative tolerance of 1e-6, which is 15 µs over
15 s. TESTS.md says the sequence "lasts exactly" the expected time, and the
file-based sibling test uses 1 ns. Use `abs=1e-9` in both.

### B3. The header-centre assertion compares `n // 2` with `n // 2` (confirmed)

[test_spin_echo.py:302–311](../../tests/physics/test_spin_echo.py#L302).
`_header_centre_column(n)` returns `n // 2` and `se.echo_sample(n)` returns
`n // 2`, so the second assertion cannot fail. It records an assumption
(that the interpreter writes N/2 in the raw data header) and does not test
one. Either make the expected value a literal (256 for 512 samples, from S9 of
the simulator test plan) or move the statement into the TESTS.md assumptions
and drop the assertion.

### B4. The crusher test hard-codes 3 cycles (confirmed)

[test_spin_echo.py:279](../../tests/physics/test_spin_echo.py#L279) asserts
`3 / params.column_width_m`, not `params.crusher_cycles / params.column_width_m`.

### B5. The frequency-offset test is partial (confirmed)

[test_spin_echo.py:382–387](../../tests/physics/test_spin_echo.py#L382)
checks the in-memory sequence and the first ADC only. It does not run on the
written file and does not check `phase_offset` of the ADC. A `phase_offset`
that survived a write would move the echo phase, and the interpreter reads the
file.

## C. Helpers the physics tests depend on

### C1. `rephaser_area` assumes the rephaser is the next block (plausible)

[rf_profiles.py:60–74](../../src/vb_pulseq/rf_profiles.py#L60) adds the
select-axis area of the next block only. A delay block between the pulse and
its rephaser silently gives the wrong residual phase, and an arbitrary
(non-trapezoid) gradient in the next block has no `.area` and raises
`AttributeError`. The vb-spin-echo sequence has the rephaser in the next block,
so `test_slice_rephaser_leaves_little_residual_phase` is right today. Document
the assumption in the docstring, or walk the following blocks until the next
RF or ADC.

### C2. `signal_fraction` is relative to the simulated window (clarification)

[column.py:70–72](../../src/vb_pulseq/column.py#L70). The denominator is the
sum over the simulated ±2W range, and the profiles are magnitudes with the
phase ignored. The docstring says "the whole area". Say "the simulated ±2W
area" and note that the phase is ignored.

## D. Analysis-tool tests

### D1. The complex-averaging test cannot tell the two averages apart (confirmed)

[test_twix.py:179–212](../../tests/tools/test_twix.py#L179), against
[twix.py:162](../../src/vb_pulseq/twix.py#L162).
`test_profile_averages_before_the_magnitude` compares the standard deviation
of the background. Averaging ten magnitudes also lowers that by √10. With the
test's seed the target is 4.59, complex averaging gives 4.798 and magnitude
averaging gives 4.799, both within the 20 % tolerance. The background mean
separates them (8.8 against 28.3). Assert on the mean.

### D2. The `--region` selection is untested (confirmed)

[test_edge_scan.py:71–125](../../tests/tools/test_edge_scan.py#L71), against
[edge_scan.py:91–101](../../src/vb_pulseq/edge_scan.py#L91). Every fake
profile is flat, so a region mask in the wrong units, with the wrong sign, or
a sum over the whole profile gives the same fit. Only the empty-region
`ValueError` is checked. No test passes `readout_sign` to `read_edge_scan`,
and no test asserts `scan.signal`. Give the fake profile a step or a ramp.

### D3. `wall_console_position` is tested at the origin only (confirmed)

[test_edge_scan.py:210–227](../../tests/tools/test_edge_scan.py#L210),
against [edge_scan.py:121–125](../../src/vb_pulseq/edge_scan.py#L121). The
test uses `u_mm[0] = 0` and `first_position_mm = 0`, so the `- scan.u_mm[0]`
and `first_scanner_mm` terms are never exercised. The `main` test reads only
the wall number by regex, so the printed Head/Left/Anterior is unverified for
a real scan, where the first step is at Left −4.

### D4. A protocol with no `sNormal` gives NaN, not an error (confirmed)

[twix.py:52–54](../../src/vb_pulseq/twix.py#L52),
[:92–94](../../src/vb_pulseq/twix.py#L92),
[wall_crossings.py:33](../../src/vb_pulseq/wall_crossings.py#L33). A wrong
file passed to `vb-wall-crossings` gives a normal of (0, 0, 0) and a NaN
matrix. `line_crossings` returns two crossings with `s_mm = nan`, and the only
signal is a RuntimeWarning. A missing `dReadoutFOV` raises `ZeroDivisionError`
in `_pixel`, which `main` does not catch: it catches `ValueError` only.
[test_twix.py:59–73](../../tests/tools/test_twix.py#L59) fixes the silent
zero default as expected behaviour. Raise a `ValueError` for a missing normal
or FOV.

### D5. All-zero noise scans give a NaN filter response (confirmed)

[wall_positions.py:70](../../src/vb_pulseq/wall_positions.py#L70). The
profile is then NaN and every wall is reported as "not found", with only a
RuntimeWarning. No test covers it.

### D6. `_pixel` hard-codes 512 samples (confirmed)

[wall_crossings.py:24](../../src/vb_pulseq/wall_crossings.py#L24), while
`twix.profile` ([twix.py:163–167](../../src/vb_pulseq/twix.py#L163)) uses the
real sample count. With an ADC of another length the pixel column disagrees
with the mm columns, and a `--noise` response of another length fails with a
numpy broadcast message. Every test uses 512.

### D7. `filter_response` has an unused argument (confirmed)

[wall_positions.py:35](../../src/vb_pulseq/wall_positions.py#L35) takes
`oversampling` and never uses it.
[test_wall_positions.py:205](../../tests/tools/test_wall_positions.py#L205)
passes it.

### D8. The table-position warning test checks only that "warning" is printed (confirmed)

[test_wall_crossings.py:163–174](../../tests/tools/test_wall_crossings.py#L163).
It would pass if the warning were unconditional. Add a run with equal table
positions that asserts the warning is absent.

### D9. `abs()` hides the sign of the in-plane sensitivity (confirmed)

[test_acr_phantom.py:130](../../tests/tools/test_acr_phantom.py#L130). At
+20° the value is +1.0006, so the expected sign is known, and swapping the
plus and minus matrices at
[acr_phantom.py:239–241](../../src/vb_pulseq/acr_phantom.py#L239) would still
pass. `per_mm_s` and `incidence_deg` are asserted nowhere.

### D10. The edge-fit scale test has an 0.008 mm margin (confirmed)

[test_edge_fit.py:92–93](../../tests/tools/test_edge_fit.py#L92). The
tolerance is 0.25 mm and the effect under test is 0.258 mm: the expected FWHM
is 5.378 mm and a fit that ignores `scale` gives 5.120 mm. `EdgeFit.fwhm_mm`,
`EdgeFit.edge_width_mm`, `EdgeModel.edge_width_mm` and
`EdgeModel.nominal_mm` are asserted nowhere.

### D11. Circular fixtures (confirmed; decision)

The step positions in
[test_edge_scan.py:96–113](../../tests/tools/test_edge_scan.py#L96) and
[test_edge_fit.py:38–48](../../tests/tools/test_edge_fit.py#L38) come from
`orientation.logical_shift`, and the amplitudes from `edge_signal` with the
model that is then fitted. A sign or convention error in either function
appears on both sides and cancels. `test_edge_model.py:56–93` and the IDEA
`SHIFTS` cover this in part. The k-space fixtures in
[test_twix.py:159–160](../../tests/tools/test_twix.py#L159),
[test_wall_crossings.py:105](../../tests/tools/test_wall_crossings.py#L105)
and [test_wall_positions.py:177](../../tests/tools/test_wall_positions.py#L177)
are the algebraic inverse of `twix.profile`, so the physical readout direction
is untested. That is open decision D8 in
[docs/plans/wall-crossings.md](../plans/wall-crossings.md). Only scanner data
can settle it.

### D12. Loops that can pass vacuously (confirmed; low)

- [test_grad_spectrum.py:59](../../tests/tools/test_grad_spectrum.py#L59)
  runs `all(...)` over `band_peaks`, which
  [grad_spectrum.py:119–120](../../src/vb_pulseq/grad_spectrum.py#L119) can
  leave empty.
- [test_wall_positions.py:131–133](../../tests/tools/test_wall_positions.py#L131)
  and [:144–146](../../tests/tools/test_wall_positions.py#L144) loop over
  `edges` with no length assertion.

### D13. Branches with no test (confirmed by grep)

- `edge_scan.py:74–75`: the thickness mismatch.
- `edge_scan.py:164–165, 179–186, 211–231`: `--every`, `--magnitude`, the
  thickness warning.
- `wall_crossings.py:105–112, 192–194`: `--noise`, the end-face note;
  `--phantom-tilt` is never passed.
- `twix.py:135–142`: the patient-position fallback to the Meas/Dicom header.
- `twix.py:150–151`: the channel-count mismatch check.

## E. CI tooling

### E1. Holes in `block-main-writes.sh` (confirmed by feeding payloads)

[.claude/hooks/block-main-writes.sh:103–116](../../.claude/hooks/block-main-writes.sh#L103).

Commands that pass on `main`:

- `git fetch && cd <main> && git commit`: only a leading `cd` is read.
- `git -C .worktrees/x status && git commit -m x`: the first `git -C` on the
  line sets the directory for the whole line.
- `git push origin feat && git push origin main`: only the first `git push`
  is checked.
- `/usr/bin/git commit`, `git push origin @`, `git merge`. `git cherry-pick`,
  `git revert` and `git pull` match no pattern either (read, not run).
- `cd "$MAIN" && git commit`: the hook allows anything when it cannot resolve
  the directory.

Commands that are wrongly blocked in a worktree:

- `X=1; cd .worktrees/x && git commit` from `main`.
- A commit message that contains "git push to main".

CI only shellchecks the hook and never runs it, so none of this is tested.
The hook matcher is `Bash` only, so Claude Code's own worktree tool is not
covered by the CLAUDE.md rule against other worktree tools (decision).

### E2. `.gitignore` gaps (confirmed)

- `simulator_results/` (45 MB of IDEA output: `.dsv`, `.pro`, `.mdh`, `.zip`)
  and `.DS_Store` are untracked and not ignored. `git add -A` would stage all
  of it.
- No rule covers `*.dat` or `*.pro`, the inputs of `vb-wall-crossings` and
  `vb-edge-fit`.
- `data/*.asc` matches only the top level of `data/`. A confidential `.asc`
  file in `data/sub/` or at the repository root is not ignored (checked with
  `git check-ignore`).

### E3. `numpy` is not declared (confirmed)

[pyproject.toml:7–12](../../pyproject.toml). `numpy` is imported in most
modules under `src/` and arrives only through pypulseq, scipy and sigpy.
[rf_profiles.py:57](../../src/vb_pulseq/rf_profiles.py#L57) uses
`np.trapezoid`, which needs numpy ≥ 2.0. The dependencies have no upper
bounds (item 1.7 of the last review).

### E4. `check_tests_md.py` blind spots (plausible; none occurs today)

[scripts/check_tests_md.py:80–86](../../scripts/check_tests_md.py#L80).

- The class name is dropped from each node ID, so two classes with the same
  method name would count as one test.
- `test.skip(`, `test.only(`, `it(` and an indented `test(` are not seen.
- A `#### \`test_x\`` line inside a fenced code block counts as an entry.

### E5. `scripts/refactor-outputs` deletes a caller-supplied path (confirmed)

[scripts/refactor-outputs:24](../../scripts/refactor-outputs#L24) runs
`rm -rf "$2"` with no sanity check. `$2` could be `.` or the worktree. Refuse
a path that exists and is not empty unless it holds a marker file from an
earlier run, or require that it does not exist.

### E6. `docs/plans/ci-speed.md` says "not started" (confirmed)

[docs/plans/ci-speed.md:3](../plans/ci-speed.md). Phases 1–3 are merged: the
SLR design cache (#51, `tests/conftest.py`), the `ci` devShell (#52,
`flake.nix`), and the single test collection (#54, `scripts/check`). Phase 4
and task 2.6 (the caches) are not in the workflow.

### E7. The main checkout's `.venv` is out of date (confirmed; local only)

It lacks `twixtools`, so `test_twix.py`, `test_acr_phantom.py`,
`test_wall_positions.py`, `test_wall_crossings.py` and `test_edge_scan.py`
fail at collection there. `nix develop --command uv sync --frozen` fixes it.

## F. Docs

### F1. The edge widths in the scanner test plan hold for 5 mm only (confirmed)

[docs/scanner-test-plan.md:79](../scanner-test-plan.md), in the table "The
same in all versions", gives 10–90 % edges of 0.9 mm (90°) and 1.0 mm (180°).
`column_cross_section` gives 0.90 / 0.95 mm for 5 mm and 0.54 / 0.57 mm for
3 mm.

## G. Still open from the 2026-09-15 review

| Item | Status |
|---|---|
| 1.1 Gradient limits after rotation | Partly: the test plan says "each logical axis"; the README does not, and there is no vector-norm test (A5). |
| 1.2 Signal from outside the column | Open. Measured kx of the 180° FID at ADC sample 0: 3.5 Δk (5mm_bw100), 18 Δk (5mm_bw260), 40 Δk (3mm_bw400); ky 6.05 cycles/W; kz 0. |
| 1.3 Safety gates | Open. No `limits.py`; the 22.8 µT peak B1 is covered only by the scanner test plan. |
| 1.4 PNS over orientations | Open. |
| 1.5 Calibration from the Bloch simulation | Open. No test asserts \|Mxy\| = 1 or \|β\|² = 1 on resonance. |
| 1.6 Magnetization over several TRs | Open. No spoiler at the end of the TR, no multi-TR test; `shortest_tr` is still public. |
| 1.7 Regression against upgrades | Open. No golden files, no upper bounds (E3). |
| 1.8 Off-resonance | Open. Only the readout fat shift, in the bandwidth table. |
| 1.9 Readout robustness | Open. [test_spin_echo.py:170–171](../../tests/physics/test_spin_echo.py#L170) still uses a 1e-9 s margin. |
| 1.10 Concomitant fields | Open. |
| 2.1a–h, 2.2 | Done. |
| 2.3 | Mostly done. The result-or-reason dataclasses are unchanged; `scripts/idea_sim_s6.py` redefines gamma. |
| 2.4 | Partly: the physics/tools split is done and block indices are found by content. The column FWHM is still asserted in `test_spin_echo.py` as well as in `test_column.py`. |

## Suggested order of work

Each item is one branch and one PR.

1. E2, then E7 locally: nothing else should wait on a 45 MB accident.
2. A1 and A2 together: build TE and TR on the raster and record what was built.
3. A3: parameter validation.
4. B1, B3, B4, B5: the physics-test fixes are small and independent.
5. D1, D2, D3: the tests that cannot fail.
6. D4, D5, D6: the NaN and hard-coded-length cases in the scanner tools.
7. A5 and the rest of section G, as decided.
