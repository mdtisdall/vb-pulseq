import math

import numpy as np
import pypulseq as pp
import pytest

from vb_pulseq import seq_utils, spin_echo

SYSTEM = spin_echo.design_system()


def test_gamma_and_time_tolerance():
    assert seq_utils.GAMMA == 42.576e6
    assert seq_utils.TIME_TOLERANCE == 1e-9


def _three_block_sequence():
    """Block pulse, an x trapezoid, and a delay block, in that order."""
    seq = pp.Sequence(SYSTEM)
    rf = pp.make_block_pulse(
        flip_angle=math.pi / 2, duration=1e-3, delay=SYSTEM.rf_dead_time, system=SYSTEM
    )
    gx = pp.make_trapezoid(channel="x", area=1000, system=SYSTEM)
    delay = pp.make_delay(2e-3)
    seq.add_block(rf)
    seq.add_block(gx)
    seq.add_block(delay)
    return seq


def test_iter_blocks_start_times_and_events():
    seq = _three_block_sequence()
    blocks = list(seq_utils.iter_blocks(seq))
    ids = list(seq.block_events)
    assert [b.block_id for b in blocks] == [int(i) for i in ids]

    t = 0.0
    for b, block_id in zip(blocks, ids):
        assert b.duration_s == seq.block_durations[block_id]
        assert b.start_s == t
        t += seq.block_durations[block_id]

    assert blocks[0].block.rf is not None
    assert blocks[1].block.gx is not None

    last = blocks[-1]
    assert last.start_s + last.duration_s == t


def test_iter_blocks_empty_sequence():
    seq = pp.Sequence(SYSTEM)
    assert list(seq_utils.iter_blocks(seq)) == []


def test_hold_samples_keeps_uniform_shapes_unchanged():
    rf = pp.make_sinc_pulse(
        flip_angle=math.pi / 2,
        duration=3e-3,
        slice_thickness=4e-3,
        delay=SYSTEM.rf_dead_time,
        system=SYSTEM,
        return_gz=False,
        use="excitation",
    )
    t = np.asarray(rf.t, dtype=float)
    dt_in = t[1] - t[0]
    assert np.diff(t) == pytest.approx(dt_in, abs=1e-12)
    assert len(t) * dt_in == pytest.approx(rf.shape_dur)

    signal, dt = seq_utils.hold_samples(rf, SYSTEM.rf_raster_time)
    assert dt == pytest.approx(dt_in)
    assert signal == pytest.approx(np.asarray(rf.signal, dtype=complex))


def test_hold_samples_interpolates_a_block_pulse():
    flip = math.pi / 3
    rf = pp.make_block_pulse(
        flip_angle=flip, duration=2e-3, delay=SYSTEM.rf_dead_time, system=SYSTEM
    )
    # The block pulse has samples only at its start and end, not filling shape_dur.
    assert len(rf.t) == 2
    assert len(rf.t) * (rf.t[1] - rf.t[0]) != pytest.approx(rf.shape_dur)

    raster = SYSTEM.rf_raster_time
    signal, dt = seq_utils.hold_samples(rf, raster)
    expected_n = max(1, round(rf.shape_dur / raster))
    assert len(signal) == expected_n
    assert dt * len(signal) == pytest.approx(rf.shape_dur)
    assert abs(signal.sum() * dt) == pytest.approx(flip / (2 * math.pi))


def test_sample_time():
    num_samples = 64
    dwell = 20e-6
    adc = pp.make_adc(
        num_samples=num_samples, dwell=dwell, delay=SYSTEM.adc_dead_time, system=SYSTEM
    )
    delay = adc.delay

    assert seq_utils.sample_time(adc, 0) == pytest.approx(delay + 0.5 * dwell)
    assert seq_utils.sample_time(adc, num_samples // 2) == pytest.approx(
        delay + (num_samples // 2 + 0.5) * dwell
    )

    i = np.arange(num_samples)
    expected = delay + (i + 0.5) * dwell
    assert seq_utils.sample_time(adc, i) == pytest.approx(expected)


def test_slice_thickness_none_without_definition():
    seq = pp.Sequence(SYSTEM)
    assert seq_utils.slice_thickness(seq) is None


def test_slice_thickness_returns_a_float():
    seq = pp.Sequence(SYSTEM)
    seq.set_definition("SliceThickness", 4e-3)
    value = seq_utils.slice_thickness(seq)
    assert value == pytest.approx(4e-3)
    assert type(value) is float


def test_on_axis_changes_channel():
    gx = pp.make_trapezoid(channel="x", area=1000, system=SYSTEM)
    assert seq_utils.on_axis(gx, "y").channel == "y"


def test_on_axis_keeps_every_other_field():
    gx = pp.make_trapezoid(channel="x", area=1000, system=SYSTEM)
    gy = seq_utils.on_axis(gx, "y")
    for name in vars(gx):
        if name == "channel":
            continue
        assert getattr(gy, name) == getattr(gx, name), name


def test_on_axis_leaves_the_input_alone():
    gx = pp.make_trapezoid(channel="x", area=1000, system=SYSTEM)
    gy = seq_utils.on_axis(gx, "y")
    assert gx.channel == "x"
    assert gy is not gx
