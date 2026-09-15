# Scanner test plan: `vb-spin-echo` column spin echo

Status: not run yet.

The sequence has passed only offline checks: the pypulseq timing check, unit
tests, and Bloch simulations of the pulses, including an emulation of how the
interpreter positions the slice from the UI. This plan lists what still has to
be checked on a scanner. The UI positioning labels (NOPOS, NOROT, NOSCL) are
marked experimental in the Pulseq specification, so tests 5 to 9 cover
behaviour that only the interpreter can confirm.

`vb-spin-echo` writes two versions, a 5 mm and a 3 mm column. Run every test
with both. Test 12 compares them directly.

## Sequences under test

Defaults of `SpinEchoParams`, Siemens 3T (B0 2.89 T). The two versions differ
only in the nominal thickness of both pulses.

| Item | `vb_spin_echo_5mm.seq` | `vb_spin_echo_3mm.seq` |
|---|---|---|
| Nominal thickness, both pulses | 5 mm | 3 mm |
| Select gradient, both pulses | 4.70 mT/m | 7.83 mT/m |
| Simulated column cross-section (FWHM), z × y | 5.1 × 4.7 mm | 3.1 × 2.8 mm |
| Relative column area (signal in a uniform phantom) | 1 | about 0.36 |
| Crushers (on y, 4 cycles across the width) | 31.9 mT/m, 0.34 ms flat | 32.0 mT/m, 0.73 ms flat |
| Fat displacement along y and z | about 2.1 mm | about 1.3 mm |
| FOV definition (readout × phase × slice) | 256 × 5 × 5 mm | 256 × 3 × 3 mm |
| Shortest TE that builds (of 16 and 20 ms) | 16 ms | 20 ms |

The same in both versions:

| Item | Value |
|---|---|
| 90° excitation | SLR linear-phase excitation (sigpy `ex`), 6 ms, TBW 6, select gradient on the slice axis (z) |
| 180° refocusing | SLR spin-echo refocusing (sigpy `se`), 6 ms, TBW 6, phase 90°, select gradient on the phase-encode axis (y) |
| RF bandwidth | 1 kHz |
| 10–90 % profile edges | about 1 mm (0.9 mm for the 90°, 1.0 mm for the 180°) |
| Peak B1 | 90°: 6.1 µT; 180°: 22.8 µT |
| ∫B1² dt per pulse | 90°: 33 µT²·ms; 180°: 264 µT²·ms |
| TE / TR | 20 ms / 500 ms |
| ADC | 256 samples, 6.4 ms (25 µs dwell), centered on the echo, no readout gradient |
| Labels | NOPOS = NOROT = NOSCL = 0 (UI position, rotation and scaling applied) |

## Setup

- Record: scanner model and software version, Pulseq interpreter version, coil, `.seq` file git commit.
- Phantoms:
  - a large uniform water phantom with a flat, sharp edge (for the edge scans in test 5);
  - a small vial (about 10 mm diameter) that you can place off-center (for tests 6 to 8);
  - optional: a fat/water phantom (for test 10).
- Acquire a product localizer for each phantom setup, so you can place the column on it.
- Unless a test says otherwise, place the column at isocenter in a transverse orientation, with the phase-encode direction A>>P.
- Use the same position, adjustments and receive coil for both versions, so that the comparisons in test 12 are valid.

## Tests

### 1. Load and protocol geometry (includes minimum UI phase FOV)

For each version:

1. Load the `.seq` file. Confirm that the interpreter accepts the file, including the LABELSET extension and the FOV definition, and that the UI shows the sequence name with the column width.
2. Record the geometry that the UI shows after loading: readout FOV, phase FOV, slice thickness, orientation.
3. **Minimum UI phase FOV.** Try to set the phase FOV to the column width (5 mm, then 3 mm) with a 256 mm readout FOV. Record the smallest phase FOV that the UI accepts, and whether it is limited as a percentage of the readout FOV. The 3 mm version asks for a smaller phase FOV, so it is more likely to be clamped.
4. If the UI cannot show the column width, record the phase FOV that it uses instead. With NOSCL = 0, the interpreter may scale the y gradients by UI phase FOV ÷ column width. Compute the implied column width along y. Test 5 then measures the width to confirm.
5. If the phase FOV is clamped, decide on a fix before further tests. Options: a larger phase FOV in the FOV definition and a thickness that matches it; or NOSCL = 1.

Pass when each file loads and the phase FOV and slice thickness shown match its FOV definition, or the clamped value and its effect are known.

### 2. RF power, B1 and SAR

1. Run the transmitter calibration (adjustments) on the uniform phantom and record the reference voltage.
2. Start each protocol. Record the SAR and B1+rms that the scanner predicts, and any warning or refusal. The 180° peak B1 is 22.8 µT in both versions, so check it against the transmit coil's peak B1 limit.
3. Flip-angle check: step the transmitter reference voltage ±20 % in 10 % steps. The echo amplitude should be highest at the calibrated value.

Pass when the scanner runs both protocols without clipping or refusing them, and the echo is largest at the calibrated voltage.

### 3. Echo formation and timing

1. In the uniform phantom, acquire at least 10 repetitions (averages or repeated measurements) with each version.
2. Export the raw data. Echo magnitude should peak near the center of the ADC (sample 128 of 256).
3. Check the echo phase and amplitude from one repetition to the next.

Pass when the echo peak is within a few samples of the center and amplitude and phase are stable.

### 4. Crushers and suppression outside the column

1. Place the column in air just outside the uniform phantom, so that both the z slab and the y slab still cut through the phantom.
2. Compare the signal with the column inside the phantom.

Pass when the signal outside is at noise level. Signal there means FID from the 180° or spins refocused outside the column. Test 12 compares how much gets through for the two versions.

### 5. Column cross-section (edge scans)

1. Orient the phantom edge perpendicular to the phase-encode direction. Step the UI position across the edge along the phase-encode axis, in 0.5 mm steps over ±8 mm (5 mm version) or 0.25 mm steps over ±5 mm (3 mm version). At each step, record the integrated echo magnitude.
2. Repeat along the slice axis.
3. Differentiate signal against position to get each profile. Measure the FWHM and the 10–90 % edge width.
4. Step along the readout axis: the signal should not change until the end of the column leaves the phantom.

Expected FWHM: about 4.7 mm along y and 5.1 mm along z (5 mm version), and 2.8 mm along y and 3.1 mm along z (3 mm version). Edges are about 1 mm in both. If test 1 found a clamped phase FOV, compare with the width implied there.

### 6. UI translation

With the small vial off-center, in a transverse orientation:

1. Place the column through the vial on the localizer. Record the signal.
2. Shift the column by +10 mm and −10 mm along the phase-encode axis, then along the slice axis. The signal should drop to noise level.
3. Shift by ±20 mm along the readout axis while the vial stays on the column's line. The signal should stay the same.
4. Move the vial about 50 mm off isocenter along each physical axis and repeat step 1. This checks that the interpreter's frequency offsets are right at larger offsets.

Pass when the signal appears only when the column goes through the vial.

### 7. UI rotation

Repeat the vial test (test 6, step 1 and one ±10 mm shift) in each orientation:

- sagittal and coronal;
- single-oblique (for example T>C 20°);
- double-oblique (for example T>C 20° and >S 15°);
- in-plane rotation (for example 30°), and the phase-encode direction swapped (A>>P and R>>L).

Pass when the column goes through the vial in each orientation, with signal similar to transverse.

### 8. Rotation and off-center together

Use a double-oblique orientation with the column shifted along all three axes (for example 15 mm, −25 mm, 20 mm). Repeat the vial test and one edge scan (test 5) along each select axis.

Pass when the vial and the edge positions match the localizer, and the widths match test 5.

### 9. UI scaling (NOSCL = 0)

1. Change the UI slice thickness to twice the column width (10 mm or 6 mm). In the uniform phantom, the signal should about double; an edge scan along z should give about twice the width.
2. If the UI allows it, change the phase FOV and check the width along y in the same way.

Pass when the widths follow the UI values. If they do not, the interpreter ignores the FOV definition for scaling: record this.

### 10. Chemical shift (optional)

With the 1 kHz RF bandwidth, fat (−3.4 ppm, about 420 Hz at 2.89 T) is selected about 0.42 column widths from water along both select axes: about 2.1 mm for the 5 mm version and 1.3 mm for the 3 mm version. In a fat/water phantom, edge scans for the fat signal should show the fat column displaced by that amount along y and along z.

### 11. Raw data

For each version, confirm that the raw data (twix) exports and opens with 256 samples for each ADC, one ADC for each TR, and no unexpected counters or flags.

### 12. 5 mm and 3 mm comparison

Run both versions one after the other, with the same phantom, position, orientation, adjustments and number of repetitions. Compare:

1. **Signal and SNR.** In the uniform phantom, the 3 mm echo should be about 0.36 of the 5 mm echo (ratio of the simulated column areas), with the same noise. Record the measured signal ratio and the SNR of each.
2. **Measured widths.** Compare the edge-scan FWHM and edge widths from test 5 with the expected values. A 3 mm column whose width is much larger than 3 mm points to clamped phase FOV scaling (test 1) or a gradient amplitude error.
3. **Minimum UI phase FOV.** Record whether the UI accepts the phase FOV for each version (test 1), and the effect on the measured y width.
4. **Suppression outside the column.** Compare the residual signal from test 4 as a fraction of the in-column signal. The 3 mm column has less signal, so the same leakage is a larger fraction of it.
5. **Positioning accuracy.** Compare vial and edge positions from tests 6 to 8. An offset of about 1 mm is small for the 5 mm column and large for the 3 mm column.
6. **Gradient load.** The 3 mm crushers stay at 32 mT/m for twice as long (0.73 ms against 0.34 ms). Record any PNS warning or acoustic difference.
7. **Chemical shift.** If test 10 is done, compare fat displacement as a fraction of the column width (about the same for both).

Decide from these results which column width to use.

## Results log

Record one row for each test and version.

| Test | Version | Date | Scanner / software / interpreter | Result | Notes |
|---|---|---|---|---|---|
| 1 | 5 mm | | | | Minimum UI phase FOV: |
| 1 | 3 mm | | | | Minimum UI phase FOV: |
| 2 | 5 mm | | | | |
| 2 | 3 mm | | | | |
| 3 | 5 mm | | | | |
| 3 | 3 mm | | | | |
| 4 | 5 mm | | | | |
| 4 | 3 mm | | | | |
| 5 | 5 mm | | | | FWHM y: , z: |
| 5 | 3 mm | | | | FWHM y: , z: |
| 6 | 5 mm | | | | |
| 6 | 3 mm | | | | |
| 7 | 5 mm | | | | |
| 7 | 3 mm | | | | |
| 8 | 5 mm | | | | |
| 8 | 3 mm | | | | |
| 9 | 5 mm | | | | |
| 9 | 3 mm | | | | |
| 10 | 5 mm | | | | |
| 10 | 3 mm | | | | |
| 11 | 5 mm | | | | |
| 11 | 3 mm | | | | |
| 12 | both | | | | Signal ratio 3 mm / 5 mm: |
