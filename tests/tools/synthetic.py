"""Small synthetic sequences for the moment and report tests."""

import math

import pypulseq as pp

from vb_pulseq import spin_echo

SYSTEM = spin_echo.design_system()
NUM_SAMPLES = 64
CENTER = NUM_SAMPLES // 2
DWELL = 20e-6  # s
WIDTH = 5e-3  # m, for crusher areas in cycles across the width


def block_pulse(use: str, flip: float):
    return pp.make_block_pulse(
        flip_angle=flip, duration=1e-3, delay=SYSTEM.rf_dead_time, system=SYSTEM, use=use
    )


def readout():
    """Readout gradient, its ADC with sample CENTER at the flat-top center, and the
    readout area from the block start to that sample."""
    gx = pp.make_trapezoid(channel="x", flat_time=1.4e-3, flat_area=1000, system=SYSTEM)
    echo_offset = (CENTER + 0.5) * DWELL
    adc = pp.make_adc(
        num_samples=NUM_SAMPLES,
        dwell=DWELL,
        delay=round((gx.rise_time + gx.flat_time / 2 - echo_offset) * 1e6) * 1e-6,
        system=SYSTEM,
    )
    return gx, adc, gx.amplitude * (adc.delay + echo_offset - gx.rise_time / 2)


def spin_echo_sequence(
    crusher_2_cycles: float = 3.0,
    prephaser_fraction: float = 1.0,
    prephaser_position: str = "before",
) -> pp.Sequence:
    """90°, readout prephaser, crusher (3 cycles across WIDTH), 180°, second crusher,
    readout. Block pulses, so no select gradients. With prephaser_position "after", the
    readout prephaser is after the second crusher, with the opposite sign."""
    if prephaser_position not in ("before", "after"):
        raise ValueError(f"prephaser_position must be 'before' or 'after': {prephaser_position!r}")
    gx, adc, balance = readout()
    seq = pp.Sequence(SYSTEM)
    sign = 1 if prephaser_position == "before" else -1
    prephaser = pp.make_trapezoid(
        channel="x", area=sign * prephaser_fraction * balance, system=SYSTEM
    )
    seq.add_block(block_pulse("excitation", math.pi / 2))
    if prephaser_position == "before":
        seq.add_block(prephaser)
    seq.add_block(pp.make_trapezoid(channel="y", area=3 / WIDTH, system=SYSTEM))
    seq.add_block(block_pulse("refocusing", math.pi))
    seq.add_block(pp.make_trapezoid(channel="y", area=crusher_2_cycles / WIDTH, system=SYSTEM))
    if prephaser_position == "after":
        seq.add_block(prephaser)
    seq.add_block(gx, adc)
    return seq
