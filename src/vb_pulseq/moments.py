"""Gradient moments at each ADC of a Pulseq sequence, for each coherence pathway.

The gradient waveforms are piecewise linear (trapezoid corners, and arbitrary
gradient samples at the centers of gradient raster steps), so their areas are
integrated exactly. ADC sample n is at delay + (n + 0.5) dwell. Both follow
section 2.6 of the Pulseq specification.

For each ADC, the pathways start at the center (`pp.calc_rf_center`) of the last
excitation pulse before the ADC. A refocusing pulse between that excitation and
the ADC inverts the moment accumulated before its center:

- "echo": inverted at every refocusing pulse. With no refocusing pulse, this is
  the FID of the excitation.
- "not refocused": excitation magnetization that no refocusing pulse inverts.
- "refocusing FID <j>": magnetization that refocusing pulse j (from 1) tips into
  the transverse plane, inverted at the later refocusing pulses.

Only RF pulses with use "excitation" or "refocusing" count. Stimulated echoes
and the other pathways of more than one refocusing pulse are not listed.
Moments are in 1/m, as in `Sequence.calculate_kspace`.
"""

from dataclasses import dataclass
from itertools import pairwise

import numpy as np
import pypulseq as pp

from vb_pulseq.seq_utils import iter_blocks, sample_time


@dataclass(frozen=True)
class Pathway:
    name: str
    start_s: float  # center of the RF pulse that starts the pathway
    inversions_s: tuple[float, ...]  # centers of the refocusing pulses that invert it
    at_adc_start: np.ndarray  # (3,) moment on x, y, z at the ADC start, 1/m
    at_samples: np.ndarray  # (3, num_samples) moment at each ADC sample, 1/m


@dataclass(frozen=True)
class AdcMoments:
    block: int
    start_s: float  # block start + ADC delay
    sample_times_s: np.ndarray
    pathways: dict[str, Pathway]  # empty when no excitation pulse is before the ADC


def cumulative_area(t_points, g_points, times) -> np.ndarray:
    """Area (1/m) of a piecewise-linear gradient (s, Hz/m) from its first point to each
    of `times` (s). The gradient is zero outside its points."""
    t = np.asarray(t_points, dtype=float)
    g = np.asarray(g_points, dtype=float)
    times = np.asarray(times, dtype=float)
    if t.size < 2:
        return np.zeros_like(times)
    widths = np.diff(t)
    cumulative = np.concatenate([[0.0], np.cumsum(widths * (g[:-1] + g[1:]) / 2)])
    i = np.clip(np.searchsorted(t, times, side="right") - 1, 0, t.size - 2)
    dt = np.clip(times - t[i], 0.0, widths[i])
    slope = np.divide(g[i + 1] - g[i], widths[i], out=np.zeros_like(dt), where=widths[i] > 0)
    area = cumulative[i] + g[i] * dt + slope * dt**2 / 2
    return np.where(times >= t[-1], cumulative[-1], area)


def zero_crossing(values) -> float | None:
    """Fractional index where `values` first reaches zero, interpolated linearly between
    neighbors; None when it does not."""
    v = np.asarray(values, dtype=float)
    hits = np.flatnonzero(v[:-1] * v[1:] <= 0)
    if hits.size == 0:
        return None
    i = hits[0]
    if v[i] == v[i + 1]:  # both zero
        return float(i)
    return float(i + v[i] / (v[i] - v[i + 1]))


def adc_moments(seq: pp.Sequence) -> list[AdcMoments]:
    """The moments of each pathway at each ADC of `seq`, in sequence order."""
    waves = seq.waveforms()

    def areas(times) -> np.ndarray:
        times = np.atleast_1d(np.asarray(times, dtype=float))
        return np.stack([cumulative_area(w[0], w[1], times) for w in waves])

    excitations, refocusings, adcs = [], [], []
    for block_id, t, _, block in iter_blocks(seq):
        rf = getattr(block, "rf", None)
        if rf is not None:
            center = t + rf.delay + pp.calc_rf_center(rf)[0]
            use = getattr(rf, "use", None)
            if use == "excitation":
                excitations.append(center)
            elif use == "refocusing":
                refocusings.append(center)
        adc = getattr(block, "adc", None)
        if adc is not None:
            adcs.append((block_id, t, adc))

    def pathway(name, start, inversions, adc_start, sample_times) -> Pathway:
        """Moment at `adc_start` and each of `sample_times`, for the pathway that starts
        at `start` (t_0) and inverts at each of `inversions` (t_1 < ... < t_n).

        With A(t) the cumulative gradient area (x, y, z) and n inversions:
        m(t) = A(t) - A(t_n) - (A(t_n) - A(t_{n-1})) + (A(t_{n-1}) - A(t_{n-2})) - ...
        i.e. the area after the last edge counts as it is, and the area of each earlier
        interval is inverted once for each inversion after it. With no inversions
        (n = 0) this is A(t) - A(t_0).
        """
        edges = (start, *inversions)
        times = np.concatenate([[adc_start], sample_times])
        # The last interval counts as it is; each earlier one is inverted once more.
        moment = areas(times) - areas(edges[-1])
        sign = -1.0
        for a, b in reversed(list(pairwise(edges))):
            moment += sign * (areas(b) - areas(a))
            sign = -sign
        return Pathway(name, start, tuple(inversions), moment[:, 0], moment[:, 1:])

    result = []
    for block_id, block_start, adc in adcs:
        start = block_start + adc.delay
        sample_times = block_start + sample_time(adc, np.arange(adc.num_samples))
        pathways = {}
        before = [c for c in excitations if c <= start]
        if before:
            excitation = before[-1]
            refs = tuple(c for c in refocusings if excitation < c <= start)
            names_starts = [("echo", excitation, refs)]
            if refs:
                names_starts.append(("not refocused", excitation, ()))
                names_starts += [
                    (f"refocusing FID {j}", c, refs[j:]) for j, c in enumerate(refs, start=1)
                ]
            for name, origin, inversions in names_starts:
                pathways[name] = pathway(name, origin, inversions, start, sample_times)
        result.append(AdcMoments(block_id, start, sample_times, pathways))
    return result
