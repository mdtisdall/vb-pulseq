# TODO

Work that is planned but not started. Delete an item when its PR merges.

## RF pulse profiles and column cross-section in `seq-report`

**Why.** The report shows the RF waveforms but not what they excite. A Bloch
simulation of each pulse shows its slice profile, and the column
cross-section shows how square the refocused column is.

**What.** Phases 2 to 4 of
[docs/plan-report-rf-profiles.md](docs/plan-report-rf-profiles.md): profile
analysis for any sequence, a card for RF pulse profiles, and a card for the
column cross-section. Phase 1 moved the simulation into `vb_pulseq.rf_sim`.
Delete this item with the plan file, in the PR for Phase 4.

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
