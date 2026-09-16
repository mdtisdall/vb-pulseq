# Code review: vb-pulseq, 2026-09-15

Reviewed at `7f29eb7` (main). Scope: all of `src/vb_pulseq/`, `tests/`,
`scripts/check`, CI and the docs. No code was changed. The report has two
parts, as requested:

1. [MRI-physics checks to add to CI](#1-mri-physics-checks-to-add-to-ci)
2. [Simplification and readability](#2-simplification-and-readability),
   mostly of `spin_echo.py`

The numbers in part 1 come from short probe scripts. Each one built the
sequence with `spin_echo.build_sequence` and used the existing
`rf_sim`, `moments` and `seq.waveforms()` code. The scripts are not in this
branch. The method is given with each number, so that a test can reproduce it.

## Summary

The test suite is already strong for a project of this size. It checks timing,
the per-axis gradient limits, TE and TR (also after a write and read of the
`.seq` file), the echo on sample N/2, the k-space step and extent, the select
axes, the column FWHM, the residual slice phase, the crusher moments for each
pathway, the labels and the frequency offsets. The analysis modules (`moments`,
`rf_sim`, `rf_profiles`) are small and well tested against analytic cases.

The main gaps:

- **Gradient limits are checked for each logical axis only.** After the UI
  rotation, simultaneous lobes add on one physical axis. The worst case is
  28.2 mT/m and 70.4 T/m/s, against the 20 mT/m and 50 T/m/s design cap.
- **Suppression outside the column is checked as moments, not as signal.**
  Crushing is only on y. The FID of the 180° has kz = 0 and passes near kx = 0
  at the start of the ADC. A simple estimate gives about 1.3 % (5 mm) and 3 %
  (3 mm) of the column signal for each 100 mm of object along z.
- **The safety numbers in `seq-report` are not gates.** PNS, the acoustic
  bands, peak B1 and B1+rms are computed and tested for plumbing, but no test
  fails when a value gets too large.

For readability, the main issue in `spin_echo.py` is that the TR is described
twice. `_echo_halves` has a hand-written sum of durations that must match the
block list in `_repetition_blocks`. Events also move between functions as
positional tuples. A TR written out as a literal list of named blocks, with
delays computed from the block start times, removes both problems. About 40 %
of `report.py` is HTML, CSS and JS in Python strings, and its "lane" dict is
built in five places.

---

## 1. MRI-physics checks to add to CI

### What is checked already

| Area | Tests |
|---|---|
| Timing | `check_timing` for each version, at TR 5 s and at the shortest TR, also after a `.seq` round trip |
| Gradient limits | amplitude and slew of each trapezoid, for each logical axis (`test_gradients_are_within_design_limits`) |
| Echo timing | 90°→180° = TE/2, 180°→sample N/2 = TE/2 (±0.5 µs) |
| k-space | Δk = 1/(2 × FOV), extent = matrix/FOV, k = 0 on sample N/2, ky = kz = 0 |
| RF | orthogonal select axes, same thickness, simulated FWHM within 10 %, residual phase < 0.2 rad, flip angle from the RF area |
| Pathways | echo refocused on y and z; "not refocused" and "180° FID" moments on y |
| Scanner interface | AVG labels, other counters 0, NOPOS/NOROT/NOSCL = 0, no REV, no frequency offsets, FOV and other definitions |
| Report modules | RF exposure, gradient spectrum and PNS are computed correctly on test inputs |

### Proposed checks, in priority order

#### 1.1 Gradient limits after rotation (high)

**Why.** The interpreter rotates the logical gradients with the UI orientation.
In block 2 the slice rephaser (`gz_reph`) and the readout prephaser (`gx_pre`)
play at the same time, both at about 20 mT/m, with ramps at the same time
([spin_echo.py:271](../../src/vb_pulseq/spin_echo.py#L271)). In a
double-oblique orientation, the whole vector can be on one physical axis.

**Measured.** The largest vector norm of the logical waveforms
(`seq.waveforms()` sampled at 10 µs), for every version:

| | Largest single axis | Largest vector norm |
|---|---|---|
| Amplitude | 19.96 mT/m | **28.2 mT/m** |
| Slew rate | 49.9 T/m/s | **70.4 T/m/s** |

This is below the Prisma hardware (32 mT/m, 130 T/m/s), so the scanner runs it.
But the 20/50 cap is documented as "every gradient" in the README and in
`docs/scanner-test-plan.md` (test 14). The PNS and acoustic results in test 14
are for the 20/50 design. At a double oblique, the actual load is higher.

**Check.** Add a test that samples all three axes on one time grid and asserts
`max |G| <= max_grad` and `max |dG/dt| <= max_slew` for the vector norm. First
decide what the cap means:

- If the cap is for each physical axis: the test fails today. Fix it by
  staggering `gz_reph` and `gx_pre` (for example put `gx_pre` after the
  first crusher, or give it a delay), or by lowering each lobe to 20/√2.
- If the cap is for each logical axis only: keep the current test, and change
  the README and the test plan to say "each logical axis". Add the vector norm
  to the report as information.

#### 1.2 Signal from outside the column (high)

**Why.** The current pathway test checks moments in cycles across W. It does
not check how much *signal* each unwanted pathway gives. That depends on the
volume that makes the signal, not only on the moment:

- **FID of the 180°.** This comes from the whole y slab: W thick along y, but
  as long as the object along x and z. Its moment at sample N/2 is about
  6 cycles/W on y and **0 on z**. On x, it goes from 3.5 Δk (3mm_bw100) or
  18 Δk (5mm_bw260) at ADC sample 0 upwards
  (`moments.adc_moments`, "refocusing FID 1"). So only the y dephasing
  suppresses it, and it is sampled near the center of k-space.
- **Not refocused.** From the whole z slab. About 12 cycles/W on y and
  kx ≥ 260 Δk during the ADC, so it stays far from the center of k-space.
  This pathway has little risk.

**Estimate.** A Cayley-Klein simulation of the 180° from Mz = 1 over ±20 W
along y, then precession by the gradient area from the RF end through the
crusher. The ratio is |∫ Mxy e^{i2πky} dy| × L_z to
∫|Mxy,ex| dz × ∫|β|² dy, with L_z = 100 mm. It does not include T2*, B0 or
the x encoding.

| Version | With crusher (3.05 cycles/W after the RF end) | Without crusher |
|---|---|---|
| 5 mm | 1.3 % | 204 % |
| 3 mm | 3.0 % | 406 % |

The leak scales with L_z. The column signal scales with W². So the 3 mm version
is about 2× worse relative to its signal. T2* decay and B0 inhomogeneity
reduce the leak on a scanner, so these values are an upper estimate. Scanner
test 6 measures the leak, and this check predicts what test 6 should find.

**Check.** Add a spatial simulation of the pathways as a test, not only the
moments:

1. Simulate the 90° profile along z and the 180° (α, β) along y with
   `rf_sim.cayley_klein`, as `column.py` does now.
2. For each pathway in `moments.adc_moments`, use its moment at each ADC sample
   to integrate Mxy over a model object (for example a uniform
   200 × 200 × 200 mm block, or a cylinder).
3. Assert that each unwanted pathway at sample N/2 is less than a threshold of
   the echo, for example 1 %. Put the threshold and the object size in one
   named constant.

A one-dimensional version (the estimate above) is fast enough for CI.

**Sequence change to consider (not made).** Crushers on a second axis, x or z,
in matched pairs around the 180°. The echo stays refocused. The FID of the 180°
then dephases along the whole object on that axis, not only across W. Each
extra pair needs time before and after the 180°, and adds gradient load (see
1.1 and 1.3), so check it against TE 20 ms.

#### 1.3 Safety values as gates, not only as report cards (high)

**Why.** `seq-report` computes PNS, the acoustic band energy, peak B1 and
B1+rms. The tests check that the computation is correct (for example
`0 < example.peak < 1` in `test_pns.py`), but no test fails if a change doubles
the PNS or moves the readout into a forbidden band. The command's exit code
depends only on the timing check.

**Check.** A `tests/test_safety.py` that runs for each version in
`spin_echo.VARIANTS`:

| Quantity | Proposed limit | Today |
|---|---|---|
| PNS, example hardware | < 80 % (margin for the real coil) | about 44 %, on y |
| PNS, real `.asc` | < 80 %, test skipped when `VB_PULSEQ_GRADIENT_ASC` is not set | not run |
| RSS gradient spectrum in each Prisma band, relative to the peak | a fixed threshold, chosen from the current values | computed, not gated |
| Peak B1 | a named limit for the transmit coil | 22.8 µT (180°) |
| B1+rms, highest 10 s window | a named limit | computed, not gated |

Put the limits in one module (for example `vb_pulseq/limits.py`) so that the
report and the tests use the same values. Optionally, give `seq-report` an exit
code for a limit violation, as it has for the timing check.

The real `.asc` file is confidential, so CI cannot run that case. A developer
can run it locally with the environment variable set.

#### 1.4 PNS and acoustics over orientations (medium)

**Why.** The SAFE model and the acoustic resonances are for *physical* axes,
and each axis has different parameters. `calculate_pns` runs on the logical
axes, which is transverse with no rotation. After the UI rotation, the y
crushers can be on the axis with the lowest stimulation threshold.

**Check.** Run the PNS prediction for the six permutations of the logical axes
(or a small set of rotations: transverse, sagittal, coronal and one double
oblique). Report and gate the worst case. With the example hardware this is
fast. The PNS card takes about 30 s for the whole 50 s sequence, so use
`num_averages=1`, as `test_pns.py` does already.

#### 1.5 Pulse calibration from the Bloch simulation (medium)

**Why.** `flip_deg` is 2π|∑ B1 dt|. That is the small-tip area. For these
pulses it is exactly 90° and 180°. But the area does not check the rotation
that a shaped pulse actually gives on resonance.

**Measured.** On resonance, at the slice center: |Mxy| after the 90° = 1.0000,
|β|² of the 180° = 1.0000, Mz after the 180° = −1.0000. Correct today.

**Check.**

- Assert these three values within 1 %. They would catch a change in sigpy's
  scaling or in the `ptype`/`cancel_alpha_phs` configuration.
- Add a B1-scale sweep (0.8×, 1.2×) that asserts a bound on the loss of column
  signal. This is a small CI version of the TODO item "Simulate B1 error
  tolerance". The full study stays out of the tests, as TODO.md says.

#### 1.6 Magnetization over several TRs (medium)

**Why.** Two cases are not covered:

1. **T1 recovery between averages.** At TR 5 s the first average starts from
   equilibrium, and the later ones from 1 − e^(−TR/T1). For T1 = 3 s (pure
   water at 3 T) this is 0.81: average 0 is about 19 % brighter than
   averages 1–9. For T1 = 1 s it is 0.993. Doped phantoms and tissue are near
   the second case, but a pure-water phantom is not. The AVG label lets the
   reconstruction drop average 0. Nothing says that it should.
2. **No spoiler at the end of the TR.** `shortest_tr` (25.3 ms for 5mm_bw260)
   is supported, and tests build and report it. At that TR, transverse
   magnetization from one TR is refocused by the next 180°, which makes
   stimulated echoes and echoes across TRs. `moments.py` says that it does not
   list those pathways.

**Check.**

- A test with a small EPG or isochromat simulation over N TRs for a few
  (T1, T2) pairs. Assert that averages 1…N−1 agree within 1 %. Report the
  ratio of average 0 to the rest.
- Either assert TR ≥ 5 × a named T1 limit in `build_sequence`, or document that
  average 0 must be discarded (or add a dummy TR). Decide which and record it in
  the test plan.
- For TRs below a few T2, require a spoiler at the end of the TR, or remove
  `shortest_tr` from the public interface if it is only for tests.

#### 1.7 Regression against dependency upgrades (medium)

**Why.** The pulses come from sigpy through `pypulseq.make_sigpy_pulse`, and
the dependency is `pypulseq>=1.5.0.post1` with no upper bound. `uv.lock`
freezes the version in CI today, but a `uv lock --upgrade` can silently change
the pulse shapes, the rounding or the file format. The docs have many
hand-copied numbers (FWHM, gradient amplitudes, TE values).

**Check.** A golden file for each version: a small JSON with the key numbers
(peak B1, ∫B1², FWHM and edge width on each axis, shortest TE, the gradient
amplitude and duration of each lobe, the PNS peak), compared with a tolerance.
Optionally a hash of the `[BLOCKS]` and shape sections of the `.seq` file,
without the signature, to detect any change. Give the test a flag that
regenerates the golden files, and review their diffs in the PR.

#### 1.8 Off-resonance and chemical shift (low)

**Why.** The test plan lists fat displacement: 0.42 W along y and z, and 1.05
to 4.2 pixels along the readout. These are computed by hand, except the
readout value in `bandwidth_table`.

**Check.**

- Assert that the fat displacement along each select axis, as a fraction of W,
  is below a named limit. For these pulses it is 420 Hz / 1 kHz.
- Simulate the column at +/−100 Hz B0 offset. Assert that the column moves by
  Δf / (γG) and keeps its width. This tests the RF bandwidth assumption that
  the displacement numbers use.
- Assert that the echo sample does not change with off-resonance. That is the
  spin-echo property: phase from off-resonance is zero at TE. The current echo
  timing test covers this only indirectly.

#### 1.9 Readout robustness (low)

- **Gradient delay sensitivity.** The test plan gives 0.5, 1.3 and 2.0 samples
  of echo shift for each 10 µs of delay. Compute this from the readout
  amplitude and dwell in a test, and assert that it stays below a limit. Put
  the values in `bandwidth_table`, so that the test plan table can come from
  the tool.
- **Minimum ADC dwell.** Scanner test 3 asks whether 4.9 µs is accepted. Add a
  named minimum dwell to `design_system` and assert it in the tests, once test 3
  gives the value.
- **Readout ramp margin.** `test_adc_is_on_the_readout_flat_top` uses 1e-9 s.
  A positive margin, for example ≥ 1 dwell on each side, makes the check
  independent of rounding.

#### 1.10 Other effects (low; consider only)

- **Concomitant (Maxwell) fields.** At 20 mT/m and 2.89 T they are small at
  the offsets in the test plan. A one-line estimate in a test,
  G²r²/(2B0) with r = 50 mm, gives a bound that can be recorded.
- **Eddy currents and gradient ringing.** These cannot be simulated without a
  scanner model. The test plan covers them (test 4).

---

## 2. Simplification and readability

### 2.1 `spin_echo.py`: the sequence generator

The file is 441 lines. About 80 of them are the bandwidth table and its CLI.
The comments are precise. The structure is harder to follow than the physics
needs to be.

#### (a) The TR is described in two places (highest value)

`_repetition_blocks` ([L245](../../src/vb_pulseq/spin_echo.py#L245)) lists the
blocks. `_echo_halves` ([L220](../../src/vb_pulseq/spin_echo.py#L220)) has a
separate, hand-written sum of the same durations in the same order. If someone
adds a block (for example a second crusher, as in 1.2), they must change both,
or TE is silently wrong. The tests catch this, but the code does not show the
coupling. The shortest TE is also computed twice: once in `_shortest_te` and
again in the `_echo_halves` call on the next line
([L258–L264](../../src/vb_pulseq/spin_echo.py#L258)).

**Suggestion.** Write the TR once, as a literal list with two TE-fill delays.
Compute the delays from the block start times:

```python
def _one_tr(ev: Events, system) -> list[tuple]:
    """One TR in play order, with TE-fill delays of 0 still to set."""
    return [
        (ev.rf_ex, ev.gz_ex),  # 90°, select on z
        (ev.gz_reph, ev.gx_pre),  # slice rephaser, readout prephaser
        TE_FILL_1,
        (ev.crusher,),
        (ev.rf_ref, ev.gy_ref),  # 180°, select on y
        (ev.crusher,),
        TE_FILL_2,
        (ev.gx, ev.adc),  # readout, echo on sample N/2
    ]
```

A helper `block_starts(blocks)` gives the start times with
`itertools.accumulate`. Then:

- `t_ex` = start of block 0 + RF delay + RF center;
- `t_ref` = the same for block 4;
- `t_echo` = start of the last block + ADC delay + (N/2 + 0.5) × dwell.

The two delays are TE/2 − (t_ref − t_ex) and TE/2 − (t_echo − t_ref), with all
delays at 0. The shortest TE is 2 × the larger of the two gaps. `_echo_halves`
and `_shortest_te` go away. A reader then sees the TR in the order it plays,
like the pypulseq demo sequences.

#### (b) Events as positional tuples

`_column_events` returns a 6-tuple and `_readout_events` a 3-tuple. They are
unpacked by position in `_echo_halves`, `_repetition_blocks` and
`bandwidth_table` (for example `rf_ex, gz_ex, gz_reph, rf_ref, gy_ref, crusher = column`).
`build_sequence` gets the ADC with `_, adc = blocks[-1]`
([L298](../../src/vb_pulseq/spin_echo.py#L298)), which depends on the readout
being the last block.

**Suggestion.** A small frozen dataclass, `ColumnEvents` and `ReadoutEvents`
(or one `Events`), with named fields. The code then says `ev.adc`, not
`blocks[-1][1]`.

#### (c) Labels are added with a search through the events

In [L313–L322](../../src/vb_pulseq/spin_echo.py#L313), the loop finds the ADC
block with `any(getattr(event, "type", None) == "adc" ...)`, and the UI flags
with `avg == 0 and i == 0`. With (a), both can be written where they belong:

```python
for avg in range(params.num_averages):
    first = [*ui_positioning_labels()] if avg == 0 else []
    seq.add_block(rf_ex, gz_ex, *first)
    seq.add_block(gz_reph, gx_pre)
    ...
    seq.add_block(gx, adc, pp.make_label(label="AVG", type="SET", value=avg))
    seq.add_block(tr_fill)
```

This is longer by a few lines, but it is the form most MRI readers expect.
Optional delays can be handled by a helper that skips a zero delay.

#### (d) The readout design hides its rounding rules

`_readout_events` ([L183](../../src/vb_pulseq/spin_echo.py#L183)) is correct,
but the flat time
`_ceil_to_raster(adc_time + dwell + 1e-6, 2 * system.grad_raster_time)` needs
the three comment lines above it. Suggestions:

- Name the constant: `ADC_DELAY_RASTER = 1e-6  # s, the .seq file stores ADC delays in µs`.
  It appears at L199 and L208. The test for the echo timing also depends on it
  (0.5 µs).
- Add a helper `sample_time(adc, i) = adc.delay + (i + 0.5) * adc.dwell`. The
  expression `(i + 0.5) * dwell` is written in `_readout_events` (L195),
  `_echo_halves` (L236), `moments.py` (L115), `test_spin_echo.py` (L167) and
  `test_moments.py` (L43, L67).
- Split the function in two steps that match the physics: (1) the ADC (dwell,
  number of samples, duration) from the bandwidth; (2) the readout gradient and
  prephaser from the ADC and the FOV.

#### (e) Tolerances and rounding

- `1e-9` is a time tolerance at L259, L301 and L405 of `spin_echo.py`, and
  `TIME_TOLERANCE` in `rf_profiles.py`. Use one named constant.
- `_ceil_to_raster` uses `round(t / raster, 6)` to avoid a ceil of
  3.0000000001. A docstring with that reason would help.

#### (f) Names and units

- `SpinEchoParams.slice_thickness` is the column width on both y and z
  ([L87](../../src/vb_pulseq/spin_echo.py#L87)), and `COLUMN_WIDTHS` uses the
  other name. Rename it to `column_width`. Keep the `SliceThickness` definition
  for the interpreter.
- The analysis modules put units in the names (`fwhm_m`, `start_s`,
  `peak_b1_ut`). `SpinEchoParams` puts them in comments. Choose one convention.
  Suffixes are clearer in code that mixes s, ms, m and mm.
- The 180° phase offset of π/2 ([L172](../../src/vb_pulseq/spin_echo.py#L172))
  has no comment. Say why (the CPMG condition, or that it does not matter for
  one echo).
- `gy_ref.channel = "y"` changes an event in place. A comment is there. A small
  helper `on_axis(trap, "y")` that returns a copy would make it explicit, and
  the tests use the same pattern (`_trapezoid_on`).

#### (g) Variant names are made in two ways

`VARIANTS` makes its keys with `f"{width}_bw{bandwidth}"`
([L103](../../src/vb_pulseq/spin_echo.py#L103)). `variant_name` makes them again
from the parameters ([L114](../../src/vb_pulseq/spin_echo.py#L114)). A test
checks that they agree. Build the dict from one of them:
`{variant_name(p): p for p in (...)}`.

#### (h) Move the bandwidth table out of the sequence module

`bandwidth_table` and `bandwidths_main`
([L337–L415](../../src/vb_pulseq/spin_echo.py#L337)) are a design tool, not a
part of the sequence. Put them in `vb_pulseq/bandwidths.py`. With (a) to (g)
and this move, `spin_echo.py` becomes about 250 lines: parameters, events, one
TR, `build_sequence`, `main`.

#### (i) The docstring repeats the docs

The module docstring, the README, `docs/scanner-test-plan.md` and `TODO.md` all
carry the same numbers (FWHM 5.1 × 4.7 mm, 426 Hz/pixel, and others). They can
drift apart. Suggestions: keep the design rationale in the docstring and remove
the numbers from it. Generate the test plan's "Sequences under test" tables
from `bandwidth_table` and `pulse_profiles`, or make the report the reference
and link to it.

### 2.2 `report.py`

1668 lines. `_TEMPLATE` (L981–L1142) and `_SCRIPT` (L1144–L1668) are about
690 lines of HTML, CSS and JS in Python strings.

- **Move the template and script into package data** (`report/template.html`,
  `report/report.js`, `report/report.css`), and load them with
  `importlib.resources`. They can then be formatted and linted as HTML/JS, and
  editors can highlight them. The dark theme variables are written twice
  (L996–L1013, for the media query and for `data-theme`). In a CSS file the
  two copies are next to each other and easier to keep in step.
- **One `Lane` dataclass.** The dict with the keys id, title, unit, color,
  kind, segments, domain, ticks, tick_labels, empty and fill is built in
  `_value_lane`, `_pulse_lane`, `_pns_lane`, inline in `spectrum_data`
  (L570–L587), and changed after it is built for the RF phase (L172–L186).
  A frozen dataclass with defaults, and `dataclasses.asdict` at the JSON
  boundary, removes about 60 lines and makes the JS contract visible in one
  place.
- **`column_data` copies `ColumnCrossSection` field by field** (L452–L473), and
  also handles the "no result" case field by field. A generic "to JSON in mm"
  helper, or `asdict` with a unit conversion, is simpler.
- **The template substitution** is a chain of 15 `.replace` calls
  (L925–L943). A dict and one loop, or `string.Template`, shows the
  placeholder set in one place and can check that none is left.
- **Card functions.** Each card is `x_data(seq) -> dict` then
  `_x_html(dict) -> str`. That is a good pattern. Put each card (data and HTML)
  in its own module under `report/`, so that `report.py` only assembles the
  page.

### 2.3 Code shared between modules

- **The block walk** (`t = 0; for block_id in seq.block_events: ...; t += seq.block_durations[block_id]`)
  is in `moments.adc_moments`, `rf_exposure.rf_exposure`,
  `report.sequence_data` and `test_spin_echo._excitation_starts`. A generator
  `iter_blocks(seq) -> (block_id, start_s, block)` in a small `seq_utils.py`
  removes four copies of the same time accumulation.
- **`GAMMA = 42.576e6`** is defined in both `report.py` (L25) and
  `rf_profiles.py` (L18). `spin_echo.py` uses `system.gamma`. Use one source.
- **`rf_exposure.py` imports the private `_hold_samples`** from `rf_profiles`
  (L15). Make it public, or move it to `rf_sim.py` or `seq_utils.py` with the
  block walk.
- **`SliceThickness` lookup.** `nominal = seq.definitions.get("SliceThickness")`
  and the float conversion are in `rf_profiles.pulse_profiles` and
  `column.column_cross_section`. One helper.
- **"Result or reason" dataclasses.** `ColumnCrossSection`, `GradientSpectrum`
  and `PnsPrediction` have a `reason` field and many fields that are None or
  empty when there is a reason (see `column._empty`). That works, but every
  reader must check `reason` first. Consider returning `Result | NoResult(reason)`,
  or one optional nested dataclass for the values.
- **`moments.adc_moments.pathway`** (L102–L111). The inner loop with the sign
  that alternates is correct, but it is dense. A docstring with the equation
  helps:
  m(t) = A(t) − A(t_n) − (A(t_n) − A(t_{n−1})) + (A(t_{n−1}) − A(t_{n−2})) − …

### 2.4 Tests

- **Block indices are hard-coded.** `seq.get_block(1)` and `seq.get_block(2)`
  in `test_spin_echo.py` depend on the block order. If 1.2 or 2.1 (a) changes
  the TR, these break for reasons that are not about the property they test.
  Find blocks by their content, as `_readout_block` does already.
- **Some checks are repeated.** The column FWHM is asserted in
  `test_spin_echo.py`, `test_column.py` and `test_rf_profiles.py`. The residual
  phase is simulated in `test_spin_echo.py` and in `test_rf_profiles.py`. Keep
  each property in one place: the sequence tests for the sequence, and the
  analysis tests for the analysis on small synthetic inputs.
- **Physics tests and plumbing tests.** A split into `tests/physics/` (the
  sequence is right) and `tests/tools/` (the report and analysis code works)
  would make the physics coverage easy to see. The checks in part 1 then have
  a clear place.

---

## Suggested order of work

Each item is one branch and one PR, following CLAUDE.md.

1. Decide whether the gradient cap is logical or physical, then add the vector
   norm check (1.1).
2. Refactor `spin_echo.py` to one literal TR with named events (2.1 a–c).
   Do this before the physics checks that change the TR, so that those
   changes are small.
3. The pathway signal simulation (1.2), and then decide on a second crusher
   axis.
4. `limits.py` and the safety gates (1.3, 1.4).
5. Golden-file regression (1.7). Add it before any dependency upgrade.
6. The rest of part 1, and the moves in 2.2–2.4, as time allows.
