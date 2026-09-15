import math

import pypulseq as pp
import pytest

from vb_pulseq import rf_exposure, rf_profiles, spin_echo

# B1 (µT) of a 1 ms 90° block pulse, and its ∫B1² dt (µT²·s).
B1_UT = 0.25 / 1e-3 / rf_profiles.GAMMA * 1e6
PULSE_ENERGY = B1_UT**2 * 1e-3


def _pulse_train(gaps_s: list[float]) -> pp.Sequence:
    """For each gap (s): a 1 ms 90° block pulse, then a delay of that gap."""
    system = spin_echo.prisma_system()
    seq = pp.Sequence(system)
    rf = pp.make_block_pulse(
        flip_angle=math.pi / 2, duration=1e-3, delay=system.rf_dead_time, system=system
    )
    for gap in gaps_s:
        seq.add_block(rf)
        seq.add_block(pp.make_delay(gap))
    return seq


def test_block_pulse_train():
    e = rf_exposure.rf_exposure(_pulse_train([3.0, 17.0]))
    assert e.num_pulses == 2
    assert e.duration_s == pytest.approx(20, abs=0.01)
    assert e.peak_b1_ut == pytest.approx(B1_UT, rel=1e-6)
    assert e.peak_block == 1
    assert e.energy_ut2_s == pytest.approx(2 * PULSE_ENERGY, rel=1e-6)
    assert e.b1rms_ut == pytest.approx(math.sqrt(2 * PULSE_ENERGY / e.duration_s), rel=1e-6)


@pytest.mark.parametrize(
    ("gaps_s", "pulses_in_window"),
    [
        ([3.0, 17.0], 2),  # both pulses are in one 10 s window
        ([15.0, 5.0], 2),  # the window goes into the next repetition
        ([11.0, 11.0], 1),  # the pulses are more than 10 s apart in both directions
    ],
)
def test_highest_window(gaps_s, pulses_in_window):
    e = rf_exposure.rf_exposure(_pulse_train(gaps_s))
    assert e.window_s == 10
    assert e.b1rms_window_ut == pytest.approx(
        math.sqrt(pulses_in_window * PULSE_ENERGY / 10), rel=1e-6
    )


def test_short_sequence_window():
    # A 10 s window holds 33 repetitions of the 0.3 s sequence, and a part of about 60 ms
    # that can hold one more pulse.
    e = rf_exposure.rf_exposure(_pulse_train([0.3]))
    repeats = math.floor(10 / e.duration_s)
    assert repeats == 33
    assert e.b1rms_window_ut == pytest.approx(
        math.sqrt((repeats + 1) * PULSE_ENERGY / 10), rel=1e-6
    )
    assert e.b1rms_window_ut > e.b1rms_ut


def test_no_rf():
    seq = pp.Sequence(spin_echo.prisma_system())
    seq.add_block(pp.make_delay(1.0))
    e = rf_exposure.rf_exposure(seq)
    assert e.num_pulses == 0
    assert e.peak_block is None
    assert e.energy_ut2_s == 0
    assert e.b1rms_ut == 0
    assert e.b1rms_window_ut == 0
