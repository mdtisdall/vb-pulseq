"""Coherence pathways card: the moment of each pathway at the first ADC that has
pathways."""

import math

import numpy as np
import pypulseq as pp

from vb_pulseq import moments, seq_utils

from .markup import Lane, _fmt, _lanes_json, _sig

_AXES = ("x", "y", "z")
_FID_COLORS = ("gz", "gy", "gx")
_TOLERANCE = 1e-6  # in the unit of each axis, for ADCs that differ
_MIN_DELTA_K = 1e-9  # 1/m


def _block_finder(seq: pp.Sequence):
    """A function that gives the ID of the block that contains a time (s)."""
    ids = list(seq.block_events)
    ends = np.cumsum([seq.block_durations[i] for i in ids])
    return lambda t: ids[int(np.searchsorted(ends, t, side="right"))]


def _no_table(reason: str, num_adcs: int) -> dict:
    return {
        "reason": reason,
        "num_adcs": num_adcs,
        "adc_block": None,
        "num_samples": None,
        "num_differ": 0,
        "readout_axis": None,
        "delta_k_per_m": None,
        "echo_sample": None,
        "echo_zero_found": False,
        "width_mm": None,
        "units": None,
        "pathways": [],
        "lanes": [],
    }


def _differs(adc: moments.AdcMoments, selected: moments.AdcMoments, scale: np.ndarray) -> bool:
    """Whether `adc` has other pathways, another number of samples, or a moment that
    differs from `selected` by more than the tolerance, in the units of `scale`."""
    if list(adc.pathways) != list(selected.pathways):
        return True
    if len(adc.sample_times_s) != len(selected.sample_times_s):
        return True
    return any(
        np.max(np.abs((p.at_samples - selected.pathways[name].at_samples) * scale)) > _TOLERANCE
        for name, p in adc.pathways.items()
    )


def _lane_axis(values: np.ndarray) -> tuple[list[float], list[float], list[str]]:
    """Domain, ticks and tick labels of a lane. 0 is always a tick."""
    lo = min(float(values.min()), 0.0)
    hi = max(float(values.max()), 0.0)
    span = hi - lo
    domain = [-1.0, 1.0] if span == 0 else [lo - 0.1 * span, hi + 0.1 * span]
    ticks = list(dict.fromkeys(_sig(v) for v in (lo, 0.0, hi)))
    return domain, ticks, [_fmt(t) for t in ticks]


def _lane_color(index: int) -> str:
    """Echo, not refocused, then the refocusing FIDs, in `AdcMoments.pathways` order."""
    return ("rf", "adc")[index] if index < 2 else _FID_COLORS[(index - 2) % 3]


def pathway_data(seq: pp.Sequence) -> dict:
    """The moment of each coherence pathway (`moments.adc_moments`) at the first ADC
    that has pathways, as JSON-ready data.

    The readout axis is the axis where the echo moment changes most over the ADC. Its
    moments are in Δk, the echo moment step between two samples at the echo sample.
    The other axes are in cycles across the SliceThickness definition, or in 1/m
    without it. `reason` is None, or why the card has no table."""
    all_adcs = moments.adc_moments(seq)
    if not all_adcs:
        return _no_table("no ADC", 0)
    selected = next((adc for adc in all_adcs if adc.pathways), None)
    if selected is None:
        return _no_table("no excitation pulse before an ADC", len(all_adcs))

    num_samples = len(selected.sample_times_s)
    echo = selected.pathways["echo"].at_samples
    readout = int(np.argmax(np.ptp(echo, axis=1)))
    readout_moment = echo[readout]
    zero = moments.zero_crossing(readout_moment)
    s = zero if zero is not None else float(num_samples // 2)
    i = min(math.floor(s), num_samples - 2)
    delta_k = float(abs(readout_moment[i + 1] - readout_moment[i]))
    if delta_k <= _MIN_DELTA_K:
        return _no_table("no readout gradient during the ADC", len(all_adcs))

    width_m = seq_utils.slice_thickness(seq)
    scale = np.full((3, 1), 1.0 if width_m is None else width_m)
    scale[readout] = 1 / delta_k
    units = {
        axis: "Δk" if a == readout else ("1/m" if width_m is None else "cycles/W")
        for a, axis in enumerate(_AXES)
    }
    block_at = _block_finder(seq)
    samples = np.arange(num_samples)

    pathways, lanes = [], []
    for index, (name, p) in enumerate(selected.pathways.items()):
        values = p.at_samples * scale
        magnitude = np.abs(values)
        pathways.append(
            {
                "name": name,
                "start_block": block_at(p.start_s),
                "inversion_blocks": [block_at(t) for t in p.inversions_s],
                "at_echo": {
                    axis: _sig(float(np.interp(s, samples, values[a])))
                    for a, axis in enumerate(_AXES)
                },
                "min_abs": {
                    axis: {
                        "value": _sig(float(magnitude[a].min())),
                        "sample": int(magnitude[a].argmin()),
                    }
                    for a, axis in enumerate(_AXES)
                },
            }
        )
        domain, ticks, tick_labels = _lane_axis(values[readout])
        lanes.append(
            Lane(
                id=f"pathway-{index}",
                title=name,
                unit="Δk",
                color=_lane_color(index),
                segments=[[[n, _sig(float(v))] for n, v in enumerate(values[readout])]],
                domain=domain,
                ticks=ticks,
                tick_labels=tick_labels,
            )
        )

    return {
        "reason": None,
        "num_adcs": len(all_adcs),
        "adc_block": selected.block,
        "num_samples": num_samples,
        "num_differ": sum(
            _differs(adc, selected, scale) for adc in all_adcs if adc is not selected
        ),
        "readout_axis": _AXES[readout],
        "delta_k_per_m": _sig(delta_k),
        "echo_sample": round(s, 3),
        "echo_zero_found": zero is not None,
        "width_mm": None if width_m is None else round(width_m * 1e3, 4),
        "units": units,
        "pathways": pathways,
        "lanes": _lanes_json(lanes),
    }
