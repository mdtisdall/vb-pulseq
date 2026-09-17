# Tests

This file describes each check that CI runs. CI runs `scripts/check` in the
`ci` Nix devShell on every pull request and on every push to `main`. The `ci`
devShell has only the tools that `scripts/check` uses. Run the same checks
locally with:

```bash
nix develop --command scripts/check
```

Each check below has:

- **Checks:** one statement of what the check makes sure of.
- **How:** the logic of the check, in words.
- **Assumptions:** what the check takes as true without testing it, and what
  it does not cover. A check can pass while one of its assumptions is false.

When you add, remove or change a test, update this file in the same pull
request. CI fails when a test has no entry here (see
[TESTS.md coverage](#testsmd-coverage)).

Terms used below:

- **W** is the column width: the nominal slice thickness of both RF pulses
  (5 mm or 3 mm).
- **TBW** is the time-bandwidth product of the RF pulses (6).
- **N** is the number of ADC samples in one readout (512).
- **Cycles across the column width** is a gradient moment (1/m) multiplied by
  W. One cycle is a phase change of 2π across the column.
- **Version** is one of the six vb-spin-echo sequences: column width 5 mm or
  3 mm, and readout bandwidth 100, 260 or 400 Hz/pixel.
- **Design limits** are the gradient limits that vb-spin-echo is built with,
  20 mT/m and 50 T/m/s. The **Prisma limits** are 32 mT/m and 130 T/m/s. Both
  use the same Siemens 3T timing: RF dead time 100 µs, RF ringdown 100 µs, ADC
  dead time 10 µs, B0 2.89 T.

Contents:

1. [Static checks](#1-static-checks)
2. [Physics tests](#2-physics-tests): the vb-spin-echo sequence and the
   bandwidth tool
3. [Tool tests](#3-tool-tests): the analysis modules and the `seq-report`
   HTML report

---

## 1. Static checks

### Dependency install

**Checks:** The locked dependencies install.

**How:** uv installs the project and its dependencies at the exact versions in
`uv.lock`, into the project environment. Every later step uses this
environment.

**Assumptions:**

- The install uses `--frozen`, which reads `uv.lock` and does not compare it to
  `pyproject.toml`. CI does not fail when `pyproject.toml` has a dependency
  change that is not in `uv.lock`.
- The Python version is the one from the Nix devShell (3.12). No other version
  is tested.

### Lint

**Checks:** The Python code has no findings from the rules that ruff turns on
by default.

**How:** ruff checks every Python file in the repository. The project sets
only the line length (100), so ruff uses its default rule set. With ruff
0.16.7, the version in `uv.lock`, that is 413 rules from these groups:

- Pyflakes: for example undefined names and unused imports and variables;
- a few pycodestyle rules, such as a bare `except`;
- import sorting (isort);
- Pylint, flake8-bugbear and Ruff's own rules: likely bugs, for example a
  `subprocess.run` call without an explicit `check` argument;
- pyupgrade, flake8-simplify, refurb, flake8-comprehensions and flake8-pie:
  code that has a simpler or more modern form;
- rules from other flake8 plugins, such as flake8-pytest-style,
  flake8-datetimez and flake8-pyi.

**Assumptions:**

- The rule set is ruff's default, not a choice that the project makes. The
  project does not pin ruff in `pyproject.toml`, so an update of ruff in
  `uv.lock` can add or remove rules.
- Some common rules are not in the default set, so ruff does not report them:
  line length (E501), function complexity (C901), `print` calls (T201),
  `assert` statements (S101), too many arguments (PLR0913) and magic numbers
  (PLR2004). The format check wraps most long lines of code, but it does not
  split long strings or comments, so a line can still be longer than 100.
- ruff does not check types. No type checker runs in CI.

### Format

**Checks:** The Python code is formatted as ruff format would format it.

**How:** ruff format runs in check mode. It fails when any file would change.
The line length is 100.

**Assumptions:** None.

### Shell scripts

**Checks:** The shell scripts have no shellcheck warnings or errors.

**How:** shellcheck runs on `scripts/check`, `scripts/refactor-outputs` and
the hook `.claude/hooks/block-main-writes.sh`, at severity warning and above.

**Assumptions:**

- Only these three files are checked. A new shell script is not checked until
  it is added to the list in `scripts/check`.
- Info and style findings do not fail the check.

### TESTS.md coverage

**Checks:** TESTS.md has exactly one entry for each test that pytest collects
and for each JavaScript test in `tests/js/`, in the section of that test's
file, and no entry for a test that does not exist.

**How:** In `scripts/check`, the pytest run writes the ID of each test that
it collects to a temporary file (option `--collected-tests-file`, from
`tests/conftest.py`), and the check reads that file (option `--collected`).
When the check runs alone, without `--collected`, it runs
`pytest --collect-only`, which lists the tests without running them. Each
pytest test is identified by its file name and its function name. A
parametrized test is one test. For each file that matches
`tests/js/test_*.js`, the check reads the file's text and takes each line
that starts with `test("test_` followed by word characters and a closing
quote as one JavaScript test, identified by its file name and its test name.
It does this by reading the file's text, without running Node.js. The check
reads TESTS.md and takes each level-4 heading that is a test name in
backticks as an entry. The entry belongs to the test file named in the
nearest level-3 heading above it. The check then reports:

- each pytest test or JavaScript test with no entry in its file's section;
- each entry for a test that does not exist in that file;
- each test with more than one entry;
- each entry that is not under a test file's heading;
- each line in a JavaScript test file that starts with `test(` but is not in
  that form, for example a test name with a hyphen, or a template string;
- each JavaScript test name that is in one file more than once.

It fails if it reports anything, if pytest cannot collect the tests, if it
cannot read the file of test IDs, or if a JavaScript test file and a pytest
test file have the same name.

**Assumptions:**

- In `scripts/check`, the check runs after pytest, although this file lists
  it before the tests. When a test fails, `scripts/check` stops, and the
  check does not run.
- In `scripts/check`, pytest runs on the `tests` directory without other
  test selection (no `-k`), so the file of test IDs lists every test. On
  2026-09-16, `pytest tests` and `pytest` without arguments collected the
  same 306 tests.
- Test files are identified by file name only, without the directory. The
  check fails if two test files have the same name, in pytest, in the
  JavaScript tests, or between the two.
- The check looks only at the headings. It does not check that an entry has
  its Checks, How and Assumptions parts, or that the text is still correct
  after a test changes.
- A level-4 heading that is not a test name in backticks (for example a
  description of shared test sequences) is not an entry and is ignored.
- A JavaScript test written in another form, for example inside `describe`,
  or indented, is not found by the check. It has no entry, and the check
  does not report it as missing.

### JavaScript unit tests

**Checks:** The JavaScript unit tests in `tests/js/` pass.

**How:** `scripts/check` runs `node --test` on every file that matches
`tests/js/test_*.js`, with the Node.js version from the Nix devShell. It
fails when the pattern matches no file, or when a test fails.

**Assumptions:**

- Only the pure functions in `chart_math.js` are tested. `report.js` and the
  page are not run.
- The Node.js version is the one from the Nix devShell. No other version is
  tested.

---

## 2. Physics tests

These tests are in `tests/physics/`. They check that the vb-spin-echo sequence
does what the MRI physics needs, and that the bandwidth tool gives correct
limits.

### 2.1 The vb-spin-echo sequence (`test_spin_echo.py`)

**Shared setup.** Most tests in this file run once for each of the six
versions. Each version is built with 3 averages, not 10, so that the tests run
faster. Some tests also use:

- **The written file.** The sequence is written to a `.seq` file and read back
  into pypulseq. This is the form the scanner runs. Rounding to the file's
  raster units happens here.
- **The shortest-TR file.** The same, with the TR set to the shortest TR that
  holds one repetition.
- **The pathway moments.** For each ADC in the written file, the gradient
  moment of each coherence pathway on x, y and z. A pathway starts at the
  center of the last excitation pulse before the ADC. Each refocusing pulse
  after that inverts the moment that is accumulated before the pulse center.
  The pathways are "echo" (inverted at the refocusing pulse), "not refocused"
  (not inverted), and "refocusing FID 1" (starts at the center of the
  refocusing pulse). Section 3.4 describes the tests of this calculation.

**Assumptions for the whole file:**

- 3 averages represent 10. The averages are identical except for the AVG
  label. Only the tests of the version list and of the command that writes the
  files use 10 averages.
- The gradients are checked in logical coordinates (x readout, y phase
  encode, z slice). The scanner rotates them with the UI orientation. No test
  checks the gradients after a rotation, where two axes that play at the same
  time add on one physical axis.
- No test runs the sequence in a scanner simulator or on a scanner.
  `docs/simulator-test-plan.md` and `docs/scanner-test-plan.md` list those
  checks.

#### `test_variants_cover_column_widths_and_bandwidths`

**Checks:** The versions are exactly the six combinations of column width
(5 mm, 3 mm) and bandwidth (100, 260, 400 Hz/pixel), and each one has the
protocol values from the README.

**How:** The test compares the set of version names with the six expected
names. For each version it checks that the name comes back from its
parameters, and that TE is 20 ms, TR is 5 s, there are 10 averages, and the
readout is a 128 mm FOV with 256 pixels and 2× oversampling.

**Assumptions:**

- This test runs once, not once for each version, and uses the real 10
  averages.

#### `test_timing_check_passes`

**Checks:** pypulseq's timing check reports no errors for each version.

**How:** The test builds the version and runs pypulseq's timing check. The
check looks at every block for: durations and delays on the raster, a block
duration that matches its events, no negative delays, the RF dead time and
ringdown time, and the ADC dead time before and after the ADC.

**Assumptions:**

- The system timing values (RF dead time 100 µs, RF ringdown 100 µs, ADC dead
  time 10 µs) are correct for the scanner. The test does not check them.
- The sequence is checked in memory, before it is written to a file.

#### `test_design_limits`

**Checks:** The design system caps the gradients at 20 mT/m and 50 T/m/s.

**How:** The test converts the system's limits from Hz/m and Hz/m/s to T/m and
T/m/s with the gyromagnetic ratio, and compares them with 20 mT/m and
50 T/m/s.

**Assumptions:** None.

#### `test_gradients_are_within_design_limits`

**Checks:** Every gradient in every block is a trapezoid whose amplitude and
ramp slew rates are within the design limits.

**How:** For each block and each logical axis with a gradient, the test checks
that the gradient is a trapezoid. It checks that the absolute amplitude is at
most the design amplitude limit, and that the amplitude divided by the rise
time, and by the fall time, is at most the design slew limit. The tolerance is
a small relative rounding margin.

**Assumptions:**

- Each trapezoid ramps between zero and its amplitude, so its slew rate is the
  amplitude divided by the ramp time.
- Each axis is checked alone, in logical coordinates. Gradients on two axes at
  the same time (for example the slice rephaser and the readout prephaser) can
  add to more than the limit on one physical axis after the UI rotation. This
  test does not check that.
- The limits are the design limits, not the hardware limits. The design limits
  are lower.

#### `test_tr`

**Checks:** The sequence lasts exactly the number of averages times TR.

**How:** The test compares the total duration of the sequence with the number
of averages multiplied by TR.

**Assumptions:**

- The sequence is checked in memory. The next test checks the written file.

#### `test_excitations_start_every_tr_in_the_written_file`

**Checks:** In the written file, excitation pulse blocks start at exact
multiples of TR, and the file lasts exactly the number of averages times TR.

**How:** The test reads the written file and adds up the block durations in
play order. It records the start time of each block that has an excitation
pulse. The start times must be 0, TR, 2 TR, and so on, within 1 ns. The total
duration must be the number of averages times TR, within 1 ns.

**Assumptions:**

- The file stores block durations in raster units, so rounding in one TR could
  move the later TRs. The test finds this only if the rounding error adds up
  to more than 1 ns over the averages.
- The start of the excitation block, not the center of the excitation pulse,
  marks the start of each TR. The pulse is at the same position in each TR.

#### `test_shortest_tr_ends_each_tr_with_the_readout`

**Checks:** At its shortest TR, each version is between 20 ms and 30 ms long
for each TR, passes the timing check after a file round trip, has no delay
after the last readout, starts an excitation every TR, and has the shortest TR
as its TR definition.

**How:** The test builds the version at its shortest TR, writes it to a file
and reads it back. It checks that the TR is between 20 ms and 30 ms, and that
the timing check passes. It checks that the last block of the sequence has an
ADC. It checks that the excitation blocks start at multiples of TR and that
the duration is the number of averages times TR, both within 1 ns. It checks
that the TR definition in the file is the shortest TR.

**Assumptions:**

- Only the last block of the whole sequence is checked for an ADC. The test
  takes it that the other TRs also end with the readout, because the
  excitations are exactly one TR apart and every TR has the same blocks.
- The 20 ms to 30 ms range is a sanity bound for TE 20 ms, not a derived
  value.

#### `test_tr_shorter_than_the_shortest_is_rejected`

**Checks:** A TR one block raster step shorter than the shortest TR is
refused with an error.

**How:** The test asks for a sequence with TR equal to the shortest TR minus
one block duration raster step (10 µs). The build must raise an error that
says the TR is shorter than one repetition.

**Assumptions:**

- The shortest TR is correct. This test checks only that a shorter value is
  refused.

#### `test_spin_echo_is_on_sample_n_over_2_at_te`

**Checks:** For each average, the refocusing pulse center is TE/2 after the
excitation pulse center, and ADC sample N/2 (0-based) is TE/2 after the
refocusing pulse center.

**How:** The test gets from pypulseq the times of the excitation pulse
centers, the refocusing pulse centers and all ADC samples. It checks that
sample N/2 is sample 256. For each average, it checks that the refocusing
center minus the excitation center is TE/2 within 1 µs. It checks that the
time of sample N/2 minus the refocusing center is TE/2 within 0.5 µs.

**Assumptions:**

- pypulseq puts ADC sample i at (i + 0.5) dwell times after the ADC delay, as
  the Pulseq specification says.
- The .seq file stores the ADC delay in whole µs. So the echo sample can be up
  to 0.5 µs from the RF spin echo, and the tolerance allows that.
- The RF pulse center is the time that pypulseq gives for it. For these SLR
  pulses that is the middle of the pulse duration, which pypulseq stores with
  the pulse when it makes it.
  `test_pulse_acts_at_its_center` checks that each pulse acts at that time.
- This checks RF timing only. The next test checks that the gradients put k = 0
  on the same sample.

#### `test_readout_encodes_fov_at_resolution_with_oversampling`

**Checks:** Along the readout, the k-space step between samples encodes twice
the 128 mm FOV, the samples cover 256 pixels of 0.5 mm, k = 0 is on sample
N/2, and there is no phase encoding on y or z.

**How:** The test gets the k-space position of each ADC sample from pypulseq
and splits it into one line for each average. For each line it checks that:

- each step in kx is 1 / (2 × 128 mm), the oversampled FOV;
- the extent (last kx minus first kx, plus one step) is 256 / 128 mm, which is
  a 0.5 mm resolution;
- the absolute kx at sample N/2 is less than 0.001 of one step.

For all samples, it checks that the absolute ky and kz are less than
10⁻⁶ /m.

**Assumptions:**

- pypulseq's k-space calculation inverts the k-space position at each
  refocusing pulse.
- ky and kz near zero here means only that the echo pathway is refocused on y
  and z. The test does not look at other pathways.

#### `test_bandwidth_per_pixel`

**Checks:** The readout bandwidth per pixel is within 1 % of the requested
value, and the BandwidthPerPixel and ReadoutOversamplingFactor definitions are
correct.

**How:** The test takes the ADC of the first readout block. It checks that the
ADC has N samples (256 pixels × 2). It calculates the bandwidth per pixel as
1 / (N × dwell time), that is, 1 / ADC duration. It checks that this is within
1 % of the requested bandwidth, that the BandwidthPerPixel definition is equal
to it, and that the ReadoutOversamplingFactor definition is 2.

**Assumptions:**

- Bandwidth per pixel is 1 / ADC duration. With 2× oversampling, that is the
  same as 1 / (256 × the dwell time of one pixel), which is the Siemens
  definition.
- The dwell time is rounded to the ADC raster, so the actual bandwidth differs
  a little from the requested one (for example 399 Hz/pixel for 400). The 1 %
  tolerance allows that.
- Only the ADC of the first readout block is checked. The other averages use
  the same ADC event.

#### `test_adc_is_on_the_readout_flat_top`

**Checks:** The whole ADC window is inside the flat top of the readout
gradient.

**How:** In the first readout block, the test checks that the ADC starts at or
after the end of the rise ramp, and that the ADC ends (delay plus N × dwell)
at or before the start of the fall ramp, within 1 ns.

**Assumptions:**

- The ADC window is N × dwell long from its delay. Sample centers are inside
  that window.
- Only the first readout block is checked. The others are the same events.

#### `test_pulses_select_orthogonal_axes_with_equal_thickness`

**Checks:** The first RF pulse is the excitation, with a select gradient on z
only, and the second is the refocusing pulse, with a select gradient on y
only; both select a nominal thickness of W.

**How:** The test takes the first two blocks with RF. It checks that their
uses are "excitation" and "refocusing". It checks that the excitation block
has a gradient on z and none on x or y, and that the refocusing block has a
gradient on y and none on x or z. The RF bandwidth is TBW / pulse duration.
For each pulse, the bandwidth divided by the absolute select gradient amplitude
must be W.

**Assumptions:**

- The nominal thickness is bandwidth / gradient, with bandwidth = TBW /
  duration. The actual profile width is checked by the next test.
- The logical axes y and z are orthogonal, and they stay orthogonal under any
  UI rotation. So the two slabs cross in a column along x.

#### `test_column_cross_section_is_roughly_square`

**Checks:** The simulated excitation profile along z and the simulated
refocusing profile along y each have a full width at half maximum within 10 %
of W.

**How:** The test runs the column cross-section analysis on the sequence. That
analysis runs a Bloch simulation of each pulse across its select axis, from
−2W to +2W at 401 positions. The excitation profile is |Mxy|. The refocusing
profile is |β|², the part of the magnetization that a crushed refocusing pulse
refocuses. The test checks that the excitation profile is on z and the
refocusing profile is on y, and that each full width at half maximum is within
10 % of W.

**Assumptions:**

- The Bloch simulation is on resonance, with no relaxation, no B1 error and no
  B0 error. Each RF sample is held constant for one sample time, and the select
  gradient is constant during the RF.
- The refocusing profile is |β|². That is correct only when the crushers remove
  all other pathways.
- The full width at half maximum is measured on the sample grid, which has a
  step of W/100.
- The column is taken as the product of the two 1-D profiles.

#### `test_slice_rephaser_leaves_little_residual_phase`

**Checks:** After the slice rephaser, the phase of the excited magnetization
changes by less than 0.2 rad across the central 80 % of the slice.

**How:** The test runs a Bloch simulation of the excitation pulse with its
select gradient, at 401 positions from −2W to +2W along z. This gives Mxy at
the end of the RF. It then adds the phase from free precession under the rest
of the gradient on z: from the end of the RF to the end of the next block
(the ramp-down of the select gradient and the slice rephaser). It unwraps the
phase over |z| ≤ 0.4W and checks that its peak-to-peak range is less than
0.2 rad.

**Assumptions:**

- All of the slice rephaser is in the block directly after the excitation
  block. Gradient on z later in the TR is not included.
- The RF samples are uniform in time.
- The phase changes by less than π between neighboring positions, so it
  unwraps correctly.
- The same simulation assumptions as in the previous test apply.
- An SLR excitation without the cancellation of the minimum-phase α leaves
  about 0.7 rad, so the 0.2 rad limit detects the loss of that cancellation.
  The measured value is about 0.14 rad.

#### `test_pulse_acts_at_its_center`

**Checks:** The excitation pulse and the refocusing pulse each act at the time
that the echo timing and the pathway moments use as its center, which is half
its duration: within 20 µs for the excitation and within 10 µs for the
refocusing pulse.

**How:** The test runs once for each pulse. It takes the first block with that
pulse, and its select gradient (z for the excitation, y for the refocusing
pulse). It checks that the RF starts at the end of the rise ramp of the select
gradient, so the gradient is on its flat top for the whole pulse, and that the
RF samples last 6 ms. It then finds the time at which the pulse acts, from a
Bloch simulation of the pulse with its select gradient at 161 positions over
±0.4W:

- A pulse acts at time tc of its duration T, with the gradient on for all of T.
- The excitation gives Mxy a phase that changes linearly across the slice,
  with slope 2π × gradient × (T − tc).
- The echo of a crushed spin echo is β² times the conjugate of the Mxy before
  the refocusing pulse. The refocusing pulse gives β² a phase with slope
  2π × gradient × (T − 2tc).
- The test fits a straight line to the unwrapped phase (of Mxy or of β²) and
  calculates tc from the slope.

tc must be equal to pypulseq's center of the pulse within the tolerance. The
measured tc is about 6.5 µs after the center for the excitation and about
1.9 µs after it for the refocusing pulse.

**Assumptions:**

- The phase that comes from the rotation itself has no linear part across the
  passband. So all of the fitted slope comes from the time at which the pulse
  acts. For the excitation, the phase that is left after the fit is about
  0.12 rad, from the α phase that the cancellation does not remove.
- The phase changes by less than π between neighboring positions, so it
  unwraps correctly.
- An excitation offset moves the echo by the offset. A refocusing offset moves
  it by 2 × the offset. So both tolerances allow about 0.13 rad of echo phase
  across the column (2π × RF bandwidth × echo shift). The test does not
  calculate the phase that is left.
- An SLR excitation without the cancellation of the minimum-phase α acts about
  115 µs before its center, so the 20 µs limit detects the loss of that
  cancellation.
- `test_slice_rephaser_leaves_little_residual_phase` checks the rephaser area,
  not this center. Both come from the same center position in pypulseq, so
  only this test detects a center that is wrong for the echo timing.
- The next test checks the method that finds tc.

#### `test_effective_center_finds_a_shifted_pulse`

**Checks:** For each of the two pulses, the method that finds the time at
which the pulse acts moves by exactly the added time when the pulse starts
later.

**How:** The test runs once for the excitation and once for the refocusing
pulse. It takes the default pulse (5 mm) and its select gradient amplitude. It
finds the time at which the pulse acts, with the method of the previous test.
It adds 300 zero samples before the pulse, which is free precession under the
same gradient, and finds the time again. The second time must be 300 sample
times later than the first, within 1 µs.

**Assumptions:**

- This test runs once for each pulse, not once for each version.
- A shift test shows that the method follows a change in timing. It does not
  show that the absolute time is correct. That comes from the relation between
  the slope and the time, in the previous test.

#### `test_crushers_are_on_the_refocusing_axis`

**Checks:** The blocks directly before and after the refocusing pulse each
have only a y gradient with an area of 3 cycles across the column width.

**How:** The test finds the refocusing pulse block. For the block before it and
the block after it, it checks that there is a gradient on y and none on x or z,
and that the y gradient area is 3 / W.

**Assumptions:**

- The crushers are directly next to the refocusing pulse. The delays that set
  TE are outside the crushers.
- The two crushers have the same area and the same sign, which is what a spin
  echo needs. The effect of the crushers on each pathway is checked in
  `test_crushers_dephase_the_other_pathways_at_adc_start`.

#### `test_readout_zero_is_on_the_header_centre_column`

**Checks:** In the written file, the readout moment of the echo pathway
crosses zero at sample N/2, within 0.01 of a sample, and N/2 is the k-space
centre column that the raw data header is expected to give.

**How:** For each ADC in the written file, the test takes the x moment of the
echo pathway at each ADC sample. It finds the first place where the moment
changes sign, with linear interpolation between samples. That position must be
N/2 within 0.01 samples. The test also checks that the echo sample that the
sequence uses is N/2.

**Assumptions:**

- The raw data header gives N/2 (0-based) as the k-space centre column for an
  ADC of N samples. The .seq file has no field for this; the Siemens
  interpreter writes it. The IDEA simulator confirms 256 for 512 samples
  (S9 in docs/simulator-test-plan.md).
- The moment calculation is independent of pypulseq's k-space calculation, so
  this test and `test_readout_encodes_fov_at_resolution_with_oversampling`
  check the same thing by two methods.

#### `test_adc_labels_do_not_flag_a_reversed_readout`

**Checks:** The readout gradient is positive and no ADC has the REV label set.

**How:** The test checks that the readout gradient amplitude in the written
file is greater than zero. It evaluates the labels at each ADC and checks that
REV is never set.

**Assumptions:**

- REV = 1 tells the reconstruction that k runs from high to low. A positive
  readout gradient after the prephaser gives k from low to high.
- pypulseq evaluates labels in the same way as the scanner's interpreter.

#### `test_each_adc_sets_the_avg_counter_to_its_average`

**Checks:** There is one ADC for each average, the ADC of average i sets the
AVG counter to i, and every other counter is 0 at every ADC.

**How:** In the written file, the test counts the blocks with an ADC. There
must be one for each average. For each of them, in order, it checks that the
block has a label that sets AVG to the index of the block (0, 1, 2, ...). It
evaluates the labels at each ADC and checks that AVG goes 0, 1, 2, and so on.
It checks that SLC, SEG, REP, SET, ECO, PHS, LIN, PAR and ACQ are 0 or not set
at every ADC.

**Assumptions:**

- A label in a block applies before the ADC in the same block, as the Pulseq
  specification says.
- The reconstruction uses AVG to separate the averages. With every other
  counter at 0, AVG is the only thing that tells the ADCs apart.

#### `test_echo_is_refocused_on_the_column_axes_at_adc_start`

**Checks:** At the start of each ADC, the echo pathway is inverted by exactly
one refocusing pulse, and its moments on y and z are each less than 0.01
cycles across the column width.

**How:** For each ADC in the written file, the test takes the echo pathway. It
checks that the pathway has one inversion. It multiplies the y and z moments
at the ADC start by W and checks that each is less than 0.01 in absolute value.

**Assumptions:**

- The moments model each RF pulse as instantaneous at its center. The test does
  not model the phase that builds up during a pulse.
- The moments are checked at the ADC start only. There are no y or z gradients
  during the readout, so the moments are the same at every sample.
- 0.01 cycles across the column width is small enough to leave the echo
  signal unchanged. The test does not calculate the signal loss.

#### `test_crushers_dephase_the_other_pathways_at_adc_start`

**Checks:** At the start of each ADC, the unwanted pathways have the y moments
that the crusher and select gradient areas predict, and no z moment; the
refocusing select gradient alone is at least TBW cycles across the column
width.

**How:** The test takes the area of the refocusing select gradient on y, as
cycles across the column width. It checks that this is at least TBW. The
crusher area is 3 cycles. For each ADC in the written file, it converts the
moment of each pathway at the ADC start to cycles across the column width, and
checks that:

- the pathways are exactly "echo", "not refocused" and "refocusing FID 1";
- on y, "not refocused" has 2 crushers plus the whole select gradient, within
  0.01 cycles;
- on y, "refocusing FID 1" has 1 crusher plus half the select gradient, within
  0.01 cycles;
- on z, both pathways have less than 0.01 cycles.

**Assumptions:**

- The select gradient is symmetric about the refocusing pulse center, so half
  of its area is after the pulse center.
- The test checks that the moments have their expected values. It does not
  check that the dephasing is enough to suppress the unwanted signal.
- The dephasing is on y only. The test does not check the x moment. The
  readout sweeps x through zero, so the FID of the refocusing pulse, with no
  z moment, can pass near k = 0 on x during the ADC. Signal from outside the
  column along z is not checked.
- Stimulated echoes and pathways from more than one refocusing pulse are not
  calculated. The sequence has one refocusing pulse in each TR, but the
  pathways across TRs are not included.

#### `test_name_definition`

**Checks:** The Name definition is `vb_spin_echo_` followed by the version
name.

**How:** The test compares the Name definition with the expected text.

**Assumptions:** None.

#### `test_fov_definition`

**Checks:** The FOV definition is 128 mm along the readout, and W along the
phase-encode and slice axes.

**How:** The test compares the FOV definition with (0.128 m, W, W).

**Assumptions:**

- The scanner uses the FOV definition as the starting size for its UI scaling
  (NOSCL = 0). The effect of the definition on the scanner is not tested.

#### `test_ui_positioning_is_enabled_from_the_first_block`

**Checks:** The first block sets NOPOS, NOROT and NOSCL to 0, and the three
flags are 0 in every block of the sequence.

**How:** The test takes the labels of the first block. They must be exactly
NOPOS, NOROT and NOSCL, each set to 0, and no other labels. It evaluates the
labels in every block and checks that each flag has a value in every block and
that the value is always 0.

**Assumptions:**

- A flag that is set keeps its value until it is set again, in pypulseq and in
  the scanner's interpreter.
- With the three flags at 0, the interpreter applies the UI position, rotation
  and scaling. This behavior is not tested here.

#### `test_rf_and_adc_have_no_frequency_offset`

**Checks:** Every RF pulse and the readout ADC have zero frequency offset and
zero ppm offset.

**How:** For every block with RF, and for the ADC of the first readout block,
the test checks that the frequency offset is 0 and that the ppm offset is 0
(or not set).

**Assumptions:**

- The interpreter calculates the RF and ADC frequencies from the gradients and
  the UI position. A frequency offset in the file would add to that and move
  the column.
- Only the ADC of the first readout block is checked. The others use the same
  ADC event.

#### `test_short_te_is_rejected`

**Checks:** A TE of 5 ms is refused with an error.

**How:** The test asks for the default sequence with TE 5 ms. The build must
raise an error that says TE is too short.

**Assumptions:**

- 5 ms is well below the shortest TE of any setting. The test does not check
  the value of the shortest TE.

#### `test_narrow_bandwidth_does_not_fit_te_20ms`

**Checks:** A readout bandwidth of 50 Hz/pixel is refused at TE 20 ms.

**How:** The test asks for the default sequence with a bandwidth of
50 Hz/pixel. The ADC is then about 20 ms long. The time from the refocusing
pulse center to the echo includes half of the ADC, so it is longer than
TE/2 = 10 ms. The build must raise an error that says TE is too short.

**Assumptions:** None.

#### `test_main_writes_every_variant`

**Checks:** The `vb-spin-echo` command writes one `.seq` file for each
version, and each file has the blocks, its name, the label extension, the AVG
label of the last average, and the three UI positioning flags set to 0.

**How:** The test runs the command with a temporary output directory. For each
version it reads the file as text and checks that the text contains the
`[BLOCKS]` section, the Name definition, the LABELSET extension, a label that
sets AVG to 9, and a label that sets each of NOPOS, NOROT and NOSCL to 0.

**Assumptions:**

- This is a text search, not a parse. It depends on the way pypulseq writes
  labels (value, then name, at the end of a line).
- The files have 10 averages. The AVG value 9 shows that the last average is
  there.
- The command runs the timing check before it writes each file, so this test
  also covers that the timing check passes with 10 averages.

### 2.2 The bandwidth tool (`test_bandwidths.py`)

The bandwidth tool calculates, for each readout bandwidth, the readout timing
and the shortest TE for each column width. It uses the same events as the
sequence.

#### `test_bandwidth_table_limits`

**Checks:** The bandwidth table marks 450 Hz/pixel as over the gradient limit,
gives the shortest TEs that fit or do not fit TE 20 ms as expected, and gives
a dwell time of 7.5 µs at 260 Hz/pixel.

**How:** The test calculates the table for 50, 260, 400 and 450 Hz/pixel. It
checks that:

- the 450 Hz/pixel row has an error (its readout gradient is above
  20 mT/m);
- at 400 Hz/pixel, the shortest TE for both column widths is 20 ms or less;
- at 50 Hz/pixel, the shortest TE for the 5 mm column is more than 20 ms;
- at 260 Hz/pixel, the shortest TE for the 3 mm column is less than 20 ms;
- at 260 Hz/pixel, the dwell time is 7.5 µs.

**Assumptions:**

- The readout gradient amplitude is 256 pixels / 128 mm / ADC duration, and
  pypulseq refuses a trapezoid above the design amplitude limit. That is where
  the error comes from.
- The expected results are known outcomes, not values calculated in the test.

#### `test_shortest_te_from_table_builds_and_one_step_shorter_does_not`

**Checks:** The shortest TE that the table gives for 260 Hz/pixel and a 5 mm
column builds a sequence that passes the timing check, and a TE 20 µs shorter
is refused.

**How:** The test takes the shortest TE from the table. It builds the sequence
at that TE and runs the timing check, which must pass. It then asks for a
sequence with TE 20 µs shorter. The build must raise an error that says TE is
too short.

**Assumptions:**

- The shortest TE is rounded so that TE/2 is on the 10 µs block raster. So the
  next shorter TE is 20 µs shorter.
- Only one bandwidth and one column width are tested.

#### `test_main_prints_table`

**Checks:** The `vb-spin-echo-bandwidths` command prints a row for
100 Hz/pixel and says that 450 Hz/pixel is over the system limit.

**How:** The test runs the command with 100 and 450 and reads what it prints.
The output must contain the text "exceeds the system limit" and a row that
starts with 100 in the right-aligned bandwidth column.

**Assumptions:**

- This is a text search. It depends on the column width of the table.
- The numbers in the row are not checked.

---

## 3. Tool tests

These tests are in `tests/tools/`. They check the analysis modules that the
physics tests and `seq-report` use, mostly on small sequences with known
answers. Unless a section says otherwise, the small sequences are made with
the Prisma limits, and the vb-spin-echo sequences with the design limits.

### 3.1 Shared helpers (`test_seq_utils.py`)

#### `test_gamma_and_time_tolerance`

**Checks:** The gyromagnetic ratio is 42.576 MHz/T and the time tolerance is
1 ns.

**How:** The test compares the two shared constants with these values.

**Assumptions:** None.

#### `test_iter_blocks_start_times_and_events`

**Checks:** The block iteration gives every block in play order, with its ID,
its duration, a start time that is the sum of the durations before it, and its
events.

**How:** The test makes a sequence with three blocks: a block pulse, an x
trapezoid, and a delay. It iterates over the blocks and checks that the IDs
are in the sequence's block order. For each block it checks that the duration
is the sequence's block duration, and that the start time is exactly the sum
of the earlier durations, added one at a time. It checks that the first block
has the RF and the second has the x gradient, and that the last start time
plus the last duration is the end of the sequence.

**Assumptions:**

- The start times are compared for exact equality, not with a tolerance. This
  is correct because the test adds the durations in the same order.

#### `test_iter_blocks_empty_sequence`

**Checks:** The block iteration of an empty sequence gives no blocks.

**How:** The test iterates over a new sequence with no blocks and checks that
the result is empty.

**Assumptions:** None.

#### `test_hold_samples_keeps_uniform_shapes_unchanged`

**Checks:** An RF shape with uniform samples that fill the pulse duration is
used as it is.

**How:** The test makes a 3 ms sinc pulse. It checks that the sample times
are uniform and that the number of samples times the step is the pulse
duration. It then gets the held samples, and checks that the sample time and
the sample values are the same as the pulse's own.

**Assumptions:**

- pypulseq's sinc pulse has uniform samples that fill its duration. The test
  checks that before it tests the helper.

#### `test_hold_samples_interpolates_a_block_pulse`

**Checks:** A block pulse, which has samples only at its start and end, is
resampled on the RF raster with the correct number of samples, the correct
duration, and the correct flip angle.

**How:** The test makes a 2 ms, 60° block pulse. It checks that the pulse has
only two samples, which do not fill the duration. It gets the held samples on
the RF raster, and checks that the number of samples is the duration divided
by the raster, that the samples fill the duration, and that the sum of the
samples times the sample time is 60° as a fraction of a cycle (1/6).

**Assumptions:**

- The flip angle in cycles is the sum of B1 (Hz) × dt, which is correct for a
  pulse with constant phase.

#### `test_sample_time`

**Checks:** ADC sample i is at the ADC delay plus (i + 0.5) dwell times.

**How:** The test makes a 64-sample ADC with a 20 µs dwell. It checks the
time of sample 0, sample 32, and all samples as an array, against
delay + (i + 0.5) × dwell.

**Assumptions:**

- The Pulseq specification (section 2.6) defines the sample times this way.
  The test uses the same formula, so it checks the implementation, not the
  specification.

#### `test_slice_thickness_none_without_definition`

**Checks:** A sequence with no SliceThickness definition has no slice
thickness.

**How:** The test asks for the slice thickness of a new sequence and checks
that there is none.

**Assumptions:** None.

#### `test_slice_thickness_returns_a_float`

**Checks:** The SliceThickness definition is given back as a Python float.

**How:** The test sets SliceThickness to 4 mm and checks that the value that
comes back is 4 mm and is of type float.

**Assumptions:** None.

#### `test_on_axis_changes_channel`

**Checks:** Moving a trapezoid to another axis gives a trapezoid on that axis.

**How:** The test moves an x trapezoid to y and checks the channel of the
result.

**Assumptions:** None.

#### `test_on_axis_keeps_every_other_field`

**Checks:** Moving a trapezoid to another axis keeps every field except the
channel.

**How:** The test moves an x trapezoid to y and compares every field of the
result, except the channel, with the original.

**Assumptions:**

- A shallow copy is enough. The fields are compared for equality, not
  identity.

#### `test_on_axis_leaves_the_input_alone`

**Checks:** Moving a trapezoid to another axis does not change the original.

**How:** The test moves an x trapezoid to y. It checks that the original is
still on x and that the result is a different object.

**Assumptions:** None.

### 3.2 Bloch simulation (`test_rf_sim.py`)

The simulation calculates the Cayley-Klein parameters α and β of an RF pulse
at positions along its select gradient. Every expected value in these tests is
calculated independently: from a closed-form rotation, a Fourier sum, or free
precession. None comes from the simulation itself or from pypulseq.

**Assumptions for the whole file:**

- The magnetization starts at M0 = (0, 0, 1).
- There is no relaxation, and the gradient is constant during the pulse.

#### `test_hard_pulse_zero_gradient_flip_angle`

**Checks:** A constant RF pulse with no gradient tips the magnetization by its
flip angle, for 30°, 90° and 180°.

**How:** For each flip angle, the test makes a 1 ms pulse of 1000 samples at
the amplitude that gives that angle, and simulates it at one position with no
gradient. It checks that Mz is cos(flip angle) and |Mxy| is |sin(flip angle)|,
within 10⁻⁹.

**Assumptions:**

- On resonance, the rotation angle is 2π × B1 (Hz) × duration.

#### `test_hard_pulse_with_gradient_matches_rodrigues_rotation`

**Checks:** A constant RF pulse with a gradient rotates the magnetization
right-handed about the effective field, by the correct angle, at each
position.

**How:** The test makes a 1 ms pulse at 300 Hz with a phase of 0.3 rad, so
that the rotation axis is not on x. It simulates the pulse at five positions
along a gradient, where the off-resonance is 0, 100, 200, 300 and −250 Hz. For
each position it calculates the effective field (B1 real part, B1 imaginary
part, off-resonance), and rotates M0 about that field with Rodrigues' rotation
formula, by the field magnitude times the duration. The simulated Mx, My and
Mz must be equal to the rotated vector within 10⁻⁹.

**Assumptions:**

- The effective field is constant during the pulse, so one rotation is exact.
- This test fixes the sign convention: a simulation that rotates in the other
  direction fails it.

#### `test_small_flip_angle_matches_fourier_prediction`

**Checks:** For a 5° pulse, the simulated |Mxy| profile is the Fourier
transform of the RF shape.

**How:** The test makes a 4 ms, Hann-windowed sinc pulse with a
time-bandwidth product of 4, scaled to 5°. It sets the gradient for a 5 mm
nominal thickness and simulates |Mxy| at 201 positions from −10 mm to +10 mm.
The small-flip-angle prediction at each position is |2π dt Σ B1(t) e^(i 2π G x
t)|. The simulation must be equal to the prediction within 2 % of the profile
maximum.

**Assumptions:**

- At 5°, the small-flip-angle approximation is accurate to better than 2 %.

#### `test_magnetization_and_crushed_echo_definitions`

**Checks:** Mxy is 2 conj(α) β, Mz is |α|² − |β|², and the crushed echo
profile is |β|².

**How:** The test takes two arbitrary pairs of α and β and compares the three
results with these formulas.

**Assumptions:**

- These are the standard formulas for M0 = (0, 0, 1). The test checks that the
  code uses them, not that they are correct.

#### `test_precess_sign_matches_free_precession_in_cayley_klein`

**Checks:** Adding free precession after a pulse gives the same Mxy as
simulating the same time with zero RF, and the opposite sign does not.

**How:** The test simulates a 70° pulse with a gradient at 13 positions. It
also simulates the same pulse followed by 500 samples of zero RF under the
same gradient. It adds free precession for the area of those 500 samples to
the first result. That must be equal to the second result within 10⁻⁹. Free
precession with the negated area must differ from it by more than 10⁻³.

**Assumptions:**

- The area of the free precession is large enough (up to about 0.94 rad of
  phase) that the wrong sign gives a clear difference.

#### `test_magnetization_has_unit_length_for_random_pulses`

**Checks:** For random pulses and gradients, the simulated magnetization
always has length 1.

**How:** With a fixed random seed, the test makes five pulses of random length
with random complex samples and a random gradient. For each, it simulates 21
positions and checks that |Mxy|² + Mz² is 1 within 10⁻⁹.

**Assumptions:**

- Length 1 is necessary but not enough: a simulation with a wrong rotation can
  keep the length. The other tests check the rotation.

### 3.3 Profile numbers (`test_profile_metrics.py`)

These tests use synthetic 1-D profiles on a symmetric grid of positions, with
known shapes: a rectangle, a trapezoid, a triangle, a cosine ripple, a spike
and a linear phase. The expected values come from the shapes, not from the
functions under test.

The profile numbers are defined as follows:

- **FWHM**: the distance between the outermost positions where the profile is
  at or above half its maximum.
- **Edge width**: the mean of the left and right distances from the 10 % point
  to the 90 % point.
- **Passband ripple**: (maximum − minimum) / maximum, over |x| ≤ 0.4 × the
  nominal thickness.
- **Stopband level**: the maximum over |x| ≥ the nominal thickness, divided by
  the maximum of the whole profile.
- **Residual phase**: the peak-to-peak unwrapped phase over |x| ≤ 0.4 × the
  nominal thickness.

**Assumptions for the whole file:**

- All numbers are measured on the sample grid, with no interpolation. So they
  are accurate only to about one sample step.
- The passband is |x| ≤ 0.4 × nominal and the stopband is |x| ≥ nominal. These
  regions are fixed choices, not derived from the pulse.

#### `test_rectangle_edge_width_is_zero`

**Checks:** A rectangular profile has an edge width of 0.

**How:** The test makes a rectangle of value 1 for |x| ≤ 6 mm and 0 outside.
The 10 % and 90 % points are at the same positions, so the edge width must be
0.

**Assumptions:** None.

#### `test_rectangle_passband_ripple_is_zero`

**Checks:** A rectangular profile that is wider than the passband has a
passband ripple of 0.

**How:** The test makes the same 12 mm rectangle and a nominal thickness of
10 mm. The passband (|x| ≤ 4 mm) is all 1, so the ripple must be 0.

**Assumptions:** None.

#### `test_rectangle_stopband_level_is_zero`

**Checks:** A rectangular profile that is narrower than the nominal thickness
on each side has a stopband level of 0.

**How:** The test makes the same rectangle (|x| ≤ 6 mm) and a nominal
thickness of 10 mm. The stopband (|x| ≥ 10 mm) is all 0, so the level must
be 0.

**Assumptions:** None.

#### `test_rectangle_fwhm_equals_width`

**Checks:** The FWHM of a rectangle is its width.

**How:** The test makes a rectangle for |x| ≤ 5 mm, with 5 mm an exact
multiple of the grid step. The FWHM must be 10 mm.

**Assumptions:**

- The edges of the rectangle are on grid points. Otherwise the FWHM is off by
  up to one step.

#### `test_trapezoid_edge_width_matches_ramp`

**Checks:** The edge width of a trapezoid profile is 80 % of its ramp width.

**How:** The test makes a profile with a flat top for |x| ≤ 3 mm and linear
edges 4 mm wide. On a linear edge, the distance from 10 % to 90 % is 0.8 ×
the ramp width. The edge width must be 3.2 mm within one grid step.

**Assumptions:** None.

#### `test_passband_ripple_known_cosine`

**Checks:** The passband ripple of a cosine ripple is (maximum − minimum) /
maximum.

**How:** The test makes the profile 1 + 0.1 cos(kx), with k chosen so that the
cosine is +1 at x = 0 and −1 exactly at the passband edges. The maximum in the
passband is 1.1 and the minimum is 0.9. The ripple must be 0.2 / 1.1 within
10⁻⁶.

**Assumptions:**

- The passband edges are on grid points, so the minimum is sampled.

#### `test_stopband_level_known_spike`

**Checks:** The stopband level is the height of a spike in the stopband,
relative to the profile maximum.

**How:** The test makes a rectangle of value 1 inside the nominal thickness,
and a spike of 0.2 at x = 7 mm, which is in the stopband for a 5 mm nominal
thickness. The stopband level must be 0.2.

**Assumptions:** None.

#### `test_phase_peak_to_peak_linear_phase`

**Checks:** The residual phase of a linear phase that wraps several times is
the full unwrapped range.

**How:** The test makes Mxy = e^(i s x), with s = 2000 rad/m, over the
passband of a 10 mm nominal thickness. The phase range is s × 8 mm = 16 rad,
which wraps more than twice. The result must be 16 rad within a relative
10⁻⁶.

**Assumptions:**

- The phase changes by less than π between samples (0.2 rad here), so
  unwrapping is correct.

#### `test_phase_peak_to_peak_constant_phase_is_zero`

**Checks:** A constant phase has a residual phase of 0.

**How:** The test makes Mxy with a constant phase of 0.7 rad. The result must
be 0.

**Assumptions:** None.

#### `test_passband_ripple_empty_region_raises`

**Checks:** The passband ripple raises an error when no sample is in the
passband.

**How:** The test uses positions 1, 2 and 3 m and a nominal thickness of
1 mm, so no position is within 0.4 mm of 0. The calculation must raise an
error.

**Assumptions:** None.

#### `test_stopband_level_empty_region_raises`

**Checks:** The stopband level raises an error when no sample is in the
stopband.

**How:** The test uses positions within 1 mm of 0 and a nominal thickness of
10 m, so no position is in the stopband. The calculation must raise an error.

**Assumptions:** None.

#### `test_phase_peak_to_peak_empty_region_raises`

**Checks:** The residual phase raises an error when no sample is in the
passband.

**How:** The same as for the passband ripple, with Mxy values. The
calculation must raise an error.

**Assumptions:** None.

#### `test_fwhm_triangle_known_width`

**Checks:** The FWHM of a triangle is half its base width.

**How:** The test makes a triangle with a 20 mm base. The FWHM must be 10 mm
within two grid steps.

**Assumptions:** None.

### 3.4 Pathway moments (`test_moments.py`)

The moment calculation integrates the gradient waveforms exactly, as
piecewise-linear functions. For each ADC it gives the moment of each coherence
pathway at the ADC start and at each sample. A pathway starts at the center of
the last excitation pulse before the ADC. Each refocusing pulse between that
excitation and the ADC inverts the moment accumulated before its center.

Most tests use a readout with 64 samples, a 20 µs dwell, and sample 32 at the
center of the flat top, with the design limits. The synthetic sequences are in
`tests/tools/synthetic.py`, which the report tests also use.

**Assumptions for the whole file:**

- RF pulses act instantly at their centers. The dephasing during a pulse is
  not modeled.
- Only RF pulses marked as excitation or refocusing count.
- Stimulated echoes and the other pathways of more than one refocusing pulse
  are not calculated.

#### `test_cumulative_area_of_a_trapezoid`

**Checks:** The cumulative area of a piecewise-linear trapezoid is correct
before, on, between and after its points.

**How:** The test uses a trapezoid with points at 0, 1, 2 and 3 s and values
0, 2, 2 and 0. It checks the area at −1 s (0), 0.5 s (0.25, on the ramp),
1.5 s (2), 2.5 s (3.75, on the ramp) and 4 s (4, after the end).

**Assumptions:**

- The gradient is zero before its first point and after its last point.

#### `test_cumulative_area_with_a_step`

**Checks:** The cumulative area is correct for a gradient with a step, where
two points have the same time.

**How:** The test uses points at 0, 1, 1 and 2 s with values 1, 1, 3 and 3.
The area at 1.5 s must be 1 + 1.5 = 2.5.

**Assumptions:** None.

#### `test_zero_crossing`

**Checks:** The zero crossing is the first position where the values reach
zero, interpolated linearly, or none.

**How:** The test checks four cases: a sign change between −1 and 1 at index
1.5, an exact zero at index 1, no zero, and two zeros at the start (index 0).

**Assumptions:** None.

#### `test_gradient_echo`

**Checks:** For a gradient echo, there is only the echo pathway, its readout
moment crosses zero at the planned sample, it increases by one readout step
for each sample, and its moment at the ADC start is correct.

**How:** The test makes an excitation block pulse, an x prephaser with the
negative of the readout area up to sample 32, and the readout. It checks that
there is one ADC, in block 3, with only the echo pathway. The x moment must
cross zero at sample 32, and increase by the readout amplitude times the dwell
time between samples. At the ADC start, the moment must be minus the readout
amplitude times 32.5 dwell times on x, and 0 on y and z.

**Assumptions:**

- The ADC delay is rounded to 1 µs. The prephaser area is calculated from the
  rounded delay, so the zero crossing is exact.

#### `test_moment_starts_at_the_rf_center`

**Checks:** A pathway starts at the center of the excitation pulse, not at its
start.

**How:** The test makes a 3 ms sinc excitation with its select gradient on z
and pypulseq's slice rephaser, then an ADC. pypulseq's rephaser cancels only
the select gradient area after the pulse center. The z moment at the ADC start
must be 0 within 10⁻³ /m, and the select gradient area must not be 0.

**Assumptions:**

- pypulseq's slice rephaser has minus the select gradient area after the
  pulse center. If the pathway started at the pulse start, the z moment would
  be about half the flat-top area of the select gradient.

#### `test_balanced_spin_echo`

**Checks:** For a spin echo with equal crushers, the echo pathway is refocused
on all axes, and the "not refocused" and "refocusing FID 1" pathways have the
crusher moments.

**How:** The test makes an excitation block pulse, an x prephaser (with the
same sign as the readout), a 3-cycle y crusher, a refocusing block pulse,
another 3-cycle y crusher, and the readout. Cycles are across a 5 mm width. It
checks that:

- the pathways are "echo", "not refocused" and "refocusing FID 1";
- the echo x moment crosses zero at sample 32, and the echo has one inversion;
- at the ADC start, on y and z, the echo has 0 cycles, "not refocused" has 6
  and 0, and "refocusing FID 1" has 3 and 0.

**Assumptions:**

- Block pulses have no select gradient, so only the crushers are on y.

#### `test_unequal_crushers_leave_a_moment_on_the_echo`

**Checks:** When the second crusher is smaller than the first, the echo keeps
the difference as a y moment.

**How:** The test makes the same spin echo with 2.5 cycles in the second
crusher. At the ADC start, the echo must have −0.5 cycles on y, and "not
refocused" must have 5.5.

**Assumptions:** None.

#### `test_short_prephaser_moves_the_echo_earlier`

**Checks:** A prephaser with 90 % of the planned area moves the echo earlier by
the expected number of samples.

**How:** The test makes the same spin echo with the prephaser at 90 % of its
area. The missing 10 % of the area, divided by the readout area in one dwell
time, is the shift in samples. The test checks that the shift is more than one
sample, and that the zero crossing of the echo x moment is at 32 minus the
shift.

**Assumptions:**

- The refocusing pulse inverts the prephaser moment, so a smaller prephaser
  makes the echo earlier.

#### `test_prephaser_position_sets_the_readout_moment_of_each_pathway`

**Checks:** The readout prephaser before the refocusing pulse, or after it with
the opposite sign, puts the echo on sample 32. Only the prephaser after the
refocusing pulse also puts the other two pathways at 0 on x at sample 32.

**How:** The test makes the spin echo of `test_balanced_spin_echo` two times:
with the prephaser before the refocusing pulse, and with the prephaser after
the second crusher, with the opposite sign. B is the readout area from the
readout start to sample 32. For each sequence, the echo x moment must cross
zero at sample 32. At sample 32, the x moments must be:

- Prephaser before: echo 0, "not refocused" 2B, "refocusing FID 1" B.
- Prephaser after: 0 for all three pathways.

**Assumptions:**

- The refocusing pulse inverts the prephaser moment only when the prephaser is
  before it.

#### `test_echo_pathway_matches_calculate_kspace`

**Checks:** For vb-spin-echo, the echo pathway moments at every ADC sample are
equal to pypulseq's k-space positions.

**How:** The test builds the default vb-spin-echo with 2 averages. It
calculates the pathway moments and checks that there are two ADCs. It joins
the echo moments of all samples and compares them with pypulseq's k-space
positions on x, y and z, within 10⁻³ /m.

**Assumptions:**

- pypulseq's k-space calculation is correct. The two methods are independent,
  so agreement makes an error in either one unlikely.

#### `test_adc_before_any_excitation`

**Checks:** An ADC with no excitation before it has no pathways.

**How:** The test makes a sequence with an ADC and then an excitation. The one
ADC must have no pathways.

**Assumptions:** None.

#### `test_no_adc`

**Checks:** A sequence without an ADC gives no results.

**How:** The test makes a sequence with only an excitation. The result must be
empty.

**Assumptions:** None.

### 3.5 RF pulse profiles (`test_rf_profiles.py`)

The pulse profile analysis finds each unique RF pulse (one combination of RF
and gradient events), finds its select gradient, runs a Bloch simulation from
−2W to +2W at 401 positions, and calculates the profile numbers of section
3.3. For an excitation pulse it also adds the precession under the slice
rephaser and gives the residual phase.

The vb-spin-echo tests run for two versions, 5 mm and 3 mm at 260 Hz/pixel,
with 2 averages.

#### `test_spin_echo_has_one_excitation_and_one_refocusing_pulse`

**Checks:** vb-spin-echo has two unique pulses, a 90° excitation on z and a
180° refocusing pulse on y, each used in both averages, each with a profile
and all profile numbers, and each simulated over ±2W.

**How:** The test runs the analysis on the version. It checks that:

- the uses are excitation then refocusing, and the axes are z then y;
- each pulse is in 2 blocks, has a profile, has W as its nominal thickness,
  and has the FWHM, edge width, passband ripple and stopband level;
- the flip angles are 90° and 180° within 0.5°;
- the excitation has |Mxy|, Mz and phase profiles, and the refocusing pulse
  has a |β|² profile;
- the excitation has 401 positions and the last one is 2W.

**Assumptions:**

- The flip angle is 2π × |Σ B1 dt|. That is correct for a pulse with constant
  phase, such as these real-valued SLR pulses.

#### `test_unique_pulses_keep_block_order`

**Checks:** The unique pulses are listed in the order of their first block,
and each group has only blocks with the same pulse use.

**How:** The test finds the unique pulses of the version. There must be two
groups. The first block of the first group must be before the first block of
the second group. Every block in the first group must be an excitation, and
every block in the second a refocusing pulse.

**Assumptions:** None.

#### `test_rephaser_area_is_half_the_flat_top_area`

**Checks:** The rephaser area after the excitation is minus half the area of
the select gradient flat top, and the refocusing pulse has no rephaser area.

**How:** The test takes the select gradient of the excitation. The rephaser
area is the area on z from the end of the RF to the end of the next block:
the fall ramp of the select gradient plus the slice rephaser. It must be
−0.5 × amplitude × flat time, within a relative 10⁻⁶. The pulse profile must
have the same rephaser area, and the refocusing pulse must have none.

**Assumptions:**

- The RF fills the whole flat top, and pypulseq's slice rephaser has minus
  the area from the pulse center to the end of the fall ramp. The ramp
  cancels, and half the flat top is left.

#### `test_residual_phase_after_rephaser`

**Checks:** After the rephaser, the excitation has less than 0.2 rad of
residual phase, its center phase is −π/2, the plotted phase is 0 at the center
and less than 0.2 rad in the passband, and a rephaser with the wrong sign
gives more than 10 rad.

**How:** The test takes the excitation profile. It checks that the residual
phase is less than 0.2 rad and the center phase is −π/2 within 10⁻³ rad. It
checks that the plotted phase, which is relative to the center, is 0 at the
center and less than 0.2 rad everywhere with |x| ≤ 0.4W. It then runs its own
Bloch simulation of the pulse and adds precession with the negated rephaser
area. The residual phase of that must be more than 10 rad.

**Assumptions:**

- A 90° pulse about +x tips M0 to −y, which is a phase of −π/2. This is the
  sign convention of the simulation (section 3.2).
- The wrong-sign check shows that the rephaser sign matters here. It does not
  test every possible error.

#### `test_block_pulse_without_gradient`

**Checks:** A block pulse without a gradient has no profile, with the reason
"no select gradient", and has the correct flip angle, peak B1 and RF energy.

**How:** The test makes a sequence with one 2 ms, 60° block pulse. The pulse
must have the reason "no select gradient", no axis, no profiles, no numbers
and no positions. Its flip angle must be 60° within 0.1°. A 60° pulse in 2 ms
has B1 = (1/6 cycle) / 2 ms = 1 / 12 ms in Hz, which the test converts to µT
with the gyromagnetic ratio. The peak B1 must be that value, and the RF energy
must be B1² × 2 ms, both within a relative 10⁻³.

**Assumptions:** None.

#### `test_gradients_on_two_axes`

**Checks:** A pulse with gradients on two axes has no profile, with the reason
"select gradient on more than one axis".

**How:** The test plays a 90° sinc pulse with its select gradient on z and a
copy of it on x. The pulse must have that reason, no profiles and no numbers,
and a flip angle of 90° within 0.5°.

**Assumptions:** None.

#### `test_zero_amplitude_gradient_is_not_a_select_gradient`

**Checks:** A gradient with zero amplitude does not count as a select
gradient.

**How:** The test plays a block pulse with a zero-amplitude trapezoid on x.
The pulse must have the reason "no select gradient" and no axis.

**Assumptions:** None.

#### `test_rf_longer_than_flat_top`

**Checks:** A pulse that is longer than the flat top of its select gradient
has no profile, with the reason "RF is not inside the flat top of the select
gradient".

**How:** The test plays a 3 ms sinc pulse with a z trapezoid that has only a
1 ms flat top. The pulse must have axis z, that reason, no profiles and no
numbers.

**Assumptions:**

- The simulation holds the gradient constant during the RF. So a pulse on a
  ramp is refused, not simulated with the wrong gradient.

#### `test_sinc_without_slice_thickness_definition`

**Checks:** Without a SliceThickness definition, a sinc excitation still gets
a profile, the FWHM and the edge width, but not the numbers that need a
nominal thickness, and a note says why.

**How:** The test makes a 4 mm sinc excitation with its rephaser and no
SliceThickness definition. The pulse must have a profile on z, no nominal
thickness, and the note "no SliceThickness definition". It must have the FWHM
and edge width, and not the passband ripple, stopband level or residual phase.
The FWHM must be within 15 % of 4 mm. There must be |Mxy|, Mz and phase
profiles at 401 positions.

**Assumptions:**

- Without a nominal thickness, the simulation range comes from the FWHM of the
  RF spectrum. That estimate is close only for small flip angles, but it is
  used only to choose the range.
- The 15 % tolerance allows for the difference between the nominal and the
  simulated width of a short sinc pulse.

#### `test_identical_rf_blocks_are_one_pulse`

**Checks:** Blocks with the same RF and gradient events are one unique pulse,
and different pulses are different unique pulses.

**How:** The test makes blocks in this order: a 90° block pulse, a delay, a
180° block pulse, and the 90° pulse again. The unique pulses must be blocks
(1, 4) and block (3). The pulse profiles must have the same groups, with flip
angles 90° and 180°.

**Assumptions:**

- pypulseq gives the same event ID to identical events.

### 3.6 Column cross-section (`test_column.py`)

The column cross-section combines the first excitation profile (|Mxy|) with
the first refocusing profile (|β|²) on a different axis, from section 3.5. The
vb-spin-echo tests run for two versions, 5 mm and 3 mm at 260 Hz/pixel, with
10 averages.

**Assumptions for the whole file:**

- The 2-D cross-section is the product of the two 1-D profiles. This is
  correct when the two pulses act on independent axes, with no off-resonance.

#### `test_column_selects_excitation_z_and_refocusing_y`

**Checks:** For vb-spin-echo, the cross-section uses the excitation on z and
the refocusing pulse on y, with W as the nominal thickness.

**How:** The test checks that there is no reason (the cross-section exists),
that the nominal thickness is W, and the axis and use of each of the two
profiles.

**Assumptions:** None.

#### `test_half_width_is_twice_the_nominal_thickness`

**Checks:** The simulated area extends to ±2W on each axis.

**How:** The test checks that the half-width of the area is 2W.

**Assumptions:** None.

#### `test_signal_fraction_matches_direct_2d_sum`

**Checks:** The signal fraction inside the W × W square is equal to a direct
sum over the 2-D map, and is between 0 and 1.

**How:** The test makes the 2-D map as the outer product of the excitation and
refocusing profiles. It adds the map inside |x| ≤ W/2 on both axes and divides
by the sum of the whole map. The signal fraction must be equal to that within
a relative 10⁻¹², and between 0 and 1.

**Assumptions:**

- The signal fraction is calculated as the product of the fractions of the
  two 1-D profiles. For a product map, that is the same as the 2-D sum. The
  test checks this identity, not the physics of the map.
- The fraction is relative to the signal in the simulated area (±2W), not in
  the whole object.

#### `test_center_signal_matches_profile_product_at_center`

**Checks:** The signal at the center is the product of the two profiles at
position 0.

**How:** The test takes the middle position of each profile and checks that
it is 0. The center signal must be the product of the two profile values
there.

**Assumptions:**

- With 401 positions on a symmetric range, the middle position is exactly 0.

#### `test_only_excitation_pulse_gives_no_refocusing_reason`

**Checks:** A sequence with only an excitation pulse has no cross-section,
with the reason "no refocusing pulse with a profile on a different axis".

**How:** The test makes a sinc excitation with its rephaser and a
SliceThickness of 4 mm. The result must have that reason, a nominal thickness
of 4 mm, and no other values.

**Assumptions:** None.

#### `test_excitation_and_refocusing_on_same_axis_gives_no_refocusing_reason`

**Checks:** A refocusing pulse on the same axis as the excitation does not
make a cross-section.

**How:** The test makes a sinc excitation and a sinc refocusing pulse, both
on z. The result must have the reason "no refocusing pulse with a profile on
a different axis" and no values.

**Assumptions:** None.

#### `test_no_slice_thickness_definition_gives_that_reason`

**Checks:** Without a SliceThickness definition there is no cross-section,
with the reason "no SliceThickness definition".

**How:** The test makes an excitation on z and a refocusing pulse on y, with
no SliceThickness definition. The result must have that reason, no nominal
thickness, and no values.

**Assumptions:** None.

#### `test_only_refocusing_pulse_gives_no_excitation_reason`

**Checks:** A sequence with only a refocusing pulse has no cross-section, with
the reason "no excitation pulse with a profile".

**How:** The test makes a sinc refocusing pulse with a SliceThickness of
4 mm. The result must have that reason, a nominal thickness of 4 mm, and no
other values.

**Assumptions:** None.

### 3.7 RF exposure (`test_rf_exposure.py`)

The RF exposure is calculated from the RF amplitudes only: the number of
pulses, the peak B1, ∫B1² dt, B1+rms over the sequence, and the highest B1+rms
in any 10 s window. The sequence is taken as one period that repeats.

The tests use a train of 1 ms, 90° block pulses, each followed by a delay. One
pulse has B1 = (1/4 cycle) / 1 ms, converted to µT, and ∫B1² dt = B1² × 1 ms.

**Assumptions for the whole file:**

- The values do not depend on the scanner, the transmit coil or the patient.
  They are not SAR, and no test compares them with a SAR or B1+rms limit.
- Each RF sample counts at its start time for the window calculation.

#### `test_block_pulse_train`

**Checks:** For two pulses in 20 s, the number of pulses, duration, peak B1,
peak block, RF energy and B1+rms are correct.

**How:** The test makes two pulses, followed by delays of 3 s and 17 s. It
checks that there are 2 pulses, the duration is 20 s within 10 ms, the peak B1
is the B1 of one pulse, the peak is in block 1, the energy is twice the energy
of one pulse, and B1+rms is √(energy / duration).

**Assumptions:**

- The duration also includes the pulses and their dead times, so it is a
  little more than 20 s. The 10 ms tolerance allows that.

#### `test_highest_window`

**Checks:** The highest 10 s window holds the right number of pulses, also
when the window wraps into the next repetition.

**How:** The test runs three cases with two pulses. For each, the B1+rms of
the highest window must be √(pulses in the window × energy of one pulse /
10 s):

- delays 3 s and 17 s: both pulses are in one window;
- delays 15 s and 5 s: the window from the second pulse wraps into the next
  repetition and holds the first pulse again, so 2 pulses;
- delays 11 s and 11 s: the pulses are more than 10 s apart both ways, so
  1 pulse.

**Assumptions:**

- The sequence repeats with no gap between repetitions.

#### `test_short_sequence_window`

**Checks:** For a sequence shorter than the window, the highest window holds
all the whole repetitions that fit, plus the pulse in the remaining part.

**How:** The test makes one pulse followed by a 0.3 s delay. 33 whole
repetitions fit in 10 s, and the remaining part (about 60 ms) can hold one
more pulse. The window B1+rms must be √(34 × energy of one pulse / 10 s), and
more than the B1+rms over the sequence.

**Assumptions:** None.

#### `test_no_rf`

**Checks:** A sequence without RF has zero pulses, no peak block, and zero
energy and B1+rms.

**How:** The test makes a sequence with a 1 s delay and checks each value.

**Assumptions:** None.

### 3.8 Gradient spectrum (`test_grad_spectrum.py`)

The spectrum is calculated as in pypulseq: 50 ms Hann windows with 50 %
overlap, the magnitude spectrum of each window, and the maximum over windows.
Here the gradients are sampled to the end of the sequence, with half a window
of zeros added at each end. The RSS spectrum is the root-sum-of-squares of the
three axes in each window, then the maximum over windows. The acoustic
resonance bands of the MAGNETOM Prisma gradient coil are 590 ± 50 Hz and
1140 ± 110 Hz.

Several tests use a 1 mT/m sine on x. On a frequency bin, a Hann window gives
an amplitude spectral density of (A/2) × Σw / √(fs × Σw²). With 5000 samples
at 100 kHz, that is the expected peak for A = 1 mT/m.

**Assumptions for the whole file:**

- The resonance bands are published values for one Prisma gradient coil, not
  read from a scanner's `.asc` file.
- The test sine frequencies (300 Hz and 600 Hz) are exactly on frequency bins,
  and each window holds a whole number of cycles. So there is no scalloping
  loss, and the peak is the full value.
- No test sets a limit on the spectrum in a resonance band for vb-spin-echo.

#### `test_prisma_resonances`

**Checks:** The resonance bands are 540–640 Hz and 1030–1250 Hz.

**How:** The test compares the low and high edge of each band with these
values.

**Assumptions:** None.

#### `test_spin_echo_spectrum`

**Checks:** For vb-spin-echo, the spectrum runs from 0 to 2 kHz, each axis has
a non-zero spectrum, the RSS is at least each axis at every frequency, and the
largest RSS value in each band is inside that band and is less than the
largest RSS value overall.

**How:** The test calculates the spectrum of the default vb-spin-echo (10
averages). It checks that there is no reason, that the frequencies start at 0
and end at 2 kHz, and that there are x, y and z spectra. Each axis spectrum
must have the same length as the frequencies and a maximum above 0, and the
RSS must be at least that axis at every frequency. There must be a band peak
for each resonance, at a frequency inside the band, with a value relative to
the overall peak of at least 0 and less than 1.

**Assumptions:**

- A relative value less than 1 means that the largest RSS value is not in a
  band. It does not mean that the value in the band is small.

#### `test_sine_in_the_first_band`

**Checks:** A 600 Hz sine gives an RSS peak at 600 Hz with the expected
amplitude, the first band holds the overall peak, and less than 5 % leaks into
the second band.

**How:** The test makes a 0.5 s, 1 mT/m, 600 Hz sine on x. The RSS peak must
be at 600 Hz, with a value within 1 % of the expected peak. The first band's
relative value must be 1. The second band's must be less than 0.05.

**Assumptions:**

- The windows that hold the abrupt start and end of the sine leak about 1 %
  into the second band.

#### `test_sine_outside_the_bands`

**Checks:** A 300 Hz sine puts less than 5 % of the peak in each band.

**How:** The test makes a 300 Hz sine and checks that both band values
relative to the peak are less than 0.05.

**Assumptions:**

- The abrupt start and end of the sine leak about 2 % into the bands.

#### `test_short_sequence_is_padded_to_one_window`

**Checks:** A sequence shorter than one window still has a spectrum, with its
peak at the sine frequency.

**How:** The test makes a 20 ms, 600 Hz sine. There must be no reason, and the
RSS peak must be within 20 Hz of 600 Hz.

**Assumptions:**

- A 20 ms sine has a wide spectral peak, so the tolerance is wider than one
  frequency bin.

#### `test_gradients_at_the_end_are_not_attenuated`

**Checks:** A sine at the end of the sequence has its full amplitude in the
spectrum.

**How:** The test makes a sequence with 440 ms of no gradient and then 60 ms
of a 600 Hz sine, so the last sample is at the end of the sequence. The RSS
peak must be within 2 % of the expected peak.

**Assumptions:**

- The sine is 60 ms long, so at least one 50 ms window is fully inside it and
  the full amplitude is expected. The test fails if the gradient samples near
  the end of the sequence are lost, or are only at the edge of a window.

#### `test_no_gradients`

**Checks:** A sequence without gradients has no spectrum, with the reason
"no gradients", and no band values.

**How:** The test makes a sequence with only a block pulse and checks the
reason and the band values.

**Assumptions:** None.

### 3.9 PNS prediction (`test_pns.py`)

The PNS prediction runs pypulseq's SAFE model. Without a gradient `.asc`
file, it uses pypulseq's example hardware, which is not a real scanner.

The real `.asc` files are confidential, so the tests write a test `.asc` file
with the PNS parameters of pypulseq's example hardware. The stimulation limits
and thresholds in it can be multiplied by a scale factor. The test file can
also have the layout of a scanner file: a main file with an `ASCCONV` block,
CRLF line ends and the name in `asCOMP[0].tName`, which includes a
`_GSWD_SAFETY.asc` file with the PNS parameters under `GradPatSup.Phys.PNS`.

The vb-spin-echo tests use the default version with one TR.

**Assumptions for the whole file:**

- pypulseq's SAFE model is correct. No test compares it with a published
  result or with a scanner.
- No test uses the parameters of a real scanner. A PNS value for vb-spin-echo
  on the scanner is not tested.

#### `test_example_hardware_for_spin_echo`

**Checks:** For vb-spin-echo on the example hardware, the prediction is below
the stimulation limit, is highest on y, has one curve for each axis, and has a
peak time inside the sequence.

**How:** The test runs the prediction without an `.asc` file. It checks that
there is no reason, that the hardware is the example hardware, and that there
is no `.asc` file name. It checks that the axes are x, y and z, and that the
peak is more than 0 and less than 1 (100 % of the limit). The axis with the
highest peak must be y, where the crushers are. Each axis curve must have the
same length as the all-axes curve, and the all-axes curve must be at least
each axis curve at every time. The peak time must be inside the time range.

**Assumptions:**

- The all-axes value is the root-sum-of-squares of the axes, so it is at least
  each axis.
- "Below the limit" is for the example hardware only.

#### `test_asc_file_with_the_example_parameters`

**Checks:** An `.asc` file with the example hardware's parameters gives the
same prediction as the example hardware, and the file's hardware name and
file name.

**How:** The test writes a test `.asc` file with scale factor 1 and runs the
prediction with it. There must be no reason, the hardware name must be the
name in the file, and the file name must be the name of the file. The
all-axes curve must be equal to the example hardware curve within a relative
10⁻⁹.

**Assumptions:**

- The test file has only the fields that pypulseq's `.asc` reader needs for
  PNS. A real file has many more fields, in the same format.

#### `test_asc_file_that_includes_the_pns_parameters`

**Checks:** A main `.asc` file that includes the PNS parameters from a second
file with `$INCLUDE` gives the same prediction as the example hardware, and
the hardware name in `asCOMP[0].tName`.

**How:** The test writes a test `.asc` file with the scanner layout and scale
factor 1, and runs the prediction with the main file. There must be no reason,
the hardware name must be the name in the main file, and the file name must be
the name of the main file. The all-axes curve must be equal to the example
hardware curve within a relative 10⁻⁹.

**Assumptions:**

- The layout is the layout of the `MP_GradSys_K2309_2250V_951A_XR_AS82.asc`
  files from the XA60 IDEA installation: the `$INCLUDE` line names a file in
  the same directory, without quotes. Other software versions are not tested.

#### `test_asc_file_with_a_missing_include`

**Checks:** When a file that `$INCLUDE` names is not there, reading the `.asc`
file stops with an error that names both files.

**How:** The test writes a test `.asc` file with the scanner layout, deletes
the `_GSWD_SAFETY.asc` file, and reads the main file. It must raise
`FileNotFoundError` with a message that has the main file name and the
included file name.

**Assumptions:** None.

#### `test_included_fields_replace_fields_with_the_same_name`

**Checks:** The fields of an included file are merged into the fields of the
main file, and a field in both files gets the value of the included file.

**How:** The test writes a main file with `a.b[0] = 1`, `a.b[1] = 2`,
`c = "old"` and a `$INCLUDE` line, and an included file with `a.b[1] = 3` and
`c = "new"`. The fields read must be `a.b[0] = 1`, `a.b[1] = 3` and
`c = "new"`.

**Assumptions:**

- In the real files, the `$INCLUDE` line is the last field of the main file,
  so the included values are the last values, as in the file order. A field
  after a `$INCLUDE` line that is also in the included file is not tested.

#### `test_hardware_name`

**Checks:** The hardware name comes from `asCOMP[0].tName` (a scanner file) or
`asCOMP.tName`, and is "unknown" without either.

**How:** The test gives the name function the fields for each of the three
cases and checks the name.

**Assumptions:** None.

#### `test_prediction_scales_with_the_stimulation_limit`

**Checks:** A stimulation limit 10 times lower gives a prediction 10 times
higher, above the limit.

**How:** The test writes a test `.asc` file with scale factor 0.1 and runs the
prediction. The peak must be 10 times the example hardware peak within a
relative 10⁻⁹, and more than 1.

**Assumptions:**

- In the SAFE model, the prediction is inversely proportional to the
  stimulation limit.

#### `test_peak_time_is_the_first_sample_at_the_peak_within_rounding`

**Checks:** The peak time is the first sample within a relative 10⁻⁶ of the
peak, and a real, larger increase moves it.

**How:** The test makes a prediction by hand with five samples. Sample 1 is
0.5 × (1 − 10⁻¹²) and sample 3 is 0.5. The peak must be 0.5 and the peak time
must be sample 1. The test then sets sample 3 to 0.5 × (1 + 10⁻³). The peak
time must be sample 3.

**Assumptions:**

- Identical TRs give PNS values that differ only by rounding. The tolerance
  puts the peak in the first of them.

#### `test_no_gradients`

**Checks:** A sequence without gradients has no prediction, with the reason
"no gradients", a peak of 0 and no peak time.

**How:** The test makes a sequence with only a delay and checks the reason,
the hardware name, the peak and the peak time.

**Assumptions:** None.

### 3.10 The HTML report (`test_report.py`)

`seq-report` writes one HTML file with these cards, in this order: timing
check, RF exposure, sequence diagram, gradient spectrum, PNS prediction, RF
pulse profiles, column cross-section, coherence pathways, definitions and
block table. The page has a JSON copy of its data in a script element, which
the page's script reads to draw the charts.

Most tests use the default vb-spin-echo (5 mm, 260 Hz/pixel) with one TR, so
that the PNS prediction is fast. The tests at the end of this section use the
whole file (10 averages).

The pathway data tests use the synthetic sequences from
`tests/tools/synthetic.py` (section 3.4), so a change to `spin_echo.py` does
not change them.

**Assumptions for the whole file:**

- The tests read the HTML as text and search for exact strings, or cut the
  page between two known strings to find a card. A change to the wording or
  the markup can fail a test when the report is still correct.
- pytest does not run the page's script. Section 3.11 tests the pure chart
  functions in Node.js. No test checks that the charts draw, that the
  buttons work, or how the page looks in a browser.
- The numbers in the report come from the analysis modules of sections
  3.1–3.9. These tests check that the numbers get to the page, not that they
  are correct.

#### `test_spin_echo_lanes`

**Checks:** For one TR of vb-spin-echo, the diagram data is 5 s long, each
gradient lane has events within 20 mT/m, there is one ADC window as long as
1 / bandwidth per pixel, there are two RF phase segments, and the first view
ends after the ADC.

**How:** The test makes the diagram data. It checks that the duration is
5000 ms. For each of Gx, Gy and Gz, the lane must have events and no value
above 20.001 mT/m. There must be one ADC window, whose length is
1000 / 260 ms within 0.01 ms. The RF phase lane must have two segments, one
for each pulse. The end of the first view must be after the end of the ADC
window.

**Assumptions:**

- The ADC duration is 1 / bandwidth per pixel (section 2.1).
- The first view of the diagram ends a little after the end of the first ADC
  (10 % later), so that it shows the first repetition up to its readout.

#### `test_block_table`

**Checks:** The block table lists the excitation with its z gradient first,
has a refocusing pulse with a y gradient, has a readout with an x gradient and
a 512-sample ADC, and ends with a delay.

**How:** The test reads the events text of each block. The first must start
with "RF" and have a z trapezoid. One must start with "RF (refocusing)" and
have a y trapezoid. One must have an x trapezoid and "ADC 512". The last must
be "delay".

**Assumptions:**

- With TR 5 s, one TR ends with a delay block.

#### `test_substitute_replaces_every_placeholder`

**Checks:** Every placeholder in the page template is replaced with its value.

**How:** The test fills a template with two placeholders and checks the
result.

**Assumptions:** None.

#### `test_substitute_raises_on_unresolved_placeholder`

**Checks:** A placeholder that has no value causes an error that names it.

**How:** The test fills a template that has a placeholder with no value. The
fill must raise an error with the placeholder's name.

**Assumptions:**

- Placeholders are upper-case names between double underscores.

#### `test_report_for_valid_sequence`

**Checks:** For vb-spin-echo, the report has no timing errors, says that the
timing check passed, has JSON data with diagram lanes, and has no placeholder
left outside its scripts.

**How:** The test writes the report. It checks that no timing errors come
back and that the page says "Timing check passed". It reads the JSON data
from the page and checks that it has lanes. It removes the script elements
and checks that the rest of the page has no double underscore.

**Assumptions:**

- Scripts are left out of the placeholder search because code can contain
  double underscores. A placeholder left inside a script is not found here,
  but the template fill refuses it (previous test).

#### `test_report_lists_timing_errors`

**Checks:** For a sequence that fails the timing check, the report returns the
errors, says that the timing check failed, and names the error.

**How:** The test makes a block pulse with no delay, which is shorter than the
RF dead time. It writes the report. The errors that come back must include
RF_DEAD_TIME, and the page must say "Timing check failed" and show
RF_DEAD_TIME.

**Assumptions:**

- pypulseq's timing check reports this case as RF_DEAD_TIME.

#### `test_main_exit_code`

**Checks:** The command offers exactly the six versions, the 5 mm,
260 Hz/pixel version builds the whole file (10 averages, 50 s), and the
command writes the report, prints that the timing check passed, and exits
with 0.

**How:** The test checks the list of sequence names. It builds the 5 mm,
260 Hz/pixel version and checks that it is 50 s long with 10 ADCs. It then
replaces the 3 mm, 400 Hz/pixel version with one TR, runs the command for it,
and checks that the exit code is 0, that the file exists, and that the output
says "timing check passed".

**Assumptions:**

- One TR is used so that the PNS prediction is fast. The whole-file tests at
  the end of this section cover the 10 averages.
- The exit code 1 for a sequence with timing errors is not tested through the
  command. `test_report_lists_timing_errors` tests the errors themselves.

#### `test_zero_phase_rf_and_zero_gradient_are_events`

**Checks:** An RF pulse with zero phase and a gradient with zero amplitude
count as events in their lanes, and an axis with no gradient does not.

**How:** The test plays a block pulse with a zero-amplitude trapezoid on x.
The RF phase lane and the Gx lane must have events. The Gy lane must be
empty.

**Assumptions:**

- A lane is empty when there is no event, not when the values are zero.

#### `test_pulse_profile_data_for_spin_echo`

**Checks:** For one TR of vb-spin-echo, the pulse profile data has the
excitation on z and the refocusing pulse on y with the correct flip angles,
lines at 401 points from −10 mm to +10 mm in the select axis color, the
excitation phase only where |Mxy| is at least 10 % of its maximum, and the
residual and center phase numbers.

**How:** The test makes the pulse profile data. It checks that there are two
pulses, excitation on z and refocusing on y, each with a profile, one block, a
nominal thickness of 5 mm, and flip angles 90° and 180° within 0.5°. It
checks that:

- the excitation has |Mxy|, Mz and phase lanes, and the refocusing pulse has
  a |β|² lane;
- every lane is a line, in the z color for the excitation and the y color for
  the refocusing pulse;
- |Mxy|, Mz and |β|² each have one segment of 401 points, and the |Mxy| and
  Mz points go from −10 mm to +10 mm within 0.5 mm;
- the phase has more than 0 and fewer than 401 points, and every one of them
  is at a position where |Mxy| is at least 10 % of its maximum;
- the excitation has a residual phase below 0.2 rad and a center phase of −π/2
  within 10⁻³, and the refocusing pulse has no center phase.

**Assumptions:**

- The values are rounded to 4 decimals, so the 10 % comparison has a 10⁻⁴
  margin.
- The phase is not drawn where |Mxy| is small, because the phase of a very
  small signal has no meaning.

#### `test_report_has_pulse_profiles_card`

**Checks:** The report has the RF pulse profiles card with all its table
headers, a chart for each of the two pulses, both pulses in the JSON data, and
the card after the sequence diagram.

**How:** The test writes the report. It checks for the card, its title, each
of the 14 table headers, and the two chart elements. It checks that the JSON
data has two pulses, and that the card is after the "Sequence diagram" text.

**Assumptions:** None beyond the file's assumptions.

#### `test_pulse_with_no_select_gradient`

**Checks:** A pulse without a select gradient has no lanes and no numbers in
the data, and the report shows the reason and no chart for it.

**How:** The test makes a sequence with one block pulse. The data must have
one pulse with the reason "no select gradient", no lanes and no numbers. The
report must have a table cell with the reason and no chart for pulse 0.

**Assumptions:** None.

#### `test_pulse_without_slice_thickness_definition`

**Checks:** A sinc excitation without a SliceThickness definition has the
FWHM and edge width but not the numbers that need a nominal thickness, and the
report shows the note and still draws the chart.

**How:** The test makes a 4 mm sinc excitation with its rephaser and no
SliceThickness definition. The data must have one pulse with no nominal
thickness, the note "no SliceThickness definition", the FWHM and edge width,
and no passband ripple, stopband level or residual phase. The report must have
a table cell with the note and a chart for pulse 0.

**Assumptions:** None.

#### `test_column_data_for_spin_echo`

**Checks:** For one TR of vb-spin-echo, the column data has the excitation on
z and the refocusing pulse on y, each with 401 points from −10 mm to +10 mm, a
half-width of 10 mm, the signal fraction of the analysis rounded to 4
decimals, and a center signal above 0 and at most 1.

**How:** The test makes the column data. It checks that there is no reason,
that the nominal thickness is 5 mm, and the axes. Each axis must have 401
positions and 401 profile values, from −10 mm to +10 mm within 0.5 mm. The
half-width must be 10 mm. The signal fraction must be equal to the column
analysis value rounded to 4 decimals, and between 0 and 1. The center signal
must be more than 0 and at most 1.

**Assumptions:**

- The center signal is about 1, so after rounding it can be exactly 1.

#### `test_report_has_column_cross_section_card`

**Checks:** The report has the column cross-section card with its tables,
rows and map elements, the column in the JSON data, and the card between the
pulse profiles card and the coherence pathways card.

**How:** The test writes the report and cuts out the text from the card to
the coherence pathways card. In that text, it checks for the title, the
headers of the two tables, the rows "Signal fraction inside W × W", "Signal at
the center" and "Simulated area (mm)", and the canvas, axes and tooltip
elements. It checks that the JSON column data has no reason. It checks the
card order.

**Assumptions:**

- The pulse profiles card has some of the same headers, so the search is
  inside the cut-out text only.

#### `test_column_data_no_slice_thickness_definition`

**Checks:** Without a SliceThickness definition, the column data has only
the reason, and the report shows the reason and no map.

**How:** The test makes a sequence with one block pulse. The column data must
have the reason "no SliceThickness definition" and no nominal thickness,
profiles, half-width, signal fraction or center signal. The report must have
the note "No column cross-section: no SliceThickness definition." and no map
canvas.

**Assumptions:** None.

#### `test_column_data_no_refocusing_reason`

**Checks:** For a sequence with only an excitation, the column data and the
report give the reason "no refocusing pulse with a profile on a different
axis".

**How:** The test makes a sinc excitation with its rephaser and a
SliceThickness definition. The column data must have that reason, and the
report must have the note with that reason.

**Assumptions:** None.

#### `test_pathway_data_follows_the_prephaser_position`

**Checks:** With a SliceThickness definition, the pathway data for a spin
echo has the readout axis, the echo sample, Δk, the units, the pathway
order, and the pathway moments at the echo sample, whether the readout
prephaser is before or after the refocusing pulse.

**How:** The test builds the spin echo with the prephaser before the
refocusing pulse and with it after, and sets SliceThickness to the
synthetic width. For both, it checks that the reason is `None`, the readout
axis is x, the echo is found, the echo sample is at sample 32, and Δk is
the readout amplitude times the dwell time. The units must be Δk on x and
cycles/W on y and z, and the pathways must be "echo", "not refocused" and
"refocusing FID 1", in that order. At the echo sample, the echo moment must
be exactly 0 on each axis, because the data gives rounding noise as 0. The
"refocusing FID 1" and "not refocused" x moments must match values
calculated from `readout()` (0 for both, with the prephaser after). "not refocused" must have 6 cycles on y. The echo's smallest
|x moment| must be at sample 32. There must be one lane for each pathway,
each with 64 points in its first segment and 0 among its ticks.

**Assumptions:**

- The expected "refocusing FID 1" and "not refocused" x moments are
  calculated from the prephaser balance that `readout()` returns, not
  copied from a report or from another test.
- The y moment of "not refocused" is constant across the readout, so
  checking it at the echo sample is the same as checking it at the ADC
  start.

#### `test_pathway_data_without_refocusing`

**Checks:** For a gradient echo (no refocusing pulse), the pathway data has
only the echo pathway, one lane, no inversion blocks for the echo, and the
excitation block as its start block.

**How:** The test builds the gradient echo of `test_gradient_echo` in
`test_moments.py`: a block excitation, an x prephaser with the negative of
the readout area, and the readout. It checks that the pathway names are
`["echo"]`, that there is one lane, that the echo has no inversion blocks,
and that its start block is block 1.

**Assumptions:** None.

#### `test_pathway_data_without_slice_thickness_definition`

**Checks:** Without a SliceThickness definition, the pathway data has no
width, uses 1/m for y and z, gives "not refocused" its crusher moment in
1/m, and the card HTML says that the other axes are in 1/m.

**How:** The test builds the default spin echo with no definitions. It
checks that `width_mm` is `None`, that the units are Δk on x and 1/m on y
and z, and that "not refocused" has 6 / WIDTH on y, within a relative
tolerance. It checks that the text "The other axes are in 1/m" is in the
card HTML that `_pathways_html` builds from the data.

**Assumptions:** None.

#### `test_pathway_data_reasons`

**Checks:** Each of the three reasons that pathway data can give is used
for the sequence it describes, and such a sequence has no pathways, no
lanes, and no ADCs counted as differing.

**How:** The test is parametrized over three sequences: an empty sequence,
a sequence with an ADC before the excitation, and a sequence with an
excitation and then an ADC with no gradient. For each, it checks that the
reason is "no ADC", "no excitation pulse before an ADC" or "no readout
gradient during the ADC", that `pathways` and `lanes` are empty, and that
`num_differ` is 0.

**Assumptions:** None.

#### `test_pathway_data_counts_adcs_that_differ`

**Checks:** A second spin echo with a smaller prephaser counts as an ADC that
differs from the first. A second spin echo that is the same does not.

**How:** The test builds one sequence from the blocks of two spin echoes,
one with the default prephaser and one at 90 % of it, by adding each block
of the second sequence to the first. It checks that `num_adcs` is 2 and
`num_differ` is 1. It repeats this with two identical spin echoes and
checks that `num_differ` is 0.

**Assumptions:**

- Adding each block of one sequence to another reproduces the same block
  events, so the copied ADC is the same as the original.

#### `test_report_has_pathways_card`

**Checks:** The report has the coherence pathways card with its title, table
headers, one row for each of the three pathways, and the chart elements, the
pathway data in the JSON with no reason and three lanes, and the card between
the column cross-section card and the definitions.

**How:** The test writes the report and cuts out the text from the card to
the "Definitions" title. In that text, it checks for the title, the headers
"Pathway", "Start block" and "Inversion blocks", a cell for each of "echo",
"not refocused" and "refocusing FID 1", and the chart, diagram and tooltip
elements. It checks that the JSON pathway data has no reason and three lanes.
It checks the card order.

**Assumptions:** None beyond the file's assumptions.

#### `test_report_without_adc_has_no_pathways_chart`

**Checks:** For a sequence without an ADC, the report says that there are no
coherence pathways and has no pathways chart.

**How:** The test makes a sequence with one block pulse and no ADC, writes
the report, and checks for the note "No coherence pathways: no ADC." and
that there is no pathways diagram element.

**Assumptions:** None.

#### `test_spectrum_data_for_spin_echo`

**Checks:** For one TR of vb-spin-echo, the spectrum data has the two
resonances, lanes for Gx, Gy, Gz and RSS with one shared value range from
0 Hz to the maximum frequency, and the two bands.

**How:** The test makes the spectrum data. It checks that there is no reason,
and that the resonances are 590 Hz (100 Hz wide) and 1140 Hz (220 Hz wide).
The lanes must be Gx, Gy, Gz and RSS. Each lane must have the unit
mT/m/√Hz, the same value range as the RSS lane, and one segment from 0 Hz to
the maximum frequency. The bands must be 540–640 Hz and 1030–1250 Hz.

**Assumptions:**

- One value range for all lanes makes the axes comparable. The RSS is the
  largest, so its range holds the others.

#### `test_report_has_gradient_spectrum_card`

**Checks:** The report has the gradient spectrum card with the two band rows,
the chart, the Linear and dB buttons with Linear selected, the −80 dB note,
and the card after the sequence diagram.

**How:** The test writes the report and cuts out the text from the spectrum
card to the pulse profiles card. In that text it checks for the title, the
cells "540–640" and "1030–1250", the chart element, the two buttons with their
pressed states, and "drawn at −80 dB". It checks that the card is after the
sequence diagram.

**Assumptions:**

- The cut-out text also holds the PNS card, which is between the two. The
  strings that the test searches for are not in the PNS card.

#### `test_report_without_gradients_has_no_spectrum_chart`

**Checks:** For a sequence without gradients, the report says that there is
no gradient spectrum and has no spectrum chart.

**How:** The test makes a sequence with one block pulse and writes the
report. It checks for the note "No gradient spectrum: no gradients." and that
there is no spectrum chart element.

**Assumptions:** None.

#### `test_rf_exposure_data_for_spin_echo`

**Checks:** For one TR of vb-spin-echo, the RF exposure data has 2 pulses in
5 s, the peak B1 of the refocusing pulse in its block, the sum of the two
pulse energies, the B1+rms from that energy, and the same B1+rms in the
highest 10 s window.

**How:** The test makes the RF exposure data and the pulse profile data. It
checks that there are 2 pulses and the duration is 5000 ms. The peak B1 must
be the peak B1 of the refocusing pulse within 10⁻³ µT, in the refocusing
pulse's block. The energy must be the sum of the two pulse energies within a
relative 10⁻³. The B1+rms must be √(energy / 5000 ms). The window B1+rms must
be equal to the B1+rms.

**Assumptions:**

- The refocusing pulse has a higher peak B1 than the excitation.
- 5 s divides 10 s exactly, so the highest 10 s window holds exactly two TRs
  and has the same B1+rms as the repeated sequence.
- The RF exposure and the pulse profiles are two calculations of the energy.
  They use the same RF resampling, so an error in that resampling is in both.

#### `test_report_has_rf_exposure_card`

**Checks:** The report has the RF exposure card with its six rows, after the
timing check.

**How:** The test writes the report and cuts out the text from the card to
the "Sequence diagram" title. In that text it checks for the title and the
rows "RF pulses", "Peak B1 (µT)", "∫B1² dt over the sequence (µT²·ms)",
"Sequence duration (ms)", "B1+rms, sequence repeated (µT)" and "B1+rms,
highest 10 s window (µT)". It checks that the card is after the timing check
title.

**Assumptions:** None.

#### `test_rf_exposure_card_without_rf`

**Checks:** For a sequence without RF, the RF exposure card says that there
are no RF pulses.

**How:** The test makes a sequence with a delay, writes the report, and
checks for the note "No RF pulses.".

**Assumptions:** None.

#### `test_pns_data_for_spin_echo`

**Checks:** For one TR of vb-spin-echo, the PNS data uses the example
hardware, has a peak between 0 % and 100 % that is at least each axis peak,
has lanes for all axes, Gx, Gy and Gz in percent with a range of 0 % to 110 %
and not too many points, draws the peak, ends at the last sample, and has no
TR zoom.

**How:** The test makes the PNS data. It checks that there is no reason, that
the example hardware is used with no `.asc` file, that the peak is more than
0 % and less than 100 %, and that it is at least each axis peak. The lanes
must be all axes, Gx, Gy and Gz. Each lane must be in percent, with a range of
0 % to 110 %, and have more than 0 and at most 100000 points. The highest
point of the all-axes lane must be the peak within 0.01 %, and its last point
must be at the end time. There must be no TR zoom range, and the data must
have no `peak_tr_lanes` key.

**Assumptions:**

- The range is 110 % of the larger of 100 % and the peak. For a peak below
  100 %, that is 0 % to 110 %.
- With one TR, there is nothing to zoom to.

#### `test_max_envelope_keeps_the_maximum_of_each_run`

**Checks:** Reducing a curve to at most 4000 points keeps its maximum and its
start time.

**How:** The test makes a curve of 10001 zeros with one value of 3 at sample
7777, and reduces it to at most 4000 points. The result must have at most
4000 points, the same number of times and values, a maximum of 3, and a first
time of 0.

**Assumptions:**

- Each point of the result is the maximum of a run of samples, at the time of
  the run's first sample. So a short peak is kept, but its time can move by up
  to one run.

#### Three-TR test sequences

Several of the next tests use these sequences.

Three 50 ms TRs, each a y trapezoid at 30 % of the Prisma amplitude limit and
a delay, with a TR definition of 50 ms. One of the three TRs (the "peak TR")
has a 0.1 ms rise and fall time. The others have 0.4 ms. The faster slew
rate gives the highest PNS in the peak TR.

**Assumptions:** A faster slew rate gives a higher PNS prediction. The SAFE
model is driven by the slew rate, so this is expected but not calculated in
the tests.

#### `test_pns_data_zooms_to_the_tr_with_the_highest_pns`

**Checks:** For each position of the peak TR (first, second or third), the
PNS data's TR zoom range is that whole TR, and the peak time is inside it.

**How:** For peak TR k = 0, 1 and 2, the test makes the PNS data. The zoom
range must be 50k ms to 50(k + 1) ms, and the peak time must be inside it.

**Assumptions:**

- TRs are counted from the start of the sequence, in steps of the TR
  definition.

#### `test_pns_data_without_a_tr_definition_has_no_zoom`

**Checks:** Without a TR definition, the PNS data has no TR zoom.

**How:** The test makes the three-TR sequence, removes its TR definition, and
makes the PNS data. There must be no zoom range, and the data must have no
`peak_tr_lanes` key.

**Assumptions:** None.

#### `test_pns_lanes_keep_every_sample_above_the_floor`

**Checks:** A PNS lane keeps every raw sample whose value is above the zero
floor, and still has fewer points than the raw sequence has samples.

**How:** The test uses the three-TR test sequence with the peak in the second
TR (see "Three-TR test sequences" above). It runs the PNS prediction directly
and makes the PNS data. For each lane, it takes the raw samples whose value is
above the zero floor, rounded the same way as the lane's own points. Every one
of those rounded samples must be among the lane's points, and the lane must
have fewer points than the raw sequence has samples.

**Assumptions:**

- The test checks only that the above-floor samples survive and that the lane
  has fewer points than the raw sequence. It does not check that the lane
  keeps exactly the points that the reduction is meant to keep, such as the
  neighbors of each above-floor sample or the ends of each zero run.
  `test_active_samples_keep_the_ends_of_zero_runs` checks that for the
  reduction function alone, with a short made-up curve.

#### `test_active_samples_keep_the_ends_of_zero_runs`

**Checks:** Reducing a PNS lane keeps the samples above the
floor, their neighbors, and the first and last sample, and drops the inside of
each run at or below the floor.

**How:** The test uses 10 samples with values 0, 0, 0, 1, 2, 0, 0, 0, 0, 0 and
a floor of 0.01. The kept samples must be 0, 2, 3, 4, 5 and 9, with values 0,
0, 1, 2, 0 and 0.

**Assumptions:**

- A run at or below the floor is drawn as a straight line between its ends,
  so dropping its inside does not change the chart.

#### `test_report_has_peak_tr_buttons`

**Checks:** For the three-TR sequence with the peak in the second TR, the
report has a "TR with the highest PNS (50–100 ms)" button on the sequence
diagram and on the PNS card, a "Full sequence" button on the PNS card that is
selected, and the note on how TRs are counted.

**How:** The test writes the report. In the text of the sequence diagram card
it checks for the zoom button, not selected. In the text of the PNS card it
checks for the full-sequence button, selected, the zoom button, not selected,
and the text "counted from the sequence start in steps of the TR definition".

**Assumptions:** None beyond the file's assumptions.

#### `test_report_has_pns_card`

**Checks:** For one TR of vb-spin-echo, the report has the PNS card with the
below-limit result, the example hardware warning, the hardware and peak rows,
and the chart; it has no zoom buttons; and the card is between the gradient
spectrum card and the pulse profiles card.

**How:** The test writes the report and cuts out the PNS card. It checks for
the title, "is below the 100 % limit", "Example hardware, not a real
scanner.", a cell with the example hardware name, the rows for the peak of all
axes, Gx, Gy and Gz, and the chart element. It checks that the card has no PNS
zoom buttons and that the page has no diagram zoom button. It checks the card
order.

**Assumptions:**

- "Below the limit" is for the example hardware only.

#### `test_main_with_gradient_asc_over_the_limit`

**Checks:** With a gradient `.asc` file whose limits give a PNS peak over
100 %, the command still exits with 0, and the PNS card says the peak is at or
above the limit and names the hardware and the file.

**How:** The test replaces the 5 mm, 260 Hz/pixel version with one TR. It
writes a test `.asc` file with the stimulation limits multiplied by 0.1
(section 3.9) and runs the command with it. The exit code must be 0. The PNS
card must say "is at or above the 100 % limit", have a cell with the hardware
name and the file name, and not have the example hardware warning.

**Assumptions:**

- A PNS peak over the limit is a finding in the report, not a failure of the
  command. CI does not fail for a PNS peak over the limit.

#### `test_report_without_gradients_has_no_pns_chart`

**Checks:** For a sequence without gradients, the report says that there is
no PNS prediction and has no PNS chart.

**How:** The test makes a sequence with a delay and writes the report. It
checks for the note "No PNS prediction: no gradients." and that there is no
PNS chart element.

**Assumptions:** None.

#### `test_zoom_controls_markup`

**Checks:** `_zoom_controls` returns the zoom button group for a chart's SVG
id, with the id HTML-escaped.

**How:** The test calls `_zoom_controls("diagram")` and compares the result
with the expected markup: a controls group labeled "Zoom", with
`data-zoom-for="diagram"`, and five buttons in this order: ×10, ×2, ×0.5, ×0.1
and Reset. It calls `_zoom_controls('a"b')` and checks that the result is the same
markup with the id HTML-escaped in `data-zoom-for`.

**Assumptions:** None beyond the file's assumptions.

#### `test_report_has_zoom_controls_on_each_line_chart`

**Checks:** The report has the zoom button group directly before each line
chart's `<svg>` element (the sequence diagram, the gradient spectrum, the
PNS chart, each RF pulse profile and the coherence pathways chart), the zoom
and pan help text once in each of those charts' cards, and no zoom controls
in the column cross-section card.

**How:** The test writes the report. For the SVG id "diagram",
"spectrum-diagram", "pns-diagram", each "pulse-diagram-*" id that the page
has, and "pathways-diagram", it checks that the markup from `_zoom_controls`
for that id appears exactly once in the page, and that the `<div
class="chart">` element with that `<svg>` comes right after it. It checks
that the column cross-section card's text has no `data-zoom-for`. It checks
that the text "Click the chart to mark the centre for the zoom buttons. Drag
across the chart to zoom to that range. Hold Shift and drag, or scroll
sideways, to pan." is exactly once in each of the sequence diagram, gradient
spectrum, PNS, RF pulse profiles and coherence pathways cards.

**Assumptions:** None beyond the file's assumptions.

#### Whole-file reports (used by the last four tests)

The report of the whole 5 mm, 260 Hz/pixel file (10 averages), made twice: at
the shortest TR and at TR 150 ms. Each of the last four tests runs for both.
The tests read the JSON data from the page.

At TR 150 ms, as at the 5 s TR of the written files, each TR ends with a delay
block. At the shortest TR, each TR ends with its readout. The PNS prediction
runs over the whole file, so its time grows with the file duration: TR 150 ms
(1.5 s) is used instead of TR 5 s (50 s), which took about 30 s.

#### `test_report_at_tr_passes_the_timing_check`

**Checks:** The report of the whole file, at the shortest TR and at TR 150 ms,
has no timing errors and says that the timing check passed.

**How:** The test checks that there are 10 averages, that no timing errors
came back, and that the page says "Timing check passed".

**Assumptions:** None.

#### `test_report_at_tr_plots_the_whole_sequence`

**Checks:** The diagram data of the whole file lasts 10 TRs, the RF magnitude
and gradient lanes each cover it from 0 to the end in one segment, each of the
10 ADC windows is inside its own TR, and the "Full sequence" button has the
whole duration.

**How:** The test checks that the duration is 10 × TR within 1 µs. For RF
magnitude, Gx, Gy and Gz, the lane must have one segment that starts at 0 and
ends at the duration. There must be 10 ADC windows, and window k must start
after k × TR and end before (k + 1) × TR. The page must have a "Full
sequence" button with the duration, not selected.

**Assumptions:** None.

#### `test_report_at_tr_excitations_start_every_tr`

**Checks:** In the block table of the whole file, the excitation blocks start
at exact multiples of TR.

**How:** The test takes the start time of each block whose events start with
"RF (excitation)". The start times must be 0, TR, 2 TR, and so on, within
1 µs.

**Assumptions:**

- The TR zoom counts TRs in steps of the TR definition. That is correct only
  when the TR definition is the real period, which this test checks.
- The block table rounds start times to 0.1 µs.

#### `test_report_at_tr_zooms_to_the_whole_tr_with_the_pns_peak`

**Checks:** The PNS zoom of the whole file is one whole TR that holds the PNS
peak, it is the first TR when the TRs are identical, the highest point of the
all-axes lane inside that TR is the peak, and the page shows the zoom buttons
and the peak.

**How:** The test takes the zoom range and finds its TR number k. k must be
from 0 to 9, and the range must be k × TR to (k + 1) × TR within 1 µs. The
peak time must be inside the range. At TR 150 ms, k must be 0. The test takes
the points of the all-axes lane that fall inside the range, and checks that
their highest value is the peak within 0.01 %. The page must have the diagram and
PNS zoom buttons with the range, and a cell with the peak and its time.

**Assumptions:**

- At TR 150 ms, the PNS response ends long before the next TR, so the TRs are
  identical except for rounding. The peak tolerance (section 3.9) then puts
  the peak in the first TR.
- At the shortest TR, the PNS response can build up over TRs, so the peak can
  be in any TR. The test does not expect a specific TR there.

### 3.11 Chart math (`test_chart_math.js`)

`chart_math.js` has the pure functions that the report page's charts use:
`fmt` formats a number for display, `niceTicks` chooses the tick values for
an axis, `valueAt` reads a lane's value at a given time, `visiblePoints`
picks the points of one line segment that the chart must actually draw for
the current view, `clampView` moves and, if needed, widens a view so it fits
inside a chart's extent, `zoomView` zooms a view by a factor about an
anchor, `panView` shifts a view by a fixed amount, and `dragView` turns the
two ends of a drag into a view. `seq-report` puts `chart_math.js` before
`report.js` in the page's one script element, and `report.js` calls these
functions to draw the charts, and calls `clampView`, `zoomView`, `panView`
and `dragView` for the zoom and pan controls on a chart. `render` calls
`visiblePoints` once for each line segment, with the current view and a
bucket count of 2 times the plot width in viewBox units (812), so a
zoomed-out chart with many points does not draw more points than the chart
can show.

The tests load `chart_math.js` directly, with Node's `require`. They use
`node:test` and `node:assert/strict`. They do not load `report.js` or the
page, and they do not use a browser or a DOM.

**Assumptions for the whole file:**

- The functions take only plain values as arguments and return only plain
  values. Nothing in a test depends on the page or the DOM.
- For the first 10 tests, of `fmt`, `niceTicks` and `valueAt`, the expected
  values are the results of the functions as they were in `report.js` before
  they moved to `chart_math.js`. The tests keep that behavior. They do not
  show that the behavior is correct for the charts.
- `visiblePoints`, `clampView`, `zoomView`, `panView` and `dragView` are new:
  they were not in `report.js` before the move. Their tests check properties
  from each function's specification, the comment above it in
  `chart_math.js`, not expected values from an earlier version of the
  function.

#### `test_nice_ticks_step_is_1_2_or_5_times_power_of_ten`

**Checks:** `niceTicks` chooses a step that is 1, 2 or 5 times a power of
ten, and lists the tick values at that step.

**How:** The test calls `niceTicks` three times, each with 8 as the target
number of ticks. For the range 0 to 8, the step is 1 and the result is 0, 1,
2, 3, 4, 5, 6, 7, 8. For the range 0 to 100, the step is 20 and the result is
0, 20, 40, 60, 80, 100. For the range 0 to 24, the step is 5 and the result
is 0, 5, 10, 15, 20.

**Assumptions:** None beyond the file's assumptions.

#### `test_nice_ticks_starts_at_first_multiple_at_or_above_lo`

**Checks:** `niceTicks` starts its list at the first multiple of the step at
or above the low end of the range, and stops at or below the high end.

**How:** The test calls `niceTicks(3, 24, 8)`. The step is 5. The first
multiple of 5 at or above 3 is 5, and the last multiple of 5 at or below 24
is 20. The result must be 5, 10, 15, 20.

**Assumptions:** None beyond the file's assumptions.

#### `test_value_at_interpolates_linearly_within_a_segment`

**Checks:** `valueAt` interpolates linearly between the two points of a
segment.

**How:** The test makes a lane with one segment from the point (0, 0) to the
point (10, 100). At t = 5, halfway between the two points, `valueAt` must
return 50.

**Assumptions:** None beyond the file's assumptions.

#### `test_value_at_gate_lane_is_on_inside_window_and_off_outside`

**Checks:** For a gate lane, `valueAt` gives "on" inside one of its windows
and "off" outside every window.

**How:** The test makes a gate lane with one window from t = 2 to t = 5. At
t = 3, inside the window, `valueAt` must return "on". At t = 7, outside the
window, it must return "off".

**Assumptions:** None beyond the file's assumptions.

#### `test_value_at_returns_lane_fill_outside_all_segments`

**Checks:** Outside every segment, `valueAt` returns the lane's fill value,
whether the fill is null or a number.

**How:** The test makes two lanes with the same one segment, from the point
(0, 0) to the point (10, 100): one with a fill of null and one with a fill
of 42. At t = 20, after the end of the segment, `valueAt` on the first lane
must return null. At t = -5, before the start of the segment, `valueAt` on
the second lane must return 42.

**Assumptions:** None beyond the file's assumptions.

#### `test_fmt_rounds_to_three_significant_figures`

**Checks:** `fmt` rounds a number to three significant figures.

**How:** The test calls `fmt(1234.5)` and checks that the result is "1230".
It calls `fmt(0.012345)` and checks that the result is "0.0123".

**Assumptions:** None beyond the file's assumptions.

#### `test_fmt_gives_zero_for_magnitudes_below_5e_minus_4`

**Checks:** `fmt` gives "0" for a value whose magnitude is below 5 × 10⁻⁴,
whether the value is positive or negative.

**How:** The test calls `fmt(0.0001)` and `fmt(-0.0001)`, and checks that
each result is "0".

**Assumptions:** None beyond the file's assumptions.

#### `test_fmt_uses_unicode_minus_sign_for_negative_numbers`

**Checks:** `fmt` writes a negative number with the Unicode minus sign, not a
hyphen.

**How:** The test calls `fmt(-12.345)` and checks that the result is
"−12.3", with the Unicode minus sign (U+2212).

**Assumptions:** None beyond the file's assumptions.

#### `test_fmt_uses_em_dash_for_null_or_undefined`

**Checks:** `fmt` gives an em dash for both null and undefined.

**How:** The test calls `fmt(null)` and `fmt(undefined)`, and checks that
each result is the em dash character "—" (U+2014).

**Assumptions:** None beyond the file's assumptions.

#### `test_fmt_returns_strings_unchanged`

**Checks:** `fmt` returns a string value unchanged.

**How:** The test calls `fmt("abc")` and checks that the result is "abc".

**Assumptions:** None beyond the file's assumptions.

#### `test_visible_points_keeps_the_largest_and_smallest_value_in_the_view`

**Checks:** `visiblePoints` keeps a single spike up and a single spike down
that lie inside the view, even after decimation.

**How:** The test builds 100000 points, indexed 0 to 99999, with x equal to
the index. Each point's value is sin(index / 500), except point 40000, whose
value is 1000, and point 70000, whose value is -1000. The test calls
`visiblePoints(points, 0, 99999, 100)`, so the view covers every point. The
result must contain the value 1000 and the value -1000.

**Assumptions:** None beyond the file's assumptions.

#### `test_visible_points_keeps_index_order`

**Checks:** `visiblePoints` returns a subsequence of the input points, in
the same order as the input, with non-decreasing x values.

**How:** The test builds 50000 points, indexed 0 to 49999, with x equal to
the index and value sin(index / 137) + cos(index / 29). It calls
`visiblePoints(points, 0, 49999, 33)`. For each point in the result, the
test looks up the point's index in the input array by identity, and checks
that this index is larger than the previous result point's index, and that
the point's x value is not smaller than the previous result point's x
value.

**Assumptions:** None beyond the file's assumptions.

#### `test_visible_points_returns_a_short_slice_unchanged`

**Checks:** When the number of points between the view edges is small
enough, `visiblePoints` returns them unchanged, with no decimation.

**How:** The test builds 10 points, with x and value both equal to the
index, 0 to 9. It calls `visiblePoints(points, 2.5, 6.5, 3)`. With 3
buckets, a range of up to 4 times 3, or 12, points comes back unchanged. The
largest index with x at or below 2.5 is 2, and the smallest index with x at
or above 6.5 is 7, so the range from index 2 to index 7 has 6 points, at or
below that limit. The result must equal the input points from index 2 to
index 7.

**Assumptions:** None beyond the file's assumptions.

#### `test_visible_points_is_empty_for_a_segment_outside_the_view`

**Checks:** `visiblePoints` returns an empty array when no point of the
segment lies inside the view, and for an empty segment.

**How:** The test builds 10 points, with x and value both equal to the
index, 0 to 9. It makes three calls, each with 10 buckets. In
`visiblePoints(points, 20, 30, 10)`, the view is to the right of every point.
In `visiblePoints(points, -30, -20, 10)`, the view is to the left of every
point. `visiblePoints([], 0, 1, 10)` has no points. Each call must return an
empty array.

**Assumptions:** None beyond the file's assumptions.

#### `test_visible_points_keeps_the_points_just_outside_the_view`

**Checks:** `visiblePoints` keeps one point just outside each edge of the
view, so the line from the edge to the first visible point still draws.

**How:** The test builds 100 points, with x and value both equal to the
index, 0 to 99, and calls `visiblePoints` three times, each with 10 buckets.
For the view 10.5 to 20.5, no point sits exactly on an edge, and the result
must start at x = 10 and end at x = 21, one point past each edge. For the
view 10 to 20, both edges sit exactly on a point, and the result must start
at x = 10 and end at x = 20. For the two-point segment [[0, 0], [100, 1]]
with the view 40 to 60, no point lies inside the view, and the result must
equal the two input points unchanged.

**Assumptions:** None beyond the file's assumptions.

#### `test_visible_points_has_at_most_4_buckets_plus_2_points`

**Checks:** `visiblePoints` never returns more than 4 times the bucket
count, plus 2, points.

**How:** The test builds 120000 points, with x equal to the index, 0 to
119999, and value sin(index / 331). It calls
`visiblePoints(points, 0, 119999, 1624)`. The length of the result must be
at most 4 times 1624, plus 2.

**Assumptions:** None beyond the file's assumptions.

#### `test_visible_points_keeps_vertical_edges`

**Checks:** `visiblePoints` keeps both the low value and the high value of
the square pulses in each bin.

**How:** The test builds 50 buckets, with 500 square pulses ("blocks") in
each bucket, 25000 blocks in all. Each block is 4 points, 10 x units apart
from the next block: value 0, then value 1 at the same x, then value 1 one x
unit later, then value 0 at that same later x. This puts the block's rising
edge and falling edge inside one bin. The test calls `visiblePoints` with
the view from x = 0 to x = 10 times the number of blocks, and 50 buckets.
For every bin, the result must contain at least one point with value 0 and
at least one point with value 1 in that bin.

**Assumptions:** None beyond the file's assumptions.

#### `test_clamp_view_keeps_a_view_that_is_inside_the_extent`

**Checks:** `clampView` returns a view unchanged when it already fits inside
the extent at or above the minimum span.

**How:** The test calls `clampView([10, 20], [0, 100], 5)` and checks that
the result is `[10, 20]`.

**Assumptions:** None beyond the file's assumptions.

#### `test_clamp_view_moves_a_view_past_an_end_inside_without_a_change_in_width`

**Checks:** `clampView` shifts a view that reaches past one end of the
extent so it lies inside, without changing its width.

**How:** The test calls `clampView([-10, 10], [0, 100], 5)`, a 20-wide view
past the left end, and checks that the result is `[0, 20]`, the same width
shifted right. It calls `clampView([90, 110], [0, 100], 5)`, a 20-wide view
past the right end, and checks that the result is `[80, 100]`, the same
width shifted left.

**Assumptions:** None beyond the file's assumptions.

#### `test_clamp_view_gives_the_extent_for_a_view_wider_than_the_extent`

**Checks:** `clampView` returns the whole extent when the view is wider than
the extent.

**How:** The test calls `clampView([-50, 200], [0, 100], 5)` and checks that
the result is `[0, 100]`.

**Assumptions:** None beyond the file's assumptions.

#### `test_clamp_view_widens_a_view_narrower_than_min_span_about_its_centre`

**Checks:** `clampView` widens a view narrower than the minimum span, about
the view's own centre, then moves the widened view inside the extent if it
still reaches past an end.

**How:** The test calls `clampView([40, 42], [0, 100], 5)`. Widening the
2-wide view about its centre (41) to the minimum span 5 gives `[38.5, 43.5]`,
which is already inside the extent, so that is the result. It calls
`clampView([0, 1], [0, 100], 5)`. Widening the 1-wide view about its centre
(0.5) to width 5 gives `[-2, 3]`, which reaches past the left end, so the
result is that view shifted right, `[0, 5]`.

**Assumptions:** None beyond the file's assumptions.

#### `test_clamp_view_gives_the_extent_when_min_span_is_wider_than_the_extent`

**Checks:** `clampView` returns the whole extent when the minimum span
itself is wider than the extent.

**How:** The test calls `clampView([10, 20], [0, 100], 200)` and checks that
the result is `[0, 100]`.

**Assumptions:** None beyond the file's assumptions.

#### `test_zoom_view_by_2_halves_the_width_about_the_anchor`

**Checks:** `zoomView` with factor 2 halves the view's width, centred on the
anchor, when the anchor lies inside the view.

**How:** The test calls `zoomView([0, 100], 2, 30, [-1000, 1000], 1)`. The
100-wide view zoomed by factor 2 is 50 wide, centred on the anchor 30, which
gives `[5, 55]`; this is inside the extent, so it is not moved further. The
result must be `[5, 55]`.

**Assumptions:** None beyond the file's assumptions.

#### `test_zoom_view_uses_the_view_centre_without_an_anchor_in_the_view`

**Checks:** `zoomView` zooms about the view's own centre when there is no
anchor, and when the anchor lies outside the view.

**How:** The test calls `zoomView([0, 100], 2, null, [-1000, 1000], 1)` with
no anchor, and checks that the result is `[25, 75]`, the halved width
centred on the view's own centre, 50. It calls
`zoomView([0, 100], 2, 200, [-1000, 1000], 1)` with the anchor 200, outside
the view, and checks that the result is the same, `[25, 75]`.

**Assumptions:** None beyond the file's assumptions.

#### `test_zoom_view_by_0_1_near_an_end_moves_the_view_inside_the_extent`

**Checks:** A zoom out that would put the view past an end of the extent
instead shifts the zoomed view inside, keeping its new, wider width.

**How:** The test calls `zoomView([0, 20], 0.1, 10, [0, 1000], 1)`. The
20-wide view zoomed by factor 0.1 is 200 wide, centred on the anchor 10,
which gives `[-90, 110]`. That is narrower than the extent (width 1000) but
reaches past the left end, so the result is shifted right, `[0, 200]`.

**Assumptions:** None beyond the file's assumptions.

#### `test_zoom_view_by_10_stops_at_min_span`

**Checks:** A zoom in that would make the view narrower than the minimum
span instead widens it back to the minimum span, about the same centre.

**How:** The test calls `zoomView([40, 60], 10, 50, [0, 1000], 5)`. The
20-wide view zoomed by factor 10 is 2 wide, narrower than the minimum span
5, so the result is widened to width 5 about the centre 50, `[47.5, 52.5]`.

**Assumptions:** None beyond the file's assumptions.

#### `test_zoom_view_by_0_1_from_a_wide_view_gives_the_extent`

**Checks:** A zoom out that would make the view wider than the extent
instead gives the whole extent.

**How:** The test calls `zoomView([400, 600], 0.1, null, [0, 1000], 1)`. The
200-wide view zoomed by factor 0.1 is 2000 wide, wider than the extent
(width 1000), so the result is the whole extent, `[0, 1000]`.

**Assumptions:** None beyond the file's assumptions.

#### `test_pan_view_moves_both_ends_by_delta`

**Checks:** `panView` shifts both ends of the view by the same amount,
without changing its width.

**How:** The test calls `panView([10, 20], 5, [0, 1000])` and checks that
the result is `[15, 25]`.

**Assumptions:** None beyond the file's assumptions.

#### `test_pan_view_stops_at_each_end_and_keeps_the_width`

**Checks:** `panView` stops a pan at each end of the extent, keeping the
view's width.

**How:** The test calls `panView([5, 15], -10, [0, 1000])`, a pan past the
left end, and checks that the result is `[0, 10]`, the same 10-wide view
shifted right to the end. It calls `panView([985, 995], 20, [0, 1000])`, a
pan past the right end, and checks that the result is `[990, 1000]`.

**Assumptions:** None beyond the file's assumptions.

#### `test_drag_view_gives_the_same_view_in_both_directions`

**Checks:** `dragView` gives the same view whichever end of the drag comes
first.

**How:** The test calls `dragView(20, 50, [0, 1000], 1)` and
`dragView(50, 20, [0, 1000], 1)`, and checks that both give `[20, 50]`.

**Assumptions:** None beyond the file's assumptions.

#### `test_drag_view_is_null_for_a_zero_width_drag`

**Checks:** `dragView` gives null for a drag whose two ends are equal.

**How:** The test calls `dragView(30, 30, [0, 1000], 1)` and checks that the
result is null.

**Assumptions:** None beyond the file's assumptions.

#### `test_drag_view_widens_a_narrow_drag_to_min_span`

**Checks:** `dragView` widens a drag narrower than the minimum span, about
the drag's own centre.

**How:** The test calls `dragView(50, 52, [0, 1000], 10)`. The 2-wide drag
is widened about its centre, 51, to the minimum span 10, which gives the
result `[46, 56]`.

**Assumptions:** None beyond the file's assumptions.

#### `test_view_functions_do_not_change_their_arguments`

**Checks:** `clampView`, `zoomView`, `panView` and `dragView` do not change
the view or extent arrays passed to them, and `clampView` returns a new
array rather than the view it was given.

**How:** The test makes a view `[10, 20]` and an extent `[0, 100]`, and a
copy of each. It calls `clampView(view, extent, 5)` and checks that `view`
and `extent` still equal their copies, and that the result is not the same
array as `view`. It calls `zoomView(view, 2, 15, extent, 5)` and checks that
`view` and `extent` still equal their copies. It calls
`panView(view, 5, extent)` and checks the same. It calls
`dragView(30, 10, extent, 5)` and checks that `extent` still equals its
copy.

**Assumptions:** None beyond the file's assumptions.

### 3.12 SLR design cache (`test_slr_cache.py`)

The tests design the same two SLR pulses many times: each vb-spin-echo
sequence that a test builds designs its excitation and refocusing pulses
again. A session fixture in `tests/conftest.py` replaces sigpy's `dzrf` with
a wrapper that stores each result by its arguments. The wrapper designs each
pulse one time and returns a copy of the stored array on every call. When
the arguments cannot be hashed, it calls `dzrf` and stores nothing. The
fixture applies to every test in the session.

**Assumptions for the whole file:**

- `dzrf` gives the same result for the same arguments. The physics and tool
  tests then get the same pulses as without the cache.
- The fixture replaces `dzrf` in the module `sigpy.mri.rf.slr`. pypulseq
  finds `dzrf` in that module each time it designs a pulse, so it uses the
  wrapper. Code that took `dzrf` from the module before the session started
  does not use the wrapper.

#### `test_slr_design_cache_matches_sigpy`

**Checks:** The cached `dzrf` gives the same pulse as sigpy's `dzrf`, on the
first call and on a repeated call.

**How:** The test calls the cached `dzrf` two times with the arguments of an
excitation pulse (600 samples, TBW 6, `ex`, `ls`, ripples 0.01,
`cancel_alpha_phs`). It calls the original function, which the wrapper keeps
in `__wrapped__`, one time with the same arguments. Both cached results must
be equal to the original result. The test fails if the fixture did not
replace `dzrf`, because the original function has no `__wrapped__`.

**Assumptions:** None beyond the file's assumptions.

#### `test_slr_design_cache_returns_a_copy`

**Checks:** A change to an array that the cached `dzrf` returned does not
change the stored pulse.

**How:** The test calls the cached `dzrf` with the excitation arguments and
adds 1 to the first sample of the result. It calls the cached `dzrf` again
with the same arguments. The second result must be equal to the first result
before the change.

**Assumptions:** None beyond the file's assumptions.

### 3.13 Slice orientation (`test_orientation.py`)

`vb_pulseq.orientation` holds the Siemens geometry conventions: `logical_matrix`
gives the 3x3 matrix whose rows are the logical axes eP, eR and eS (readout,
phase encode and slice) in scanner coordinates, head first supine, from a
slice normal and an in-plane rotation. `logical_shift` gives the P/R/S shift
of a slice position, using that matrix. `scanner_position`,
`console_to_position` and `position_to_console` convert between the Siemens
protocol axes (dSag, dCor, dTra), scanner coordinates and the console's Head,
Left, Anterior display. `tests/tools/idea_orientations.py` holds
reference matrices and shifts, read from the IDEA simulator runs S2, S3 and
S4 of `docs/simulator-test-plan.md`.

**Assumptions for the whole file:**

- The reference matrices and shifts in `idea_orientations.py` come from the
  IDEA simulator, not from the scanner. The scanner can use different
  conventions; scanner tests 8 and 9 check the readout direction and the
  shifts on the scanner (see `docs/plans/wall-crossings.md`).
- No test covers the tie rule that `logical_matrix` uses when two absolute
  components of the normal are equal (transverse before coronal before
  sagittal). `idea_orientations.py`'s runs do not include this case.

#### `test_logical_matrix_matches_idea_simulator`

**Checks:** `logical_matrix` gives the same matrix as the IDEA simulator's
event-block matrix, for the S3 orientations and S4 case 1.

**How:** The test is parametrized over each orientation in
`idea_orientations.ORIENTATIONS`. For each one, it computes
`logical_matrix(normal, inplane_rot_rad)` and compares every element of the
result with the reference matrix, within 1e-4.

**Assumptions:**

- The reference matrix of each orientation comes from
  `SimulationProtocol_INF.dsv` of the matching IDEA simulator run, as
  `idea_orientations.py` describes.

#### `test_logical_matrix_is_a_rotation`

**Checks:** For 50 random normals and in-plane angles, the matrix is
orthonormal, has determinant +1, and its eS row follows the fact that
eS = -(dSag, -dCor, -dTra) of the normal.

**How:** A seeded random generator (seed 0) draws 50 unit normals and 50
in-plane angles in [0, 2π). For each pair, the test checks that the matrix
times its own transpose is the identity within 1e-12, that the determinant is
1 within 1e-12, and that the eS row equals (-normal[0], normal[1], normal[2])
within 1e-12.

**Assumptions:** None beyond the file's assumptions.

#### `test_logical_shift_matches_idea_prs_shift`

**Checks:** `logical_shift` gives the same P/R/S shift as the IDEA simulator,
for S2 cases 1, 2, 3, 4a and 4b, and S4 case 1.

**How:** The test is parametrized over each run in `idea_orientations.SHIFTS`.
For each one, it computes the logical matrix from the run's normal and
in-plane rotation, then `logical_shift` from that matrix and the run's
position. The result must equal the reference shift within 0.001 mm.

**Assumptions:**

- The reference shift of each run comes from the P/R/S shift of the
  frequency/phase events in `SimulationProtocol_INF.dsv`, divided by
  18286.07 units per mm, as `idea_orientations.py` describes.

#### `test_console_position_round_trip`

**Checks:** `console_to_position` converts Head 1, Left 2, Anterior 3 to
(dSag, dCor, dTra) = (2, -3, 1), and `position_to_console` gives the input
back.

**How:** The test calls `console_to_position(1.0, 2.0, 3.0)` and compares the
result with [2.0, -3.0, 1.0]. It then calls `position_to_console` on that
result and compares it with (1.0, 2.0, 3.0).

**Assumptions:** None.

#### `test_phase_encode_swap_is_inplane_90_degrees`

**Checks:** A transverse orientation with `dInPlaneRot` = π/2, the
phase-encode swap, gives eP = Y and eR = -X.

**How:** The test calls `logical_matrix` with normal (0, 0, 1) and
`inplane_rot_rad` = π/2. It compares the eP row with [0, 1, 0] and the eR row
with [-1, 0, 0], within 1e-9.

**Assumptions:** None.

### 3.14 Scanner raw data (`test_twix.py`)

`vb_pulseq.twix` reads the slice geometry and the ADC data of a Siemens
scanner run. `read_protocol_file` and `geometry_from_protocol` turn the
ASCCONV block of a protocol text, from a stand-alone `.pro` file or from a
`.dat` file's header, into a `SliceGeometry`. `read_scan` reads the
image-scan ADCs of a `.dat` file with `twixtools`, into a `Scan`. `profile`
Fourier-transforms the averaged ADCs of a `Scan` into a magnitude profile
along the readout. `tests/tools/fake_twix.py` writes a `.dat`
file with `twixtools.write_twix`, for a given geometry and given ADC data.

**Assumptions for the whole file:**

- `fake_twix.py` writes each `.dat` file with `twixtools.write_twix`, not a
  real scanner. The tests check that `read_scan` reads back what
  `write_fake_twix` wrote; they do not check the reader against a file that a
  scanner produced.
- `geometry_from_protocol`'s `table_position_mm` comes from
  `lPtabAbsStartPosZ`. Its unit is not verified; `twix.py` says to compare it
  only between runs.
- The profile direction on the scanner, which value of `readout_sign` matches
  increasing pixel index, is not known until scanner test 9 (see
  `docs/plans/wall-crossings.md`, decision D8). The tests below check
  `profile`'s own convention for `readout_sign`, not the scanner's readout
  direction.

#### `test_read_protocol_file_parses_ascconv`

**Checks:** `read_protocol_file` reads the ASCCONV block of a protocol text
file: a float value, a quoted string without its quotes, and tab-separated
`key\t = \tvalue` lines like the IDEA files; a line outside the block is
ignored.

**How:** The test writes a short protocol text to `tmp_path`, with one line
before the `### ASCCONV BEGIN ###` marker, three ASCCONV lines (a normal, a
position and a quoted `tPatientPosition`), and one line after
`### ASCCONV END ###`. It calls `read_protocol_file` and compares the result
with a dict of the three expected keys and values.

**Assumptions:** None.

#### `test_geometry_from_protocol_defaults_missing_values_to_zero`

**Checks:** `geometry_from_protocol` gives 0 for a missing numeric field and
"" for a missing patient position, when only the normal is given.

**How:** The test calls `geometry_from_protocol` with a mapping that has only
`sSliceArray.asSlice[0].sNormal.dTra`. It checks that `position_mm` is
(0, 0, 0), that `inplane_rot_rad`, `thickness_mm`, `readout_fov_mm`,
`phase_fov_mm` and `table_position_mm` are each 0.0, and that
`patient_position` is "".

**Assumptions:**

- Since normalizing an all-zero normal is undefined, only the normal is given
  a nonzero value; every other field is left out of the mapping.

#### `test_geometry_reads_patient_and_table_position`

**Checks:** `geometry_from_protocol` reads `tPatientPosition` into
`patient_position` and `lPtabAbsStartPosZ` into `table_position_mm`.

**How:** The test builds a protocol mapping with `lPtabAbsStartPosZ` set to
-120.0 and `tPatientPosition` "HFS". It checks that the geometry's
`patient_position` is "HFS" and `table_position_mm` is -120.0.

**Assumptions:** None beyond the file's assumption that the unit of
`lPtabAbsStartPosZ` is not verified.

#### `test_read_scan_keeps_image_adcs_in_order`

**Checks:** `read_scan` returns the image-scan ADCs of a `.dat` file in
acquisition order, as a complex array of shape (averages, channels, samples).

**How:** The test builds 10 ADCs of 2 channels and 512 samples, each filled
with a different constant (1 to 10), and writes them to a fake twix file with
`write_fake_twix`. It calls `read_scan` and checks that `scan.path` is the
file path, that `scan.data` has shape (10, 2, 512) and is complex, and that
each ADC's data equals the constant of its row.

**Assumptions:**

- `write_fake_twix` writes one image-scan ADC for each row of `adc_data`, in
  order, so an ADC that reads back with the constant of row i shows that
  `read_scan` kept that order.

#### `test_read_scan_rejects_adcs_of_different_sizes`

**Checks:** `read_scan` raises `ValueError` when the image-scan ADCs of a file
do not all have the same number of samples.

**How:** The test writes a fake twix file with an object-dtype `adc_data`
array of two rows of different shapes, (2, 512) and (2, 256) samples. It
calls `read_scan` and checks that it raises `ValueError`.

**Assumptions:**

- `write_fake_twix` only iterates over the first axis of `adc_data` and
  converts each row separately with `np.asarray`, so an object array of
  differently shaped rows still writes a valid file with ADCs of different
  sizes.

#### `test_profile_puts_a_point_at_its_position`

**Checks:** `profile` puts the magnitude peak of a k-space point object at
the point's position: +20 mm with `readout_sign` 1, and -20 mm with
`readout_sign` -1. The pixel size is 0.5 mm, for a 128 mm readout FOV, 2x
oversampling and 512 samples.

**How:** The test builds k-space samples `exp(2j*pi*k*x0)` for a point at
x0 = 20 mm, with k = (n - N/2) / (N * pixel_mm) for each sample index n; this
is the discrete Fourier transform of a pure complex exponential, so it gives
a single peak at x0. It calls `profile` with `readout_sign` 1 and checks that
position 0 is at pixel index N/2, that the pixel step is 0.5 mm, and that the
peak is at +20 mm within half a pixel. It calls `profile` again with
`readout_sign` -1 and checks that the peak is at -20 mm within half a pixel.

**Assumptions:**

- The k-space samples match `profile`'s own FFT convention: `ifftshift`
  before the forward FFT so that sample N/2 is k = 0, then `fftshift` so that
  position 0 is pixel N/2.

#### `test_profile_averages_before_the_magnitude`

**Checks:** Averaging 10 ADCs of the same signal plus independent noise,
before taking the magnitude, lowers the noise level away from the signal peak
by about the square root of 10, within 20 %.

**How:** The test builds a point signal at position 0 plus independent
complex Gaussian noise (seed 0), for 10 ADCs. It calls `profile` on the first
ADC alone and on all 10 averaged, and takes the standard deviation of the
magnitude at positions more than 2 mm from the peak, for each. It checks that
the standard deviation of the 10-ADC profile is the standard deviation of the
1-ADC profile divided by the square root of 10, within a relative 20 %.

**Assumptions:**

- This checks that `profile` averages the complex ADCs, which cancels
  independent noise, rather than averaging already-computed magnitudes,
  which would not.

#### `test_profile_combines_channels_by_root_sum_of_squares`

**Checks:** `profile` combines two channels, each with a point signal of a
different constant amplitude at the same position, as the root-sum-of-squares
of their magnitudes: 3 and 4 combine to 5.

**How:** The test builds k-space data for two channels, one a constant 3.0
and the other a constant 4.0, both a point at position 0. It calls `profile`
and checks that the magnitude at position 0 is 5.0 times the number of
samples, and that the magnitude away from the peak (index 0) is close to 0.

**Assumptions:** None beyond the file's assumptions.

### 3.15 ACR phantom crossings (`test_acr_phantom.py`)

`vb_pulseq.acr_phantom` models the ACR phantom as a cylinder and finds where a
column's line crosses it. `Phantom` holds the phantom's centre, in console
Head/Left/Anterior, and its tilt of the phantom axis from the untilted axis
(sagittal, coronal), in degrees. `line_crossings` gives the 0 or 2 points
where a line, through a point and along a direction, crosses the cylinder
wall or the two end planes, as `Crossing` objects with the distance along the
line, the surface, whether the line enters the phantom there, and the
incidence angle. `crossing_sensitivities` gives, for each crossing of a
`SliceGeometry`'s column line, how far it moves for a 1 mm shift of the UI
position along eR or eS, or a 1 degree in-plane rotation, by central
difference.

**Assumptions for the whole file:**

- The phantom is an ideal cylinder with the inside dimensions from the ACR
  Large Phantom Guidance: radius 95 mm, half-length 74 mm. It has no internal
  structures and no bubble.
- The tests use the orientation conventions of `orientation.py`, which come
  from the IDEA simulator.
- The expected values are analytic line-cylinder results.

#### `test_centred_transverse_column_crosses_both_walls`

**Checks:** For an untilted, centred phantom, a transverse column through the
centre (eP = X) crosses the cylinder wall at -95 mm and +95 mm.

**How:** The test builds a `Phantom` centred at the scanner isocentre, gets
eP from `logical_matrix` for the transverse normal, and calls
`line_crossings` from the isocentre along eP. It sorts the two crossings by
`s_mm` and compares them with [-95.0, 95.0] within 1e-6 mm. It checks that
both crossings' `surface` is "wall".

**Assumptions:** None beyond the file's assumptions.

#### `test_centred_sagittal_column_crosses_both_end_faces`

**Checks:** For the same phantom, a sagittal column through the centre
(eP = Z) crosses the end faces at -74 mm and +74 mm, and the crossing at
-74 mm is the head end.

**How:** The test gets eP for the sagittal normal and calls `line_crossings`
from the isocentre. It sorts the two crossings by `s_mm` and compares them
with [-74.0, 74.0] within 1e-6 mm. It checks that the crossing at -74 mm has
`surface` "head end" and the crossing at +74 mm has `surface` "feet end".

**Assumptions:**

- Scanner +z is toward the feet, so the head end of the phantom is the
  crossing at -74 mm along +eP.

#### `test_offset_column_length_and_sensitivity`

**Checks:** A transverse column 60 mm from the axis, along eR, is a chord of
the 95 mm circle at 60 mm from its centre: length
2 * sqrt(95**2 - 60**2) = 147.31 mm. The chord's length changes by
-1.629 mm for each further mm of shift along eR.

**How:** The test builds a point 60 mm from the isocentre along eR and calls
`line_crossings` along eP. It compares the length (the difference of the
sorted crossings' `s_mm`) with 147.31 mm within 0.01 mm. It then builds a
`SliceGeometry` at the same point and orientation, calls
`crossing_sensitivities`, and sorts the two (`Crossing`, `Sensitivity`)
pairs by `s_mm`. It checks that the first pair's crossing is entering and the
second's is not, then compares the second pair's `per_mm_r` minus the
first's with -1.629 within 0.005.

**Assumptions:** None beyond the file's assumptions.

#### `test_sagittal_inplane_rotation_length_and_sensitivity`

**Checks:** A sagittal column with a 20 degree in-plane rotation has a chord
length of 157.50 mm. The length's sensitivity to the in-plane rotation has a
magnitude of 1.00 mm per degree.

**How:** The test gets eP for the sagittal normal with `inplane_rot_rad` set
to 20 degrees in radians, and calls `line_crossings` from the isocentre. It
compares the chord length with 157.50 mm within 0.01 mm. It builds the
matching `SliceGeometry`, calls `crossing_sensitivities`, sorts the two
pairs by `s_mm`, checks that the first crossing is entering and the second
is not, and compares the absolute difference of the second pair's
`per_deg_inplane` minus the first's with 1.00 within 0.01.

**Assumptions:**

- The sign of the sensitivity depends on the rotation direction; the test
  checks only its magnitude.

#### `test_line_outside_the_phantom_has_no_crossing`

**Checks:** A sagittal column more than 95 mm from the axis misses the
phantom.

**How:** The test builds a point at console Left 110, Anterior 110 and calls
`line_crossings` along the sagittal eP. It checks that the result is an
empty list.

**Assumptions:** None.

#### `test_tilted_phantom_lengthens_the_axial_line`

**Checks:** A phantom with a 5 degree sagittal tilt, with a centred sagittal
column, has a chord length of 148.56 mm: longer than the 148 mm inside
length.

**How:** The test builds a `Phantom` with `tilt_deg=(5.0, 0.0)` and calls
`line_crossings` from the isocentre along the sagittal eP (no in-plane
rotation). It compares the chord length with 148.56 mm within 0.01 mm.

**Assumptions:**

- The column stays parallel to the untilted axis while the phantom's own
  axis tilts, so the column is no longer parallel to the phantom axis; this
  is why the chord is longer than the phantom's length along its own axis.

#### `test_phantom_centre_moves_the_crossings`

**Checks:** A phantom centred at console Left 10, with a transverse column
through the scanner isocentre (not re-centred on the phantom), crosses the
wall at -85 mm and +105 mm.

**How:** The test builds a `Phantom` with `centre_console_mm=(0.0, 10.0,
0.0)` and calls `line_crossings` from the isocentre (not the phantom centre)
along the transverse eP. It compares the sorted crossings' `s_mm` with
[-85.0, 105.0] within 1e-6 mm.

**Assumptions:** None beyond the file's assumptions.

#### `test_surface_change_gives_nan_sensitivity`

**Checks:** A sagittal column through the centre, in-plane rotated by
atan(95 / 74) (about 52.08 degrees) so that it meets the rim where the wall
and an end face join, has a NaN `per_deg_inplane` sensitivity with a
non-empty `note`.

**How:** The test builds a `SliceGeometry` for the sagittal normal at this
in-plane rotation, from the isocentre, and calls `crossing_sensitivities`.
It checks that at least one of the two crossings has a NaN
`per_deg_inplane`, and that every crossing with a NaN sensitivity has a
non-empty `note`.

**Assumptions:**

- A +-0.5 degree change of the in-plane rotation moves this crossing between
  the end face and the wall, which is why the central difference is NaN.

#### `test_sagittal_tilt_moves_the_head_end_anterior`

**Checks:** A phantom with a 2 degree sagittal tilt, with a transverse
column with the phase encode swapped (eP = Y, in-plane rotation pi/2) at
Head +50, crosses at Anterior -93.31 mm and +96.80 mm.

**How:** The test builds a `Phantom` with `tilt_deg=(2.0, 0.0)`, gets eP for
the transverse normal with `inplane_rot_rad` set to pi/2, and calls
`line_crossings` from console Head +50. It compares the sorted crossings'
`s_mm` with [-93.31, 96.80] within 0.01 mm.

**Assumptions:**

- The tilt moves the cross-section's circle off-centre along A/P away from
  Head 0, which is why the two crossings are not symmetric around 0.

#### `test_coronal_tilt_moves_the_head_end_left`

**Checks:** The same setup with a 2 degree coronal tilt instead of a
sagittal one, and a transverse column along L/R (eP = X, no in-plane
rotation), crosses at Left -93.31 mm and +96.80 mm.

**How:** The test builds a `Phantom` with `tilt_deg=(0.0, 2.0)`, gets eP for
the transverse normal with no in-plane rotation, and calls `line_crossings`
from console Head +50. It compares the sorted crossings' `s_mm` with
[-93.31, 96.80] within 0.01 mm.

**Assumptions:** None beyond the file's assumptions.

### 3.16 Wall positions (`test_wall_positions.py`)

`vb_pulseq.wall_positions` measures the ACR phantom walls in a reconstructed
readout profile, against the predicted crossings from
`vb_pulseq.acr_phantom.line_crossings`. `measure_walls` gives a `WallEdge` for
each crossing: the 50 % point between a background and a plateau median, and
the 10-90 % edge width, both found by linear interpolation between profile
samples, or NaN with a note when they cannot be found. `filter_response`
gives the relative amplitude response of the receive filter from noise-only
scans, so a profile can be corrected for it before measurement.

**Assumptions for the whole file:**

- The profiles are synthetic: erf-smoothed rectangles on the 512-pixel,
  0.5 mm grid, standing in for an ACR phantom section, not scanner data.
  Where a test adds noise, it comes from a seeded generator
  (`np.random.default_rng(0)`).
- The 10-90 % edge width comes from linear interpolation between pixels. On
  this 0.5 mm grid it comes out larger than the analytic width of the
  Gaussian-blurred step (about 0.93 mm measured against about 0.87 mm
  analytic), which the 0.1 mm test tolerance allows for.

#### `test_measure_walls_finds_the_50_percent_points`

**Checks:** The 50 % point of each wall edge is within 0.05 mm of the true
edge position, both in the profile's own grid order and with the positions
and the profile reversed.

**How:** The test builds an erf-blurred rectangle profile of a 190 mm
phantom section on the 0.5 mm grid, with walls at +-95 mm. It calls
`measure_walls` with the two wall `Crossing`s that `line_crossings` would
give for a centred transverse column, and checks that the measured 50 %
points are -95 mm and +95 mm within 0.05 mm. It repeats the check with
`x_mm` and the profile both reversed, as `readout_sign` -1 gives in
`twix.profile`.

**Assumptions:**

- The rectangle edges fall exactly on a grid point, so the erf edge's 50 %
  point is exactly at +-95 mm before measurement.

#### `test_measure_walls_gives_the_edge_width`

**Checks:** The measured 10-90 % edge width of the blurred rectangle is
within 0.1 mm of the analytic width of a Gaussian-blurred step.

**How:** The test uses the same profile. It compares each edge's
`edge_width_mm` with `2 * norm.ppf(0.9) * sigma_mm`, the 10 %-to-90 % width
of a normal CDF of standard deviation `sigma_mm`.

**Assumptions:** None beyond the file's assumptions.

#### `test_measure_walls_with_noise`

**Checks:** With 2 % Gaussian noise added to the profile, the 50 % points
are still within 0.2 mm of +-95 mm.

**How:** The test adds noise from `np.random.default_rng(0)`, scaled to 2 %
of the plateau, to the blurred rectangle profile, and checks the same two
50 % points with a looser tolerance.

**Assumptions:**

- The noise seed is fixed, so the test does not show what happens for other
  noise realizations.

#### `test_background_outside_the_profile_is_zero_with_a_note`

**Checks:** When a crossing's background window falls entirely outside the
profile, `measure_walls` gives a background of 0 and a non-empty note.

**How:** The test shortens the profile to +-97 mm, so the background window
(3 to 15 mm beyond each wall) has no sample of the profile, and checks that
`background` is 0.0 and `note` is not empty for both edges.

**Assumptions:** None beyond the file's assumptions.

#### `test_missing_edge_gives_nan_with_a_note`

**Checks:** A profile with no plateau-to-background step gives a NaN 50 %
point and a non-empty note, for both crossings.

**How:** The test uses a flat profile at the plateau value, and checks that
`measured_mm` is NaN and `note` is not empty for both edges.

**Assumptions:** None beyond the file's assumptions.

#### `test_filter_response_is_one_at_the_centre`

**Checks:** `filter_response` recovers a known amplitude roll-off from
noise-only scans: about 1 in the central half of the profile, tapering by a
cosine to about 0.5 at the ends.

**How:** The test builds a `Scan` of seeded white noise in the image domain,
scaled by the known roll-off and transformed to k-space with the algebraic
inverse of `twix.profile`'s transform, with 50 ADCs and 4 channels. It
checks that `filter_response` has 512 values, that the centre value is
within 10 % of 1, and that the other values, except the outer 5 pixels at
each end, are within 10 % of the roll-off.

**Assumptions:**

- The outer 5 pixels at each end are excluded because the 9-pixel moving
  average and the Fourier transform have edge effects there.
- 50 ADCs and 4 channels make the power estimate stable enough for the 10 %
  tolerance; the test does not check the estimate's variance directly.

### 3.16.1 The `vb-wall-crossings` command (`test_wall_crossings.py`)

`vb_pulseq.wall_crossings` is the `vb-wall-crossings` command. For each run
(a raw data file or a protocol file) it reads the slice geometry, finds
where the column line crosses the ACR phantom with `vb_pulseq.acr_phantom`,
and prints the predicted crossings and their sensitivities. For a raw data
file it also computes the readout profile with `vb_pulseq.twix.profile` and
measures the walls in it with `vb_pulseq.wall_positions.measure_walls`,
optionally after dividing by a noise-derived filter response.

Every run in these tests is a transverse slice (`sNormal.dTra = 1`, no
in-plane rotation), for which `orientation.logical_matrix` gives eP along
the console Left direction. So a phantom centred at console Left L, with the
UI position at the isocentre, gives predicted crossings of a centred,
untilted phantom at L - 95 mm and L + 95 mm (radius 95 mm). A raw data
run's target profile is a rectangle, 1 inside and 0 outside, with each edge
smoothed by an erf of 0.8 mm FWHM on the 512-sample readout grid, so its
50 % point sits at the rectangle's nominal edge.

**Assumptions for the whole file:**

- The raw data files are written by `twixtools.write_twix` through
  `tests/tools/fake_twix.py`, not by a scanner.
- In the raw data tests, the rectangle profile is offset from the predicted
  wall position (0.6 mm, or 20.6 mm in the readout-sign test), so a
  correctly measured wall is a different number from its prediction.
- The command tests find numbers in the printed output by a
  regular-expression value match, not by a fixed column, since the exact
  layout of the output is not specified.
- The readout sign on the scanner is not tested directly: only the
  synthetic mirroring behaviour of `--readout-sign`, on profiles built by
  inverting `twix.profile`'s transform, is checked.

#### `test_protocol_file_prints_predictions_only`

**Checks:** For a protocol file, which has no raw data, the command prints
predicted crossings at -95 mm and +95 mm, and does not report a measured
wall.

**How:** The test writes a transverse protocol file at the isocentre, with
the phantom centred at the isocentre, and runs `main` on it. It checks that
the printed output has numbers within 0.05 mm of -95 mm and of 95 mm, and
that "measured" (case-insensitive) does not appear.

**Assumptions:**

- The check for "measured" is a wording check on the output text, not a
  check of its layout.

#### `test_raw_data_file_prints_measured_walls`

**Checks:** For a raw data file of a centred transverse column, the command
prints both the predicted and the measured walls, and the measured walls
are close to the offset rectangle's true edges.

**How:** The test writes a fake twix file with a 190 mm rectangle profile
(radius 95 mm) centred 0.6 mm from the phantom centre, and runs `main` with
the phantom centred at the isocentre. It checks that "measured" appears in
the output, that numbers near -95 mm and +95 mm appear (the predictions),
and that numbers near -94.4 mm and +95.6 mm appear (the measured walls,
0.6 mm from the predictions).

**Assumptions:**

- The 0.6 mm offset between the rectangle and the phantom centre means the
  test cannot pass by printing the prediction twice; a correctly measured
  wall must be a different number.

#### `test_other_patient_position_stops`

**Checks:** A patient position other than "HFS" or empty stops the command
with `SystemExit`.

**How:** The test writes a protocol file with `tPatientPosition` "FFS" and
checks that `main` raises `SystemExit`.

**Assumptions:** None beyond the file's assumptions.

#### `test_different_table_positions_warn`

**Checks:** Two runs with different table positions (`lPtabAbsStartPosZ`)
print a warning.

**How:** The test writes two protocol files that differ only in
`lPtabAbsStartPosZ`, runs `main` on both, and checks that "warning"
(case-insensitive) appears in the output.

**Assumptions:**

- The phantom centre is valid for one table position only; the test checks
  only that the command warns, not that its predictions change.

#### `test_readout_sign_mirrors_the_profile`

**Checks:** The same raw data file gives edges that mirror about 0 when
`--readout-sign` is -1 instead of +1.

**How:** The test writes one fake twix file with a rectangle profile
centred at 20.6 mm along the readout (positions for readout sign +1). It
runs `main` with `--readout-sign 1` and a phantom centred at console Left
20, and checks that the measured edges are near -74.4 mm and +115.6 mm. It
runs `main` again on the same file with `--readout-sign -1` and a phantom
centred at console Left -20, and checks that the measured edges are near
-115.6 mm and +74.4 mm.

**Assumptions:**

- Without the sign correctly mirroring the profile, no edge would fall
  inside the 10 mm search window of these predictions, so the test would
  fail rather than silently pass with the wrong sign.

### 3.17 Edge-scan model (`test_edge_model.py`)

`edge_model` gives the column profile of a `.seq` file along the logical step
axis of an edge scan, "S" (the excitation profile) or "R" (the refocusing
profile), the same pulse choice as `column_cross_section`. `edge_signal` gives
the fraction of that column's signal that is inside the phantom, for a column
centred at each of a set of positions, a wall position, a width scale and a
side. The tests use module-scoped fixtures that build `5mm_bw260` and
`3mm_bw260`, as `test_column.py` does, and run for both versions and both
axes.

**Assumptions for the whole file:**

- The model uses the ideal `.seq` waveforms, simulated by
  `rf_profiles.pulse_profiles`. It ignores relaxation, gradient delays and the
  receive coil sensitivity across the step range.
- The default profile is complex: β² for "R", conj(Mxy) for "S" (see D7 in
  `docs/plans/edge-fit.md`). The `model` fixture calls `edge_model(seq, axis)`
  without `complex_profile`, so it uses this default. `|profile|` is the same
  for the complex and the magnitude profile, so `fwhm_mm` is the same for both.
  `edge_signal` differs a little along "S", and no test compares the two.
- The same simulation assumptions as `test_rf_sim.py` and `test_column.py`
  apply: no relaxation, no B1 or B0 error, the gradient constant during the
  RF, and 401 positions from −2W to +2W (grid step W/100).

#### `test_edge_model_widths_match_column_cross_section`

**Checks:** `fwhm_mm` agrees with `column_cross_section`'s FWHM of the same
pulse (excitation for "S", refocusing for "R"), within the grid step of
`rf_profiles` (W/100).

**How:** The test compares `model.fwhm_mm` with `cross.excitation.fwhm_m` (in
mm) for axis "S", or `cross.refocusing.fwhm_m` for axis "R".

**Assumptions:**

- `column_cross_section`'s FWHM is measured on the same 401-point grid, with
  no interpolation. `edge_model`'s FWHM is interpolated. The grid-step
  tolerance allows for that difference.

#### `test_edge_signal_is_zero_outside_and_one_inside`

**Checks:** With the wall at 0, scale 1 and side +1, the inside fraction is
below 0.01 at 3W outside the wall and above 0.99 at 3W inside.

**How:** The test calls `edge_signal` at u_mm = −3W and u_mm = +3W and checks
each fraction against its bound.

**Assumptions:** None.

#### `test_edge_signal_is_half_at_the_wall_for_a_symmetric_profile`

**Checks:** With the column centred on the wall (1.7 mm), the fraction is 0.5
within 0.01.

**How:** The test calls `edge_signal` at u_mm equal to the wall position and
compares the result with 0.5.

**Assumptions:**

- The profile is symmetric enough that half of it is on each side of its own
  centre. The test does not check this separately.

#### `test_edge_signal_side_mirrors_the_curve`

**Checks:** For a wall at −0.6 mm, the curve for side −1 is the mirror image
of the curve for side +1 about the wall.

**How:** The test evaluates `edge_signal` at `wall + offsets` with side +1 and
at `wall - offsets` with side −1, for 25 offsets from 0.1 mm to 3W. The two
results must be equal within 10⁻⁶.

**Assumptions:** None.

#### `test_scale_changes_the_width_of_the_edge`

**Checks:** The 10–90 % rise distance of the curve at scale 2 is twice the
rise distance at scale 1, within 2 %.

**How:** For each scale, the test evaluates `edge_signal` on 20001 positions
over ±4W × scale around the wall (0), then reads back the positions where the
signal is 10 % and 90 % by interpolating position against signal (the signal
rises monotonically). The rise distance is the difference of those two
positions.

**Assumptions:**

- The signal is monotonic enough over the evaluated range for this
  interpolation to be valid. The test does not check monotonicity directly.

#### `test_unknown_axis_raises`

**Checks:** `edge_model` raises `ValueError` for an axis that is not "R" or
"S".

**How:** The test calls `edge_model(seq, "Q")` and checks that it raises.

**Assumptions:** None.

### 3.18 Edge fit (`test_edge_fit.py`)

`fit_edge` fits `amplitude * edge_signal(model, u_mm, wall, scale, side) +
baseline` to a measured or synthetic edge-scan signal, with
`scipy.optimize.least_squares`. It tries `side` +1 and −1 and keeps the fit
with the smaller sum of squares. `data_profile` and `data_widths` give a
model-free FWHM and 10–90 % edge width from the derivative of the signal
against step position. `coarse_fits` repeats `fit_edge` on evenly spaced
subsets of the steps. The tests make synthetic scans with the "S" axis
`edge_model` of `5mm_bw260`, with a true wall at +1.3 mm, scale 1.05,
amplitude 100 and baseline 5, at 0.5 mm steps over ±8 mm around the wall
unless a test says otherwise.

**Assumptions for the whole file:**

- The synthetic data comes from `edge_model` and `edge_signal`.
  A mistake shared between the model and the fit is not caught by these
  tests.
- Only the "S" axis of `5mm_bw260` is used to build synthetic data. The "R"
  axis and the 3 mm version are not exercised here.

#### `test_fit_recovers_the_parameters_without_noise`

**Checks:** Without noise, the fitted wall is within 0.01 mm of the true wall
and the fitted scale is within 0.005 of the true scale.

**How:** The test builds a noiseless signal at 0.5 mm steps over ±8 mm around
the true wall, fits it, and compares `wall_mm` and `scale` with the true
values.

**Assumptions:** None beyond the file's assumptions.

#### `test_fit_recovers_the_wall_with_noise`

**Checks:** With noise, every fitted wall is within 0.1 mm of the true wall,
and the reported standard deviation, averaged over seeds, is between 0.3 and
3 times the actual spread of the fitted walls.

**How:** The test adds seeded Gaussian noise (standard deviation 2) to the
clean signal, for seeds 0 to 19, and fits each noisy signal. It checks that
every `wall_mm` is within 0.1 mm of the true wall. It compares the mean of
the 20 `wall_sd_mm` values with the sample standard deviation (ddof 1) of the
20 `wall_mm` values.

**Assumptions:**

- 20 seeds are enough for the reported standard deviation to fall within a
  factor of 3 of the sample spread. The test does not check the reported
  standard deviation against a closed-form value.

#### `test_fit_finds_the_side`

**Checks:** Data built with `side` −1 is fit with `side` −1.

**How:** The test builds the synthetic signal with `side=-1` and checks that
`fit_edge` returns `side == -1`.

**Assumptions:** None.

#### `test_data_widths_match_the_model`

**Checks:** The FWHM from `data_widths`, on noise-free data, agrees with
`model.fwhm_mm * scale` within 0.25 mm.

**How:** The test builds a noiseless signal at 0.25 mm steps over ±8 mm
around the true wall and compares the FWHM from `data_widths` with
`model.fwhm_mm` times the true scale.

**Assumptions:**

- `data_widths` is measured on 0.25 mm steps, coarser than the model's
  interpolated crossings. The 0.25 mm tolerance allows for that.

#### `test_coarse_fits_agree_with_the_full_fit`

**Checks:** For noise-free data at 0.5 mm steps and `every=2`, `coarse_fits`
gives 2 fits, each with a wall within 0.02 mm of the full fit, and the
result does not depend on the order of the input steps.

**How:** The test compares each of the 2 fits from `coarse_fits` with the
full fit from `fit_edge`. It then permutes the steps and signal with a
seeded random permutation, runs `coarse_fits` again, and checks that the
walls of the permuted result are equal, within 10⁻⁹, to the walls of the
unpermuted result.

**Assumptions:**

- `coarse_fits` sorts by step position internally, so this test's permutation
  check depends on that sort, not on `fit_edge` being order-independent by
  itself.

#### `test_too_few_steps_raises`

**Checks:** `fit_edge` raises `ValueError` with fewer than 6 steps.

**How:** The test fits the first 5 of the 0.5 mm-step positions and checks
that `fit_edge` raises.

**Assumptions:** None.

#### `test_repeated_positions_raise`

**Checks:** `fit_edge` raises `ValueError` when two steps share a position.

**How:** The test takes the first 7 of the 0.5 mm-step positions, sets the
second position equal to the first, and checks that `fit_edge` raises.

**Assumptions:** None.

### 3.19 The `vb-edge-fit` command (`test_edge_scan.py`)

`read_edge_scan` reads the raw data files of an edge scan, one file for each
step of a column across a phantom wall. It finds the logical step axis (R or
S) from the file positions, checks that the files agree on orientation,
thickness and table position, and sums each file's profile over a region of
the readout. `wall_console_position` converts a wall position on the step
axis to console Head, Left and Anterior. `main`, the `vb-edge-fit` command,
reads the files and a `.seq` file, fits the wall with
`vb_pulseq.edge_fit.fit_edge`, and prints the step table and the fit. The
tests build a synthetic edge scan with fake Siemens raw data files: a
sagittal slice (normal (1, 0, 0)), 17 files with Left from −4 to +4 mm in 0.5
mm steps, a 128 mm readout FOV, 5 mm thickness, "HFS", table position 0, one
channel, one ADC and 512 samples per file.

**Assumptions for the whole file:**

- The files are written by `twixtools.write_twix` through
  `tests/tools/fake_twix.py`, not by a scanner.
- Each fake file has one channel, one ADC and a flat profile along the
  readout (a single non-zero raw-data sample at the DC index), so the region
  sum does not test a real profile shape.
- The profile direction on the scanner (the `readout_sign` argument of
  `twix.profile`) is not tested.
- For this sagittal geometry, `orientation.logical_matrix` gives eS = −X, so
  the step axis is S and S = −Left. The flat amplitude of each file follows
  `edge_signal` of the 5 mm "S" model (`edge_model(seq, "S")`, the default
  complex profile) at the file's S position, for a wall at 1.3 mm, side +1
  and a small baseline, the same construction as
  `tests/tools/test_edge_fit.py`.

#### `test_read_edge_scan_finds_the_slice_axis_and_positions`

**Checks:** `read_edge_scan` picks axis "S", and its `u_mm`, `matrix` and
`first_position_mm` match the expected values for the 17-file sagittal scan.

**How:** The test compares `scan.u_mm` with S positions computed directly by
`orientation.logical_shift`, within 0.001 mm, compares `scan.matrix` with the
sagittal logical matrix, within 10⁻⁹, and compares `scan.first_position_mm`
with the first file's (Left, 0, 0) position.

**Assumptions:** None beyond the file's assumptions.

#### `test_read_edge_scan_rejects_a_changed_orientation`

**Checks:** `read_edge_scan` raises `ValueError` when one file's slice normal
differs from the first file's.

**How:** The test writes the 17 files with file index 5 given a slice normal
of (1, 0.1, 0) instead of (1, 0, 0), and checks that `read_edge_scan` raises.

**Assumptions:**

- The changed normal moves `logical_matrix` by more than `MATRIX_TOLERANCE`
  (10⁻⁶). The test does not check the exact error message.

#### `test_read_edge_scan_rejects_a_changed_readout_shift`

**Checks:** `read_edge_scan` raises `ValueError` when one file's dTra
position differs from the others, at a fixed sagittal normal.

**How:** The test writes the 17 files with file index 5 given `dtra_mm=2.0`,
and checks that `read_edge_scan` raises.

**Assumptions:**

- For this sagittal geometry, a dTra change moves the P shift, not the R or
  S shift. Since the step axis is S, the changed P shift exceeds
  `STEP_TOLERANCE_MM` (0.01 mm) across the files.

#### `test_read_edge_scan_rejects_different_table_positions`

**Checks:** `read_edge_scan` raises `ValueError` when one file's table
position differs from the others.

**How:** The test writes the 17 files with file index 5 given `table_mm=5.0`,
and checks that `read_edge_scan` raises.

**Assumptions:** None beyond the file's assumptions.

#### `test_region_outside_the_profile_raises`

**Checks:** `read_edge_scan` raises `ValueError` when `region_mm` has no
readout position inside a file's profile.

**How:** The test calls `read_edge_scan` on the 17 files with `region_mm =
(200.0, 210.0)`, outside the profile's position range (about −128 to +127.5
mm, for a 128 mm readout FOV, 2x oversampling and 512 samples), and checks
that it raises.

**Assumptions:** None beyond the file's assumptions.

#### `test_command_prints_the_fitted_wall`

**Checks:** `main`, run on the 17 fake files and the `.seq` file of the same
sequence, prints a fitted wall within 0.05 mm of the true wall (1.3 mm).

**How:** The test writes the `5mm_bw260` sequence to a `.seq` file, runs
`main` with the file paths, `--seq` and `--region -5 5`, captures stdout, and
finds the number after a "wall" label with a regular expression, so the
comparison does not depend on the exact column layout of the printed step
table and fit report.

**Assumptions:**

- A regular-expression match on the word "wall" finds the intended number.
  The test does not check the rest of the printed output.

#### `test_wall_console_position_for_a_sagittal_scan`

**Checks:** For a sagittal scan whose first step is at S = 0, the console
position of the wall at S = 1.3 mm is Head 0, Left −1.3, Anterior 0.

**How:** The test builds an `EdgeScan` directly, with the sagittal logical
matrix and `first_position_mm = (0, 0, 0)`, and compares
`wall_console_position(scan, 1.3)` with the expected `(head_mm, left_mm,
anterior_mm)`, each within 10⁻⁶.

**Assumptions:**

- eS = −X for this sagittal geometry, so S = −Left. The test does not
  exercise the R axis or a non-sagittal geometry.
