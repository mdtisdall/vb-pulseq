from dataclasses import replace

import numpy as np
import pypulseq as pp
import pytest

from vb_pulseq import spin_echo as se
from vb_pulseq.profile_metrics import phase_peak_to_peak
from vb_pulseq.rf_profiles import pulse_profiles, rephaser_area, unique_pulses
from vb_pulseq.rf_sim import cayley_klein, magnetization, precess

SYSTEM = se.prisma_system()


@pytest.fixture(scope="module", params=["5mm_bw260", "3mm_bw260"])
def params(request):
    return replace(se.VARIANTS[request.param], num_repetitions=2)


@pytest.fixture(scope="module")
def seq(params):
    return se.build_sequence(params)


@pytest.fixture(scope="module")
def pulses(seq):
    return pulse_profiles(seq)


def test_spin_echo_has_one_excitation_and_one_refocusing_pulse(pulses, params):
    assert [p.use for p in pulses] == ["excitation", "refocusing"]
    assert [p.axis for p in pulses] == ["z", "y"]
    for p in pulses:
        assert len(p.blocks) == 2
        assert p.reason is None
        assert p.nominal_m == pytest.approx(params.slice_thickness)
        assert p.metrics["fwhm_m"] == pytest.approx(params.slice_thickness, rel=0.1)
        assert {"edge_width_m", "passband_ripple", "stopband_level"} <= set(p.metrics)
    ex, ref = pulses
    assert ex.flip_deg == pytest.approx(90, abs=0.5)
    assert ref.flip_deg == pytest.approx(180, abs=0.5)
    assert set(ex.profiles) == {"mxy_abs", "mz", "phase"}
    assert set(ref.profiles) == {"beta_sq"}
    assert len(ex.x_m) == 401
    assert ex.x_m[-1] == pytest.approx(2 * params.slice_thickness)


def test_unique_pulses_keep_block_order(seq):
    groups = unique_pulses(seq)
    assert len(groups) == 2
    first, second = groups
    assert first[0] < second[0]
    assert all(seq.get_block(b).rf.use == "excitation" for b in first)
    assert all(seq.get_block(b).rf.use == "refocusing" for b in second)


def test_rephaser_area_is_half_the_flat_top_area(seq, pulses):
    ex = pulses[0]
    gz = seq.get_block(ex.blocks[0]).gz
    expected = -0.5 * gz.amplitude * gz.flat_time
    assert rephaser_area(seq, ex.blocks[0], "z") == pytest.approx(expected, rel=1e-6)
    assert ex.rephaser_area == pytest.approx(expected, rel=1e-6)
    assert pulses[1].rephaser_area is None


def test_residual_phase_after_rephaser(seq, pulses):
    ex = pulses[0]
    assert ex.metrics["residual_phase_rad"] < 0.2  # 0.140 rad with cancel_alpha_phs
    # A real 90° pulse tips M0 to -y; the plotted phase is relative to that.
    assert ex.metrics["center_phase_rad"] == pytest.approx(-np.pi / 2, abs=1e-3)
    center = np.argmin(np.abs(ex.x_m))
    assert ex.profiles["phase"][center] == pytest.approx(0, abs=1e-12)
    passband = np.abs(ex.x_m) <= 0.4 * ex.nominal_m
    assert np.all(np.abs(ex.profiles["phase"][passband]) < 0.2)
    rf = seq.get_block(ex.blocks[0]).rf
    gz = seq.get_block(ex.blocks[0]).gz
    a, b = cayley_klein(rf.signal, rf.t[1] - rf.t[0], gz.amplitude, ex.x_m)
    mxy, _ = magnetization(a, b)
    wrong = phase_peak_to_peak(ex.x_m, precess(mxy, -ex.rephaser_area, ex.x_m), ex.nominal_m)
    assert wrong > 10


def _sinc(**kwargs):
    return pp.make_sinc_pulse(
        flip_angle=np.pi / 2,
        duration=3e-3,
        slice_thickness=4e-3,
        system=SYSTEM,
        return_gz=True,
        delay=SYSTEM.rf_dead_time,
        **kwargs,
    )


def test_block_pulse_without_gradient():
    seq = pp.Sequence(SYSTEM)
    rf = pp.make_block_pulse(
        flip_angle=np.pi / 3, duration=2e-3, system=SYSTEM, delay=SYSTEM.rf_dead_time
    )
    seq.add_block(rf)
    (p,) = pulse_profiles(seq)
    assert p.reason == "no select gradient"
    assert p.axis is None
    assert p.profiles == {} and p.metrics == {}
    assert p.x_m is None
    assert p.flip_deg == pytest.approx(60, abs=0.1)
    # 60° in 2 ms: B1 = 1 / 12 ms / GAMMA.
    b1_ut = 1 / 12e-3 / 42.576e6 * 1e6
    assert p.peak_b1_ut == pytest.approx(b1_ut, rel=1e-3)
    assert p.energy_ut2_ms == pytest.approx(b1_ut**2 * 2, rel=1e-3)


def _trapezoid_on(g, channel):
    return pp.make_trapezoid(
        channel=channel,
        system=SYSTEM,
        amplitude=g.amplitude,
        rise_time=g.rise_time,
        flat_time=g.flat_time,
        delay=g.delay,
    )


def test_gradients_on_two_axes():
    rf, gz, _ = _sinc()
    gx = _trapezoid_on(gz, "x")
    seq = pp.Sequence(SYSTEM)
    seq.add_block(rf, gz, gx)
    (p,) = pulse_profiles(seq)
    assert p.reason == "select gradient on more than one axis"
    assert p.profiles == {} and p.metrics == {}
    assert p.flip_deg == pytest.approx(90, abs=0.5)


def test_zero_amplitude_gradient_is_not_a_select_gradient():
    seq = pp.Sequence(SYSTEM)
    rf = pp.make_block_pulse(
        flip_angle=np.pi / 2, duration=1e-3, system=SYSTEM, delay=SYSTEM.rf_dead_time
    )
    seq.add_block(rf, pp.make_trapezoid("x", amplitude=0, duration=2e-3, system=SYSTEM))
    (p,) = pulse_profiles(seq)
    assert p.reason == "no select gradient"
    assert p.axis is None


def test_rf_longer_than_flat_top():
    rf, gz, _ = _sinc()
    short = pp.make_trapezoid(channel="z", system=SYSTEM, amplitude=gz.amplitude, flat_time=1e-3)
    seq = pp.Sequence(SYSTEM)
    seq.add_block(rf, short)
    (p,) = pulse_profiles(seq)
    assert p.axis == "z"
    assert p.reason == "RF is not inside the flat top of the select gradient"
    assert p.profiles == {} and p.metrics == {}


def test_sinc_without_slice_thickness_definition():
    rf, gz, gzr = _sinc(use="excitation")
    seq = pp.Sequence(SYSTEM)
    seq.add_block(rf, gz)
    seq.add_block(gzr)
    (p,) = pulse_profiles(seq)
    assert p.reason is None
    assert p.axis == "z"
    assert p.nominal_m is None
    assert "no SliceThickness definition" in p.notes
    assert {"fwhm_m", "edge_width_m"} <= set(p.metrics)
    assert not {"passband_ripple", "stopband_level", "residual_phase_rad"} & set(p.metrics)
    assert p.metrics["fwhm_m"] == pytest.approx(4e-3, rel=0.15)
    assert set(p.profiles) == {"mxy_abs", "mz", "phase"}
    assert len(p.x_m) == 401


def test_identical_rf_blocks_are_one_pulse():
    seq = pp.Sequence(SYSTEM)
    rf_a = pp.make_block_pulse(
        flip_angle=np.pi / 2, duration=2e-3, system=SYSTEM, delay=SYSTEM.rf_dead_time
    )
    rf_b = pp.make_block_pulse(
        flip_angle=np.pi, duration=2e-3, system=SYSTEM, delay=SYSTEM.rf_dead_time
    )
    seq.add_block(rf_a)
    seq.add_block(pp.make_delay(1e-3))
    seq.add_block(rf_b)
    seq.add_block(rf_a)
    assert unique_pulses(seq) == [(1, 4), (3,)]
    pulses = pulse_profiles(seq)
    assert [p.blocks for p in pulses] == [(1, 4), (3,)]
    assert [round(p.flip_deg) for p in pulses] == [90, 180]
