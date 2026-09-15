import numpy as np
import pypulseq as pp
import pytest

from vb_pulseq import spin_echo as se
from vb_pulseq.column import column_cross_section

SYSTEM = se.prisma_system()


@pytest.fixture(scope="module", params=["5mm_bw260", "3mm_bw260"])
def params(request):
    return se.VARIANTS[request.param]


@pytest.fixture(scope="module")
def seq(params):
    return se.build_sequence(params)


@pytest.fixture(scope="module")
def cross(seq):
    return column_cross_section(seq)


def test_column_selects_excitation_z_and_refocusing_y(cross, params):
    assert cross.reason is None
    assert cross.nominal_m == pytest.approx(params.slice_thickness)
    assert cross.excitation.axis == "z"
    assert cross.excitation.use == "excitation"
    assert cross.refocusing.axis == "y"
    assert cross.refocusing.use == "refocusing"
    assert cross.excitation.fwhm_m == pytest.approx(params.slice_thickness, rel=0.1)
    assert cross.refocusing.fwhm_m == pytest.approx(params.slice_thickness, rel=0.1)


def test_half_width_is_twice_the_nominal_thickness(cross, params):
    assert cross.half_width_m == pytest.approx(2 * params.slice_thickness)


def test_signal_fraction_matches_direct_2d_sum(cross):
    assert 0 < cross.signal_fraction < 1
    half_nominal = cross.nominal_m / 2
    inside_ex = np.abs(cross.excitation.x_m) <= half_nominal
    inside_ref = np.abs(cross.refocusing.x_m) <= half_nominal
    outer = np.outer(cross.excitation.profile, cross.refocusing.profile)
    direct_fraction = outer[np.ix_(inside_ex, inside_ref)].sum() / outer.sum()
    assert cross.signal_fraction == pytest.approx(direct_fraction, rel=1e-12)


def test_center_signal_matches_profile_product_at_center(cross):
    center = len(cross.excitation.x_m) // 2
    assert cross.excitation.x_m[center] == pytest.approx(0.0, abs=1e-12)
    assert cross.refocusing.x_m[center] == pytest.approx(0.0, abs=1e-12)
    expected = cross.excitation.profile[center] * cross.refocusing.profile[center]
    assert cross.center_signal == pytest.approx(expected, rel=1e-9)


def _empty_reason_fields(cross):
    return (
        cross.excitation is None
        and cross.refocusing is None
        and cross.half_width_m is None
        and cross.signal_fraction is None
        and cross.center_signal is None
    )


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


def _trapezoid_on(g, channel):
    return pp.make_trapezoid(
        channel=channel,
        system=SYSTEM,
        amplitude=g.amplitude,
        rise_time=g.rise_time,
        flat_time=g.flat_time,
        delay=g.delay,
    )


def test_only_excitation_pulse_gives_no_refocusing_reason():
    rf, gz, gzr = _sinc(use="excitation")
    seq = pp.Sequence(SYSTEM)
    seq.add_block(rf, gz)
    seq.add_block(gzr)
    seq.set_definition("SliceThickness", 4e-3)
    cross = column_cross_section(seq)
    assert cross.reason == "no refocusing pulse with a profile on a different axis"
    assert cross.nominal_m == pytest.approx(4e-3)
    assert _empty_reason_fields(cross)


def test_excitation_and_refocusing_on_same_axis_gives_no_refocusing_reason():
    rf_ex, gz_ex, gzr_ex = _sinc(use="excitation")
    rf_ref, gz_ref, _ = _sinc(use="refocusing")
    seq = pp.Sequence(SYSTEM)
    seq.add_block(rf_ex, gz_ex)
    seq.add_block(gzr_ex)
    seq.add_block(rf_ref, gz_ref)
    seq.set_definition("SliceThickness", 4e-3)
    cross = column_cross_section(seq)
    assert cross.reason == "no refocusing pulse with a profile on a different axis"
    assert _empty_reason_fields(cross)


def test_no_slice_thickness_definition_gives_that_reason():
    rf_ex, gz_ex, gzr_ex = _sinc(use="excitation")
    rf_ref, gz_ref, _ = _sinc(use="refocusing")
    gy_ref = _trapezoid_on(gz_ref, "y")
    seq = pp.Sequence(SYSTEM)
    seq.add_block(rf_ex, gz_ex)
    seq.add_block(gzr_ex)
    seq.add_block(rf_ref, gy_ref)
    cross = column_cross_section(seq)
    assert cross.reason == "no SliceThickness definition"
    assert cross.nominal_m is None
    assert _empty_reason_fields(cross)


def test_only_refocusing_pulse_gives_no_excitation_reason():
    rf_ref, gz_ref, _ = _sinc(use="refocusing")
    seq = pp.Sequence(SYSTEM)
    seq.add_block(rf_ref, gz_ref)
    seq.set_definition("SliceThickness", 4e-3)
    cross = column_cross_section(seq)
    assert cross.reason == "no excitation pulse with a profile"
    assert cross.nominal_m == pytest.approx(4e-3)
    assert _empty_reason_fields(cross)
