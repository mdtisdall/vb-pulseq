# Plan: remove the prephaser order test

Branch: `fix/prephaser-order-test`. This file stays on the branch only. Before
the merge, delete it.

## Problem

`test_readout_prephaser_is_before_the_refocusing_pulse`
([test_spin_echo.py:166](../../tests/physics/test_spin_echo.py#L166)) does not
check what its name says, and nothing it could check is worth keeping in a test:

1. **The name.** The test never compares the position of the prephaser with
   the refocusing pulse. `TESTS.md` says so under Assumptions.
2. **The block order.** The position of the prephaser (before the 180° with the
   sign of the readout, or after it with the opposite sign) is a design
   decision, not a requirement. Both put k = 0 on sample N/2. They differ in
   how the unwanted pathways are dephased along x at the echo:

   | Pathway at sample N/2 (5mm_bw260) | Prephaser before the 180° (now) | Prephaser after the 180°, inverted |
   |---|---|---|
   | echo | 0 Δk | 0 Δk |
   | not refocused | 548 Δk | 0 Δk |
   | FID of the 180° | 274 Δk | 0 Δk |

   A test that pins the order would make that decision for the reader.
   The report should show these pathways, so that the reports of two designs
   can be compared. That is a separate branch, `feature/pathway-card`.
3. **The area.** The area assertion repeats the formula in
   `_readout_prephaser`, so it checks that the code agrees with itself. The
   physics (k = 0 on sample N/2) is already checked by two methods:
   `test_readout_encodes_fov_at_resolution_with_oversampling`
   (`calculate_kspace`) and `test_readout_zero_is_on_the_header_centre_column`
   (`moments.adc_moments`).

### Evidence

`_tr_blocks` was patched in memory (no tracked file changed), and
`tests/physics/test_spin_echo.py` was run for `5mm_bw260`:

| Change to one TR | This test | The two k = 0 tests |
|---|---|---|
| The rephaser and prephaser block moved to after the 180° | passes | fail |
| Prephaser sign inverted, same position | fails | fail |
| Prephaser alone, after the 180°, same sign | fails (`StopIteration`) | fail |
| Prephaser alone, after the 180°, inverted (k = 0 still on N/2) | fails (`StopIteration`) | pass |

Every error in the physics is caught by the two k = 0 tests. The only change
that this test alone catches is the valid alternative design in the last row,
and it catches that one only because its block search finds nothing.

## Change

1. **Test.** Delete `test_readout_prephaser_is_before_the_refocusing_pulse`
   from `tests/physics/test_spin_echo.py`. `seq_utils` and `_readout_block` stay
   in use by other tests. Check for unused imports with the lint step.
2. **`TESTS.md`.** Delete the entry for the test (about line 336). In the
   entries for the two k = 0 tests, nothing refers to it. Check with
   `grep -n prephaser TESTS.md`.
3. **Other text.** The `spin_echo.py` docstring and
   `docs/scanner-test-plan.md` ("Readout prephaser (before the 180°)") describe
   the design. They stay.

## Verification

1. `nix develop --command scripts/check` passes.
2. `grep -rn prephaser_is_before .` finds nothing outside `.worktrees/`.

## Out of scope

- The pathway card in the report: `feature/pathway-card`, with its own plan.
- Other tests that could also pin design decisions, for example the crusher
  area in `test_crushers_are_on_the_refocusing_axis`. Review them on a separate
  branch if needed.
