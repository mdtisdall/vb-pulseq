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

`vb-spin-echo` writes six versions: column width 5 mm or 3 mm, each with
readout bandwidth 100, 260 or 400 Hz/pixel. Unless a test says otherwise, run
it with the 260 Hz/pixel version of both widths. Test 16 compares the column
widths and test 17 compares the bandwidths.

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

- Record: scanner model and software version, Pulseq interpreter version, coil, `.seq` file git commit.
- **To do: get the gradient coil hardware file (`.asc`) from the Prisma (XA60).** The offline PNS check (SAFE model, pypulseq `Sequence.calculate_pns`) needs it. Without it, the check can use only an example scanner.
  - Location on an NX-platform host (XA60 is an NX release), from the [safe_pns_prediction README](https://github.com/filip-szczepankiewicz/safe_pns_prediction): `...\MIDEA\NX***\Config\MriProduct\Measurement\InitMeas\MP_GPA_*.asc`. The README does not give the drive prefix or the full `NX***` folder name: confirm both on the scanner. If the folder is not there, search the host for `MP_GPA_*.asc`.
  - Older Windows software (VB to VE, n4 platform) keeps the file in `...\n4\pkg\MrServers\MrMeasSrv\Config\InitMeas\`. Do not use a file copied from a scanner with other software.
  - The file name suffix identifies the gradient system. Run `imprint` on the console to find which `MP_GPA_*` file applies. pypulseq gives `MP_GPA_K2309_2250V_951A_AS82.asc` as an example name for a Prisma.
  - If you cannot copy the file from the host, request the parameters on the MAGNETOM forum.
  - The file is Siemens-confidential. Put it in `data/` (see `data/README.md`), which git-ignores `.asc` files, and do not commit it. Record its file name and the `imprint` output.
- Phantoms:
  - a large uniform water phantom with a flat, sharp edge (for the edge scans in test 7);
  - a small vial (about 10 mm diameter) that you can place off-center (for tests 9 to 11);
  - an object of known length along the column, for example two vials a measured distance apart (for test 8);
  - optional: a fat/water phantom (for test 13).
- Acquire a product localizer for each phantom setup, so you can place the column on it.
- Unless a test says otherwise, place the column at isocenter in a transverse orientation, with the readout direction R>>L and the phase-encode direction A>>P.
- Use the same position, adjustments and receive coil for all versions, so that the comparisons in tests 16 and 17 are valid.
- Reconstruction for the profile: Fourier transform of the 512 samples, then keep the central 256 pixels (the encoded 128 mm).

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
| 9. UI translation | The shift on each logical axis, not the offset frequencies (S2, S5, S6) | The offset frequencies, which the simulator does not play: the vial runs on each axis |
| 10. UI rotation | Physical gradients in every orientation (S3) | One oblique vial run |
| 11. Rotation and shift | Offsets with rotation (S4, S6) | One combined vial run |
| 12. UI scaling | None: in the simulator the UI cannot change the FOV (S7) | Only if the scanner UI can change the FOV (test 1): then all of it |
| 13. Chemical shift | None | All |
| 14. Gradient load, PNS | Simulator messages, physical waveforms (S12) | Real PNS, heating, acoustic noise |
| 15. Raw data | Counters, samples, centre column, flags (S9) | Twix export, dwell time in the raw data, and that the scanner does not average the ADCs |
| 16. Width comparison | Items 3 and 6 (S1, S12) | Signal, SNR, measured widths, leakage |
| 17. Bandwidth comparison | Item 3 (S10); echo sample and PNS level for each bandwidth (S9, S12) | SNR, echo position, sharpness, filter |

## Scanner tests

### 1. Load and protocol geometry (includes minimum UI phase FOV)

For each version:

1. Load the `.seq` file. Confirm that the interpreter accepts the file, including the LABELSET extension and the FOV definition, and that the UI shows the sequence name with the column width and bandwidth.
2. Record the geometry that the UI shows after loading: readout FOV (expected 128 mm), phase FOV, slice thickness, orientation, and any readout resolution, bandwidth or oversampling fields.
3. **Minimum UI phase FOV.** Try to set the phase FOV to the column width (5 mm, then 3 mm) with the 128 mm readout FOV. That is 3.9 % and 2.3 % of the readout FOV. Record the smallest phase FOV that the UI accepts, and whether it is limited as a percentage of the readout FOV. The 3 mm version asks for a smaller phase FOV, so it is more likely to be clamped.
4. If the UI cannot show the column width, record the phase FOV that it uses instead. With NOSCL = 0, the interpreter may scale the y gradients by UI phase FOV ÷ column width. Compute the implied column width along y. Test 7 then measures the width to confirm.
5. If the phase FOV is clamped, decide on a fix before further tests. Options: a larger phase FOV in the FOV definition and a thickness that matches it; or NOSCL = 1.
6. S1 found in POET that the phase FOV is locked to the FOV definition (3.9 % and 2.3 %, below the nominal UI minimum of about 6.9 %), so steps 4 and 5 are expected not to apply. Confirm that the scanner UI does the same. In S7, POET also locked the slice thickness and the readout FOV: try to change each of the three fields on the scanner and record which ones revert. Because the phase FOV is below the UI minimum, also confirm that it stays at the column width after you save the protocol.
7. **H/F shift.** In a transverse orientation, shift the column 10 mm H/F on the UI. Record whether the scanner shifts the FOV or moves the table. In the IDEA simulator, POET applied this shift as a table move (S2). If the scanner also moves the table, the steps that shift the column along H/F in tests 7, 9, 11 and 12 test the table position, not the interpreter's offsets: change them before those tests, as S2 and S4 did (a sagittal orientation for a slice-axis shift, and shifts without an H/F component).

Pass when each file loads and the FOV and slice thickness shown match its FOV definition, or the clamped value and its effect are known.

### 2. RF power, B1 and SAR

1. Run the transmitter calibration (adjustments) on the uniform phantom and record the reference voltage.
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

1. In the uniform phantom, run each bandwidth. Each run acquires 10 averages.
2. Export the raw data. Echo magnitude should peak at sample 257 of 512 (1-based). The interpreter writes `ushKSpaceCentreColumn` 256 (0-based), the same sample, and with ideal gradients the simulator puts the echo there (S9).
3. Record the echo position in samples. A shift that grows with bandwidth points to a readout gradient delay: each 10 µs of delay moves the echo about 0.5, 1.3 and 2.0 samples at 100, 260 and 400 Hz/pixel. Estimate the delay from the three shifts.
4. Check the echo phase and amplitude from one repetition to the next.

Pass when the echo is within one sample of sample 257 at 100 Hz/pixel, the shifts are consistent with one gradient delay, and amplitude and phase are stable.

With ideal gradients (S9, S10 runs), k = 0 is on 0-based sample 255.999 at 100 Hz/pixel, 256.000 at 260 Hz/pixel and 255.979 at 400 Hz/pixel: take these as the zero-delay positions when you estimate the delay. At 400 Hz/pixel the ADC starts 3 µs after the readout flat top (S5), so a gradient delay above about 3 µs puts its first samples on the ramp.

### 5. Receive filter and oversampling

1. Acquire noise-only data: the column in air, well away from the phantom, with the 400 Hz/pixel and 100 Hz/pixel versions.
2. Average the power spectrum of the 512-sample noise over the repetitions.
3. The spectrum should be flat over the central half (the encoded 128 mm) and roll off only in the outer half (the oversampled region).
4. With the phantom, check that the profile has no aliasing or intensity roll-off inside the central 128 mm.

Pass when the filter roll-off is outside the encoded FOV at both bandwidths.

### 6. Crushers and suppression outside the column

1. Place the column in air just outside the uniform phantom, so that both the z slab and the y slab still cut through the phantom.
2. Compare the signal with the column inside the phantom.

Pass when the signal outside is at noise level. Signal there means FID from the 180° or spins refocused outside the column. The crushers use 3 cycles (about 6 cycles across the column after the 180°, with half the select lobe), fewer than in earlier versions, so this test checks that it is still enough. Test 16 compares how much gets through for the two widths.

### 7. Column cross-section (edge scans)

1. Orient the phantom edge perpendicular to the phase-encode direction. Step the UI position across the edge along the phase-encode axis, in 0.5 mm steps over ±8 mm (5 mm version) or 0.25 mm steps over ±5 mm (3 mm version). At each step, record the signal integrated over the profile.
2. Repeat along the slice axis.
3. Differentiate signal against position to get each profile. Measure the FWHM and the 10–90 % edge width.

Expected FWHM: about 4.7 mm along y and 5.1 mm along z (5 mm version), and 2.8 mm along y and 3.1 mm along z (3 mm version). Edges are about 1 mm in both. If test 1 found a clamped phase FOV, compare with the width implied there.

### 8. Readout profile along the column

1. Place the column through the object of known length. Reconstruct the profile for each bandwidth.
2. Measure the length in the profile. It should match the known length (0.5 mm per pixel).
3. Measure the 10–90 % width of a sharp edge along the profile. It should be about one to two pixels (0.5–1 mm).
4. Rotate in-plane by 180° on the UI. This reverses the readout direction, so the profile should mirror. In the simulator (S3, in-plane 180°), the readout gradient reverses on the physical axis, and the logical waveforms and the scan headers do not change (no `REFLECT` flag).

Pass when lengths are within one pixel of the known length at all bandwidths. A consistent scale error means a readout gradient amplitude or FOV scaling error (see test 12).

### 9. UI translation

Do S2, S5 and S6 first. They give the offset of each pulse directly, so this
test only has to confirm them on spins. With the small vial off-center, in a
transverse orientation:

1. Place the column through the vial on the localizer. Record the signal and the vial position in the profile.
2. Shift the column by +10 mm and −10 mm along the phase-encode axis, then along the slice axis. The signal should drop to noise level.
3. Shift by +20 mm and −20 mm along the readout axis. The vial should move in the profile by −20 mm and +20 mm (40 pixels), with the same signal. This checks the ADC frequency offset that the interpreter derives from the readout gradient.
4. Move the vial about 50 mm off isocenter along each physical axis and repeat step 1. This checks that the interpreter's RF and ADC frequency offsets are right at larger offsets.

Pass when the signal appears only when the column goes through the vial, and the vial is at the position expected from the localizer, to within one pixel.

If the column or the vial is not where expected, the DSP does not apply the offsets as S2 read them. A fix that puts the offsets in the `.seq` file with NOPOS = 1 needs S8 first.

### 10. UI rotation

Do S3 first: it compares the physical gradients with the UI rotation in every
orientation below. Repeat the vial test (test 9, step 1, one ±10 mm shift and one readout shift) in each orientation:

- sagittal and coronal;
- single-oblique (for example T>C 20°);
- double-oblique (for example T>C 20° and >S 15°);
- in-plane rotation (for example 30°), and the phase-encode direction swapped (A>>P and R>>L).

Pass when the column goes through the vial in each orientation, with signal similar to transverse, and the vial is at the expected profile position.

### 11. Rotation and off-center together

Do S4 and S6 first. Use a double-oblique orientation with the column shifted along all three axes (for example 15 mm, −25 mm, 20 mm). Repeat the vial test, one edge scan (test 7) along each select axis, and the length measurement (test 8).

Pass when the vial and edge positions match the localizer, and the widths and length match tests 7 and 8.

### 12. UI scaling (NOSCL = 0)

This test confirms the effect of UI scaling on signal and width. In the simulator, POET locked the slice thickness,
the readout FOV and the phase FOV, so S7 was not possible. If scanner test 1
finds the same lock on the scanner, this test is not possible either: record
that and skip it. Otherwise, do the steps below on each field that the scanner
UI can change.

1. Change the UI slice thickness to twice the column width (10 mm or 6 mm). In the uniform phantom, the signal should about double; an edge scan along z should give about twice the width.
2. If the UI allows it, change the phase FOV and check the width along y in the same way.
3. Change the UI readout FOV from 128 mm to 256 mm. If the interpreter scales Gx, the object in test 8 should appear half as long in pixels.

Pass when the widths and the profile scale follow the UI values. If they do not, the interpreter ignores the FOV definition for scaling: record this.

### 13. Chemical shift (optional)

- **Select axes.** With the 1 kHz RF bandwidth, fat (−3.4 ppm, about 420 Hz at 2.89 T) is selected about 0.42 column widths from water along both select axes: about 2.1 mm for the 5 mm version and 1.3 mm for the 3 mm version.
- **Readout.** Fat is shifted along the profile by 4.2, 1.6 and 1.05 pixels (2.1, 0.8 and 0.52 mm) at 100, 260 and 400 Hz/pixel.

In a fat/water phantom, edge scans for the fat signal should show the fat column displaced along y and z, and the fat profile shifted along the readout, by those amounts.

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

1. **Signal and SNR.** In the uniform phantom, the 3 mm profile should be about 0.36 of the 5 mm profile (ratio of the simulated column areas), with the same noise. Record the measured signal ratio and the SNR of each.
2. **Measured widths.** Compare the edge-scan FWHM and edge widths from test 7 with the expected values. A 3 mm column whose width is much larger than 3 mm points to clamped phase FOV scaling (test 1) or a gradient amplitude error.
3. **Minimum UI phase FOV.** Record whether the UI accepts the phase FOV for each width (test 1), and the effect on the measured y width. In S1 the UI kept the phase FOV of both widths at the FOV definition.
4. **Suppression outside the column.** Compare the residual signal from test 6 as a fraction of the in-column signal. The 3 mm column has less signal, so the same leakage is a larger fraction of it.
5. **Positioning accuracy.** Compare vial and edge positions from tests 9 to 11. An offset of about 1 mm is small for the 5 mm column and large for the 3 mm column.
6. **Gradient load.** The 3 mm crushers and slice rephaser stay at 20 mT/m for longer (crushers 1.58 ms against 1.11 ms). Compare the results of test 14. In the simulator, the relative PNS level (threshold / limit) is 0.552 / 0.442 for 3 mm and 0.541 / 0.433 for 5 mm (transverse), and 0.555 / 0.444 and 0.543 / 0.434 (sagittal): about 2 % higher for 3 mm, with no stimulation.
7. **Chemical shift.** If test 13 is done, compare fat displacement along y and z as a fraction of the column width (about the same for both).

Decide from these results which column width to use.

### 17. Bandwidth comparison

Run the three bandwidths of one width one after the other, with the same phantom, position, orientation, adjustments and number of repetitions. Compare:

1. **SNR.** Expected relative SNR 1, 0.62 and 0.50 at 100, 260 and 400 Hz/pixel (SNR ∝ 1/√bandwidth). Record the measured SNR of each profile.
2. **Echo position.** Compare the echo shifts from test 4, and the gradient delay they imply.
3. **Dwell acceptance.** Record the result of test 3 for 400 Hz/pixel. The simulator accepted 4.9 µs (S10).
4. **Profile sharpness.** Compare the edge width along the profile from test 8. At 100 Hz/pixel the 10 ms ADC is short against the T2* of water, so little blurring is expected at any of the three.
5. **Chemical shift.** If test 13 is done, compare the fat shift along the readout with 4.2, 1.6 and 1.05 pixels.
6. **Filter roll-off.** Compare the noise spectra from test 5.
7. **Gradient load.** Compare the results of test 14.

Decide from these results which bandwidth to use.

## Results log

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
| 8 | | | | | Measured length: |
| 9 | | | | | |
| 10 | | | | | |
| 11 | | | | | |
| 12 | | | | | |
| 13 | | | | | |
| 14 | | | | | |
| 15 | | | | | |
| 16 | 5mm_bw260, 3mm_bw260 | | | | Signal ratio 3 mm / 5 mm: |
| 17 | | | | | SNR at 100 / 260 / 400 Hz/px: |
