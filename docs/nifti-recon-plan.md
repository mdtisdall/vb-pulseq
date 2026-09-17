# Plan: `meas.dat` → NIfTI recon for `vb-spin-echo`

Status: planned, not started. Updated 2026-09-16 with the results of simulator
tests S1 to S12 in `docs/scanner-test-plan.md`. This planning file stays on
the `feature/nifti-recon` branch. Before the merge, move the lasting content
into the permanent documentation and delete this file.

## What the recon has to produce

Each TR gives one 512-sample echo from the column. The sequence runs 10
averages, one TR each. The recon is an FFT, then a crop to the central 256
pixels (128 mm at 0.5 mm). The NIfTI is a 256 × 1 × 1 × 10 image (one volume
for each average) plus a 256 × 1 × 1 mean. Its sform and qform map each voxel
to its scanner position, so the profile lines up in world space with product
images of the same session (for example dcm2niix output).

Array axes: i = readout (along the column), j = phase encode, k = slice. The
affine is `A = [R·diag(Δro, Δpe, Δsl) | t]`:

- **R**: columns are the readout, phase-encode and slice unit vectors in RAS.
  These are the `.seq` x, y and z axes as the interpreter plays them (eP, eR
  and eS in `_INF`).
- **Voxel sizes**: `dReadoutFOV` / 256, `dPhaseFOV`, `dThickness`. Each
  profile pixel is a projection over the column cross-section.
- **t**: set so that the FOV center (the UI position) is at voxel (128, 0, 0).

## What the simulator tests settled

| Finding | Source | Effect on this plan |
|---|---|---|
| Software line XA60 (IDEA NXVA60A), Prisma | S1 | Open question 1 is mostly answered. The twix reader must read XA60 raw data. |
| The ADC header quaternion gives the rotation. With w = `aflQuaternion[0]` and the standard quaternion-to-matrix formula, the columns are (PE, RO, SL) in patient LPS, and they are the negatives of eR, eP and eS. This fits all 8 S3 orientations (sagittal, coronal, oblique, double-oblique, in-plane 30°, 90° and 180°) within 0.0015, which is the rounding of the recorded values. | S3 (matrices and results log quaternions) | The rotation comes from the quaternion, in patient coordinates, with no device-to-patient conversion. The Siemens normal and in-plane rotation rules do not have to be written. |
| eS = −(slice normal) in patient coordinates. Every block that plays an event has the same matrix, orthonormal with determinant +1. | S3 | Check the quaternion slice column against `sNormal`. R is right-handed: qfac = +1. |
| The UI shift on each logical axis is the projection of `sPosition` onto that axis, in every S2 and S4 case. The ADC header slice position equals `sPosition`. | S2, S4, S9 | t comes from the slice position of the ADC header, checked against `sPosition`. |
| `fReadOutOffcentre` is 0, also with a readout shift. The interpreter moves the readout FOV only with the ADC frequency. | S4, S9 | The recon applies no shift in the image. The FOV center is at the UI position already. |
| `ushKSpaceCentreColumn` is 256 (0-based, of 512), and k = 0 of the played gradients is on sample 256.000 (255.98 at 400 Hz/pixel). | S9 | The echo is on a sample, not between two samples. x = 0 is at index 256 of 512 and at index 128 of the crop. |
| Scan headers have no dwell time. `sRXSPEC.alDwellTime[0]` gives 19500, 7500 and 4900 ns. | S9, S10 | The dwell time comes from the protocol, checked against the `.seq` file. |
| Ten ADCs with `ushAcquisition` 0 to 9, all other counters 0, then one header with 0 samples and `ACQEND`. | S9 | Averages are distinct. Take the image scans with 512 samples and index them by `ushAcquisition`. The REP label PR is not needed. |
| Phase encode R>>L sets bit 19 (`SWAPPED`). The quaternion already includes the swap. | S3, S9 | Ignore `SWAPPED`. Do not swap axes a second time. |
| The `.seq` file name is in `sWipMemBlock.tFree`. | Simulator setup | The recon can find and check the `.seq` file name in the protocol. |
| POET locks the slice thickness, readout FOV and phase FOV to the FOV definition. | S7 | Voxel sizes from the protocol are the FOV definition. A difference is an error, not a warning. Scanner test 1 checks that the scanner UI locks the same fields. |
| POET applies a UI shift along H/F as a table move. `lPtabAbsStartPosZ` is 0 in every run. | S2, simulator setup | A table move is a translation that `sPosition` does not show. The recon stops when the table position is not 0, until scanner test 1 shows how to handle it (open question 5). |
| The echo phase is the same in every TR at one position, but it changes with the UI shift and with when the DSP starts the offset phase. | S5, S6 | A complex mean over the averages is valid. Absolute phase has no meaning, and complex data from different positions must not be combined. |
| Played-waveform column FWHM: 4.72 × 5.12 mm (5 mm) and 2.83 × 3.07 mm (3 mm), R × S. | S6 | Put these in the JSON sidecar (open question 4). |

What the simulator cannot settle, because it does not play the offset
frequencies or model the receiver:

- whether the scanner DSP puts the column and the readout FOV where the P/R/S
  shifts say (scanner test 9);
- the sign of the image index along the readout: whether i increases along
  +eP or −eP depends on the receiver's demodulation sign and on the FFT
  convention (scanner tests 8 and 9);
- how the scanner handles an H/F shift (scanner test 1).

## Step 1: Read the raw data (`twix_io.py`)

- Use **twixtools** (Siemens) to read the file. Confirm that it reads XA60
  raw data: first try it on the simulator's `/MDH+` file
  (`SimulationProtocol.mdh`, scan headers only; its measurement header is a
  template, so read only the scan headers from it). Take the last measurement
  in a multi-RAID file; the earlier ones are adjustment scans.
- Take the image scans with 512 samples. Skip the `ACQEND` header. Index the
  scans by `ushAcquisition`, and check that there are 10, numbered 0 to 9, in
  order.
- Return a small dataclass so the rest of the recon never touches twix:
  - `data`: complex array (n_avg, n_coil, 512);
  - `geometry`: the fields listed below;
  - `protocol`: TE, TR, dwell time (`sRXSPEC.alDwellTime[0]`), `.seq` file name
    (`sWipMemBlock.tFree`), software version.
- Geometry fields:
  - from the first ADC header: `sSliceData.sSlicePosVec` (flSag, flCor, flTra),
    `sSliceData.aflQuaternion`, `ushKSpaceCentreColumn`, `fReadOutOffcentre`,
    the table position (`lPTABPosZ`);
  - from the protocol: `sSliceArray.asSlice[0].sPosition.{dSag,dCor,dTra}`,
    `sNormal.{dSag,dCor,dTra}`, `dInPlaneRot`, `dReadoutFOV`, `dPhaseFOV`,
    `dThickness`, `lPtabAbsStartPosZ`, patient position.
- Check that every ADC header has the same slice position and quaternion
  (S3: every block has the same matrix).
- Dependency: add `twixtools` and `nibabel` with uv. If twixtools has no PyPI
  release, add it as a git dependency pinned to a commit. Both are pure
  Python, so the Nix shell does not change.

## Step 2: Geometry (`geometry.py`, pure functions, no I/O)

1. Quaternion to rotation: `(w, x, y, z) = aflQuaternion[0:4]`, standard
   formula. Its columns are (PE, RO, SL) in LPS. The `.seq` axes in LPS are
   eP = −column 1, eR = −column 0, eS = −column 2. Keep this mapping in one
   named function.
2. Checks, each one an error:
   - eS equals −`sNormal` within 0.001;
   - the ADC header slice position equals `sPosition` within 0.01 mm;
   - the table position is 0 (protocol and ADC header);
   - `fReadOutOffcentre` is 0;
   - patient position is HFS. The simulator runs are all HFS. Another patient
     position needs a scanner check first.
3. LPS to RAS: flip the signs of x and y. R is right-handed, so qfac = +1.
4. The readout sign: one named constant says whether the image index i
   increases along +eP or −eP. The offline tests fix it for the convention
   s(k) = ρ·exp(−i2π k·x). Scanner tests 8 and 9 may flip it.

The Siemens rules that build the rotation from `sNormal` and `dInPlaneRot` are
not needed: the quaternion gives the rotation, and `sNormal` checks it.

## Step 3: Recon (`recon.py`)

1. Check `ushKSpaceCentreColumn` = 256 = N/2. For each coil: centered FFT with
   x = 0 at index 256, then keep indices 128–383. The FOV center is at index
   **128** of the 256 pixels.
2. Readout direction: apply the sign from step 2.4 as a sign on the readout
   column of the affine, or as a centered reflection (m → −m mod N). A plain
   `[::-1]` moves the center by one pixel (0.5 mm).
3. No image shift along the readout: the interpreter does it with the ADC
   frequency (`fReadOutOffcentre` is 0).
4. Coil combination: root-sum-of-squares magnitude for each average. The mean
   volume is the complex mean over averages, then root-sum-of-squares (valid:
   the echo phase is the same in every TR, S6). Optionally write a complex
   per-coil output too (open question 3).
5. Output: the 4-D NIfTI over averages, the mean NIfTI, and a JSON sidecar. The
   sidecar holds TE, TR, dwell time, bandwidth, variant name, source file,
   `.seq` file name and MD5, position, R, the played-waveform FWHM (S6), and a
   note that the absolute echo phase has no meaning.
6. Check the raw data against the `.seq` file passed on the command line: read
   it with `pp.Sequence.read`. The ADC count (10), the sample count (512), the
   dwell time and the FOV definition must match the raw data and the protocol.
   Stop with an error on a difference: S7 found the FOV fields locked.

CLI: `vb-spin-echo-recon meas.dat --seq vb_spin_echo_5mm_bw260.seq -o
out.nii.gz`, added in `pyproject.toml`.

## Step 4: Offline tests (no scanner data)

CI tests in `tests/tools/`, with entries in `TESTS.md`. They use the numbers
recorded in `docs/scanner-test-plan.md`, so they need no simulator files:

- **Quaternion:** the 8 S3 orientations. Each recorded quaternion gives eP, eR
  and eS of the S3 table within 0.002.
- **Slice normal:** T>C 20° and T>C 20° >S 15° give eS = −`sNormal`.
- **Position:** the logical shift eP·p, eR·p, eS·p (p = `sPosition` in LPS)
  gives the S2 and S4 P/R/S shifts. Example: S4 case 1 gives +7.049 / −11.665 /
  +5.677 mm.
- **Checks:** a nonzero table position, `fReadOutOffcentre`, a non-HFS patient
  position, a wrong centre column, or a FOV definition difference each stops
  the recon.
- **End-to-end simulation:**
  - put a point object at a known world position r;
  - get k(t) from `seq.calculate_kspace()` for the built sequence;
  - generate s(k) = exp(−i2π k·(r − pos)·eP) and wrap it in the step 1
    dataclass, with quaternions and positions from S3 and S4;
  - run the recon and find the peak voxel;
  - apply the affine and assert the result equals the projection of r on the
    column, to within 0.5 mm.

  This proves that the recon is self-consistent. It cannot find the scanner's
  readout sign.
- **Half-pixel test:** an object at the FOV center must land exactly on index
  128.

Optional script, not CI: run the header reader and `geometry.py` on simulator
run directories (`.pro` and `.mdh`), and compare R and the P/R/S shifts with
`_INF`. This checks the reader on real XA60 header text.

## Step 5: Scanner validation (add to `docs/scanner-test-plan.md`)

Do this with tests 8–11, which check the positioning itself:

1. In the same session, acquire a product 3D GRE of the vial phantom and
   convert it with dcm2niix.
2. For transverse, sagittal, double-oblique with in-plane rotation,
   phase-encode swapped, and off-center positions: reconstruct each profile,
   then resample it into the product image's world space (nibabel, or view
   both in FSLeyes/ITK-SNAP). The column must go through the vial, and the
   vial must be at the same place in the profile to within 1 pixel.
3. Fix the readout sign (step 2.4) with a readout shift of the vial (test 9,
   step 3) or an object that is asymmetric along the column (test 8, step 4).
4. Scanner test 1: if the scanner applies an H/F shift as a table move, repeat
   step 2 with a table move, and find how the product DICOM positions include
   it. Then replace the table position error in step 2.2 with that rule.
5. Scanner test 15: check `ushAcquisition` 0 to 9 and that the scanner does not
   average the ADCs in the twix file.
6. Keep one small real `meas.dat` outside git as a regression case. It can be
   added later if its size is acceptable.

## PRs (one concern each, per CLAUDE.md)

1. `geometry.py` and its tests (with `TESTS.md`).
2. `twix_io.py`, `recon.py`, CLI, dependencies, simulation tests, `TESTS.md`,
   README row.
3. The scanner test plan addition (step 5).

## Open questions

1. **Mostly answered:** XA60 (IDEA NXVA60A) on a Prisma. Still to record: the
   interpreter version on the scanner (S1 did not record it). Still to check:
   twixtools reads XA60 raw data (step 1).
2. **Open:** there is no `meas.dat` yet. May the simulator `.pro` and `.mdh`
   files be committed as small test fixtures, or do they stay outside git like
   the gradient coil file?
3. **Partly answered:** a complex output is valid within one acquisition (the
   echo phase is the same in every TR), but its absolute phase has no meaning.
   Is it wanted, per coil or combined?
4. **Recommendation:** use the nominal column width for the phase-encode and
   slice voxel sizes. It is what the locked protocol fields and the FOV
   definition give (S7). Put the played-waveform FWHM (S6) in the sidecar.
   The B1 error study in `TODO.md` may change the expected width later, not
   the voxel size.
5. **New, open until scanner test 1:** does the scanner apply an H/F shift as a
   table move, as POET does? If it does, how do the product DICOM positions
   include the table move, so that the NIfTI can match them?
