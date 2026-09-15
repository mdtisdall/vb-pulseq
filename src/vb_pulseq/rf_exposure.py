"""RF exposure of a Pulseq sequence: peak B1, RF energy and B1+rms.

The values come only from the RF amplitudes in the sequence, so they do not
depend on the scanner, the transmit coil or the patient. They are not SAR: the
scanner computes SAR in W/kg itself. The sequence is taken as one period that
repeats, for example one TR.
"""

import math
from dataclasses import dataclass

import numpy as np
import pypulseq as pp

from vb_pulseq.rf_profiles import GAMMA, _hold_samples

WINDOW_S = 10.0  # averaging window (s) for the highest B1+rms


@dataclass(frozen=True)
class RfExposure:
    duration_s: float  # one period of the sequence
    num_pulses: int
    peak_b1_ut: float
    peak_block: int | None  # the first block with the peak B1
    energy_ut2_s: float  # integral of B1^2 over one period
    b1rms_ut: float  # over the repeated sequence
    window_s: float
    b1rms_window_ut: float  # the highest over any window_s window of the repeated sequence


def _max_window_energy(
    times: np.ndarray, energy: np.ndarray, period: float, length: float
) -> float:
    """The largest energy in a window of `length` (s, less than `period`) that starts at a
    sample, with the sequence repeated. Each sample counts at its start time."""
    if length <= 0 or times.size == 0:
        return 0.0
    t = np.concatenate([times, times + period])
    cumulative = np.concatenate([[0.0], np.cumsum(np.concatenate([energy, energy]))])
    end = np.searchsorted(t, times + length, side="left")
    return float(np.max(cumulative[end] - cumulative[: times.size]))


def rf_exposure(seq: pp.Sequence, window_s: float = WINDOW_S) -> RfExposure:
    """Peak B1, ∫B1² dt and B1+rms of `seq`, repeated."""
    raster = seq.system.rf_raster_time
    times, energies = [], []
    peak_b1, peak_block, num_pulses = 0.0, None, 0

    t = 0.0
    for block_id in seq.block_events:
        rf = getattr(seq.get_block(block_id), "rf", None)
        if rf is not None:
            signal, dt = _hold_samples(rf, raster)
            b1_ut = np.abs(signal) / GAMMA * 1e6
            times.append(t + rf.delay + np.arange(b1_ut.size) * dt)
            energies.append(b1_ut**2 * dt)
            num_pulses += 1
            if b1_ut.max() > peak_b1:
                peak_b1, peak_block = float(b1_ut.max()), int(block_id)
        t += seq.block_durations[block_id]
    duration = t

    if num_pulses == 0 or duration <= 0:
        return RfExposure(duration, num_pulses, 0.0, None, 0.0, 0.0, window_s, 0.0)

    sample_times = np.concatenate(times)
    sample_energy = np.concatenate(energies)
    total = float(sample_energy.sum())
    repeats, rest = divmod(window_s, duration)
    window_energy = repeats * total + _max_window_energy(
        sample_times, sample_energy, duration, rest
    )
    return RfExposure(
        duration_s=duration,
        num_pulses=num_pulses,
        peak_b1_ut=peak_b1,
        peak_block=peak_block,
        energy_ut2_s=total,
        b1rms_ut=math.sqrt(total / duration),
        window_s=window_s,
        b1rms_window_ut=math.sqrt(window_energy / window_s),
    )
