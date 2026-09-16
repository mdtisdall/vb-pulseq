# Plan: a coherence pathways card in seq-report

Branch: `feature/pathway-card`. This file stays on the branch only. Before the
merge, move its lasting content into `README.md` and `TESTS.md`, and delete it.

## Why

The block order and the gradient areas of a spin echo are design decisions.
One example is the readout prephaser: before the 180° with the sign of the
readout, or after it with the opposite sign. Both put the echo (k = 0) on
sample N/2. They differ in the unwanted pathways at the echo:

| Pathway at sample N/2 (5mm_bw260) | Prephaser before the 180° (now) | Prephaser after the 180°, inverted |
|---|---|---|
| echo | x 0 Δk, y 0 cycles/W | x 0 Δk, y 0 cycles/W |
| not refocused | x 548 Δk, y 12.1 cycles/W | x 0 Δk, y 12.1 cycles/W |
| FID of the 180° | x 274 Δk, y 6.05 cycles/W | x 0 Δk, y 6.05 cycles/W |

(From `moments.adc_moments`, with `_tr_blocks` patched in memory.) The report
does not show these values now. A test should not choose between the designs.
The report should show the pathways, so that a user can compare the reports of
two designs and decide what is important to them.

`vb_pulseq.moments.adc_moments` already calculates the moment of each pathway
at each ADC sample. The card presents it. It adds no new physics.

## Card

Title "Coherence pathways", `id="pathways"`, after the column cross-section
card and before the definitions.

### Data (`src/vb_pulseq/report/pathways_card.py`, `pathway_data(seq)`)

- **Which ADC.** The first ADC that has pathways. The data also gives the
  number of ADCs, and the number whose moments differ from the first by more
  than 1e-6 of Δk or of cycles/W. The card shows that number when it is not 0.
- **Echo sample.** The fractional sample where the x moment of the echo pathway
  is zero (`moments.zero_crossing`). When it has no zero, the card uses the
  center sample and says so.
- **Units.**
  - Readout axis (the axis where the echo moment changes most over the ADC):
    Δk, the echo moment step between two samples at the echo sample. That is
    the number of samples from k = 0.
  - The other axes: cycles across W, from the `SliceThickness` definition
    (`seq_utils.slice_thickness`). Without that definition: 1/m, with a note.
- **For each pathway** (echo, not refocused, refocusing FID j):
  - the RF block that starts it, and the refocusing blocks that invert it;
  - the moment on each axis at the echo sample;
  - for each axis, the smallest |moment| during the ADC and the sample where it
    occurs. The FID of the 180° is an example: 274 Δk at N/2, but 18 Δk at
    sample 0 (3.5 Δk for bw100).
- **Chart data.** For each pathway, one lane: the readout-axis moment (Δk)
  against ADC sample, with the `Lane` dataclass from `markup.py`.

### HTML

- One table, one row for each pathway, with the values above.
- One chart of the lanes, drawn by the lane chart that the pulse profile cards
  use in `report.js` (x label "ADC sample"), with a band at 0.
- A note: what each pathway is, and that the moments do not give the signal
  level. The signal also depends on the excited volume, T2* and B0 (review
  2026-09-15, item 1.2, which is not on this branch). The note also gives the assumptions of
  `moments.py`: RF acts at its center, and stimulated echoes are not included.
- A sequence with no ADC, or no excitation before the ADC: one muted line, as
  the other cards do.

### Wiring

- `report/__init__.py`: `data["pathways"] = pathway_data(seq)` and a
  `__PATHWAYS__` placeholder.
- `assets/template.html`: the new section.
- `assets/report.js`: draw the chart when `DATA.pathways` has lanes.

## Tests (`tests/tools/test_report.py`)

These tests check the card, not the design. They use small sequences that the
test builds, so a change to `spin_echo.py` does not break them.
`tests/tools/test_moments.py` already has `_spin_echo`, `_readout` and
`_block_pulse`. Move them to a shared test module (or `conftest.py`) and add a
parameter for the position of the prephaser. Do not copy them.

1. `test_pathway_data_follows_the_prephaser_position`: two synthetic spin
   echoes, with the prephaser before the 180° and after it (inverted). Both:
   echo x moment 0 on the echo sample. Before: FID of the 180° at the prephaser
   area in Δk. After: at 0 Δk. The test gives the expected values from the
   prephaser area, not from numbers copied from a report.
2. `test_pathway_data_without_refocusing`: a gradient echo has only the echo
   pathway.
3. `test_pathway_data_without_slice_thickness_definition`: moments in 1/m,
   with the note.
4. `test_report_has_pathways_card`: the table, the chart elements, the JSON
   data, and the card between the column cross-section and the definitions.
5. `test_report_without_adc_has_no_pathways_chart`.

Update `TESTS.md` 3.10: the list of cards in order, and one entry for each new
test.

## Documentation

`README.md`, "Review report": one paragraph on the card, and add the card to
the list of cards in the first paragraph.

## Verification

1. `nix develop --command scripts/check` passes.
2. `seq-report vb-spin-echo-5mm-bw260` and `vb-spin-echo-3mm-bw100`. Look at the
   card in the Browser pane (`browser-check-localhost` skill): light and dark
   themes, narrow width, hover values.
3. Make one report with the prephaser after the 180°, from a scratch script
   that patches `_tr_blocks`. Compare its card with the current design, and put
   both screenshots in the PR description. Do not commit the script.

## Decisions

- **Chart:** included. The minimum |k| during the ADC is easier to read on a
  plot.
- **Signal estimate:** not on this branch. The card shows moments only.

## Out of scope

- The estimated signal of each pathway relative to the echo (review item 1.2, a
  spatial Bloch simulation). It needs an object model and a threshold, so it
  gets its own branch.
- A page that compares two reports side by side.
- Removing `test_readout_prephaser_is_before_the_refocusing_pulse`: branch
  `fix/prephaser-order-test`.
