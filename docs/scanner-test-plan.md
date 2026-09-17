# Scanner test plan: `vb-spin-echo` column spin echo with readout

Status (2026-09-16): not run yet. The simulator tests are done
([simulator-test-plan.md](simulator-test-plan.md)): S1 to S6 and S9 to S11
passed, S12 is recorded, S7 is not possible in the simulator and S8 is
conditional.

These tests check what only spins and hardware can show. The simulator tests
already cover part of each one: see
[What the simulator covers](#what-the-simulator-covers). S1 to S12 in this plan
are the tests of [simulator-test-plan.md](simulator-test-plan.md).

In the IDEA simulator, POET applied a UI shift along H/F (the table axis) as a
table move, and locked the slice thickness, the readout FOV and the phase FOV to
the FOV definition. It is not known yet whether the scanner does the same: test 1
checks both before the tests that shift or scale the column.

All the tests use one ACR large MRI phantom (see [Phantom](#phantom)), except
the optional test 13, which needs fat. The phantom has no small object, so the
position tests use the phantom's inside walls, and the width tests can use its
slice-thickness ramps.

`vb-spin-echo` writes six versions: column width 5 mm or 3 mm, each with
readout bandwidth 100, 260 or 400 Hz/pixel. Unless a test says otherwise, run
it with the 260 Hz/pixel version of both widths. Test 16 compares the column
widths and test 17 compares the bandwidths. Run the tests in three sessions,
in the order in [Test order](#test-order).

All gradients are capped at 20 mT/m and 50 T/m/s, below the 32 mT/m and
130 T/m/s hardware limits. The cap limits the readout bandwidth to about
426 Hz/pixel, and the crushers use 3 cycles so that every version fits TE 20 ms.
The cap applies on each logical axis: in an oblique orientation a physical
axis carries more than one logical gradient and can exceed it (S12: 22.9 mT/m
and 57.3 T/m/s on Z in the double-oblique case).

## Sequences under test

Defaults of `SpinEchoParams`, Siemens 3T (B0 2.89 T). File names are
`vb_spin_echo_<width>_bw<bandwidth>.seq`.

### Column width

| Item | 5 mm | 3 mm |
|---|---|---|
| Nominal thickness, both pulses | 5 mm | 3 mm |
| Select gradient, both pulses | 4.70 mT/m, ramp 0.10 ms | 7.83 mT/m, ramp 0.16 ms |
| Slice rephaser | 19.9 mT/m, 1.12 ms | 19.9 mT/m, 1.61 ms |
| Simulated column cross-section (FWHM), z × y | 5.1 × 4.7 mm | 3.1 × 2.8 mm |
| Relative column area (signal in a uniform phantom) | 1 | about 0.36 |
| Crushers (on y, 3 cycles across the width) | 19.8 mT/m, 1.11 ms | 19.9 mT/m, 1.58 ms |
| Gradient area on y after the 180° (crusher and half the select lobe) | 6.0 cycles across the width | 6.1 cycles across the width |
| Fat displacement along y and z | about 2.1 mm | about 1.3 mm |
| FOV definition (readout × phase × slice) | 128 × 5 × 5 mm | 128 × 3 × 3 mm |

### Readout bandwidth

`vb-spin-echo-bandwidths` prints these values, and more bandwidths.

| Item | 100 Hz/pixel | 260 Hz/pixel | 400 Hz/pixel |
|---|---|---|---|
| Actual bandwidth per pixel | 100.2 Hz | 260.4 Hz | 398.6 Hz |
| ADC dwell | 19.5 µs | 7.5 µs | 4.9 µs |
| ADC bandwidth (1 / dwell) | 51.3 kHz | 133.3 kHz | 204.1 kHz |
| ADC duration (512 samples) | 9.98 ms | 3.84 ms | 2.51 ms |
| Readout gradient | 4.71 mT/m, ramp 0.10 ms | 12.23 mT/m, ramp 0.25 ms | 18.72 mT/m, ramp 0.38 ms |
| Readout prephaser (before the 180°) | 19.8 mT/m, 1.60 ms | 20.0 mT/m, 1.66 ms | 20.0 mT/m, 1.76 ms |
| Shortest TE, 5 mm / 3 mm | 18.64 / 19.70 ms | 17.94 / 19.12 ms | 18.14 / 19.32 ms |
| Fat shift along the readout | 4.2 pixels (2.1 mm) | 1.6 pixels (0.8 mm) | 1.05 pixels (0.52 mm) |
| Relative SNR | 1 | 0.62 | 0.50 |
| Echo shift for each 10 µs of readout gradient delay | 0.5 samples | 1.3 samples | 2.0 samples |

### The same in all versions

| Item | Value |
|---|---|
| 90° excitation | SLR linear-phase excitation (sigpy `ex`, alpha phase canceled), 6 ms, TBW 6, select gradient on the slice axis (z) |
| 180° refocusing | SLR spin-echo refocusing (sigpy `se`), 6 ms, TBW 6, phase 90°, select gradient on the phase-encode axis (y) |
| RF bandwidth | 1 kHz |
| 10–90 % profile edges | about 1 mm (0.9 mm for the 90°, 1.0 mm for the 180°) |
| Peak B1 | 90°: 6.1 µT; 180°: 22.8 µT |
| ∫B1² dt per pulse | 90°: 33 µT²·ms; 180°: 264 µT²·ms |
| Readout | Along the column (x): 128 mm FOV, 0.5 mm, 256 pixels; 2× oversampling, 512 ADC samples over 256 mm; no phase encoding |
| Echo position | On sample 257 of 512 (1-based; 0-based N/2 = 256, where FFT-based reconstruction expects k = 0) |
| TE / TR | 20 ms / 5 s |
| Averages | 10, one TR each (sequence duration 50 s) |
| Gradient limits | 20 mT/m and 50 T/m/s for every gradient |
| Labels | NOPOS = NOROT = NOSCL = 0 (UI position, rotation and scaling applied); AVG = 0 to 9, set on the ADC of each average; all other counters 0 |
| Extra definitions | `BandwidthPerPixel`, `ReadoutOversamplingFactor` |

## Scanner setup

- Record: scanner model and software version, Pulseq interpreter version, coil (Head/Neck 20) and its selected elements, `.seq` file git commit.
- **To do: get the gradient coil hardware file (`.asc`) from the Prisma (XA60).** The offline PNS check (SAFE model, pypulseq `Sequence.calculate_pns`) needs it. Without it, the check can use only an example scanner.
  - Location on an NX-platform host (XA60 is an NX release), from the [safe_pns_prediction README](https://github.com/filip-szczepankiewicz/safe_pns_prediction): `...\MIDEA\NX***\Config\MriProduct\Measurement\InitMeas\MP_GPA_*.asc`. The README does not give the drive prefix or the full `NX***` folder name: confirm both on the scanner. If the folder is not there, search the host for `MP_GPA_*.asc`.
  - Older Windows software (VB to VE, n4 platform) keeps the file in `...\n4\pkg\MrServers\MrMeasSrv\Config\InitMeas\`. Do not use a file copied from a scanner with other software.
  - The file name suffix identifies the gradient system. Run `imprint` on the console to find which `MP_GPA_*` file applies. pypulseq gives `MP_GPA_K2309_2250V_951A_AS82.asc` as an example name for a Prisma.
  - If you cannot copy the file from the host, request the parameters on the MAGNETOM forum.
  - The file is Siemens-confidential. Put it in `data/` (see `data/README.md`), which git-ignores `.asc` files, and do not commit it. Record its file name and the `imprint` output.
- Phantom and coil: the ACR large MRI phantom (see [Phantom](#phantom)) in the Siemens Head/Neck 20 coil. At the start of each session, load, align and landmark it (see [Loading, alignment and landmark](#loading-alignment-and-landmark)), then acquire the reference images and measure the phantom (see [Reference images and measurements](#reference-images-and-measurements)). Optional: a fat/water phantom for test 13.
- Unless a test says otherwise, place the column in a transverse orientation at Head 0 (ACR slice 7 after the landmark), Left 0, Anterior 0, with the readout direction R>>L and the phase-encode direction A>>P.
- Set the H/F position of the phantom with the landmark (a table move), not with a UI shift, unless test 1 shows that the scanner applies a UI shift along H/F.
- Use the same position, adjustments and receive coil for all versions, so that the comparisons in tests 16 and 17 are valid.
- Reconstruction for the profile: Fourier transform of the 512 samples, then keep the central 256 pixels (the encoded 128 mm). The phantom is 190 mm across, more than 128 mm: tests 5, 8, 9, 10 and 11 use all 512 pixels (256 mm).
- Each run is 10 TRs of 5 s (50 s). A scan with 33 steps takes about 28 minutes.

### Phantom

From the [ACR Large Phantom Guidance](https://mriquestions.com/uploads/3/4/5/7/34572113/largephantomguidance.pdf):
an acrylic cylinder, inside diameter 190 mm and inside length 148 mm, filled
with 10 mM NiCl₂ and 75 mM NaCl. The outside has the words "NOSE" and "CHIN",
to orient it as a head, and an etched centre mark. ACR slice locations are
10 mm apart: slice 1 is at the CHIN end, on the vertex of the crossed wedges,
and slice 7 is 60 mm from it.

![Sagittal section of the ACR phantom](images/scanner-test-plan/phantom-sagittal.svg)

*Figure 1. Sagittal section through the phantom axis, as the console shows it
(Head up, Anterior left), after the landmark on ACR slice 7. To scale for the
walls; the positions of the internal parts are schematic. Take the real
positions from the reference images.*

Parts of the phantom that the tests use:

- **Uniform section** around ACR slice 7 (the ACR uniformity slice): only solution.
- **Inside walls.** The cylinder wall is 95 mm from the axis. Across a 5 mm column, its curve differs from a plane by 0.03 mm, so it is a sharp, flat edge when the column is parallel to the axis. The flat end faces are 74 mm from the centre.
- **Slice-thickness ramps** in ACR slice 1: two crossed 1 mm slots, filled with the solution, at a 10:1 slope to the transverse plane. A column along R/L through a ramp shows its H/F profile 10 times longer along the readout.
- **Low-contrast sheets** at ACR slices 8 to 11: thin plastic sheets that appear as dips in a profile along H/F.
- **Bubble.** A bubble of a few cm³ is left in the phantom on purpose. It is at the top (anterior). Find it on the reference images and keep wall scans and profile sums away from it.

Geometry that affects the tests:

- **Symmetry.** In a transverse orientation the cross-section is a circle: an in-plane rotation, a phase-encode swap or a reversed readout does not change the profile of a centred column. In a sagittal or coronal orientation the cross-section is a 190 × 148 mm rectangle, and these changes are visible.
- **Walls 95 mm off-centre.** Gradient non-linearity there moves the column a little. Compare with the reference images with distortion correction off (see above).
- **Readout band.** The 190 mm diameter fills ±95 mm of the ±128 mm oversampled band. A readout shift of more than about 30 mm moves a wall out of the band.
- **Relaxation.** The NiCl₂ solution has shorter T1, T2 and T2* than water.

Column placements used by the tests (shifts as Head, Left, Anterior):

| Use | Orientation | Column | Tests |
|---|---|---|---|
| Uniform section | Transverse, readout R/L | Head 0 (ACR slice 7), Left 0, Anterior 0 | 2, 4, 5 (step 4), 8, 16, 17 |
| Noise only | Sagittal, phase encode A>>P (readout H/F) | Left 110, Anterior 110: neither slab cuts the phantom | 5 |
| Outside the column | Sagittal, readout H/F | Left 80, Anterior −80: both slabs cut the phantom, the column does not | 6 |
| Walls | Sagittal, readout H/F | W1 and W2: step Left across +95 and −95 mm (Anterior 0). W3 and W4: step Anterior across −95 and +95 mm (Left 0). Sum Head −5 to +5 mm of each profile. | 7, 9 |
| Ramps | Transverse (z width) or coronal with phase encode H>>F (y width), readout R/L | ACR slice 1 (landmark moved), Anterior on a ramp | 7, 12 |

![Column placements in a transverse section](images/scanner-test-plan/column-placements.svg)

*Figure 2. Column placements in a transverse section at Head 0, as the console
shows it (Anterior up, patient Left on the right). To scale. A sagittal run is
a column along H/F, so it shows as a point.*

### Loading, alignment and landmark

Do these steps at the start of each session. The planned commands
`vb-wall-crossings` and `vb-edge-fit` accept only head first supine, and use
positions relative to this landmark.

![Loading the ACR phantom in the Head/Neck 20 coil](images/scanner-test-plan/phantom-loading.svg)

*Figure 3. The ACR phantom in the Head/Neck 20 coil, side view, not to scale.*

**Load**

1. Keep the phantom in the scanner room before the session, so that it is at room temperature.
2. Carry the phantom level. Do not shake it: the bubble breaks up into small bubbles that are hard to see on the images.
3. Register the phantom as a patient, head first supine. Enter the weight that your site uses for phantoms, and record it. The SAR prediction of test 2 uses it.
4. Put the posterior part of the Head/Neck 20 coil on the table, with its head end toward the bore. Remove the anterior part.
5. If the site has an ACR phantom cradle for this coil, put it in the coil. If not, use pads.
6. Put the phantom in the head part of the coil. "NOSE" is up (anterior). The "CHIN" end is toward the feet.

**Align**

7. Centre the phantom L/R and A/P in the coil. Align the etched centre mark with the centre of the head part along H/F.
8. Put the bubble level on top of the phantom along H/F, then along L/R. Adjust the pads until the phantom is level in both directions.
9. Put pads at the sides, so that the phantom cannot move or turn. Examine the level again.
10. Put on the anterior part of the coil and lock it. Make sure that the console shows the coil.

**Landmark**

11. Align the laser with the etched centre mark. Landmark, and move the phantom to isocenter.
12. Acquire a product localizer. On the sagittal image, find the crossed wedges at the CHIN end (figure 1). Their vertex is ACR slice 1. ACR slice 7 is 60 mm from it, toward the head.
13. Measure the distance d from isocenter to ACR slice 7 along H/F (positive toward the head).
14. If d is 2 mm or less, keep this landmark. If not, move the table out. Put a narrow tape mark across the top of the phantom, d from the centre mark (toward the head when d is positive). Align the laser with the tape mark, landmark again and move to isocenter.
15. Acquire the localizer again. Make sure that ACR slice 7 is within 2 mm of Head 0.
16. From now to the end of the session, do not move the table and do not landmark again, unless the test order says so. After a table move, acquire the reference images and do the measurements again.
17. Wait at least 10 minutes after loading before a run whose signal a test compares, so that the solution is still. Acquire the reference images during this time.

### Reference images and measurements

The tests and the planned commands take the phantom position from these
images. Distortion correction off gives the reference images the same gradient
non-linearity as the column, so a difference between them comes from the
interpreter.

1. Select the head elements of the coil. If a protocol selects coil elements automatically, switch this off. Use the same elements for the reference images and for every column run. Record them.
2. Acquire product 2D images with distortion correction off, 0.5 mm pixels or smaller, and slices 3 mm thick or thinner:
   - sagittal through the phantom axis;
   - coronal through the phantom axis;
   - transverse at Head 0 (ACR slice 7);
   - transverse at ACR slice 1, for the ramp pilot only.
3. Read each position below as Head, Left and Anterior. For example, in the graphic slice positioning, put the centre of a thin slice on the feature and read the slice position. Use the same method in each session.
4. Measure these values and write them in the [setup record](#setup-record):

| Value | How to measure it | Used by |
|---|---|---|
| Phantom centre, Head | Midpoint of the two end faces, on the sagittal image | `vb-wall-crossings --phantom-centre` |
| Phantom centre, Left | Midpoint of the two side walls, on the transverse image at Head 0 | `vb-wall-crossings --phantom-centre` |
| Phantom centre, Anterior | Midpoint of the anterior and posterior walls, on the transverse image at Head 0 | `vb-wall-crossings --phantom-centre` |
| Sagittal tilt | On the sagittal image, the Anterior position of the posterior wall at Head +50 and −50 mm. Tilt = atan((A at +50 − A at −50) / 100 mm). Positive when the head end is more anterior. | `vb-wall-crossings --phantom-tilt` (first value) |
| Coronal tilt | On the coronal image, the Left position of the left wall at Head +50 and −50 mm. Tilt = atan((L at +50 − L at −50) / 100 mm). Positive when the head end is more to the left. | `vb-wall-crossings --phantom-tilt` (second value) |
| Wall positions | Left of each side wall and Anterior of each A/P wall, on the transverse image at Head 0 | Centre of each wall scan (tests 7, 9); expected positions (test 9) |
| Diameter | Distance between the side walls along the column line of test 8 | Test 8 |
| Bubble | Head range, and depth below the anterior wall | W4 (test 9), test 10 |
| Uniform section | Head range around Head 0 with no structure, on the sagittal and coronal images | `vb-edge-fit --region` |
| ACR slice 1 | Head position; Anterior position of each ramp, on the transverse image at slice 1 | Ramp pilot (test 7) |

5. If a tilt is more than 0.5°, move the table out, remove the anterior part of the coil and level the phantom again (from step 8 of the loading). Then do the landmark steps, the reference images and the measurements again. Over the 10 mm region that a wall scan sums, a tilt of 0.5° moves the wall by 0.09 mm. Over the 148 mm length of the phantom, it moves the wall by 1.3 mm.
6. Make sure that the uniform section includes Head −5 to +5 mm. The low-contrast sheet of ACR slice 8 is 10 mm from Head 0. If the uniform section is shorter, record it and use a shorter region.
7. Find out if the bubble is inside Head −5 to +5 mm at the anterior wall. If it is, record it: W4 (test 9) then needs another part of the uniform section, and its region depends on the readout direction (test 9 step 3).

## What the simulator covers

The S tests are in [simulator-test-plan.md](simulator-test-plan.md).

| Scanner test | Covered by the simulator | Still needs the scanner |
|---|---|---|
| 1. Load and geometry | Load, geometry fields, locked FOV fields (S1, S7) | Whether the scanner UI locks the same FOV fields; repeat the load if the scanner's interpreter build differs |
| 2. RF power, B1, SAR | RF amplitude scaling (S11) | SAR and B1+rms prediction, flip-angle check |
| 3. ADC dwell | Dwell in the protocol, ADC timing, no preparation error at 4.9 µs (S10) | Confirm the accepted dwell on hardware |
| 4. Echo formation | Nominal ADC and gradient timing as played (S1, S6); echo on sample 256 (0-based) of 512 with ideal gradients (S9) | Gradient delay, eddy currents, amplitude and phase stability |
| 5. Receive filter | None | All |
| 6. Crushers | Crusher areas as played (S1); in the simulator the UI cannot scale them (S7) | Residual signal outside the column |
| 7. Cross-section | Predicted widths from the played waveforms (S6) | Measured widths |
| 8. Readout profile | Readout amplitude and direction (S1, S3); the UI cannot change the readout FOV in the simulator (S7) | Measured length and edge width |
| 9. UI translation | The shift on each logical axis, not the offset frequencies (S2, S5, S6) | The offset frequencies, which the simulator does not play: the wall positions on each axis |
| 10. UI rotation | Physical gradients in every orientation (S3) | Wall positions in the profile in oblique orientations |
| 11. Rotation and shift | Offsets with rotation (S4, S6) | One combined run |
| 12. UI scaling | None: in the simulator the UI cannot change the FOV (S7) | Only if the scanner UI can change the FOV (test 1): then all of it |
| 13. Chemical shift | None | All |
| 14. Gradient load, PNS | Simulator messages, physical waveforms (S12) | Real PNS, heating, acoustic noise |
| 15. Raw data | Counters, samples, centre column, flags (S9) | Twix export, dwell time in the raw data, and that the scanner does not average the ADCs |
| 16. Width comparison | Items 3 and 6 (S1, S12) | Signal, SNR, measured widths, leakage |
| 17. Bandwidth comparison | Item 3 (S10); echo sample and PNS level for each bandwidth (S9, S12) | SNR, echo position, sharpness, filter |

## Test order

The tests are numbered by topic. Run them in three sessions, in this order: the
tests that can stop or change the others first, then runs grouped by column
position so that each position is prescribed once. Tests 16 and 17 mostly
compare data from the other tests.

### Before the first session

- The wall crossings: `vb-wall-crossings` (see README.md) computes where the column line crosses the phantom's walls and end faces for each run, and, for raw data, measures the walls in the profile (tests 8 to 11). Give it the phantom centre and tilt from the reference images. Check its predictions against the reference images before session 3. The profile direction (`--readout-sign`) is not known until test 9 step 3; until then it is +1.
- The edge fit: `vb-edge-fit` (see README.md) fits a wall scan with the edge that the `.seq` file predicts, and gives the wall position, the column FWHM and the edge width. `--every 2` fits every second step, to show whether coarse steps are enough (test 7).

### Session 1: checks that can change the plan, and the uniform section

1. **Setup.** Load, align and landmark the phantom. Acquire the reference images and do the measurements. Record the scanner, software and interpreter versions.
2. **Test 1.** It decides whether test 9 has an H/F step, whether the shifts in test 11 need an H/F component, and whether test 12 is possible.
3. **Test 2.** Every later run uses the calibration. Do the flip-angle steps with one version (5 runs), then set the calibrated reference voltage again.
4. **All six versions across the uniform section** (transverse, ACR slice 7), 400 Hz/pixel first, so that a dwell refusal shows before the other runs. The 6 runs (about 5 minutes) give the data for test 3, test 4, test 8 steps 1–3, test 14 (every version runs), test 16 item 1 and test 17 items 1, 2 and 4.
5. **Test 15.** Export the first run and open it before you continue.
6. **Same position:** test 9 step 3 (readout shifts of ±20 mm) and test 8 step 4 (20 mm shift, then in-plane 180°).
7. **Sagittal:** test 5 (noise only, 400 and 100 Hz/pixel), then test 6 for both widths, with the one-slab positions if there is signal.

Before session 2: compute the filter response (test 5), which test 8 divides by. Measure the echo positions (test 4) and the diameters (test 8).

### Session 2: widths and wall positions

At the start: load, align and landmark the phantom, then acquire the reference images and do the measurements again.

8. **Ramp pilot (test 7).** Put a second tape mark 60 mm toward the feet from the slice 7 mark, and landmark on it (ACR slice 1 is now Head 0). Acquire the transverse reference image at slice 1 and find the ramps. For each width, run transverse and coronal with phase encode H>>F. Then landmark on the slice 7 mark again, and acquire the reference images and do the measurements again.
9. **Test 7, fine wall scans:** phase-encode and slice axis for each width. A fine scan takes 28 minutes (5 mm) or 34 minutes (3 mm), about 2 hours for all four. If time is short, run one fine scan, and compare it with the edge fit and the ramps before the others.
10. **Test 9 steps 1–2:** the opposite walls, with coarse steps (about 14–18 minutes each).

Before session 3: fit the edges, compare the widths with the ramps (test 7), and compute the wall midpoints and separations (test 9). If test 9 fails, stop: tests 10 and 11 would fail for the same reason, and a fix with NOPOS = 1 needs S8 first.

### Session 3: rotation, and the conditional and optional tests

At the start: load, align and landmark the phantom, then acquire the reference images and do the measurements again.

11. **Test 10:** in each orientation, a centred run and two shifted runs. The in-plane rotation and the phase-encode swap are sagittal.
12. **Test 11.**
13. **Test 12:** only if test 1 found that the UI can change the FOV.
14. **Test 13:** optional, with a separate fat/water phantom, so last.

Then complete tests 16 and 17 from the data, and choose the column width and bandwidth.

## Scanner tests

### 1. Load and protocol geometry (includes minimum UI phase FOV)

For each version:

1. Load the `.seq` file. Confirm that the interpreter accepts the file, including the LABELSET extension and the FOV definition, and that the UI shows the sequence name with the column width and bandwidth.
2. Record the geometry that the UI shows after loading: readout FOV (expected 128 mm), phase FOV, slice thickness, orientation, and any readout resolution, bandwidth or oversampling fields.
3. **Minimum UI phase FOV.** Try to set the phase FOV to the column width (5 mm, then 3 mm) with the 128 mm readout FOV. That is 3.9 % and 2.3 % of the readout FOV. Record the smallest phase FOV that the UI accepts, and whether it is limited as a percentage of the readout FOV. The 3 mm version asks for a smaller phase FOV, so it is more likely to be clamped.
4. If the UI cannot show the column width, record the phase FOV that it uses instead. With NOSCL = 0, the interpreter may scale the y gradients by UI phase FOV ÷ column width. Compute the implied column width along y. Test 7 then measures the width to confirm.
5. If the phase FOV is clamped, decide on a fix before further tests. Options: a larger phase FOV in the FOV definition and a thickness that matches it; or NOSCL = 1.
6. S1 found in POET that the phase FOV is locked to the FOV definition (3.9 % and 2.3 %, below the nominal UI minimum of about 6.9 %), so steps 4 and 5 are expected not to apply. Confirm that the scanner UI does the same. In S7, POET also locked the slice thickness and the readout FOV: try to change each of the three fields on the scanner and record which ones revert. Because the phase FOV is below the UI minimum, also confirm that it stays at the column width after you save the protocol.
7. **H/F shift.** In a transverse orientation, shift the column 10 mm H/F on the UI. Record whether the scanner shifts the FOV or moves the table. In the IDEA simulator, POET applied this shift as a table move (S2). If the scanner also moves the table, a UI shift along H/F tests the table position, not the interpreter's offsets: test 9 skips its H/F step, and the shifts in test 11 need no H/F component, as in S4. The other tests place the column with shifts along L/R and A/P only.

Pass when each file loads and the FOV and slice thickness shown match its FOV definition, or the clamped value and its effect are known.

### 2. RF power, B1 and SAR

1. Run the transmitter calibration (adjustments) on the phantom and record the reference voltage. The NaCl in the phantom loads the coil more like a head than plain water does.
2. Start each protocol. Record the SAR and B1+rms that the scanner predicts, and any warning or refusal. The 180° peak B1 is 22.8 µT in all versions, so check it against the transmit coil's peak B1 limit.
3. Flip-angle check: step the transmitter reference voltage ±20 % in 10 % steps. The echo amplitude should be highest at the calibrated value.

Pass when the scanner runs the protocols without clipping or refusing them, and the echo is largest at the calibrated voltage.

### 3. ADC dwell and bandwidth acceptance

1. Run the 400 Hz/pixel version (4.9 µs dwell, 204 kHz ADC bandwidth). Record any error or warning about the ADC dwell time or receiver bandwidth.
2. If it is refused, find the shortest accepted dwell by running `vb-spin-echo-bandwidths` values between 260 and 400 Hz/pixel, and record the limit.
3. Check the raw data header: the dwell time and number of samples should match the table above.

Pass when all three bandwidths run with the expected dwell times, or the shortest accepted dwell is known.

In the simulator (S10), all three bandwidths prepared and ran with no error, with dwell times 19500, 7500 and 4900 ns. The scan headers have no dwell time field: take it from the protocol in the raw data.

### 4. Echo formation and timing

1. With the column across the uniform section, run each bandwidth. Each run acquires 10 averages.
2. Export the raw data. Echo magnitude should peak at sample 257 of 512 (1-based). The interpreter writes `ushKSpaceCentreColumn` 256 (0-based), the same sample, and with ideal gradients the simulator puts the echo there (S9).
3. Record the echo position in samples. A shift that grows with bandwidth points to a readout gradient delay: each 10 µs of delay moves the echo about 0.5, 1.3 and 2.0 samples at 100, 260 and 400 Hz/pixel. Estimate the delay from the three shifts.
4. Check the echo phase and amplitude from one repetition to the next.

Pass when the echo is within one sample of sample 257 at 100 Hz/pixel, the shifts are consistent with one gradient delay, and amplitude and phase are stable.

With ideal gradients (S9, S10 runs), k = 0 is on 0-based sample 255.999 at 100 Hz/pixel, 256.000 at 260 Hz/pixel and 255.979 at 400 Hz/pixel: take these as the zero-delay positions when you estimate the delay. At 400 Hz/pixel the ADC starts 3 µs after the readout flat top (S5), so a gradient delay above about 3 µs puts its first samples on the ramp.

### 5. Receive filter and oversampling

1. Acquire noise-only data with the 400 Hz/pixel and 100 Hz/pixel versions. Neither slab may cut the phantom: use a sagittal orientation with the column at Left 110, Anterior 110. If the UI does not allow that shift, use the largest one that keeps both slabs more than 95 mm from the phantom's axis.
2. Average the power spectrum of the 512-sample noise over the repetitions.
3. The spectrum should be flat over the central half (the encoded 128 mm) and roll off only in the outer half (the oversampled region).
4. With the column across the uniform section, check that the profile has no aliasing or intensity roll-off inside the central 128 mm. The solution fills ±95 mm, so the profile also shows the roll-off into the outer half. Keep the filter response (the square root of the noise spectrum) for test 8.

Pass when the filter roll-off is outside the encoded FOV at both bandwidths.

### 6. Crushers and suppression outside the column

1. Place the column just outside the phantom, with both the z slab and the y slab still cutting through it. This is possible only when the phantom's cross-section across the readout is not a rectangle aligned with the slabs, so use a sagittal orientation (readout H/F, along the phantom's axis) with the column at Left 80, Anterior −80. The column is 113 mm from the axis, and each slab cuts about 100 mm of solution.
2. Compare the signal with the column inside the phantom (the same orientation at Left 0, Anterior 0).
3. If there is signal, find which pulse it comes from: at Left 80, Anterior −110 only the 90° slab cuts the phantom, and at Left 110, Anterior −80 only the 180° slab does.

Pass when the signal outside is at noise level. Signal there means FID from the 180° or spins refocused outside the column. The crushers use 3 cycles (about 6 cycles across the column after the 180°, with half the select lobe), fewer than in earlier versions, so this test checks that it is still enough. Test 16 compares how much gets through for the two widths.

### 7. Column cross-section (edge scans)

Use a sagittal orientation with the readout along H/F, parallel to the phantom wall.

1. Step the UI position Anterior across the wall along the phase-encode axis, in 0.5 mm steps over ±8 mm (5 mm version) or 0.25 mm steps over ±5 mm (3 mm version) around the wall position from the reference images (W3 in figure 2). Keep Left within 2 mm of the phantom centre: a 2 mm error broadens the edge by about 0.1 mm. At each step, record the signal summed over Head −5 to +5 mm of the profile. This region is symmetric about Head 0, so the sum does not depend on the readout direction.
2. Repeat along the slice axis: step Left across the side wall (W1), with Anterior within 2 mm of the phantom centre.
3. Differentiate signal against position to get each profile. Measure the FWHM and the 10–90 % edge width.

Expected FWHM: about 4.7 mm along y and 5.1 mm along z (5 mm version), and 2.8 mm along y and 3.1 mm along z (3 mm version). Edges are about 1 mm in both. If test 1 found a clamped phase FOV, compare with the width implied there.

A fine scan takes about 28 minutes (5 mm) or 34 minutes (3 mm). Two ways to shorten it:

- **Coarse steps.** Fit the edge with the shape that S6 predicts, with position and width as the parameters. If the fit matches the fine scan of one wall, use 1 mm steps (5 mm version) or 0.5 mm steps (3 mm version) for the other walls in tests 9 to 11.
- **Ramps (pilot).** Place the column at ACR slice 1, with Anterior on one ramp (from the reference image), readout R/L. In a transverse orientation the profile along the readout shows the z profile 10 times longer (about 51 mm FWHM for 5 mm). In a coronal orientation with phase encode H>>F, it shows the y profile. Each is one run. Run each ramp, or both at once if one column covers both, and combine the two FWHMs as the ACR formula does (width = 0.2 × top × bottom / (top + bottom)) to cancel phantom tilt. The 1 mm slot blurs the profile: include it in the predicted shape. If the ramp widths match the fine edge scans, use the ramps for the width comparisons in tests 12 and 16.

### 8. Readout profile along the column

1. Place the column across the uniform section (transverse, readout R/L). Reconstruct all 512 pixels for each bandwidth, and divide by the filter response from test 5.
2. Measure the inside diameter in the profile, between the 50 % points of the two walls. It should match the diameter measured along the same line on the reference image (nominal 190 mm, 380 pixels at 0.5 mm).
3. Measure the 10–90 % width of each wall along the profile. It should be about one to two pixels (0.5–1 mm).
4. Shift the readout by 20 mm, then rotate in-plane by 180° on the UI. This reverses the readout direction, so the profile should mirror. The shift is needed because the profile of a centred column is symmetric. In the simulator (S3, in-plane 180°), the readout gradient reverses on the physical axis, and the logical waveforms and the scan headers do not change (no `REFLECT` flag).

Pass when the diameter is within one pixel of the reference image at all bandwidths. A consistent scale error means a readout gradient amplitude or FOV scaling error (see test 12).

### 9. UI translation

Do S2, S5 and S6 first. They give the offset of each pulse directly, so this
test only has to confirm them on spins.

1. **Select axes.** Scan across both opposite walls along each select axis (sagittal orientation, as in test 7): W1 and W2 on the slice axis, and W3 and W4 on the phase-encode axis (figure 2). Centre each scan on the wall position from the reference images. Test 7 gives one wall of each pair. Use the coarse steps from test 7 for the others. Find the 50 % point of each wall.
2. The midpoint of each pair should match the phantom's axis on the reference images, and the distance between them the diameter measured there. The midpoint checks the position, and the distance checks that the offsets scale with the shift. The walls are 95 mm off-centre, so this also checks the RF frequency offsets at large offsets.
3. **Readout axis.** With the column across the uniform section (transverse, all 512 pixels), shift by +20 mm and −20 mm along the readout axis. Both walls should move in the profile by −20 mm and +20 mm (40 pixels), with the same diameter. This checks the ADC frequency offset that the interpreter derives from the readout gradient. Do not shift more than about 30 mm, or a wall leaves the band.
4. **H/F.** Only if test 1 found that the scanner applies a UI shift along H/F: in a transverse orientation, scan across one end face along the slice axis, at the Head position of the end face from the reference images. If the scanner moves the table instead, the interpreter never gets an H/F offset, and there is nothing to test.

Pass when each wall is at the position expected from the reference images, to within one pixel (0.5 mm).

If the walls are not where expected, the DSP does not apply the offsets as S2 read them. A fix that puts the offsets in the `.seq` file with NOPOS = 1 needs S8 first.

### 10. UI rotation

Do S3 first: it compares the physical gradients with the UI rotation in every
orientation below. In each orientation, run the column through the centre of
the phantom, then with a 20 mm readout shift and a shift along one select axis.
Reconstruct all 512 pixels. From the UI rotation and position and the phantom
position on the reference images, compute where the column line crosses the walls
and end faces, and compare with the wall positions in the profile. Choose select
shifts where these positions change quickly with the shift: in a transverse
orientation, a column about 60 mm from the axis crosses 147 mm of solution, and
this length changes by about 1.6 mm for each mm of shift.

- sagittal and coronal;
- single-oblique (for example T>C 20°);
- double-oblique (for example T>C 20° and >S 15°);
- in-plane rotation (for example 20°), and the phase-encode direction swapped. Do these in a sagittal orientation, not transverse, where the circular cross-section hides them. In a sagittal orientation, a 20° in-plane rotation lengthens the 148 mm by about 1 mm for each degree, and swapping the phase-encode direction changes the length from 148 mm (readout H/F) to 190 mm (readout A/P) (figure 4).

![Readout lines for the in-plane checks](images/scanner-test-plan/sagittal-orientations.svg)

*Figure 4. Readout lines of the in-plane checks, in a sagittal section through
the phantom axis (Head up, Anterior left). To scale.*

Pass when the wall positions in each orientation match the computed positions to within one pixel, with signal similar to transverse.

### 11. Rotation and off-center together

Do S4 and S6 first. Use a double-oblique orientation with the column shifted along all three axes (for example 15 mm, −25 mm, 20 mm). Compare the wall positions in the profile with the computed positions (test 10), and do one coarse edge scan across a wall along each select axis (test 7). The wall is not parallel to an oblique column, so the edge scan gives the position of the column, but a wider edge than test 7.

Pass when the wall and edge positions match the positions computed from the reference images, to within one pixel.

### 12. UI scaling (NOSCL = 0)

This test confirms the effect of UI scaling on signal and width. In the simulator, POET locked the slice thickness,
the readout FOV and the phase FOV, so S7 was not possible. If scanner test 1
finds the same lock on the scanner, this test is not possible either: record
that and skip it. Otherwise, do the steps below on each field that the scanner
UI can change.

1. Change the UI slice thickness to twice the column width (10 mm or 6 mm). In the uniform section, the signal should about double; the ramp profile or an edge scan along z should give about twice the width.
2. If the UI allows it, change the phase FOV and check the width along y in the same way.
3. Change the UI readout FOV from 128 mm to 256 mm. If the interpreter scales Gx, the diameter in test 8 should appear half as long in pixels.

Pass when the widths and the profile scale follow the UI values. If they do not, the interpreter ignores the FOV definition for scaling: record this.

### 13. Chemical shift (optional)

- **Select axes.** With the 1 kHz RF bandwidth, fat (−3.4 ppm, about 420 Hz at 2.89 T) is selected about 0.42 column widths from water along both select axes: about 2.1 mm for the 5 mm version and 1.3 mm for the 3 mm version.
- **Readout.** Fat is shifted along the profile by 4.2, 1.6 and 1.05 pixels (2.1, 0.8 and 0.52 mm) at 100, 260 and 400 Hz/pixel.

The ACR phantom has no fat, so this test needs a separate fat/water phantom. In it, edge scans for the fat signal should show the fat column displaced along y and z, and the fat profile shifted along the readout, by those amounts.

### 14. Gradient load, PNS and acoustics

1. Run all six versions. Record any PNS warning, gradient heating or duty-cycle message, and a qualitative note on acoustic noise.
2. Every gradient is at most 20 mT/m with slew rate at most 50 T/m/s on each logical axis. In an oblique orientation a physical axis can carry more (S12: 22.9 mT/m and 57.3 T/m/s on Z, double-oblique). The largest are the readout prephaser (20 mT/m for 1.6–1.8 ms), the slice rephaser (19.9 mT/m for 1.1–1.6 ms), the crushers (20 mT/m for 1.1 ms at 5 mm and 1.6 ms at 3 mm) and the 400 Hz/pixel readout (18.7 mT/m for 2.5 ms).
3. If the scanner reports a PNS level, compare it with the offline SAFE prediction made with the `.asc` file from Setup. Offline, with the example hardware only (not a real scanner), every version peaks at about 44 %, on the y axis (the crushers).

Pass when no version is refused, and any PNS warning, heating message or acoustic observation is recorded.

### 15. Raw data

For each version, confirm that the raw data (twix) exports and opens with 512 samples for each ADC, one ADC for each TR (10 ADCs), the dwell time from the table above, and no unexpected counters or flags. Each ADC must have a different average counter (MDH `ushAcquisition`, `Ave` in mapVBVD), 0 to 9 in acquisition order, and all other counters 0. Confirm that the scanner does not average the 10 ADCs into one before the raw data is written.

The simulator gives the expected headers (S9): 10 scans of 512 samples with `ushAcquisition` 0 to 9, other counters 0, `ushKSpaceCentreColumn` 256, no cut-off and readout off-centre 0; flags `ONLINE` on every ADC, `FIRSTSCANINSLICE` on the first and `LASTSCANINSLICE`, `LASTSCANINMEAS` and `PHASEFFT` on the last. The interpreter sends each ADC as its own scan. Record these flags in the raw data, and in particular whether bit 19 (`SWAPPED`) appears with phase encode R>>L, as in the simulator: a reader that honours it may swap the readout and phase-encode axes.

### 16. 5 mm and 3 mm comparison

Run both widths at 260 Hz/pixel one after the other, with the same phantom, position, orientation, adjustments and number of repetitions. Compare:

1. **Signal and SNR.** In the uniform section, the 3 mm profile should be about 0.36 of the 5 mm profile (ratio of the simulated column areas), with the same noise. Record the measured signal ratio and the SNR of each.
2. **Measured widths.** Compare the FWHM and edge widths from test 7 (edge scans or ramps) with the expected values. A 3 mm column whose width is much larger than 3 mm points to clamped phase FOV scaling (test 1) or a gradient amplitude error.
3. **Minimum UI phase FOV.** Record whether the UI accepts the phase FOV for each width (test 1), and the effect on the measured y width. In S1 the UI kept the phase FOV of both widths at the FOV definition.
4. **Suppression outside the column.** Compare the residual signal from test 6 as a fraction of the in-column signal. The 3 mm column has less signal, so the same leakage is a larger fraction of it.
5. **Positioning accuracy.** Compare the wall positions from tests 9 to 11. An offset of about 1 mm is small for the 5 mm column and large for the 3 mm column.
6. **Gradient load.** The 3 mm crushers and slice rephaser stay at 20 mT/m for longer (crushers 1.58 ms against 1.11 ms). Compare the results of test 14. In the simulator, the relative PNS level (threshold / limit) is 0.552 / 0.442 for 3 mm and 0.541 / 0.433 for 5 mm (transverse), and 0.555 / 0.444 and 0.543 / 0.434 (sagittal): about 2 % higher for 3 mm, with no stimulation.
7. **Chemical shift.** If test 13 is done, compare fat displacement along y and z as a fraction of the column width (about the same for both).

Decide from these results which column width to use.

### 17. Bandwidth comparison

Run the three bandwidths of one width one after the other, with the same phantom, position, orientation, adjustments and number of repetitions. Compare:

1. **SNR.** Expected relative SNR 1, 0.62 and 0.50 at 100, 260 and 400 Hz/pixel (SNR ∝ 1/√bandwidth). Record the measured SNR of each profile.
2. **Echo position.** Compare the echo shifts from test 4, and the gradient delay they imply.
3. **Dwell acceptance.** Record the result of test 3 for 400 Hz/pixel. The simulator accepted 4.9 µs (S10).
4. **Profile sharpness.** Compare the edge width along the profile from test 8. At 100 Hz/pixel the 10 ms ADC is short against the T2* of water, so little blurring is expected at any of the three. The NiCl₂ solution has a shorter T2* than water: if the 100 Hz/pixel walls are wider, that is the cause.
5. **Chemical shift.** If test 13 is done, compare the fat shift along the readout with 4.2, 1.6 and 1.05 pixels.
6. **Filter roll-off.** Compare the noise spectra from test 5.
7. **Gradient load.** Compare the results of test 14.

Decide from these results which bandwidth to use.

## Results log

### Setup record

Record one row for each landmark: at the start of each session, and after each
table move.

| Session | Date | Coil elements | Weight entered | Landmark (ACR slice) | Phantom centre H, L, A (mm) | Tilt sagittal, coronal (°) | Wall positions L+, L−, A+, A− (mm) | Bubble | Uniform section (Head, mm) | Notes |
|---|---|---|---|---|---|---|---|---|---|---|
| | | | | | | | | | | |

### Tests

Record one row for each test and version that you run. Use the version name,
for example `5mm_bw260`.

| Test | Version | Date | Scanner / software / interpreter | Result | Notes |
|---|---|---|---|---|---|
| 1 | | | | | Minimum UI phase FOV: |
| 2 | | | | | |
| 3 | | | | | Shortest accepted dwell: |
| 4 | | | | | Echo shift (samples) at 100 / 260 / 400 Hz/px: |
| 5 | | | | | |
| 6 | | | | | |
| 7 | | | | | FWHM y: , z: |
| 8 | | | | | Measured diameter: |
| 9 | | | | | Wall separation L/R, A/P: |
| 10 | | | | | |
| 11 | | | | | |
| 12 | | | | | |
| 13 | | | | | |
| 14 | | | | | |
| 15 | | | | | |
| 16 | 5mm_bw260, 3mm_bw260 | | | | Signal ratio 3 mm / 5 mm: |
| 17 | | | | | SNR at 100 / 260 / 400 Hz/px: |
