import math

import numpy as np
import pypulseq as pp
import pytest
from synthetic import (
    CENTER,
    DWELL,
    SYSTEM,
    WIDTH,
    block_pulse,
    readout,
    spin_echo_sequence,
)

from vb_pulseq import moments, spin_echo


def test_cumulative_area_of_a_trapezoid():
    areas = moments.cumulative_area([0, 1, 2, 3], [0, 2, 2, 0], [-1, 0.5, 1.5, 2.5, 4])
    assert areas == pytest.approx([0, 0.25, 2, 3.75, 4])


def test_cumulative_area_with_a_step():
    assert moments.cumulative_area([0, 1, 1, 2], [1, 1, 3, 3], [1.5]) == pytest.approx([2.5])


@pytest.mark.parametrize(
    ("values", "expected"),
    [([-2, -1, 1, 2], 1.5), ([-1, 0, 1], 1.0), ([1, 2, 3], None), ([0, 0, 1], 0.0)],
)
def test_zero_crossing(values, expected):
    assert moments.zero_crossing(values) == expected


def test_gradient_echo():
    gx, adc, balance = readout()
    seq = pp.Sequence(SYSTEM)
    seq.add_block(block_pulse("excitation", math.pi / 2))
    seq.add_block(pp.make_trapezoid(channel="x", area=-balance, system=SYSTEM))
    seq.add_block(gx, adc)

    (m,) = moments.adc_moments(seq)
    assert m.block == 3
    assert list(m.pathways) == ["echo"]
    echo = m.pathways["echo"]
    assert moments.zero_crossing(echo.at_samples[0]) == pytest.approx(CENTER, abs=1e-6)
    assert np.diff(echo.at_samples[0]) == pytest.approx(gx.amplitude * DWELL)
    assert echo.at_adc_start == pytest.approx(
        [-gx.amplitude * (CENTER + 0.5) * DWELL, 0, 0], abs=1e-9
    )


def test_moment_starts_at_the_rf_center():
    # pypulseq's slice rephaser cancels the select gradient area after the center of a
    # sinc pulse, so no z moment is left.
    rf, gz, gz_reph = pp.make_sinc_pulse(
        flip_angle=math.pi / 2,
        duration=3e-3,
        slice_thickness=WIDTH,
        delay=SYSTEM.rf_dead_time,
        system=SYSTEM,
        return_gz=True,
        use="excitation",
    )
    _, adc, _ = readout()
    seq = pp.Sequence(SYSTEM)
    seq.add_block(rf, gz)
    seq.add_block(gz_reph)
    seq.add_block(adc)

    (m,) = moments.adc_moments(seq)
    assert gz.area > 0
    assert m.pathways["echo"].at_adc_start[2] == pytest.approx(0, abs=1e-3)


def test_balanced_spin_echo():
    (m,) = moments.adc_moments(spin_echo_sequence())
    assert list(m.pathways) == ["echo", "not refocused", "refocusing FID 1"]
    echo = m.pathways["echo"]
    assert moments.zero_crossing(echo.at_samples[0]) == pytest.approx(CENTER, abs=1e-6)
    assert len(echo.inversions_s) == 1
    cycles = {name: p.at_adc_start[1:] * WIDTH for name, p in m.pathways.items()}
    assert cycles["echo"] == pytest.approx([0, 0], abs=1e-9)
    assert cycles["not refocused"] == pytest.approx([6, 0])
    assert cycles["refocusing FID 1"] == pytest.approx([3, 0])


def test_unequal_crushers_leave_a_moment_on_the_echo():
    (m,) = moments.adc_moments(spin_echo_sequence(crusher_2_cycles=2.5))
    assert m.pathways["echo"].at_adc_start[1] * WIDTH == pytest.approx(-0.5)
    assert m.pathways["not refocused"].at_adc_start[1] * WIDTH == pytest.approx(5.5)


def test_short_prephaser_moves_the_echo_earlier():
    gx, _, balance = readout()
    (m,) = moments.adc_moments(spin_echo_sequence(prephaser_fraction=0.9))
    shift = 0.1 * balance / (gx.amplitude * DWELL)  # samples
    assert shift > 1
    zero = moments.zero_crossing(m.pathways["echo"].at_samples[0])
    assert zero == pytest.approx(CENTER - shift, abs=1e-6)


@pytest.mark.parametrize("position", ["before", "after"])
def test_prephaser_position_sets_the_readout_moment_of_each_pathway(position):
    _, _, balance = readout()
    (m,) = moments.adc_moments(spin_echo_sequence(prephaser_position=position))
    assert moments.zero_crossing(m.pathways["echo"].at_samples[0]) == pytest.approx(
        CENTER, abs=1e-6
    )
    expected = {
        "before": {"echo": 0, "not refocused": 2 * balance, "refocusing FID 1": balance},
        "after": {"echo": 0, "not refocused": 0, "refocusing FID 1": 0},
    }[position]
    for name, value in expected.items():
        assert m.pathways[name].at_samples[0, CENTER] == pytest.approx(value, abs=1e-6)


def test_echo_pathway_matches_calculate_kspace():
    seq = spin_echo.build_sequence(spin_echo.SpinEchoParams(num_averages=2))
    result = moments.adc_moments(seq)
    assert len(result) == 2
    k_adc = np.asarray(seq.calculate_kspace()[0])
    ours = np.concatenate([m.pathways["echo"].at_samples for m in result], axis=1)
    assert ours == pytest.approx(k_adc, abs=1e-3)


def test_adc_before_any_excitation():
    _, adc, _ = readout()
    seq = pp.Sequence(SYSTEM)
    seq.add_block(adc)
    seq.add_block(block_pulse("excitation", math.pi / 2))
    (m,) = moments.adc_moments(seq)
    assert m.pathways == {}


def test_no_adc():
    seq = pp.Sequence(SYSTEM)
    seq.add_block(block_pulse("excitation", math.pi / 2))
    assert moments.adc_moments(seq) == []
