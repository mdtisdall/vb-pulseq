import numpy as np
import pytest

from vb_pulseq import spin_echo as se
from vb_pulseq.column import column_cross_section
from vb_pulseq.edge_model import edge_model, edge_signal

# rf_profiles.pulse_profiles simulates 401 positions from -2W to +2W, so its
# grid step is W / 100 (see docs/plans/edge-fit.md, "Facts that the plan uses").
GRID_DIVISIONS = 100

AXIS_NOMINAL_MM = {
    "5mm_bw260": 5.0,
    "3mm_bw260": 3.0,
}


@pytest.fixture(scope="module", params=["5mm_bw260", "3mm_bw260"])
def variant_name(request):
    return request.param


@pytest.fixture(scope="module")
def seq(variant_name):
    return se.build_sequence(se.VARIANTS[variant_name])


@pytest.fixture(scope="module")
def cross(seq):
    return column_cross_section(seq)


@pytest.fixture(scope="module", params=["S", "R"])
def axis(request):
    return request.param


@pytest.fixture(scope="module")
def model(seq, axis):
    return edge_model(seq, axis)


@pytest.fixture(scope="module")
def nominal_mm(variant_name):
    return AXIS_NOMINAL_MM[variant_name]


def test_edge_model_widths_match_column_cross_section(model, cross, axis, nominal_mm):
    grid_step_mm = nominal_mm / GRID_DIVISIONS
    expected_fwhm_mm = (
        cross.excitation.fwhm_m * 1e3 if axis == "S" else cross.refocusing.fwhm_m * 1e3
    )
    assert model.fwhm_mm == pytest.approx(expected_fwhm_mm, abs=grid_step_mm)


def test_edge_signal_is_zero_outside_and_one_inside(model, nominal_mm):
    wall_mm = 0.0
    outside = edge_signal(model, np.array([-3 * nominal_mm]), wall_mm, 1.0, 1)
    inside = edge_signal(model, np.array([3 * nominal_mm]), wall_mm, 1.0, 1)
    assert outside[0] < 0.01
    assert inside[0] > 0.99


def test_edge_signal_is_half_at_the_wall_for_a_symmetric_profile(model, nominal_mm):
    wall_mm = 1.7
    fraction = edge_signal(model, np.array([wall_mm]), wall_mm, 1.0, 1)
    assert fraction[0] == pytest.approx(0.5, abs=0.01)


def test_edge_signal_side_mirrors_the_curve(model, nominal_mm):
    wall_mm = -0.6
    offsets = np.linspace(0.1, 3 * nominal_mm, 25)
    plus_side = edge_signal(model, wall_mm + offsets, wall_mm, 1.0, 1)
    minus_side = edge_signal(model, wall_mm - offsets, wall_mm, 1.0, -1)
    assert minus_side == pytest.approx(plus_side, abs=1e-6)


def test_scale_changes_the_width_of_the_edge(model, nominal_mm):
    wall_mm = 0.0

    def rise_distance_mm(scale):
        span_mm = 4 * nominal_mm * scale
        u_mm = np.linspace(wall_mm - span_mm, wall_mm + span_mm, 20001)
        signal = edge_signal(model, u_mm, wall_mm, scale, 1)
        # signal rises monotonically (within noise) from ~0 to ~1 as u_mm increases;
        # np.interp needs an increasing xp, so feed it the signal directly as xp.
        u10 = np.interp(0.10, signal, u_mm)
        u90 = np.interp(0.90, signal, u_mm)
        return u90 - u10

    width_1 = rise_distance_mm(1.0)
    width_2 = rise_distance_mm(2.0)
    assert width_2 == pytest.approx(2 * width_1, rel=0.02)


def test_unknown_axis_raises(seq):
    with pytest.raises(ValueError):
        edge_model(seq, "Q")
