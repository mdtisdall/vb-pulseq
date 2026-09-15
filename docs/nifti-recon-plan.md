# Plan: `meas.dat` → NIfTI recon for `vb-spin-echo`

Status: planned, not started. This planning file stays on the
`feature/nifti-recon` branch. Before the merge, move the lasting content into
the permanent documentation and delete this file.

## What the recon has to produce

Each TR gives one 512-sample echo from the column. The recon is an FFT, then a
crop to the central 256 pixels (128 mm at 0.5 mm). The NIfTI is a 256 × 1 × 1
image, or 256 × 1 × 1 × N_rep. Its sform and qform map each voxel to its
scanner position, so the profile lines up in world space with product images
of the same session (for example dcm2niix output).

Array axes: i = readout (along the column), j = phase encode, k = slice. The
affine is `A = [R·diag(Δro, Δpe, Δsl) | t]`:

- **R**: columns are the readout, phase-encode and slice unit vectors in RAS.
- **Voxel sizes**: readout FOV / 256, then phase FOV and slice thickness. Each
  profile pixel is a projection over the column cross-section.
- **t**: set so that the FOV center (the UI position) lands on the right voxel
  (details in step 3).

## Step 1: Read the raw data (`twix_io.py`)

- Use **twixtools** (Siemens) to read the file. Take the last measurement in a
  multi-RAID file; the earlier ones are adjustment scans.
- **Keep the ADC blocks in acquisition order.** Do not use the counter-indexed
  array from `map_twix`, or `mapVBVD`. The sequence sets no LIN/REP labels, so
  every ADC has counters 0 and those readers would overwrite or average the
  repetitions.
- Return a small dataclass so the rest of the recon never touches twix:
  - `data`: complex array (n_rep, n_coil, 512);
  - `geometry`: the fields listed below;
  - `protocol`: TE, TR, the `.seq` file name if it is in the header, and the
    software version.
- Geometry fields from the protocol (ASCCONV/MeasYaps):
  - `sSliceArray.asSlice[0].sPosition.{dSag,dCor,dTra}` and
    `sNormal.{dSag,dCor,dTra}`;
  - `dInPlaneRot`, `dReadoutFOV`, `dPhaseFOV`, `dThickness`;
  - the patient position (HFS etc.).
- Also read `sSliceData.sSlicePosVec` and `aflQuaternion` from the first ADC
  header, if the interpreter fills them. They give a second, independent
  source for the geometry.
- Dependency: add `twixtools` and `nibabel` with uv. If twixtools has no PyPI
  release, add it as a git dependency pinned to a commit. Both are pure
  Python, so the Nix shell does not change.

## Step 2: Geometry (`geometry.py`, pure functions, no I/O)

1. Build R from `sNormal` and `dInPlaneRot` with the Siemens rules: pick the
   main orientation from the largest normal component, start from that
   orientation's default phase-encode direction, rotate it in-plane about the
   normal, and take readout = phase × normal (or normal × phase; the
   handedness must be pinned).
2. Build R a second way, from the ADC header quaternion. Assert that the two
   agree. The quaternion's column order (PE, RO, SL) and signs are an
   assumption to confirm against `siemens_to_ismrmrd` and twixtools. spec2nii's
   twix orientation code is another good reference.
3. Convert Siemens patient coordinates to NIfTI RAS: Sag/Cor/Tra is DICOM LPS,
   so flip the signs of x and y. Support HFS only at first, and fail on any
   other patient position until it is tested.
4. Map the Pulseq logical axes (x = RO, y = PE, z = SL, per the
   `spin_echo.py` docstring) onto R, and keep that mapping in one named place.
5. R may be left-handed. The sform can hold that; for the qform, let nibabel
   set qfac.

## Step 3: Recon (`recon.py`)

1. For each coil: FFT with the centering that puts x = 0 at index N/2 = 256,
   then crop indices 128–383. The FOV center is then at index **128** of the
   256 pixels, not 127.5, and `t` must use that.
2. Readout direction: the direction of i depends on the FFT sign convention and
   on whether Siemens stores the data conjugated. Encode it as a sign on the
   readout column of the affine, or as a centered reflection (m → −m mod N). A
   plain `[::-1]` moves the center by one pixel (0.5 mm).
3. Coil combination: root-sum-of-squares magnitude. Optionally write a complex
   per-coil output too (open question 3).
4. Output: a 4-D NIfTI over repetitions plus the mean over repetitions, and a
   JSON sidecar. The sidecar holds TE, TR, bandwidth, variant name, source
   file, `.seq` MD5, position, R, and any warnings.
5. Check the raw data against the `.seq` file passed on the command line: read
   it with `pp.Sequence.read` and compare the ADC count, sample count and
   dwell. Also compare `dReadoutFOV`, `dPhaseFOV` and `dThickness` with the FOV
   definition, and warn when they differ. The voxel sizes come from the
   protocol, because NOSCL = 0 lets the UI scale the gradients. Scanner test 12
   must confirm that choice.

CLI: `vb-spin-echo-recon meas.dat --seq vb_spin_echo_5mm_bw260.seq -o
out.nii.gz`, added in `pyproject.toml`.

## Step 4: Offline tests (no scanner data)

- **Geometry unit tests:**
  - transverse, sagittal and coronal defaults;
  - the phase-encode direction swapped;
  - single- and double-oblique with in-plane rotation;
  - R is orthonormal;
  - the normal+rotation and quaternion versions agree;
  - LPS→RAS.
- **End-to-end simulation:**
  - put a point object at a known world position r;
  - get k(t) from `seq.calculate_kspace()` for the built sequence;
  - generate s(k) = exp(−i2π k·Rᵀ(r − pos)) and wrap it in the step 1
    dataclass;
  - run the recon and find the peak voxel;
  - apply the affine and assert the result equals r to within 0.5 mm, for
    several orientations and off-center positions.

  This proves the recon is self-consistent. It cannot find a scanner-side sign
  convention.
- **Half-pixel test:** an object at the FOV center must land exactly on index
  128.

## Step 5: Scanner validation (add to `docs/scanner-test-plan.md`)

Do this after tests 8–11, which check the positioning itself:

1. In the same session, acquire a product 3D GRE of the vial phantom and
   convert it with dcm2niix.
2. For transverse, sagittal, double-oblique with in-plane rotation,
   phase-encode swapped, and off-center positions: reconstruct each profile,
   then resample it into the product image's world space (nibabel, or view
   both in FSLeyes/ITK-SNAP). The column must go through the vial, and the
   vial must be at the same place in the profile to within 1 pixel.
3. Use an object that is asymmetric along the column, to fix the readout sign
   (step 3.2) once for good.
4. Keep one small real `meas.dat` outside git as a regression case. It can be
   added later if its size is acceptable.

## PRs (one concern each, per CLAUDE.md)

1. `geometry.py` and its tests.
2. `twix_io.py`, `recon.py`, CLI, dependencies, simulation tests, README row.
3. The scanner test plan addition (step 5).
4. Optional, separate: add REP label increments in `spin_echo.py`, so
   counter-based readers also work.

## Open questions

1. Scanner software (VE11 or XA) and Pulseq interpreter version? They affect
   the header fields and whether the interpreter fills the slice data in the
   ADC headers.
2. Is there a `meas.dat` from this sequence, or from any Pulseq sequence, to
   check the header fields against?
3. Magnitude only, or also complex and per-coil outputs?
4. Should the phase-encode and slice voxel sizes be the nominal column width,
   or the simulated FWHM (step 2 of the TODO B1 study)?
