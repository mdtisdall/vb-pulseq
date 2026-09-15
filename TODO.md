# TODO

Work that is planned but not started. Delete an item when its PR merges.

## Confirm the k-space centre column in the twix header

**Why.** `vb-spin-echo` puts the echo (k = 0) on ADC sample N/2 (0-based 256
of 512). `tests/test_spin_echo.py` assumes that the raw data header gives the
same sample as the k-space centre column (`_header_centre_column`). The `.seq`
file has no field for this value: the Siemens Pulseq interpreter writes
`ushKSpaceCentreColumn` in the MDH of each ADC itself. If it writes a different
value, for example counted from 1 or for the samples without oversampling, a
reconstruction that uses the header puts k = 0 on the wrong sample.

**What.** In the raw data from scanner test 15 in
[docs/scanner-test-plan.md](docs/scanner-test-plan.md), read
`ushKSpaceCentreColumn` (`centerCol` in mapVBVD) for each ADC of each version.
Record the interpreter version.

**Output.** The value, and a change to `_header_centre_column` in
`tests/test_spin_echo.py` if it is not N/2. If a different sample must hold
k = 0, change `spin_echo.echo_sample` so that the sequence and the tests
follow the header.

## Simulate B1 error tolerance of the vb-spin-echo column

**Why.** The SLR pulses in `vb-spin-echo` match the column widths only at the
calibrated flip angle (simulated FWHM 5.1 mm along z × 4.7 mm along y for the
5 mm version). At 3T, B1+ varies across the head. A B1 error changes the
90° |Mxy| profile and the crushed 180° |β|² profile in different ways, so the
column can lose signal and stop being square.

**What.**

- Scale B1 from 0.6 to 1.4 of nominal. Apply the same scale to both pulses,
  and also different scales to each, because B1+ changes over the column.
- Do it for both versions, 5 mm and 3 mm.
- Record for each case:
  - the column FWHM and 10–90 % edge width along y and along z;
  - the echo amplitude at the column center;
  - the signal fraction inside the nominal square.
- Compare these designs:
  - the current design: SLR, 6 ms, TBW 6;
  - TBW 4 and TBW 8;
  - the equal-thickness sinc pulses that SLR replaced;
  - a 180° nominal thickness about 1.08× the 90°, which matches the FWHM at nominal B1.
- Optional reference: an adiabatic refocusing pair, as in LASER or semi-LASER. It
  costs more SAR and a longer TE.

**How.** Reuse the Cayley-Klein simulation (`vb_pulseq.rf_sim.cayley_klein`)
and the width function (`vb_pulseq.profile_metrics.fwhm`). Put the study in a
script or notebook, not in the unit tests.

**Output.**

- A table or plot of width and signal against B1 scale for each design.
- A recommendation: keep the current pulses, add the 1.08× thickness scale, or
  change the design.

Do this before scanner tests 7 and 16 in
[docs/scanner-test-plan.md](docs/scanner-test-plan.md), so that the measured
widths can be compared with the expected range for a given B1 error.
