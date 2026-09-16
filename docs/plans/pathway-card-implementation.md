# Implementation plan: the coherence pathways card

Source: [pathway-card.md](pathway-card.md), the high-level plan on
`feature/pathway-card`. This file tells how to do that plan. It does not change
what the card shows. When the two files do not agree, this file has the
decision that was made later (see [Decisions](#decisions)).

This file stays on `feature/pathway-card`. PR 3 deletes it together with
`pathway-card.md`, in Task 3.6.

## Terms

- **Main agent:** the Claude session that owns a phase. It starts the task,
  syncs the dependencies, starts the sub-agents, reviews each diff, runs the
  checks, and ships the PR.
- **Sub-agent:** an `Agent` call that the main agent starts. It follows the
  `parallel-agents` skill: it changes only the files that it owns, and it does
  not run git commands that write.
- **Tier:** the model for a sub-agent, from the `parallel-agents` skill.

  | Tier | Model | Work |
  |---|---|---|
  | T1 | `haiku` | Mechanical work: code moves, renames, doc edits with the exact text given |
  | T2 | `sonnet` | Feature work with a clear specification and tests |
  | T3 | `opus` | Design decisions, subtle correctness |
  | Main | the session model | Git, dependency sync, review, checks, ship. Never a sub-agent. |

- **Δk:** the change of the echo moment on the readout axis between two
  samples, at the echo sample. A moment in Δk is a distance from k = 0 in
  samples.
- **cycles/W:** a moment (1/m) multiplied by W, the `SliceThickness`
  definition.
- **Echo sample:** the fractional sample where the echo moment on the readout
  axis is 0.

## Decisions

The user made these decisions on 2026-09-16.

1. **Three PRs.** PR 1 moves the test sequences into a shared module. PR 2 adds
   the card data. PR 3 adds the HTML, the chart, and the documentation.
2. **No band on the chart.** Each lane has 0 as a tick, so `laneChart` draws
   its base line at 0. `laneChart` does not change. The table gives the
   smallest |moment| and its sample. This replaces "with a band at 0" in the
   high-level plan.
3. **Shared test sequences** go in `tests/tools/synthetic.py`, a plain module.
   It is not `conftest.py`.
4. **This plan** is on `feature/pathway-card`, in `.worktrees/pathway-card`.
5. PR 1 adds the prephaser position parameter and one test for it in
   `test_moments.py`. Thus PR 1 has a test for the parameter, and PR 2 does not
   change `synthetic.py`.
6. PR 2 adds two tests that the high-level plan does not list:
   `test_pathway_data_reasons` and `test_pathway_data_counts_adcs_that_differ`.
   Without them, those code paths have no test until PR 3.
7. When the echo moment does not change on any axis during the ADC, the card
   shows a reason and no table. A readout axis is necessary for Δk.
8. Lane colors use CSS variables that exist now: `rf`, `adc`, `gz`, `gy` and
   `gx`. `report.css` does not change.
9. `gh` cannot attach images. The user adds the two screenshots of Task 3.7 to
   the PR 3 description by hand.

## Phases

| Phase | PR | Branch | Worktree | Depends on | Sub-agent tiers |
|---|---|---|---|---|---|
| 0 | none | `feature/pathway-card` | `.worktrees/pathway-card` | nothing | Main only |
| 1 | PR 1 | `test/synthetic-sequences` | `.worktrees/synthetic-sequences` | Phase 0 | T1, T2 |
| 2 | PR 2 | `feature/pathway-data` | `.worktrees/pathway-data` | PR 1 merged (Task 2.3 only) | T2, T2 |
| 3 | PR 3 | `feature/pathway-card` | `.worktrees/pathway-card` | PR 2 merged | T2, T2, T1, T1 |

### Parallel schedule

```
Phase 0  ██
Phase 1     ████████ review ── merge
Phase 2     ████ (Task 2.2) ···· wait for PR 1 merge ···· rebase ─ ████ (2.3, 2.4) ── review ── merge
Phase 3                                                                                          ████████ ── review ── merge
```

1. Do Phase 0 first.
2. Start Phase 1 and Phase 2 at the same time, in two sessions.
3. In Phase 2, do Task 2.2 while PR 1 is open. Do not start Task 2.3 until
   PR 1 merges. Task 2.3 imports `tests/tools/synthetic.py`.
4. Merge PR 1 before PR 2.
5. Start Phase 3 after PR 2 merges. Phase 3 changes `pathways_card.py` and
   `test_report.py`, which PR 2 creates and changes.

### File ownership across phases

Two phases that are open at the same time must not change the same lines.

| File | Phase 1 | Phase 2 | Phase 3 |
|---|---|---|---|
| `tests/tools/synthetic.py` | create | read | read |
| `tests/tools/test_moments.py` | change | none | none |
| `TESTS.md` | section 3.4 only | section 3.10 only | section 3.10 only |
| `src/vb_pulseq/report/pathways_card.py` | none | create | change |
| `tests/tools/test_report.py` | none | change | change |
| `src/vb_pulseq/report/__init__.py` | none | none | change |
| `src/vb_pulseq/report/assets/template.html` | none | none | change |
| `src/vb_pulseq/report/assets/report.js` | none | none | change |
| `README.md` | none | none | change |
| `docs/plans/pathway-card.md`, this file | read | read | delete |

Phase 1 and Phase 2 both change `TESTS.md`, but in different sections. Git
merges the two changes without a conflict. If a conflict occurs, the main agent
of Phase 2 resolves it during the rebase in Task 2.3.1.

---

## Phase 0: approve and commit this plan (done)

No PR. The commit goes into PR 3. All tasks: Main.

### Task 0.1: review (done)

The user confirmed decisions 1 to 9 on 2026-09-16.

### Task 0.2: commit (done)

This file is committed on `feature/pathway-card`. It is not pushed.

The Phase 1 and Phase 2 sessions read this file from
`/Users/dylan/dev/vb_pulseq/.worktrees/pathway-card/docs/plans/`.

---

## Phase 1 (PR 1): shared synthetic test sequences

**Goal:** move the synthetic sequences from `test_moments.py` into
`tests/tools/synthetic.py`, and add a parameter for the prephaser position.

**Parallel work in this phase:** none. Tasks 1.2 and 1.3 change the same two
files. Do them one after the other.

### Task 1.1: start (Main)

1. Use the `start-task` skill. Branch: `test/synthetic-sequences`. Worktree:
   `.worktrees/synthetic-sequences`.
2. Run `nix develop --command uv sync --frozen` in the worktree.
3. Run `nix develop --command uv run pytest tests/tools/test_moments.py -q`.
   Record the number of tests that pass.

### Task 1.2: move the helpers (T1, one sub-agent)

Owned files: `tests/tools/synthetic.py` (create), `tests/tools/test_moments.py`.

1.2.1. Create `tests/tools/synthetic.py`. Give it a module docstring:
"Small synthetic sequences for the moment and report tests."

1.2.2. Move these names from `test_moments.py` into `synthetic.py`. In their
bodies, change only the names of the moved functions that they call. Move the
imports that they need (`math`, `pypulseq as pp`, `spin_echo`):

| In `test_moments.py` | In `synthetic.py` |
|---|---|
| `SYSTEM` | `SYSTEM` |
| `NUM_SAMPLES` | `NUM_SAMPLES` |
| `CENTER` | `CENTER` |
| `DWELL` | `DWELL` |
| `WIDTH` | `WIDTH` |
| `_block_pulse` | `block_pulse` |
| `_readout` | `readout` |
| `_spin_echo` | `spin_echo_sequence` |

The new name `spin_echo_sequence` prevents a clash with
`from vb_pulseq import spin_echo`.

1.2.3. In `test_moments.py`, delete the moved definitions. Add this import:

```python
from synthetic import (
    CENTER,
    DWELL,
    NUM_SAMPLES,
    SYSTEM,
    WIDTH,
    block_pulse,
    readout,
    spin_echo_sequence,
)
```

pytest puts `tests/tools` on `sys.path` in its default import mode, so this
import works without `__init__.py`.

1.2.4. Change each call to use the new names. Do not change any other line of
a test.

1.2.5. Run `nix develop --command uv run pytest tests/tools/test_moments.py -q`.
The number of tests that pass must be equal to the number from Task 1.1.

### Task 1.3: add the prephaser position (T2, one sub-agent, after Task 1.2)

Owned files: `tests/tools/synthetic.py`, `tests/tools/test_moments.py`.

1.3.1. Write the test first. Add this test to `test_moments.py`, after
`test_short_prephaser_moves_the_echo_earlier`:

- Name: `test_prephaser_position_sets_the_readout_moment_of_each_pathway`.
- Parametrize on `position` in `("before", "after")`.
- Build `spin_echo_sequence(prephaser_position=position)`. Get
  `gx, _, balance = readout()`.
- At sample `CENTER`, the x moment of each pathway must be (abs 1e-6 1/m):

  | Pathway | `"before"` | `"after"` |
  |---|---|---|
  | echo | 0 | 0 |
  | not refocused | 2 × `balance` | 0 |
  | refocusing FID 1 | `balance` | 0 |

- For both positions, the zero crossing of the echo x moment must be at
  `CENTER` (abs 1e-6).

1.3.2. Run the test. It must fail, because the parameter does not exist.

1.3.3. Add `prephaser_position: str = "before"` to `spin_echo_sequence`.

- `"before"`: the block order does not change.
- `"after"`: the block order is excitation, first crusher, refocusing pulse,
  second crusher, prephaser, readout. The prephaser area is
  `-prephaser_fraction * balance`.
- Any other value: raise `ValueError`.
- Add one line to the docstring for the parameter.

1.3.4. Run `nix develop --command uv run pytest tests/tools/test_moments.py -q`.
All tests must pass.

### Task 1.4: update TESTS.md (T1, one sub-agent, after Task 1.3)

Owned file: `TESTS.md`. Change section 3.4 only.

1.4.1. In the introduction to section 3.4, after the sentence that starts
"Most tests use a readout with 64 samples", add:
"The synthetic sequences are in `tests/tools/synthetic.py`, which the report
tests also use."

1.4.2. After the entry for `test_short_prephaser_moves_the_echo_earlier`, add
this entry. Change the numbers only if the test from Task 1.3 is different.

```markdown
#### `test_prephaser_position_sets_the_readout_moment_of_each_pathway`

**Checks:** The readout prephaser before the refocusing pulse, or after it with
the opposite sign, puts the echo on sample 32. Only the prephaser after the
refocusing pulse also puts the other two pathways at 0 on x at sample 32.

**How:** The test makes the spin echo of `test_balanced_spin_echo` two times:
with the prephaser before the refocusing pulse, and with the prephaser after
the second crusher, with the opposite sign. B is the readout area from the
readout start to sample 32. For each sequence, the echo x moment must cross
zero at sample 32. At sample 32, the x moments must be:

- Prephaser before: echo 0, "not refocused" 2B, "refocusing FID 1" B.
- Prephaser after: 0 for all three pathways.

**Assumptions:**

- The refocusing pulse inverts the prephaser moment only when the prephaser is
  before it.
```

### Task 1.5: review and ship (Main)

1. Read the diff: `git -C <worktree> diff`. Check that Task 1.2 changed no test
   body except the names.
2. Run `nix develop --command scripts/check` in the worktree.
3. Use the `ship` skill. Commit message subject:
   `test: move the synthetic sequences into a shared module`.
4. Merge only when the user tells you to (`finish-task` skill).

---

## Phase 2 (PR 2): the pathway data

**Goal:** add `pathway_data(seq)` in `src/vb_pulseq/report/pathways_card.py`,
and its tests. PR 2 does not change `report/__init__.py`, the template, or
`report.js`. The report does not show the card until PR 3.

**Parallel work in this phase:** Task 2.2 and Task 2.3 own different files.
They can run at the same time after PR 1 merges. Task 2.2 can also start
before PR 1 merges.

### Task 2.1: start (Main)

1. Use the `start-task` skill. Branch: `feature/pathway-data`. Worktree:
   `.worktrees/pathway-data`.
2. Run `nix develop --command uv sync --frozen` in the worktree.

### Specification of `pathway_data(seq) -> dict`

Give this whole section to the sub-agents of Task 2.2 and Task 2.3.

The function uses `moments.adc_moments(seq)`. It adds no physics. The result
is JSON-ready. It has these keys, in this order:

| Key | Type | Value |
|---|---|---|
| `reason` | `str` or `None` | Why the card has no table. `None` when the card has a table. |
| `num_adcs` | `int` | The number of ADCs in the sequence. |
| `adc_block` | `int` or `None` | The block of the first ADC that has pathways. |
| `num_samples` | `int` or `None` | The number of samples of that ADC. |
| `num_differ` | `int` | The number of other ADCs that differ from that ADC (see 2.2.3). |
| `readout_axis` | `"x"`, `"y"`, `"z"` or `None` | See 2.2.4. |
| `delta_k_per_m` | `float` or `None` | Δk in 1/m, 4 significant digits. |
| `echo_sample` | `float` or `None` | Rounded to 3 decimals. |
| `echo_zero_found` | `bool` | `False` when the card uses the center sample. |
| `width_mm` | `float` or `None` | W in mm. `None` without a `SliceThickness` definition. |
| `units` | `dict` or `None` | For each axis: `"Δk"`, `"cycles/W"` or `"1/m"`. |
| `pathways` | `list[dict]` | One item for each pathway, in the order of `AdcMoments.pathways`. |
| `lanes` | `list[dict]` | One lane for each pathway, in the same order. |

The `reason` values, checked in this order:

1. `"no ADC"`: `adc_moments` returns an empty list.
2. `"no excitation pulse before an ADC"`: no ADC has pathways.
3. `"no readout gradient during the ADC"`: the echo moment changes by 1e-9 1/m
   or less on each axis during the ADC.

When `reason` is not `None`, `num_adcs` and `num_differ` are integers,
`echo_zero_found` is `False`, `pathways` and `lanes` are `[]`, and the other
keys are `None`.

Each item of `pathways`:

| Key | Type | Value |
|---|---|---|
| `name` | `str` | `Pathway.name` |
| `start_block` | `int` | The block that contains `Pathway.start_s` |
| `inversion_blocks` | `list[int]` | The block that contains each of `Pathway.inversions_s` |
| `at_echo` | `dict` | For `"x"`, `"y"`, `"z"`: the moment at the echo sample, in the unit of that axis, 4 significant digits |
| `min_abs` | `dict` | For `"x"`, `"y"`, `"z"`: `{"value": float, "sample": int}`, the smallest \|moment\| over the samples, in the unit of that axis, and its sample |

### Task 2.2: the data module (T2, one sub-agent)

Owned file: `src/vb_pulseq/report/pathways_card.py` (create).

Read-only context: `src/vb_pulseq/moments.py`, `src/vb_pulseq/seq_utils.py`,
`src/vb_pulseq/report/markup.py`, `src/vb_pulseq/report/column_card.py` (as an
example of a card module), the specification above.

2.2.1. Module docstring: `"""Coherence pathways card: the moment of each
pathway at the first ADC that has pathways."""`

2.2.2. Write `_block_at(seq, t) -> int`. It returns the block ID whose
`[start_s, start_s + duration_s)` contains `t`. Use `seq_utils.iter_blocks`.

2.2.3. Select the ADC and count the ADCs that differ.

- Select the first `AdcMoments` that has pathways.
- Another ADC differs when one of these is true:
  - Its pathway names are not the same, in the same order.
  - Its number of samples is not the same.
  - A moment at a sample differs by more than 1e-6 in the unit of its axis.
    Convert both moments to the units of the selected ADC before you compare.
- An ADC without pathways differs.

2.2.4. Find the readout axis. For each axis, calculate the range
(maximum − minimum) of the echo moment over the samples. The readout axis has
the largest range. If the largest range is 1e-9 1/m or less, set `reason` to
`"no readout gradient during the ADC"`.

2.2.5. Find the echo sample.

- `s = moments.zero_crossing(echo.at_samples[r])`, where `r` is the readout
  axis.
- If `s` is `None`, use `s = num_samples // 2`, and set `echo_zero_found` to
  `False`.

2.2.6. Calculate Δk. Let `i = min(floor(s), num_samples - 2)`. Δk is
`abs(m[i + 1] - m[i])`, where `m` is the echo moment on the readout axis.

2.2.7. Convert the moments to the units.

- Readout axis: moment ÷ Δk. Unit: `"Δk"`.
- Other axes, with W: moment × W. Unit: `"cycles/W"`. Get W with
  `seq_utils.slice_thickness`.
- Other axes, without W: moment. Unit: `"1/m"`.

2.2.8. For each pathway, calculate `at_echo` with `np.interp(s, samples,
values)`. Calculate `min_abs` with `np.argmin(np.abs(values))`.

2.2.9. Make one `markup.Lane` for each pathway. Use `markup._lanes_json` for
the JSON.

| Field | Value |
|---|---|
| `id` | `f"pathway-{index}"` |
| `title` | the pathway name |
| `unit` | `"Δk"` |
| `color` | `"rf"` for echo, `"adc"` for not refocused, `"gz"`, `"gy"`, `"gx"` for refocusing FID 1, 2, 3, then repeat |
| `segments` | `[[[n, v] for each sample]]`, with `n` the sample index and `v` the readout moment in Δk, rounded to 4 significant digits (`markup._sig`). Do not use `markup._points`, which converts s to ms. |
| `domain` | `[lo − 0.1 × span, hi + 0.1 × span]`, with `lo = min(values, 0)`, `hi = max(values, 0)`, `span = hi − lo`. When `span` is 0: `[-1, 1]`. |
| `ticks` | `lo`, `0` and `hi`, rounded with `_sig`. Remove duplicates. 0 is always a tick. |
| `tick_labels` | `markup._fmt` of each tick |

2.2.10. Run `nix develop --command uv run ruff check src/vb_pulseq/report/pathways_card.py`.
When Task 2.3 is done, run
`nix develop --command uv run pytest tests/tools/test_report.py -q -k pathway_data`.

### Task 2.3: the data tests (T2, one sub-agent)

Owned files: `tests/tools/test_report.py`, `TESTS.md` (section 3.10 only).

Start condition: PR 1 is merged. Before the sub-agent starts, the main agent
does 2.3.1.

2.3.1. (Main) Rebase `feature/pathway-data` onto `origin/main`. The file from
Task 2.2 is new and not tracked, so the rebase does not change it. Do not use
`git stash`. Then run `nix develop --command uv sync --frozen`.

2.3.2. Write the tests first. Put them after the column cross-section tests.
Import `pathway_data` from `vb_pulseq.report.pathways_card`. Import the
sequences from `synthetic`. The synthetic sequences have no definitions. A
test that needs cycles/W must call `seq.set_definition("SliceThickness",
WIDTH)`.

1. `test_pathway_data_follows_the_prephaser_position`: parametrize on
   `position` in `("before", "after")`. With W set:
   - `reason` is `None`, `readout_axis` is `"x"`, `echo_zero_found` is `True`.
   - `echo_sample` is `CENTER` (abs 1e-3).
   - `delta_k_per_m` is `gx.amplitude * DWELL` (rel 1e-3).
   - The echo `at_echo["x"]` is 0 (abs 1e-3).
   - "refocusing FID 1" `at_echo["x"]`: `balance / (gx.amplitude * DWELL)` for
     `"before"`, 0 for `"after"` (abs 1e-2). Calculate the expected value from
     `readout()`. Do not copy numbers from a report.
   - "not refocused" `at_echo["y"]` is 6 cycles/W (abs 1e-3).
2. `test_pathway_data_without_refocusing`: build the gradient echo of
   `test_gradient_echo` in `test_moments.py` with `block_pulse` and `readout`.
   The pathway names are `["echo"]`, and `lanes` has one lane.
3. `test_pathway_data_without_slice_thickness_definition`:
   `spin_echo_sequence()` with no definitions. `width_mm` is `None`. The units
   are `"Δk"` on x and `"1/m"` on y and z. "not refocused" `at_echo["y"]` is
   `6 / WIDTH` 1/m (rel 1e-3).
4. `test_pathway_data_reasons`: parametrize on three sequences:
   - An empty `pp.Sequence(SYSTEM)`: `"no ADC"`.
   - An ADC and then an excitation, as in `test_adc_before_any_excitation`:
     `"no excitation pulse before an ADC"`.
   - An excitation and then an ADC with no gradient:
     `"no readout gradient during the ADC"`.

   For each: `pathways == []` and `lanes == []`.
5. `test_pathway_data_counts_adcs_that_differ`: one sequence with two spin
   echoes, the first with `prephaser_fraction=1.0` and the second with `0.9`.
   Make it from the blocks of two `spin_echo_sequence` calls. `num_adcs` is 2,
   `num_differ` is 1. A sequence with the same spin echo two times has
   `num_differ` 0.

2.3.3. Run `nix develop --command uv run pytest tests/tools/test_report.py -q -k pathway_data`.
Report which tests fail. They fail until Task 2.2 is done.

2.3.4. Update `TESTS.md` section 3.10.

- Add one entry for each test from 2.3.2, in the same order as in the file.
  Use the format of the other entries: **Checks**, **How**, **Assumptions**.
- In the introduction, after "Most tests use the default vb-spin-echo", add:
  "The pathway data tests use the synthetic sequences from
  `tests/tools/synthetic.py`, so a change to `spin_echo.py` does not change
  them."
- Do not change the list of cards. PR 3 changes it.

### Task 2.4: review and ship (Main)

1. Read both diffs. Check these items by hand:
   - Δk and the echo sample for the `"before"` case. Calculate them from
     `readout()` and compare.
   - The comparison in 2.2.3 converts both moments to the same units.
   - The tests calculate expected values from the sequence, not from copied
     numbers.
2. Run `nix develop --command scripts/check`.
3. Use the `ship` skill. Commit message subject:
   `feat: add the coherence pathway data for seq-report`.

---

## Phase 3 (PR 3): the card in the report

**Goal:** show the card in the report. Add the chart, the tests of the HTML,
and the documentation. Delete the plan files.

**Parallel work in this phase:** Tasks 3.2, 3.3, 3.4 and 3.5 own different
files. Start them in one message. Task 3.3 writes the tests that Task 3.2 runs,
so Task 3.2 runs the tests only after Task 3.3 reports.

### Task 3.1: start (Main)

1. In `.worktrees/pathway-card`, rebase `feature/pathway-card` onto
   `origin/main`. The branch has only the plan commits, so no conflict is
   expected.
2. Run `nix develop --command uv sync --frozen`.

### Task 3.2: the HTML and the wiring (T2, one sub-agent)

Owned files: `src/vb_pulseq/report/pathways_card.py`,
`src/vb_pulseq/report/__init__.py`, `src/vb_pulseq/report/assets/template.html`.

Read-only context: `column_card.py` and `_column_html` (the pattern to follow),
`tests/tools/test_report.py` after Task 3.3.

3.2.1. Add `_pathways_html(data: dict) -> str` to `pathways_card.py`.

- When `reason` is not `None`, return
  `<p class="muted">No coherence pathways: {reason}.</p>`, with the reason
  escaped.
- Otherwise, return these parts in this order:
  1. A summary paragraph: "ADC in block {adc_block}, {num_samples} samples.
     The echo is at sample {echo_sample}." When `echo_zero_found` is `False`:
     "The echo moment on G{axis} does not cross zero during the ADC. The
     values are at sample {echo_sample}." When `num_differ` is more than 0:
     "{num_differ} of the other {num_adcs − 1} ADCs have different moments."
  2. A table made with `markup._table`. One row for each pathway. Headers:
     "Pathway", "Start block", "Inversion blocks", then "G{a} at echo
     ({unit})" for x, y, z, then "Smallest |G{a} moment| ({unit})" for x, y,
     z. The value of a "Smallest" cell is "{value} at sample {sample}". Use
     `markup._fmt` for numbers and `markup._blocks_cell` for the inversion
     blocks. An empty list shows "none".
  3. The chart:
     ```html
     <div class="chart" id="pathways-chart">
     <svg id="pathways-diagram" tabindex="0" role="img" aria-label="..."></svg>
     <div class="tip" id="pathways-tip" hidden></div>
     </div>
     ```
     The aria label: "Coherence pathways: the G{axis} moment of each pathway
     in Δk against ADC sample."
  4. The note, as `<p class="muted">`, with this text:

     > Each row is one coherence pathway at the ADC above. "echo" is the
     > excitation magnetization, inverted at each refocusing pulse. "not
     > refocused" is excitation magnetization that no refocusing pulse
     > inverts. "refocusing FID j" is magnetization that refocusing pulse j
     > tips into the transverse plane. A pathway makes an echo at the sample
     > where its moment is 0 on every axis. G{axis} is the readout axis, in
     > Δk: the change of the echo moment between two samples at the echo. A
     > value in Δk is a distance from k = 0 in samples. {OTHER_AXES} The
     > moments do not give the signal of a pathway. The signal also depends
     > on the excited volume, T2* and B0. The calculation assumes that each
     > RF pulse acts at its center. It does not include stimulated echoes or
     > other pathways of more than one refocusing pulse.

     `{OTHER_AXES}` with W: "The other axes are in cycles across W, the
     SliceThickness definition." Without W: "The other axes are in 1/m,
     because the sequence has no SliceThickness definition."

3.2.2. In `report/__init__.py`:

- Import `_pathways_html` and `pathway_data` from `.pathways_card`.
- After `data["column"] = column_data(seq)`, add
  `data["pathways"] = pathway_data(seq)`.
- Add `"__PATHWAYS__": _pathways_html(data["pathways"])` to the replacements.
- Add "coherence pathways" to the list of cards in the module docstring.

3.2.3. In `template.html`, after the column cross-section section and before
the definitions section, add:

```html
<section class="card" id="pathways">
<h2>Coherence pathways</h2>
__PATHWAYS__
</section>
```

3.2.4. When Task 3.3 is done, run
`nix develop --command uv run pytest tests/tools/test_report.py -q`.

### Task 3.3: the report tests (T2, one sub-agent)

Owned files: `tests/tools/test_report.py`, `TESTS.md` (section 3.10 only).

3.3.1. Add `test_report_has_pathways_card(default_seq, tmp_path)`:

- Cut the card from `id="pathways"` to `<h2>Definitions</h2>`.
- The card has `<h2>Coherence pathways</h2>`, the headers "Pathway", "Start
  block" and "Inversion blocks", one row for each of "echo", "not refocused"
  and "refocusing FID 1", and the elements `pathways-chart`,
  `pathways-diagram` and `pathways-tip`.
- The JSON data has `pathways` with `reason` `None` and three lanes.
- The order on the page: `id="column-cross-section"` before `id="pathways"`,
  and `id="pathways"` before `<h2>Definitions</h2>`.

3.3.2. Add `test_report_without_adc_has_no_pathways_chart(tmp_path)`: a
sequence with one block pulse and no ADC. The page has
`<p class="muted">No coherence pathways: no ADC.</p>`, and it does not have
`id="pathways-diagram"`.

3.3.3. Extend `test_pathway_data_without_slice_thickness_definition`: pass the
data to `_pathways_html`, and check that the result has "The other axes are in
1/m".

3.3.4. Change `test_report_has_column_cross_section_card`. The card cut now
ends at `id="pathways"`, not at `<h2>Definitions</h2>`. The order check ends at
`id="pathways"`.

3.3.5. Update `TESTS.md` section 3.10.

- In the introduction, add "coherence pathways" to the list of cards, after
  "column cross-section".
- Add entries for the tests from 3.3.1 and 3.3.2.
- Change the entries for the tests from 3.3.3 and 3.3.4.

### Task 3.4: the chart (T1, one sub-agent)

Owned file: `src/vb_pulseq/report/assets/report.js`.

3.4.1. Before the line `columnChart();`, add this code, with no other change:

```js
  if (DATA.pathways.lanes.length) {
    laneChart({
      svg: document.getElementById("pathways-diagram"),
      chart: document.getElementById("pathways-chart"),
      tip: document.getElementById("pathways-tip"),
      lanes: DATA.pathways.lanes,
      xDomain: [0, DATA.pathways.num_samples - 1],
      xLabel: "ADC sample",
      cursorText: v => `sample ${v.toFixed(1)}`,
    });
  }
```

3.4.2. Do not change `laneChart`. No test runs `report.js`. Task 3.7 checks it
in the Browser pane.

### Task 3.5: the README (T1, one sub-agent)

Owned file: `README.md`.

3.5.1. In the first paragraph of "Review report", change "the column
cross-section, the definitions" to "the column cross-section, the coherence
pathways, the definitions".

3.5.2. After the paragraph about the column cross-section card, add this
paragraph:

> The coherence pathways card shows the gradient moment of each coherence
> pathway at the first ADC: the echo, the magnetization that no refocusing
> pulse inverts, and the FID of each refocusing pulse. A table gives, for each
> pathway and each axis, the moment at the echo sample and the smallest
> |moment| during the ADC, with its sample. The readout axis is in Δk, which
> is a distance from k = 0 in samples. The other axes are in cycles across W.
> A chart plots the readout moment of each pathway against the ADC sample.
> Compare the cards of two designs to see which unwanted pathways come near
> k = 0. The moments do not give the signal level.

### Task 3.6: review and checks (Main)

1. Read the four diffs.
2. Check that the IDs in `_pathways_html`, `report.js` and the tests are the
   same: `pathways`, `pathways-chart`, `pathways-diagram`, `pathways-tip`.
3. Delete `docs/plans/pathway-card.md` and this file. Before you delete them,
   check that `README.md` and `TESTS.md` have their lasting content.
4. Run `nix develop --command scripts/check`.

### Task 3.7: check in the browser (Main)

This task needs the Browser pane. Do not give it to a sub-agent.

1. Run `seq-report vb-spin-echo-5mm-bw260` and `seq-report vb-spin-echo-3mm-bw100`
   into the scratchpad.
2. Use the `browser-check-localhost` skill. For each report, check:
   - The light theme and the dark theme.
   - A narrow width (375 px). The table scrolls in its own container.
   - The hover values on the chart.
   - The values in the table agree with the high-level plan table (5 mm, bw260:
     FID of the 180° at 274 Δk at the echo, 18 Δk at sample 0).
3. In the scratchpad, write a script that patches `spin_echo._tr_blocks` so
   that the prephaser is after the refocusing pulse, with the opposite sign.
   Make a report with it. Do not commit the script.
4. Take a screenshot of the card for the current design and for the patched
   design.

### Task 3.8: ship (Main)

1. Use the `ship` skill. Commit message subject:
   `feat: add a coherence pathways card to seq-report`.
2. `gh` cannot attach images. Give the two screenshots to the user. The user
   adds them to the PR description.

---

## Notes

- The high-level plan lists "Removing
  `test_readout_prephaser_is_before_the_refocusing_pulse`" as out of scope, on
  branch `fix/prephaser-order-test`. That work merged as #41. No task in this
  plan depends on it.
- `feature/pathway-card` is behind `main` by #40 and #41. Task 3.1 rebases it.
  #40 added `scripts/check_tests_md.py`, which fails when a test has no entry
  in `TESTS.md`. Each phase adds its `TESTS.md` entries in the same PR as its
  tests.
