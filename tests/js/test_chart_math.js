const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");

const {fmt, niceTicks, valueAt} = require(
  path.join(__dirname, "..", "..", "src", "vb_pulseq", "report", "assets", "chart_math.js")
);

test("test_nice_ticks_step_is_1_2_or_5_times_power_of_ten", () => {
  // step 1 * 10^0
  assert.deepEqual(niceTicks(0, 8, 8), [0, 1, 2, 3, 4, 5, 6, 7, 8]);
  // step 2 * 10^1
  assert.deepEqual(niceTicks(0, 100, 8), [0, 20, 40, 60, 80, 100]);
  // step 5 * 10^0
  assert.deepEqual(niceTicks(0, 24, 8), [0, 5, 10, 15, 20]);
});

test("test_nice_ticks_starts_at_first_multiple_at_or_above_lo", () => {
  // step is 5 here; the first multiple of 5 at or above lo=3 is 5, and ticks stop at hi=24.
  assert.deepEqual(niceTicks(3, 24, 8), [5, 10, 15, 20]);
});

test("test_value_at_interpolates_linearly_within_a_segment", () => {
  const lane = {segments: [[[0, 0], [10, 100]]], fill: null};
  assert.equal(valueAt(lane, 5), 50);
});

test("test_value_at_gate_lane_is_on_inside_window_and_off_outside", () => {
  const lane = {kind: "gate", windows: [[2, 5]]};
  assert.equal(valueAt(lane, 3), "on");
  assert.equal(valueAt(lane, 7), "off");
});

test("test_value_at_returns_lane_fill_outside_all_segments", () => {
  const nullFillLane = {segments: [[[0, 0], [10, 100]]], fill: null};
  assert.equal(valueAt(nullFillLane, 20), null);

  const numericFillLane = {segments: [[[0, 0], [10, 100]]], fill: 42};
  assert.equal(valueAt(numericFillLane, -5), 42);
});

test("test_fmt_rounds_to_three_significant_figures", () => {
  assert.equal(fmt(1234.5), "1230");
  assert.equal(fmt(0.012345), "0.0123");
});

test("test_fmt_gives_zero_for_magnitudes_below_5e_minus_4", () => {
  assert.equal(fmt(0.0001), "0");
  assert.equal(fmt(-0.0001), "0");
});

test("test_fmt_uses_unicode_minus_sign_for_negative_numbers", () => {
  assert.equal(fmt(-12.345), "−12.3");
});

test("test_fmt_uses_em_dash_for_null_or_undefined", () => {
  assert.equal(fmt(null), "—");
  assert.equal(fmt(undefined), "—");
});

test("test_fmt_returns_strings_unchanged", () => {
  assert.equal(fmt("abc"), "abc");
});
