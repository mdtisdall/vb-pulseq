"""PNS prediction card: the stimulation percent over time, full sequence and peak TR."""

import html
import math
from pathlib import Path

import numpy as np
import pypulseq as pp

from vb_pulseq import pns

from .markup import _AXIS_COLOR, Lane, _lanes_json, _points, _table

_PNS_MAX_POINTS = 4000  # the most points drawn in each PNS lane
_PNS_ZERO_PERCENT = 0.01  # the TR zoom leaves out the inside of runs at or below this


def _max_envelope(
    t: np.ndarray, values: np.ndarray, max_points: int
) -> tuple[np.ndarray, np.ndarray]:
    """At most `max_points` points: the maximum of `values` in each run of equal length,
    at the time of the run's first sample."""
    step = math.ceil(values.size / max_points)
    if step <= 1:
        return t, values
    starts = np.arange(0, values.size, step)
    return t[starts], np.maximum.reduceat(values, starts)


def _active_samples(
    t: np.ndarray, values: np.ndarray, floor: float
) -> tuple[np.ndarray, np.ndarray]:
    """The samples above `floor`, the samples next to them, and the first and last sample.
    A run at or below `floor` keeps only its ends, so it is drawn as a straight line."""
    above = values > floor
    keep = above.copy()
    keep[1:] |= above[:-1]
    keep[:-1] |= above[1:]
    keep[[0, -1]] = True
    return t[keep], values[keep]


def _peak_tr_window(seq: pp.Sequence, peak_time_s: float | None) -> tuple[float, float] | None:
    """Start and end (s) of the TR that holds `peak_time_s`, counted from the sequence
    start in steps of the TR definition. None without a TR definition, or when the
    sequence is not longer than one TR."""
    tr = seq.definitions.get("TR")
    if tr is None or peak_time_s is None:
        return None
    tr = float(np.atleast_1d(tr)[0])
    duration = seq.duration()[0]
    if tr <= 0 or duration <= tr * (1 + 1e-9):
        return None
    start = math.floor(peak_time_s / tr + 1e-9) * tr
    return start, min(start + tr, duration)


def _pns_lane(lane_id: str, title: str, color: str, top: float, t, values) -> Lane:
    return Lane(
        id=lane_id,
        title=title,
        unit="%",
        color=color,
        segments=[_points(t, values, digits=2)],
        domain=[0.0, top],
        ticks=[0.0, 100.0],
        tick_labels=["0", "100"],
    )


def pns_data(seq: pp.Sequence, gradient_asc: str | Path | None = None) -> dict:
    """PNS prediction (`pns.pns_prediction`) as JSON-ready data, in ms and percent of the
    stimulation limit."""
    p = pns.pns_prediction(seq, gradient_asc)
    out = {
        "reason": p.reason,
        "hardware": p.hardware,
        "asc_file": p.asc_file,
        "example": p.asc_file is None,
        "peak_percent": round(100 * p.peak, 2),
        "peak_time_ms": round(p.peak_time_s * 1e3, 4) if p.peak_time_s is not None else None,
        "axis_peaks_percent": {axis: round(100 * v, 2) for axis, v in p.axis_peaks.items()},
        "end_ms": round(float(p.t_s[-1]) * 1e3, 4) if p.t_s.size else None,
        "lanes": [],
        # The TR that holds the peak, in ms, and the lanes over only that TR; None and []
        # without a TR definition or with only one TR.
        "peak_tr_ms": None,
        "peak_tr_lanes": [],
    }
    if p.reason is not None:
        return out

    window = _peak_tr_window(seq, p.peak_time_s)
    if window is not None:
        out["peak_tr_ms"] = [round(w * 1e3, 4) for w in window]
        inside = (p.t_s >= window[0]) & (p.t_s <= window[1])
    top = 1.1 * max(100.0, 100 * p.peak)
    series = [("pns", "All axes", "ink-2", p.norm)]
    series += [(f"g{a}", f"G{a}", _AXIS_COLOR[a], p.axes[a]) for a in "xyz"]
    for lane_id, title, color, values in series:
        t, v = _max_envelope(p.t_s, 100 * values, _PNS_MAX_POINTS)
        out["lanes"].append(_pns_lane(lane_id, title, color, top, t, v))
        if window is not None:
            # A long TR is mostly zero PNS: leave out those samples to keep more detail.
            t, v = _active_samples(p.t_s[inside], 100 * values[inside], _PNS_ZERO_PERCENT)
            t, v = _max_envelope(t, v, _PNS_MAX_POINTS)
            out["peak_tr_lanes"].append(_pns_lane(lane_id, title, color, top, t, v))
    out["lanes"] = _lanes_json(out["lanes"])
    out["peak_tr_lanes"] = _lanes_json(out["peak_tr_lanes"])
    return out


def _pns_html(p: dict) -> str:
    """The body of the "PNS prediction" card: the result, the table, the chart and its
    explanation, or a note that there is no prediction."""
    if p["reason"] is not None:
        return f'<p class="muted">No PNS prediction: {html.escape(p["reason"])}.</p>'

    peak = p["peak_percent"]
    if peak >= 100:
        status = (
            '<p class="status bad"><span aria-hidden="true">✕</span> '
            f"Predicted PNS peak {peak:.1f} % is at or above the 100 % limit.</p>"
        )
    else:
        status = (
            '<p class="status good"><span aria-hidden="true">✓</span> '
            f"Predicted PNS peak {peak:.1f} % is below the 100 % limit.</p>"
        )
    if p["example"]:
        source = (
            "<p><strong>Example hardware, not a real scanner.</strong> Run "
            "<code>seq-report</code> with <code>--gradient-asc PATH</code> and the gradient "
            ".asc file of your scanner for a real prediction.</p>"
        )
        hardware = p["hardware"]
    else:
        source = ""
        hardware = f"{p['hardware']} ({p['asc_file']})"
    axes = p["axis_peaks_percent"]
    table = _table(
        ["Quantity", "Value"],
        [
            ["Hardware", hardware],
            ["Peak, all axes (%)", f"{peak:.1f} at {p['peak_time_ms']:.3f} ms"],
            *[[f"Peak, G{a} (%)", f"{axes[a]:.1f}"] for a in "xyz"],
        ],
    )
    aria = (
        "PNS prediction: all axes, Gx, Gy and Gz in percent of the stimulation limit "
        f"against time, peak {peak:.1f} %"
    )
    controls = zoom_note = ""
    if p["peak_tr_ms"] is not None:
        lo, hi = p["peak_tr_ms"]
        controls = (
            '<div class="controls" role="group" aria-label="PNS time window">'
            '<button type="button" data-pns-view="full" aria-pressed="true">'
            f"Full sequence (0–{p['end_ms']:g} ms)</button>"
            '<button type="button" data-pns-view="peak-tr" aria-pressed="false">'
            f"TR with the highest PNS ({lo:g}–{hi:g} ms)</button></div>"
        )
        zoom_note = (
            "TR with the highest PNS shows the TR that holds the peak, counted from the "
            "sequence start in steps of the TR definition. Its lanes leave out the inside of "
            f"each run of samples at or below {_PNS_ZERO_PERCENT:g} %, so they keep more "
            "detail. "
        )
    chart = (
        '<div class="chart" id="pns-chart">'
        f'<svg id="pns-diagram" tabindex="0" role="img" aria-label="{html.escape(aria)}"></svg>'
        '<div class="tip" id="pns-tip" hidden></div></div>'
    )
    note = (
        '<p class="muted">The prediction is the SAFE model (Hebrank and Gebhardt) in pypulseq '
        "<code>calculate_pns</code>, a port of safe_pns_prediction by Szczepankiewicz and "
        "Witzel. Each axis is its predicted stimulation as a percent of that axis's "
        "stimulation limit. All axes is the root-sum-of-squares of the three, and the check "
        "passes below 100 %. The gradients are sampled at the gradient raster time up to the "
        "last gradient point. When there are more than "
        f"{_PNS_MAX_POINTS} samples, each lane draws the maximum of each run of samples. "
        f"{zoom_note}The model can be inaccurate, and the scanner's own stimulation monitor "
        "decides: record the PNS level that the scanner reports.</p>"
    )
    return status + source + table + controls + chart + note
