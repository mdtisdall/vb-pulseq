# Scanner test plan: `vb-spin-echo` column spin echo with readout

Status (2026-09-16): simulator tests S1, S2, S3, S4, S5, S6, S9, S10 and S11
passed, and S12 is recorded. S7 is not possible
in the simulator: POET locks the slice thickness, the readout FOV and the phase
FOV to the FOV definition, so the UI cannot scale any gradient. S8 is
conditional: run it only before a design that sets NOPOS or NOROT to 1. The
scanner tests are not run yet.

In the IDEA simulator, a UI shift along the table axis (H/F) cannot be tested:
POET applies it as a table move, not as a shift of the FOV. The simulator tests
therefore use no UI shift with an H/F component, and a shift along the slice
axis uses a sagittal orientation, where the slice axis is L/R. It is not known
yet whether the scanner does the same: scanner test 1 checks it before the
scanner tests that shift the column.

The sequence has passed only offline checks: the pypulseq timing check, unit
tests, and Bloch simulations of the pulses. No offline check yet shows how the
interpreter positions the column from the UI. The UI positioning labels (NOPOS,
NOROT, NOSCL) are marked experimental in the Pulseq specification, and the
column has a different select axis for each pulse (z for the 90°, y for the
180°), so there is no single slice plane for the interpreter to move.

This plan has two parts:

- **Simulator tests (S1 to S12)** run the Pulseq interpreter in the Siemens
  IDEA simulator. The simulator writes the RF, gradient and ADC events that the
  interpreter plays, with the frequency and phase of each event, for any UI
  position, rotation and scaling. Do these tests first: they need no scanner
  time and no phantom, and they show directly whether the 90°, the 180° and the
  ADC each follow the UI.
- **Scanner tests (1 to 17)** check what only spins and hardware can show.
  [Where each test runs](#where-each-test-runs) gives the part of each scanner
  test that the simulator covers.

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

## Simulator setup

- Use an IDEA installation for the scanner's software line (XA60) and the same Pulseq interpreter build as the scanner. Select the system configuration of the scanner (Prisma). Record: IDEA version, interpreter version, system configuration, `.seq` file git commit.
- Load the `.seq` file into the Pulseq interpreter, set the protocol in POET, and simulate with RF phase output (`sim /RFP+`). The S1 simulation used `/RFD+` without `/RFP+` and wrote no `_RFP` file: S2 and S6 need it.
- Keep these files for each simulation: `SimulationProtocol.pro`, `_INF`, `_RFD`, `_RFP`, `_RF2`, `_RP2`, `_GRX`, `_GRY`, `_GRZ`, `_ADC` and `_NC1`. Name each set by test, case and column width, for example `S.2.1-5mm`. The S1 and S2 sets have names of this form.
- Record the transmitter reference voltage of the simulation (S11). dsv2pulseq uses 223.529 V by default. The S1 simulation used 250 V (`sTXSPEC.asNucleusInfo[0].flReferenceAmplitude` in `SimulationProtocol.pro`).
- What the files contain:
  - The simulator names each file `SimulationProtocol_<type>.dsv`. The values are compressed: each value is the change from the previous sample, and two equal values in a row are followed by the number of further repeats.
  - `SimulationProtocol.pro` is the protocol. It has the UI geometry (`sSliceArray.asSlice[0]`), the dwell time (`sRXSPEC.alDwellTime[0]`) and the `.seq` file name (`sWipMemBlock.tFree`).
  - `SimulationProtocol.mdh` (written with `/MDH+`) is a binary raw data file with the scan header of each ADC and no samples. Its scan headers are the same as the `adc MeasHeader` blocks in `_INF`. Its measurement header is a template (protocol name `t2_tse_sag_FOV 280`, baseline `N4_VD13A_LATEST_20120616`), not this measurement: do not use it for geometry, dwell time or versions.
  - `_INF` lists each event block with the time of each event. Its `Freq/Phase` column gives the frequency and phase of each RF and ADC event. The header of each ADC (`adc MeasHeader`) has the MDH fields, including the loop counters, the slice position (`sSD.sSlicePosVec`) and the rotation as a quaternion (`sSD.aflQuaternion`).
  - `_INF` gives the rotation of each event block as a matrix with rows eP, eR and eS: the physical direction of the logical axes P (the `.seq` x axis, readout), R (the `.seq` y axis, phase encode) and S (the `.seq` z axis, slice). The physical gradients match this matrix in every orientation of S3. Every block that plays an event has the same matrix; the 20 µs start block, which plays nothing, shows the identity matrix. The slice row is eS = −(dSag, −dCor, −dTra) of the slice normal in `sSliceArray.asSlice[0].sNormal`. The ADC header quaternion uses a different convention: transverse gives the identity matrix with quaternion (0.707, 0, 0, 0.707), and sagittal gives quaternion (0.5, 0.5, 0.5, 0.5).
  - **Where the UI shift goes.** The interpreter does not put the UI shift in `Freq/Phase`: the frequency stays 0 for every event. It puts the shift in the P/R/S column of each frequency/phase event (`[sSRF01zSet]: P/R/S`), on the logical axes, the same for every event of the sequence. The value is 18286.07 for each mm of shift. This agrees with γ × shift in Hz/(mT/m) (γ = 42.576 MHz/T, the pypulseq value) × 2³²/10⁷, which is probably the NCO frequency unit; the files do not document the unit. In every S2 run (head first supine, transverse and sagittal, shifts on all three logical axes and of both signs), the shift was P/R/S = M · (dSag, −dCor, −dTra), with M the `_INF` matrix and dSag, dCor, dTra the UI position in `sSliceArray.asSlice[0].sPosition` of the `.pro` file.
  - **The sign in the UI can differ from the stored position.** In S2, a transverse readout shift entered as +10 mm in POET was stored as dSag −10, and −20 mm as dSag +20. A transverse phase-encode shift, and a sagittal slice or phase-encode shift, kept its sign in `sPosition`. Use the `.pro` values, not the UI values, for the expected shifts.
  - **The simulator does not show the offset frequency.** With a UI shift, `_NC1`, `_RFP`, `_RP2` and every other waveform file are the same, bit for bit, as without the shift. The DSP probably calculates the frequency of each event while it plays, as γ × (gradient on each logical axis × shift on that axis), and the simulator does not model this. The offset of an event is therefore a calculated value: the P/R/S shift of the event × the `.seq` gradient during the event. Only the scanner (test 9) measures it.
  - `_RFD` and `_RFP` give the RF magnitude (V) and phase (degrees) on a 5 µs raster. With a two-channel transmit system configuration (the S1 simulation used `021_XR_2Tx_128Rx`), `_RFD` is channel 0 and `_RF2` is channel 1. `_RP2` is the phase of channel 1. The simulator splits each pulse over the two channels with a fixed ratio: channel 1 has 1.86 to 1.87 times the amplitude of channel 0, at +130° phase, the same for both pulses and both widths. The root-sum-of-squares of the two channel voltages gives the voltage that the reference voltage applies to (S11).
  - `_RFP` has only the phase of the pulse shape (0° and ±180° where the SLR shape changes sign). The phase of the frequency/phase event (90° for the 180° pulse) is in `_NC1`, the NCO phase, on a 1 µs raster.
  - `_GRX`, `_GRY` and `_GRZ` give the gradients (mT/m) on a 10 µs raster, on the physical axes: in the sagittal run of S2 case 2, X = −S, Y = R and Z = P, as the `_INF` matrix gives. In S1 the gradients and the RF were 5 µs earlier than the `.seq` file, which is half of the gradient raster: this comes from how the file is sampled, not from a delay. The ADC had no shift.
  - The interpreter starts the sequence after a 1000 µs lead-in, with a 20 µs block that sets the frequency and phase. Block 1 of the `.seq` file starts at 1020 µs, and TR n starts at 1020 µs + n × TR.
- **No UI shift along H/F in the simulator.** POET in IDEA applies a UI shift along H/F (the table axis) as a table move, not as a shift of the FOV, so the interpreter gets no shift to apply. This may be a behaviour of IDEA only: scanner test 1 checks it on the scanner. For a shift along the slice axis, use a sagittal orientation (slice axis L/R). With the logical axes along the physical axes, one logical axis is always along H/F, so a transverse or sagittal shift can move at most two logical axes. A shift on all three logical axes needs an oblique orientation (S4).
- Siemens patient-axis conventions can change the sign of an offset. The P/R/S rule above gives the expected sign; S2 checked it on each logical axis.
- The `.seq` file runs 10 averages at TR 5 s (50 s). If the simulation is too slow, ask for a copy with one average.
- The IDEA installation may have the gradient coil file (`MP_GPA_*.asc`) of the selected system. If it does, record its file name: it can replace the file from the scanner in the scanner setup below, if the system and software match. The file is Siemens-confidential: do not commit it.

## Scanner setup

- Record: scanner model and software version, Pulseq interpreter version, coil, `.seq` file git commit.
- **To do: get the gradient coil hardware file (`.asc`) from the Prisma (XA60).** The offline PNS check (SAFE model, pypulseq `Sequence.calculate_pns`) needs it. Without it, the check can use only an example scanner.
  - Location on an NX-platform host (XA60 is an NX release), from the [safe_pns_prediction README](https://github.com/filip-szczepankiewicz/safe_pns_prediction): `...\MIDEA\NX***\Config\MriProduct\Measurement\InitMeas\MP_GPA_*.asc`. The README does not give the drive prefix or the full `NX***` folder name: confirm both on the scanner. If the folder is not there, search the host for `MP_GPA_*.asc`.
  - Older Windows software (VB to VE, n4 platform) keeps the file in `...\n4\pkg\MrServers\MrMeasSrv\Config\InitMeas\`. Do not use a file copied from a scanner with other software.
  - The file name suffix identifies the gradient system. Run `imprint` on the console to find which `MP_GPA_*` file applies. pypulseq gives `MP_GPA_K2309_2250V_951A_AS82.asc` as an example name for a Prisma.
  - If you cannot copy the file from the host, request the parameters on the MAGNETOM forum.
  - The file is Siemens-confidential. Keep it outside this repository and do not commit it. Record its file name and the `imprint` output.
- Phantoms:
  - a large uniform water phantom with a flat, sharp edge (for the edge scans in test 7);
  - a small vial (about 10 mm diameter) that you can place off-center (for tests 9 to 11);
  - an object of known length along the column, for example two vials a measured distance apart (for test 8);
  - optional: a fat/water phantom (for test 13).
- Acquire a product localizer for each phantom setup, so you can place the column on it.
- Unless a test says otherwise, place the column at isocenter in a transverse orientation, with the readout direction R>>L and the phase-encode direction A>>P.
- Use the same position, adjustments and receive coil for all versions, so that the comparisons in tests 16 and 17 are valid.
- Reconstruction for the profile: Fourier transform of the 512 samples, then keep the central 256 pixels (the encoded 128 mm).

## Simulator tests

Run these before any scanner time. S2 is the decisive one for the column: it
shows whether the 180°, which selects along the phase-encode axis, follows a UI
shift along that axis.

Expected offsets are γ·G·r, with G the gradient of that event in the `.seq`
file and r the UI shift along its logical axis. The simulator does not play
these offsets (see [Simulator setup](#simulator-setup)): check the P/R/S shift
in `_INF` against r, and calculate the offset from it. Unless a test says
otherwise, use `vb_spin_echo_5mm_bw260.seq`, transverse, readout R>>L,
phase-encode A>>P, and accept a value within 1 % of the expectation, or below
1 Hz where the expectation is 0.

### S1. Load, protocol geometry and baseline waveforms

1. Load each of the six versions in POET. Record the geometry fields (scanner test 1, step 2) and the smallest phase FOV that the UI accepts for each column width (scanner test 1, step 3).
2. Simulate `5mm_bw260` at isocenter, transverse. Record any preparation error or warning.
3. Compare `_GRX`, `_GRY` and `_GRZ` with the gradients of the `.seq` file: amplitude, duration and order of every block. Record any fixed time shift; dsv2pulseq reports 20 µs for a frequency or phase event.
4. Every RF and ADC event should have frequency 0. The 180° may show its 90° phase offset.

Pass when the played waveforms match the `.seq` file and nothing is offset at isocenter.

Result (2026-09-16): pass. See the [results log](#simulator). The UI phase FOV
is locked to the FOV definition: POET shows a nominal minimum of about 6.9 %,
but an entered value reverts to 3.9 % (5 mm) or 2.3 % (3 mm). The simulated
`5mm_bw260` protocol stores `dPhaseFOV` 5.0 mm, so 3.9 % is a rounded display
value. The `3mm_bw260` protocols of S2 store `dPhaseFOV` 3.0 mm, so 2.3 % is a
rounded display value too.

### S2. Translation along each logical axis

Simulate `5mm_bw260` in each case, changing only the position (and, for cases
2 and 4b, the orientation). The UI shift is given as the `sPosition` fields of
the `.pro` file (dSag positive is L, dCor positive is P). The expected P/R/S
shift is M · (dSag, −dCor, −dTra) in mm (see
[Simulator setup](#simulator-setup)); `_INF` shows 18286.07 for each mm. The
offsets are γ × the `.seq` gradient of the event × the shift on its axis. All
the event gradients are positive in the `.seq` file, so each offset has the
sign of its shift. Take the UI shift from the `.pro` file: the sign that POET
shows for a transverse readout shift is the opposite of dSag (see
[Simulator setup](#simulator-setup)).

| Case | Orientation | UI shift | P / R / S shift | 90° | 180° | ADC | Result |
|---|---|---|---|---|---|---|---|
| 0 | transverse | none | 0 / 0 / 0 | 0 | 0 | 0 | Pass |
| 1 | transverse | dCor 10 mm (A/P, phase encode) | 0 / −10 / 0 | 0 | **−2000 Hz** | 0 | Pass |
| 2 | sagittal | dSag 10 mm (L/R, slice) | 0 / 0 / −10 | −2000 Hz | 0 | 0 | Pass |
| 3 | transverse | dSag 20 mm (R/L, readout) | +20 / 0 / 0 | 0 | 0 | +10417 Hz | Pass |
| 3, extra | transverse | dSag −10 mm (R/L, readout) | −10 / 0 / 0 | 0 | 0 | −5208 Hz | Pass |
| 4a | transverse | dSag 7, dCor 13 mm | +7 / −13 / 0 | 0 | −2600 Hz | +3646 Hz | Pass |
| 4b | sagittal | dSag 11, dCor 7 mm | 0 / −7 / −11 | −2200 Hz | −1400 Hz | 0 | Pass |
| 1, 3 mm | transverse | dCor 10 mm | 0 / −10 / 0 | 0 | −3333 Hz | 0 | Pass |
| 2, 3 mm | sagittal | dSag 10 mm | 0 / 0 / −10 | −3333 Hz | 0 | 0 | Pass |

Case 4a was planned as dSag 13, dCor 7 mm. The run used dSag 7, dCor 13 mm,
which tests the same thing: a shift on P and R together, with a different size
on each axis. The extra case 3 run checks the other sign and that the shift is
proportional to the position. The 3 mm case 1 has no transverse isocenter run
of its own: its waveforms were compared with the `3mm_bw260` `.seq` file
instead (every gradient plateau within 0.001 %, ADC timing as in the file).

Changes from the first version of this test, because POET in IDEA applies an
H/F shift as a table move:

- Case 2 was a transverse H/F shift of 10 mm. It is now a sagittal L/R shift,
  with a sagittal run at isocenter as its reference. The sagittal matrix is
  eP = Z, eR = Y, eS = −X, so P/R/S = (−dTra, −dCor, −dSag).
- Case 4 was one transverse shift of R/L 13, A/P 7, H/F 11 mm, on all three
  logical axes. A transverse or sagittal shift without H/F moves only two
  logical axes, so case 4 is now two runs: 4a (P and R) and 4b (R and S). S4
  case 1 tests a shift on all three logical axes.

Repeat cases 1 and 2 with `3mm_bw260`. The P/R/S shifts do not change. The RF
offsets become 3333 Hz, because the select gradients are 5/3 larger, and the
ADC values do not change. Also check `dPhaseFOV` (expected 3.0 mm; it was
3.0 mm) in the `.pro` file.

Check all 10 averages, including the first block, which also sets the NOPOS,
NOROT and NOSCL labels.

Pass when, in all 10 TRs:

- every frequency/phase event of the 90°, the 180° and the ADC (`zSet` and
  `zNeg`), and the `m_GLOBzSet` event of the first block, has the expected
  P/R/S shift within 1 %, and 0 on the other axes;
- `Freq/Phase` is unchanged from the unshifted run of the same orientation;
- the waveform files are unchanged from the unshifted run of the same
  orientation, and the ADC headers give the UI position.

A shift with the other sign on an axis is a fail: the P/R/S shift and the
physical gradients would then not agree about where the column is. Record the
calculated offsets.

**Case 1 decides whether the sequence works as written.** If the 180° gets no
offset there, the interpreter moves only along the slice normal, the refocused
slab stays at the phase-encode center, and a shifted column loses its signal.
Stop and change the design before scanner tests 9 to 11: either put the offsets
in the file with NOPOS = 1 (run S8 first), or use a rotated block for the 180°.

Result for case 1 (2026-09-16): the interpreter puts the shift on R, the axis
of the 180° select gradient, so the sequence works as written, as far as
`_INF` shows. The DSP calculates the frequency (see
[Simulator setup](#simulator-setup)), so scanner test 9 must confirm it.

With the P/R/S rule, the calculated offset of each event is γ × G_physical ×
r_physical, so the selected slabs and the readout are at the UI position if the
DSP calculates the frequency as described.

Result (2026-09-16): pass, for every case in the table. In every run, each
logical axis took the shift from its own UI axis only, with the sign of the
P/R/S rule, and nothing else in `_INF` or the waveform files changed. The
offset frequencies are calculated, not measured: scanner test 9 measures them.

### S3. Rotation of the gradients

Simulate `5mm_bw260` at isocenter in each orientation: sagittal, coronal,
single-oblique (T>C 20°), double-oblique (T>C 20° and >S 15°), in-plane 30°,
and with the phase-encode direction swapped (R>>L).

For each, take the rotation matrix of the event blocks in `_INF` and compare
the physical gradients with the rotation applied to the logical gradients of the
`.seq` file. Record the quaternion in an ADC header too: it uses a different
convention (see [Simulator setup](#simulator-setup)). Check every gradient: the
two select gradients, the slice rephaser, both crushers, the readout prephaser
and the readout.

Pass when each physical waveform matches within 1 %, with no change in timing,
and the rotation is the same in every block.

Result (2026-09-16): pass in every orientation. Sagittal is from the isocenter
runs of S2 case 2 (`5mm_bw260` and `3mm_bw260`); transverse is from S1; the
others are `5mm_bw260` runs at isocenter. In each run, over all 10 TRs, every
physical axis matches the rotated `.seq` gradients within 0.23 µT/m at every
sample (every plateau within 0.001 %), so the timing does not change. The
matrix is orthonormal with determinant +1, and the same in every block that
plays an event.

| Orientation | `.pro` geometry | eP | eR | eS |
|---|---|---|---|---|
| Transverse (S1) | normal Tra 1 | X | Y | Z |
| Sagittal (S2) | normal Sag 1 | Z | Y | −X |
| Coronal | normal Cor 1 | −Z | −X | Y |
| T>C 20° | normal (0, −0.342, 0.940) | X | (0, 0.940, 0.342) | (0, −0.342, 0.940) |
| T>C 20° >S 15° | normal (−0.259, −0.330, 0.908) | (0.966, 0.089, −0.243) | (0, 0.940, 0.342) | (0.259, −0.330, 0.908) |
| Transverse, in-plane 30° | `dInPlaneRot` 0.5236 | (0.866, 0.5, 0) | (−0.5, 0.866, 0) | Z |
| Transverse, phase encode R>>L | `dInPlaneRot` 1.5708 | Y | −X | Z |
| Transverse, in-plane 180° (extra) | `dInPlaneRot` 3.1416 | −X | −Y | Z |

The phase-encode swap is an in-plane rotation of 90°: the readout plays on Y,
and the 180° select gradient and the crushers play on X. The extra 180° run
reverses both in-plane axes without swapping them.

S4 case 1 needs a reference run in its own orientation (double-oblique with
in-plane 30°, at isocenter), which is not run yet. S4 case 2 can use the
phase-encode swap run as its reference.

### S4. Rotation and translation together

1. Double-oblique (T>C 20° and >S 15°), in-plane 30°, with a UI shift of dSag 13 mm and dCor 7 mm: on the console, **Head 0, Left +13, Anterior −7 mm** (Siemens stores Left, Posterior and Head as positive dSag, dCor and dTra; check the `.pro` values after you enter them). The shift has no H/F component, because POET in IDEA applies an H/F shift as a table move. The oblique rotation spreads it over P, R and S, so this is the test of a shift on all three logical axes. Expected P/R/S shift: M · (dSag, −dCor, −dTra), with M the matrix in `_INF`. Expected offset of each event: γ × its `.seq` gradient × its P/R/S shift. Simulate the same orientation at isocenter first, as the reference.

   Predicted values, with M built from the S3 double-oblique matrix and a 30° in-plane rotation within its plane (eP = (0.8365, 0.5465, −0.0396), eR = (−0.4830, 0.7695, 0.4178), eS = (0.2588, −0.3304, 0.9077); confirm M with the reference run): P/R/S = +7.049 / −11.665 / +5.677 mm (`_INF` 128901.35 / −213312.07 / 103813.88), offsets 90° +1135 Hz, 180° −2333 Hz, ADC +3671 Hz.
2. Phase-encode direction swapped (R>>L), shifted 10 mm along the new phase-encode direction: on the console, **Head 0, Left +10, Anterior 0 mm** (dSag 10). With the S3 matrix of this orientation, P/R/S = 0 / −10 / 0 mm: the 180° should take −2000 Hz, and the ADC and the 90° should take 0. The S3 phase-encode swap run is the reference.

Pass when every P/R/S shift and calculated offset matches within 1 %.

Result (2026-09-16): pass.

- Case 1 (stored dSag 13, dCor 7): the `_INF` matrix in every block that plays
  an event is the predicted one. P/R/S = 128901.33 / −213312.03 / 103813.84
  (+7.049 / −11.665 / +5.677 mm), within 0.00004 % of M · (dSag, −dCor, −dTra),
  on every frequency/phase event of all 10 TRs; calculated offsets 90° +1135 Hz,
  180° −2333 Hz, ADC +3671 Hz. No isocenter reference run was needed: the
  physical gradients match the rotated `.seq` gradients directly (within
  0.19 µT/m, plateaus within 0.001 %), and the logical `_INF` event rows other
  than P/R/S are the same as in S2 case 0.
- Case 2 (stored `dInPlaneRot` 1.5708, dSag 10): P/R/S = 0 / −10 / 0 mm on every
  event, so 180° −2000 Hz and 0 for the ADC and the 90°. The waveform files are
  the same as the S3 phase-encode swap run, bit for bit.
- A first case 2 run was stored with `dInPlaneRot` 2.0944 (120°), not 90°. It
  gave P/R/S = −5.000 / −8.660 / 0 mm, as the rule predicts, but put an offset
  on the ADC too; it was replaced by the 90° run. Check `dInPlaneRot` in the
  `.pro` file after you set the phase-encode direction.
- The ADC headers give the stored position and `fReadOutOffcentre` 0: the
  interpreter applies the readout shift only through the ADC frequency.

### S5. Timing of the offset events

From `_INF`, for each RF and ADC event with an offset: the frequency or phase
event starts at or before the event and ends at or after it.

From `_RFD` with `_GRX`, `_GRY` and `_GRZ`: each RF pulse lies entirely on the
constant part of its select gradient. The flat top of the select gradient is
exactly as long as the pulse in the `.seq` file, with no margin, so a delay on
the interpreter side would put the ends of the pulse on the ramps.

Pass when the offsets cover the whole event and the gradient is constant within
0.1 % over each RF pulse and over every ADC sample.

Result (2026-09-16, all 12 runs of S1 and S2, both widths, transverse and
sagittal): pass.

- `_INF`: in every run, the frequency/phase event starts 10 µs before each RF
  pulse and ends at the pulse end (no margin), and starts 6 µs before each ADC
  and ends 4 µs after it. Each RF pulse fills the flat top of its select
  gradient exactly (0 µs at both ends); each ADC starts 6 µs after the readout
  flat top starts and ends 14 µs before it ends.
- Waveforms (checked in the four configurations of width and orientation; the
  other runs have the same waveform files): over every RF pulse and ADC, the
  gradient on the active physical axis does not change (spread 0.0000 %), and
  the other two axes are 0. The non-zero `_RFD` samples start at the `_INF`
  pulse start and end with the last 5 µs sample before the pulse end. The ADC
  in `_ADC` (1 µs raster) matches the `_INF` times to the µs.

The simulator plays ideal gradients. With no margin at the pulse ends, a
gradient delay on the scanner puts the ends of each pulse on the ramps: scanner
tests 4 and 7 cover this.

The S10 runs (all six versions, transverse, isocenter) also pass. The RF timing
is the same in every version. Around the ADC:

| Bandwidth | Frequency/phase event | Readout flat top |
|---|---|---|
| 100 Hz/pixel | from 8 µs before to 8 µs after | 8 µs before, 28 µs after |
| 260 Hz/pixel | from 6 µs before to 4 µs after | 6 µs before, 14 µs after |
| 400 Hz/pixel | from 3 µs before to 8.2 µs after | 3 µs before, 8.2 µs after |

The gradient is constant over every RF pulse and ADC (spread 0.0000 %), and the
other axes are 0. At 400 Hz/pixel the ADC starts only 3 µs after the readout
flat top, the smallest margin of any version (scanner test 4).

The frequency/phase event starts while the select gradient (or the readout) is
still on its ramp. If the DSP accumulates phase from the start of that event,
each shifted event gets a fixed extra phase: about 7° for a 10 mm shift of the
5 mm column, 12° for the 3 mm column, and 22° on the ADC for a 20 mm readout
shift. This changes the echo phase, not its magnitude. The simulator does not
play the offsets, so S5 cannot show it; S6 (echo phase) and the scanner can.

### S6. End-to-end simulation of the played waveforms

This checks frequency, phase reference and timing together.
`scripts/idea_sim_s6.py` does it (see the script's docstring for the method):

    nix develop --command uv run python scripts/idea_sim_s6.py RUN_DIR [RUN_DIR ...]

The simulator waveforms do not include the offset frequencies (S2), so this
test cannot take them from `_NC1` or `_RFP`. It must add the offset of each
event from its P/R/S shift in `_INF` and its gradient. S6 therefore depends on
the same reading of the P/R/S shift as S2, and is not an independent check of
the offsets: scanner test 9 is. S6 still checks the phase reference, the timing
and the column widths from the played waveforms.

1. Take one TR of `_RFD` and `_RFP`, and `_RF2` and `_RP2` for the second channel, the physical gradients, the event phases from `_NC1`, and the offset of each event from S2. Use the root-sum-of-squares of the two channel voltages, with the pulse phase of `_RFP`, as the RF amplitude, and convert it to B1 with the reference voltage (S11: 11.74 µT at the reference voltage).
2. Bloch-simulate a grid of positions around the UI position: the plane across the column, and a line along it.
3. Report the column center and its FWHM on each axis, the position of the echo in the profile, and the echo phase.

Do this for S2 cases 0, 4a and 4b, and S4 case 1. Pass when the column center is
within 0.1 mm of the UI position, the FWHM matches the unshifted case within
0.1 mm, the echo stays on sample 257 of 512, and a spin at the UI position
appears at the center of the profile within 0.1 pixel. Record the echo phase of
each case: a phase that changes with the shift is harmless for magnitude, but
matters if averages are ever combined as complex data.

Result (2026-09-16): pass for all four cases, with both timings of the offset
phase. The script combines the two transmit channels by root-sum-of-squares
(S11), takes the event phase from `_NC1`, and keeps the spin-echo pathway only.
It is run two ways, because when the DSP starts the offset phase is not known
(S5): from the frequency/phase event (zSet, on the gradient ramp) and from the
RF pulse or ADC itself.

| Case | Centre R, S (mm) | FWHM R, S (mm) | Echo sample (0-based) | Spin at UI position in profile | Echo phase: from zSet / from event |
|---|---|---|---|---|---|
| S2 case 0 | 0.000, 0.000 | 4.721, 5.121 | 256.000 | 0.000 px | −90.0° / −90.0° |
| S2 case 4a | 0.000, 0.000 | 4.722, 5.121 | 256.000 | 0.000 px | +23.3° / +49.0° |
| S2 case 4b | 0.000, 0.000 | 4.721, 5.120 | 256.000 | 0.000 px | −20.1° / −18.0° |
| S4 case 1 | 0.000, 0.000 | 4.722, 5.121 | 256.000 | 0.000 px | +73.8° / +101.6° |

The other shifted runs of S2 and S4 (cases 1, 2, 3 and the extra case 3 run,
S4 case 2, and the 3 mm cases 1 and 2) also give centre 0.000 mm, echo sample
256.000 and 0.000 px. The 3 mm FWHM is 2.834 × 3.073 mm (R × S). The FWHM
matches the design values (4.7 × 5.1 mm and 2.8 × 3.1 mm). At isocenter, the six
S10 runs give centre 0.000 mm, 0.000 px, echo phase −90.0°, and the same FWHM at
every bandwidth (4.721 × 5.121 mm and 2.833 × 3.073 mm); the echo sample is
255.999 at 100 Hz/pixel and 256.000 at 260 and 400 Hz/pixel.

The zero errors follow from how S6 is built: the offsets come from the P/R/S
shifts, which S2 found consistent with the UI position. As a control, offsets
5 % too large move the S4 case 1 column by 5 % of its shift (−0.583 mm along R,
+0.284 mm along S, 0.35 mm in the profile), and no offsets put it outside the
simulated plane. So S6 confirms that the played timing, RF, event phases and
rotation give the column at the UI position with the design widths; only
scanner test 9 checks that the DSP plays the offsets this way.

The echo phase changes with the shift. When the offset phase starts at the RF
pulse or ADC, the echo phase is −90° − 360° × frac(f90 × 3 ms) + 2 × 360° ×
frac(f180 × 3 ms) − 360° × f_ADC × 1.924 ms, with f the offset of each event: the
phase at the centre of each 6 ms pulse, and the ADC offset phase at the echo
sample (256.5 dwell times after the ADC starts). Starting at the frequency/phase
event adds the phase of the 6 to 10 µs before each event. The phase is the same
in every TR, so averages at one position add in magnitude; it matters only if
data from different positions are combined as complex data.

### S7. UI scaling (NOSCL = 0)

With `5mm_bw260`:

1. Set the UI slice thickness to 10 mm. The 90° select gradient and the slice rephaser should halve (4.70 to 2.35 mT/m), and with a 10 mm slice shift the 90° offset should halve to 1000 Hz.
2. Change the phase FOV, as far as the UI allows. Record what scales with it: the 180° select gradient, the crushers (19.85 mT/m at 5 mm), or both. A gradient that scales up must stay within the hardware limits, and crushers that scale change how much is crushed across the column.
3. Set the UI readout FOV to 256 mm. The readout should halve (12.23 to 6.12 mT/m), and with a 20 mm readout shift the ADC offset should halve to 5208 Hz.

Pass when each offset follows its scaled gradient. Record every gradient that
the UI scales, and every one it does not.

Result (2026-09-16): not possible. POET locks the slice thickness, the readout
FOV and the phase FOV to the FOV definition of the `.seq` file: an entered
value reverts at once. The UI therefore cannot scale any gradient, so NOSCL = 0
has no effect that the simulator can show. To change the column width or the
readout FOV, write a new `.seq` file. Scanner test 1 checks whether the scanner
UI locks the same fields.

### S8. The flags (NOPOS, NOROT, NOSCL = 1)

**Conditional.** Run S8 only before a design that sets NOPOS or NOROT to 1: for
example, if scanner test 9 shows that the DSP does not place the column where
the P/R/S shifts say, and the fix is to put the offsets in the `.seq` file with
NOPOS = 1, or a variant fixes the column in scanner coordinates with NOROT = 1.

The sequence as written does not need S8. It sets NOPOS = NOROT = NOSCL = 0
explicitly, and S2, S3 and S4 showed that the interpreter then applies the UI
position and rotation. An interpreter that reads the flags and one that always
applies the UI give the same result for this file. The fallback that S2 case 1
could have required (NOPOS = 1) is not needed, because case 1 passed. The Pulseq
specification marks these labels as experimental, so check them before any
design depends on them.

Needs control files that set each flag to 1. `vb-spin-echo` does not write them
yet.

1. NOPOS = 1, with the S2 case 4a shift and with the case 4b shift: every P/R/S shift should be 0.
2. NOROT = 1, double-oblique: the physical gradients should stay as they are in the transverse case.
3. NOSCL = 1, UI slice thickness 10 mm: no gradient should change. Not possible in the simulator: POET locks the slice thickness (S7), so no UI change can show whether the interpreter reads NOSCL.

Pass when each flag has its effect. This confirms that the interpreter reads
the flags, so a design that sets one to 1 can rely on it.

### S9. Raw data headers

From the ADC headers in `_INF` of the S2 case 0 simulation of each version:

1. Ten ADCs, `ushSamplesInScan` 512, and the dwell time of the version.
2. `sLC.ushAcquisition` 0 to 9 in order, every other counter 0.
3. `ushKSpaceCentreColumn`: record the value. The sequence puts k = 0 on sample 256 (0-based).
4. The slice position and quaternion equal the UI values of the case.

Pass when the counters and sample count are as expected and the centre column is recorded.

Result for `5mm_bw260` (2026-09-16, S2 case 0): pass. Ten ADC headers with 512
samples, `ushAcquisition` 0 to 9 in order, every other counter 0, and
`ushKSpaceCentreColumn` 256. An 11th header with 0 samples follows the last ADC
(`aulEvalInfoMask0` 0x1, probably the end of the acquisition). The slice
position and quaternion follow the UI in every S2 run. The `3mm_bw260` runs of
S2 give the same sample count, counters and `ushKSpaceCentreColumn` 256, but
none of them is a transverse run at isocenter. The scan headers have no dwell
time field; the protocols of both versions give `alDwellTime` 7500 ns.

Result for all six versions (2026-09-16, S10 runs, transverse, isocenter):
pass. Each has 10 ADC headers with 512 samples, `ushAcquisition` 0 to 9 in
order, every other counter 0, `ushKSpaceCentreColumn` 256, no cut-off, readout
off-centre 0, and the same flags as above. The protocols give `alDwellTime`
19500, 7500 and 4900 ns for 100, 260 and 400 Hz/pixel.

**Centre column: 256, and the echo is on it.** In every S2, S3 and S4 run, all
10 ADC headers give `ushKSpaceCentreColumn` 256: 0-based, over the 512
oversampled samples. From the played readout gradient (its area from the 90°
centre, with the sign inverted at the 180° centre, at each sample taken at the
middle of its dwell interval), k = 0 falls on sample 256.000 in the first and
last ADC of case 0, S4 case 1 and the 3 mm case 1, 9999.75 µs after the 180°
centre. In the S10 runs, k = 0 is on sample 255.999 at 100 Hz/pixel (9999.74 µs)
and 255.979 at 400 Hz/pixel (9999.85 µs), for both widths: the ADC delay is
rounded to whole µs, which the unit test allows (0.5 µs). The header and the echo agree, so `_header_centre_column` in
`tests/physics/test_spin_echo.py` (N/2) is right. The sequence always puts the
echo on N/2, so these runs cannot show whether the interpreter derives the value
from the echo or always writes N/2; only a `.seq` file with the echo elsewhere
would.

Other fields of the scan headers, in every run: `sCutOff` 0 / 0,
`fReadOutOffcentre` 0 (also with a readout shift), `ulTimeSinceLastRF` 0.
`aulEvalInfoMask0` has `ONLINE` on every ADC, `FIRSTSCANINSLICE` on the first,
and `LASTSCANINSLICE`, `LASTSCANINMEAS` and `PHASEFFT` on the last; the header
after the last ADC has `ACQEND`. With phase encode R>>L (in-plane 90°), every
ADC also has bit 19 (`SWAPPED` in the common Siemens flag table). No run sets
`REFLECT`, `NOISEADJSCAN`, `PATREFSCAN` or `PHASCOR`.

### S10. ADC dwell times

Simulate all six versions at isocenter. Record the dwell time in each ADC
header and any preparation error, in particular for the 400 Hz/pixel versions
(4.9 µs dwell). A refusal here should also happen on the scanner, if the
simulator uses the scanner's system configuration.

Result (2026-09-16): pass. All six versions prepared and simulated with no
error or warning. The scan headers have no dwell time field, so the dwell time
is from the protocol (`sRXSPEC.alDwellTime[0]`).

| Bandwidth | Dwell time | ADC duration (`_INF`) | Readout prephaser, readout (peak, played) |
|---|---|---|---|
| 100 Hz/pixel | 19500 ns | 9984.0 µs | 19.84 mT/m, 4.71 mT/m |
| 260 Hz/pixel | 7500 ns | 3840.0 µs | 19.95 mT/m, 12.23 mT/m |
| 400 Hz/pixel | 4900 ns | 2508.8 µs | 19.96 mT/m, 18.72 mT/m |

Each ADC duration is 512 dwell times. In every version the played gradients match
the `.seq` file (plateaus within 0.001 %, all 10 TRs), and the ADC window in
`_ADC` starts and ends where the `.seq` file puts it (on its 1 µs raster: the
400 Hz/pixel ADC ends 0.2 µs later). No refusal in the simulator does not prove
that the scanner accepts 4.9 µs: scanner test 3 still checks it.

### S11. RF amplitude scaling

From `_RFD`, record the peak voltage of each pulse and divide by the reference
voltage of the simulation. Expected, if the interpreter uses the Siemens
reference-voltage definition (a 1 ms rectangular 180°, 11.74 µT): 0.520 for the
90° and 1.941 for the 180°, the same for all six versions. At 223.53 V that is
116 V and 434 V; at 250 V (the S1 simulation) it is 130 V and 485 V.

With a two-channel transmit configuration, use the root-sum-of-squares of the
two channel voltages (`_RFD` and `_RF2`): neither channel alone gives the ratios
above.

Pass within 2 %. A different ratio means the interpreter scales RF amplitude in
another way, which changes the flip angles on the scanner.

Result (2026-09-16, `5mm_bw260` S2 case 0 and `3mm_bw260` S2 case 1, reference
voltage 250 V): pass.

| Pulse | Channel 0 peak | Channel 1 peak | Root-sum-of-squares peak | ÷ reference voltage | Expected | Error |
|---|---|---|---|---|---|---|
| 90° | 61 V | 114 V | 129.3 V | 0.517 | 0.520 | −0.5 % |
| 180° | 230 V | 427 V | 485.0 V | 1.940 | 1.941 | −0.05 % |

The values are the same for both widths. Channel 1 has 1.86 to 1.87 times the
amplitude of channel 0 at a constant +130° phase, for both pulses. The files
give the voltages in steps of 0.1 V, so the −0.5 % of the 90° is not a rounding
effect; it is within the 2 % limit.

### S12. Gradient load in the simulator

Record any stimulation, gradient-limit or duty-cycle message that the simulator
or the sequence unit test reports, for the transverse case and for the
double-oblique case of S3. The physical axes carry different loads once the FOV
is rotated, which the offline PNS prediction of `seq-report` does not cover: it
uses the logical waveforms.

Result (2026-09-16, `5mm_bw260` at isocenter, from the S2 and S3 runs): no
stimulation, gradient-limit or duty-cycle message in any orientation. Every run
passed the simulator's gradient amplitude and slew rate checks (limits of the
system configuration: 80 mT/m and 200 T/m/s on each axis) and reported the PNS
level "No stimulation". The simulator files have no output of the sequence unit
test. The log of the runs with `/MDH+` has one warning, "setting measurement
type to: MR_PARC_RAID_MDHONLY", which comes from the MDH output, not from the
gradients.

| Orientation | Relative PNS level (threshold / limit) | Peak gradient X / Y / Z (mT/m) | Peak slew rate X / Y / Z (T/m/s) |
|---|---|---|---|
| Transverse | 0.541 / 0.433 | 19.95 / 19.85 / 19.90 | 49.9 / 49.6 / 49.7 |
| Transverse, in-plane 180° | 0.541 / 0.433 | 19.95 / 19.85 / 19.90 | 49.9 / 49.6 / 49.7 |
| Sagittal | 0.543 / 0.434 | 19.90 / 19.85 / 19.95 | 49.7 / 49.6 / 49.9 |
| T>C 20° | 0.548 / 0.438 | 19.95 / 18.65 / 18.70 | 49.9 / 46.6 / 46.7 |
| Transverse, in-plane 30° | 0.552 / 0.442 | 17.28 / 17.19 / 19.90 | 43.2 / 43.0 / 49.7 |
| T>C 20° >S 15° | 0.555 / 0.444 | 19.27 / 18.65 / **22.91** | 48.2 / 46.6 / **57.3** |
| Transverse, phase encode R>>L | 0.585 / 0.468 | 19.85 / 19.95 / 19.90 | 49.6 / 49.9 / 49.7 |
| Coronal | **0.606 / 0.485** | 19.85 / 19.90 / 19.95 | 49.6 / 49.7 / 49.9 |

The PNS level is highest when the crushers play on X (phase encode R>>L, and
coronal, where R is −X). In the double-oblique case, Z carries parts of all
three logical gradients and goes above the 20 mT/m and 50 T/m/s cap of each
logical axis.

In the S10 runs (transverse, isocenter), every version reports no stimulation.
The relative PNS level (threshold / limit) hardly changes with bandwidth:
0.540 / 0.432, 0.541 / 0.433 and 0.541 / 0.433 for `5mm` at 100, 260 and
400 Hz/pixel, and 0.551 / 0.441, 0.552 / 0.442 and 0.553 / 0.442 for `3mm`. The
3 mm crushers and slice rephaser stay at 20 mT/m for longer (scanner test 16,
item 6).

## Where each test runs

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

### Simulator

| Test | Version | Date | IDEA / interpreter / system configuration | Result | Notes |
|---|---|---|---|---|---|
| S1 | All six (step 1); 5mm_bw260 (steps 2–4) | 2026-09-16 | IDEA NXVA60A_336701 (NUMARIS/X build 2023-09-04) / interpreter version not recorded / `021_XR_2Tx_128Rx` | Pass | `.seq` files identical to the output of commit 15aa5d2. Geometry: readout FOV 128 mm; phase FOV 3.9 % and slice 5.0 mm (5 mm versions), 2.3 % and 3.0 mm (3 mm versions). Minimum UI phase FOV: nominally about 6.9 %, but the field is locked: an entered value reverts to 3.9 % or 2.3 %. Preparation: no errors or warnings; peak 19.95 mT/m and 49.9 T/m/s. Waveforms: every gradient plateau within 0.001 % and every lobe area within 0.02 % of the `.seq` file, in all 10 TRs; ADC 512 samples, 7.5 µs dwell, 3840 µs, 256 µs into the readout block. Time shift: none inside the blocks; a 20 µs frequency/phase block after a 1000 µs lead-in, before block 1 only. Frequency 0 for every RF and ADC event; phase 0° (90°, ADC) and 90° (180°). Rotation matrix identity in every block. Reference voltage 250 V; RF on two transmit channels (see S11). |
| S2 | 5mm_bw260 (cases 0 to 4b); 3mm_bw260 (cases 1 and 2) | 2026-09-16 | As S1 | Pass (every case) | Case 0 (transverse, isocenter): P/R/S shift 0 on every event; frequency 0 everywhere; `_INF` event rows the same as S1. Case 1 (transverse, dCor 10 mm): P/R/S 0 / −182860.70 / 0 (R −10 mm) on all 61 frequency/phase events; `Freq/Phase` unchanged; every waveform file the same as case 0, bit for bit, including `_NC1`, `_RFP` and `_RP2`. Calculated 90° / 180° / ADC offset (Hz), case 1: 0 / −2000 / 0. Case 2: a transverse H/F shift became a table move in POET, so case 2 used a sagittal orientation: dSag 10 mm gave P/R/S 0 / 0 / −182860.70 (S −10 mm) on every event of the 90°, 180° and ADC and on the first block; waveform files the same as the sagittal isocenter run; calculated offsets −2000 / 0 / 0 Hz. Case 3 (dSag 20 mm; entered as −20 mm in POET): P/R/S +365721.41 / 0 / 0 (P +20 mm); offsets 0 / 0 / +10417 Hz. Extra case 3 run (dSag −10 mm; entered as +10 mm): P −10 mm; offsets 0 / 0 / −5208 Hz. Case 4a (dSag 7, dCor 13 mm, not the planned 13 and 7): P/R/S +128002.49 / −237718.91 / 0 (+7 / −13 mm); offsets 0 / −2600 / +3646 Hz. Case 4b (sagittal, dSag 11, dCor 7 mm): P/R/S 0 / −128002.49 / −201146.77 (0 / −7 / −11 mm); offsets −2200 / −1400 / 0 Hz. 3 mm (`dThickness` and `dPhaseFOV` 3.0 mm): case 1 R −10 mm, offsets 0 / −3333 / 0 Hz, waveforms as in the `3mm_bw260` `.seq` file (plateaus within 0.001 %); case 2 (sagittal) S −10 mm, offsets −3333 / 0 / 0 Hz, waveform files the same as the 3 mm sagittal isocenter run. In cases 3 to 4b and the 3 mm runs, `Freq/Phase` and the other `_INF` event rows were the same as in the unshifted run, and the ADC headers gave the stored position. Table position (`lPtabAbsStartPosZ`) 0 in every run. Simulations with `/RFP+` (and `/MDH+` from case 2). |
| S3 | 5mm_bw260 (every orientation); 3mm_bw260 (sagittal) | 2026-09-16 | As S1 | Pass | Transverse (S1), sagittal (S2 case 2 references), coronal, T>C 20°, T>C 20° >S 15°, in-plane 30°, phase encode R>>L (in-plane 90°), and an extra in-plane 180°. Every physical axis matches the `_INF` matrix applied to the `.seq` gradients within 0.23 µT/m (plateaus within 0.001 %), all 10 TRs, no timing change; one matrix in every block that plays an event. Matrices in the S3 section. ADC header quaternions: transverse (0.707, 0, 0, 0.707), sagittal (0.5, 0.5, 0.5, 0.5), coronal (0.707, −0.707, 0, 0), T>C 20° (0.696, 0.123, −0.123, 0.696), T>C 20° >S 15° (0.706, 0.031, −0.213, 0.674), in-plane 30° (0.866, 0, 0, 0.5), R>>L (1, 0, 0, 0), in-plane 180° (0.707, 0, 0, −0.707). |
| S4 | 5mm_bw260 | 2026-09-16 | As S1 | Pass | Case 1 (double-oblique T>C 20° >S 15°, in-plane 30°; dSag 13, dCor 7): P/R/S +7.049 / −11.665 / +5.677 mm, within 0.00004 % of the rule; offsets 90° +1135 Hz, 180° −2333 Hz, ADC +3671 Hz; gradients match the rotated `.seq` file within 0.19 µT/m. Case 2 (phase encode R>>L, dSag 10): P/R/S 0 / −10 / 0 mm; 180° −2000 Hz, ADC 0; waveforms the same as the S3 swap run. A first case 2 run at in-plane 120° (P/R/S −5.000 / −8.660 / 0 mm) was replaced. PNS "No stimulation" (0.464 and 0.468). |
| S5 | All six | 2026-09-16 | As S1 | Pass | All 12 runs of S1 and S2, and the six S10 runs. Frequency/phase event: from 10 µs before to the end of each RF pulse, from 6 µs before to 4 µs after each ADC. RF pulses fill the select flat tops exactly; ADC 6 µs and 14 µs inside the readout flat top (bw260), 8 and 28 µs (bw100), 3 and 8.2 µs (bw400). Gradient over every RF pulse and ADC constant (spread 0.0000 %), other axes 0. |
| S6 | 5mm_bw260 (S2 cases 0, 4a, 4b; S4 case 1); all six at isocenter | 2026-09-16 | As S1 | Pass | `scripts/idea_sim_s6.py`. Column center error: 0.000 mm on R and S in every case, both offset-phase timings. FWHM: 4.721 to 4.722 mm (R), 5.120 to 5.121 mm (S). Echo sample 256.000; spin at the UI position at 0.000 px. Echo phase (from zSet / from the event): case 0 −90.0 / −90.0°, 4a +23.3 / +49.0°, 4b −20.1 / −18.0°, S4 case 1 +73.8 / +101.6°. Control: offsets 5 % too large move the S4 case 1 column by 5 % of its shift. S10 runs: centre 0.000 mm, 0.000 px, same FWHM at every bandwidth. |
| S7 | All | 2026-09-16 | As S1 | Not possible | Gradients that the UI scales: none. POET locks the slice thickness, the readout FOV and the phase FOV to the FOV definition; an entered value reverts at once. |
| S8 | | | | Conditional: not needed for the current design | Run only before a design that sets NOPOS or NOROT to 1. |
| S9 | All six | 2026-09-16 | As S1 | Pass | ushKSpaceCentreColumn: 256 (0-based, of 512) in every run, and k = 0 of the played gradients on sample 256.000 (bw260), 255.999 (bw100), 255.979 (bw400). Ten ADC headers, 512 samples, `ushAcquisition` 0 to 9, other counters 0; an 11th header with 0 samples and `ACQEND`. Dwell 19500, 7500, 4900 ns (protocol). Flags: `ONLINE`; `FIRSTSCANINSLICE` first; `LASTSCANINSLICE`, `LASTSCANINMEAS`, `PHASEFFT` last; bit 19 (`SWAPPED`) with phase encode R>>L. The `.mdh` scan headers match `_INF`. |
| S10 | All six | 2026-09-16 | As S1 | Pass | Dwell times: 19500 ns (bw100), 7500 ns (bw260), 4900 ns (bw400), from the protocol; ADC durations 9984.0, 3840.0, 2508.8 µs. No preparation error or warning. Gradients and ADC timing match each `.seq` file. PNS "No stimulation". |
| S11 | 5mm_bw260, 3mm_bw260 | 2026-09-16 | As S1 | Pass | Reference voltage: 250 V; V/Vref 90° / 180°: 0.517 / 1.940 (expected 0.520 / 1.941), from the root-sum-of-squares of the two channels (peaks 61 and 114 V, 230 and 427 V). Channel 1 / channel 0 amplitude 1.86 to 1.87, phase +130°. |
| S12 | 5mm_bw260 (orientations); all six (transverse) | 2026-09-16 | As S1 | Recorded: no messages | Transverse, double-oblique and the other S3 orientations. No stimulation, gradient-limit or duty-cycle message; gradient amplitude and slew rate checks passed (limits 80 mT/m, 200 T/m/s); PNS "No stimulation". Relative PNS level (threshold / limit): transverse 0.541 / 0.433, double-oblique 0.555 / 0.444, highest coronal 0.606 / 0.485. Double-oblique peak on Z: 22.91 mT/m, 57.3 T/m/s. All six versions, transverse: 0.540 to 0.553 / 0.432 to 0.442. |

### Scanner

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
