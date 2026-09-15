"""HTML review report for a Pulseq sequence: diagram, timing check, gradient spectrum,
PNS prediction and RF pulse profiles.

`seq-report NAME [OUTPUT]` builds a sequence from this package, runs the
pypulseq timing check, and writes one self-contained HTML file. The diagram
is inline SVG, drawn by an inline script, with a hover crosshair.
"""

import argparse
import html
import json
import math
from collections.abc import Callable
from functools import partial
from importlib.metadata import version
from pathlib import Path

import numpy as np
import pypulseq as pp

from vb_pulseq import grad_spectrum, pns, rf_profiles, spin_echo
from vb_pulseq.column import ColumnAxis, column_cross_section
from vb_pulseq.rf_exposure import rf_exposure

GAMMA = 42.576e6  # Hz/T
MAX_BLOCK_ROWS = 500

SEQUENCES: dict[str, Callable[[], pp.Sequence]] = {
    f"vb-spin-echo-{name.replace('_', '-')}": partial(spin_echo.build_sequence, params)
    for name, params in spin_echo.VARIANTS.items()
}


def timing_errors(seq: pp.Sequence) -> list[dict]:
    """Errors from `Sequence.check_timing`, one dict for each."""
    ok, report = seq.check_timing()
    errors = [dict(vars(r)) if hasattr(r, "__dict__") else {"message": str(r)} for r in report]
    if not ok and not errors:
        errors = [{"error_type": "TIMING_CHECK_FAILED"}]
    return errors


def _gradient_points(g, t0: float) -> tuple[np.ndarray, np.ndarray]:
    """Corner or sample times (s) and amplitudes (mT/m) of one gradient event."""
    if g.type == "trap":
        t = t0 + g.delay + np.cumsum([0.0, g.rise_time, g.flat_time, g.fall_time])
        amp = np.array([0.0, g.amplitude, g.amplitude, 0.0])
    else:
        t = t0 + g.delay + np.asarray(g.tt, dtype=float)
        amp = np.asarray(g.waveform, dtype=float)
        if hasattr(g, "first") and hasattr(g, "shape_dur"):
            t = np.concatenate([[t0 + g.delay], t, [t0 + g.delay + g.shape_dur]])
            amp = np.concatenate([[g.first], amp, [g.last]])
    return t, amp / GAMMA * 1e3


def _points(t_s, values, digits: int = 4) -> list[list[float]]:
    return [[round(float(t) * 1e3, 4), round(float(v), digits)] for t, v in zip(t_s, values)]


def _fmt(v: float) -> str:
    return f"{v:.3g}".replace("-", "−")


def _value_lane(lane_id, title, unit, color, segments, symmetric, has_events, fill=0.0):
    values = [abs(v) for seg in segments for _, v in seg]
    peak = max(values, default=0.0)
    if peak == 0.0:
        domain, ticks, labels = [-1.0, 1.0], [0.0], ["0"]
    elif symmetric:
        domain, ticks, labels = (
            [-1.1 * peak, 1.1 * peak],
            [-peak, 0.0, peak],
            [
                _fmt(-peak),
                "0",
                _fmt(peak),
            ],
        )
    else:
        domain, ticks, labels = [0.0, 1.1 * peak], [0.0, peak], ["0", _fmt(peak)]
    return {
        "id": lane_id,
        "title": title,
        "unit": unit,
        "color": color,
        "kind": "line",
        "segments": segments,
        "domain": domain,
        "ticks": ticks,
        "tick_labels": labels,
        "empty": not has_events,
        "fill": fill,
    }


def sequence_data(seq: pp.Sequence) -> dict:
    """Waveforms, ADC windows and the block table, in ms, µT, rad and mT/m."""
    grads: dict[str, list] = {"gx": [], "gy": [], "gz": []}
    rf_mag: list = []
    rf_phase: list = []
    adc_windows: list = []
    blocks: list = []

    t = 0.0
    for block_id in seq.block_events:
        block = seq.get_block(block_id)
        duration = seq.block_durations[block_id]
        events = []

        rf = getattr(block, "rf", None)
        if rf is not None:
            rt = np.asarray(rf.t, dtype=float)
            signal = np.asarray(rf.signal, dtype=complex)
            mag = np.abs(signal) / GAMMA * 1e6
            phase = np.angle(
                signal * np.exp(1j * (rf.phase_offset + 2 * np.pi * rf.freq_offset * rt))
            )
            start = t + rf.delay
            rf_mag.append(
                _points(
                    np.concatenate([[start], start + rt, [start + rt[-1]]]),
                    np.concatenate([[0.0], mag, [0.0]]),
                )
            )
            keep = mag > 0.01 * mag.max() if mag.max() > 0 else np.zeros_like(mag, bool)
            rf_phase.append(_points(start + rt[keep], phase[keep], digits=3))
            use = getattr(rf, "use", "")
            events.append(f"RF ({use})" if use else "RF")

        for axis, parts in grads.items():
            g = getattr(block, axis, None)
            if g is not None:
                gt, amp = _gradient_points(g, t)
                parts.append(_points(gt, amp))
                events.append(f"G{axis[1]} {g.type}")

        adc = getattr(block, "adc", None)
        if adc is not None:
            a0 = t + adc.delay
            adc_windows.append(
                [round(a0 * 1e3, 4), round((a0 + adc.num_samples * adc.dwell) * 1e3, 4)]
            )
            events.append(f"ADC {adc.num_samples} × {adc.dwell * 1e6:g} µs")

        blocks.append(
            {
                "block": int(block_id),
                "start_ms": round(t * 1e3, 4),
                "duration_ms": round(duration * 1e3, 4),
                "events": ", ".join(events) or "delay",
            }
        )
        t += duration

    duration_ms = round(t * 1e3, 4)

    def joined(parts: list) -> list:
        # One zero-padded segment across the whole sequence.
        return [[[0.0, 0.0], *[p for part in parts for p in part], [duration_ms, 0.0]]]

    lanes = [
        _value_lane(
            "rf_mag",
            "RF |B1|",
            "µT",
            "rf",
            joined(rf_mag),
            symmetric=False,
            has_events=bool(rf_mag),
        ),
        {
            **_value_lane(
                "rf_phase",
                "RF phase",
                "rad",
                "rf",
                rf_phase,
                symmetric=True,
                has_events=bool(rf_phase),
            ),
            "domain": [-1.1 * math.pi, 1.1 * math.pi],
            "ticks": [-math.pi, 0.0, math.pi],
            "tick_labels": ["−π", "0", "π"],
            "fill": None,
        },
        {
            "id": "adc",
            "title": "ADC",
            "unit": "",
            "color": "adc",
            "kind": "gate",
            "windows": adc_windows,
            "domain": [0.0, 1.25],
            "ticks": [0.0, 1.0],
            "tick_labels": ["off", "on"],
            "empty": not adc_windows,
        },
    ]
    for axis, parts in grads.items():
        lanes.append(
            _value_lane(
                axis,
                f"G{axis[1]}",
                "mT/m",
                axis,
                joined(parts),
                symmetric=True,
                has_events=bool(parts),
            )
        )

    first_adc_window_ms = min(duration_ms, 1.1 * adc_windows[0][1]) if adc_windows else duration_ms
    return {
        "duration_ms": duration_ms,
        "first_adc_window_ms": round(first_adc_window_ms, 4),
        "lanes": lanes,
        "blocks": blocks,
    }


def _timing_html(errors: list[dict]) -> str:
    if not errors:
        return (
            '<p class="status good"><span aria-hidden="true">✓</span> '
            "Timing check passed: pypulseq reported no errors.</p>"
        )
    head = (
        f'<p class="status bad"><span aria-hidden="true">✕</span> '
        f"Timing check failed: {len(errors)} error{'s' if len(errors) != 1 else ''}.</p>"
    )
    main_keys = ("block", "event", "field", "error_type", "value", "message")
    rows = []
    for e in errors:
        limits = ", ".join(
            f"{k} = {v:g}" if isinstance(v, float) else f"{k} = {v}"
            for k, v in e.items()
            if k not in main_keys
        )
        value = e.get("value", "")
        cells = [
            e.get("block", ""),
            e.get("event", ""),
            e.get("field", ""),
            e.get("error_type", e.get("message", "")),
            f"{value:g}" if isinstance(value, float) else value,
            limits,
        ]
        rows.append("<tr>" + "".join(f"<td>{html.escape(str(c))}</td>" for c in cells) + "</tr>")
    return (
        head + '<div class="scroll"><table><thead><tr><th>Block</th><th>Event</th><th>Field</th>'
        "<th>Error</th><th>Value (s)</th><th>Limits (s)</th></tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table></div>"
    )


def _table(headers: list[str], rows: list[list]) -> str:
    head = "".join(f"<th>{html.escape(h)}</th>" for h in headers)
    body = "".join(
        "<tr>" + "".join(f"<td>{html.escape(str(c))}</td>" for c in row) + "</tr>" for row in rows
    )
    return f'<div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


# Fixed lane display specs for RF pulse profiles: title, unit, domain, ticks, tick_labels.
_PULSE_LANES = {
    "mxy_abs": ("|Mxy|", "", [0.0, 1.1], [0.0, 0.5, 1.0], ["0", "0.5", "1"]),
    "mz": ("Mz", "", [-1.1, 1.1], [-1.0, 0.0, 1.0], ["−1", "0", "1"]),
    "phase": (
        "Phase after rephaser",
        "rad",
        [-1.1 * math.pi, 1.1 * math.pi],
        [-math.pi, 0.0, math.pi],
        ["−π", "0", "π"],
    ),
    "beta_sq": ("|β|²", "", [0.0, 1.1], [0.0, 0.5, 1.0], ["0", "0.5", "1"]),
}
_PULSE_LANE_ORDER = {
    "excitation": ("mxy_abs", "mz", "phase"),
    "refocusing": ("beta_sq",),
}
_DEFAULT_PULSE_LANE_ORDER = ("mxy_abs", "mz")
_AXIS_COLOR = {"x": "gx", "y": "gy", "z": "gz"}
_PHASE_MIN_FRACTION = 0.1  # the phase is drawn where |Mxy| is at least this of its maximum

_PULSE_TABLE_HEADERS = [
    "Blocks",
    "Use",
    "Axis",
    "Flip (°)",
    "Peak B1 (µT)",
    "RF energy (µT²·ms)",
    "W (mm)",
    "FWHM (mm)",
    "Edge 10–90% (mm)",
    "Passband ripple",
    "Stopband level",
    "Residual phase (rad)",
    "Center phase (rad)",
    "Notes",
]


def _pulse_lane(lane_id: str, x_mm: np.ndarray, values: np.ndarray, color: str, keep=None) -> dict:
    """One profile lane. With `keep` (a boolean array), only the kept points are drawn,
    as continuous segments."""
    title, unit, domain, ticks, tick_labels = _PULSE_LANES[lane_id]
    points = [[round(float(xv), 4), round(float(v), 4)] for xv, v in zip(x_mm, values)]
    if keep is None:
        segments = [points]
    else:
        segments, current = [], []
        for point, kept in zip(points, keep):
            if kept:
                current.append(point)
            elif current:
                segments.append(current)
                current = []
        if current:
            segments.append(current)
    return {
        "id": lane_id,
        "title": title,
        "unit": unit,
        "color": color,
        "kind": "line",
        "segments": segments,
        "domain": domain,
        "ticks": ticks,
        "tick_labels": tick_labels,
        "empty": False,
        "fill": None,
    }


def pulse_profile_data(seq: pp.Sequence) -> list[dict]:
    """Table numbers and chart lanes for each unique RF pulse (`rf_profiles.pulse_profiles`),
    in that order. `x` is given in mm; other values keep their `rf_profiles` units."""
    out = []
    for p in rf_profiles.pulse_profiles(seq):
        lanes: list[dict] = []
        metrics: dict = {}
        if p.reason is None:
            color = _AXIS_COLOR[p.axis]
            x_mm = p.x_m * 1e3
            order = _PULSE_LANE_ORDER.get(p.use, _DEFAULT_PULSE_LANE_ORDER)
            keep = None
            if "mxy_abs" in p.profiles:
                mxy = p.profiles["mxy_abs"]
                keep = mxy >= _PHASE_MIN_FRACTION * mxy.max()
            lanes = [
                _pulse_lane(
                    lane_id, x_mm, p.profiles[lane_id], color, keep if lane_id == "phase" else None
                )
                for lane_id in order
            ]
            metrics = {
                "fwhm_mm": round(p.metrics["fwhm_m"] * 1e3, 4),
                "edge_width_mm": round(p.metrics["edge_width_m"] * 1e3, 4),
            }
            for key in (
                "passband_ripple",
                "stopband_level",
                "residual_phase_rad",
                "center_phase_rad",
            ):
                if key in p.metrics:
                    metrics[key] = round(p.metrics[key], 4)
        out.append(
            {
                "blocks": list(p.blocks),
                "use": p.use,
                "axis": p.axis,
                "reason": p.reason,
                "notes": list(p.notes),
                "flip_deg": round(p.flip_deg, 4),
                "peak_b1_ut": round(p.peak_b1_ut, 4),
                "energy_ut2_ms": round(p.energy_ut2_ms, 4),
                "nominal_mm": round(p.nominal_m * 1e3, 4) if p.nominal_m is not None else None,
                "lanes": lanes,
                "metrics": metrics,
            }
        )
    return out


def _blocks_cell(blocks: list[int]) -> str:
    shown = ", ".join(str(b) for b in blocks[:4])
    if len(blocks) > 4:
        shown += f" … ({len(blocks)} blocks)"
    return shown


def _pulse_table_rows(pulses: list[dict]) -> list[list]:
    rows = []
    for p in pulses:
        m = p["metrics"]
        notes = "; ".join(s for s in [p["reason"], *p["notes"]] if s)
        rows.append(
            [
                _blocks_cell(p["blocks"]),
                p["use"] or "—",
                f"G{p['axis']}" if p["axis"] else "—",
                f"{p['flip_deg']:.1f}",
                _fmt(p["peak_b1_ut"]),
                _fmt(p["energy_ut2_ms"]),
                f"{p['nominal_mm']:g}" if p["nominal_mm"] is not None else "—",
                f"{m['fwhm_mm']:.2f}" if "fwhm_mm" in m else "—",
                f"{m['edge_width_mm']:.2f}" if "edge_width_mm" in m else "—",
                _fmt(m["passband_ripple"]) if "passband_ripple" in m else "—",
                _fmt(m["stopband_level"]) if "stopband_level" in m else "—",
                f"{m['residual_phase_rad']:.3f}" if "residual_phase_rad" in m else "—",
                _fmt(m["center_phase_rad"]) if "center_phase_rad" in m else "—",
                notes,
            ]
        )
    return rows


def _pulse_chart_html(index: int, item: dict) -> str:
    """The heading and chart container for one pulse. Call only when it has lanes."""
    lane_titles = ", ".join(lane["title"] for lane in item["lanes"])
    axis_label = f"G{item['axis']}" if item["axis"] else ""
    heading = f"Pulse {index + 1}: {item['use']}, {axis_label}"
    aria = (
        f"Pulse {index + 1} ({item['use']}) profile: {lane_titles} "
        f"against position along {axis_label}"
    )
    return (
        '<div class="pulse-block">'
        f"<h3>{html.escape(heading)}</h3>"
        f'<div class="chart" id="pulse-chart-{index}">'
        f'<svg id="pulse-diagram-{index}" tabindex="0" role="img" '
        f'aria-label="{html.escape(aria)}"></svg>'
        f'<div class="tip" id="pulse-tip-{index}" hidden></div>'
        "</div></div>"
    )


def _column_axis_json(a: ColumnAxis) -> dict:
    return {
        "axis": a.axis,
        "blocks": list(a.blocks),
        "x_mm": [round(float(v) * 1e3, 4) for v in a.x_m],
        "profile": [round(float(v), 4) for v in a.profile],
        "fwhm_mm": round(a.fwhm_m * 1e3, 4),
        "edge_width_mm": round(a.edge_width_m * 1e3, 4),
    }


def column_data(seq: pp.Sequence) -> dict:
    """Column cross-section (`column.column_cross_section`) as JSON-ready data, in mm."""
    cs = column_cross_section(seq)
    if cs.reason is not None:
        return {
            "reason": cs.reason,
            "nominal_mm": round(cs.nominal_m * 1e3, 4) if cs.nominal_m is not None else None,
            "excitation": None,
            "refocusing": None,
            "half_width_mm": None,
            "signal_fraction": None,
            "center_signal": None,
        }
    return {
        "reason": None,
        "nominal_mm": round(cs.nominal_m * 1e3, 4),
        "excitation": _column_axis_json(cs.excitation),
        "refocusing": _column_axis_json(cs.refocusing),
        "half_width_mm": round(cs.half_width_m * 1e3, 4),
        "signal_fraction": round(cs.signal_fraction, 4),
        "center_signal": round(cs.center_signal, 4),
    }


def _column_table_rows(column: dict) -> list[list]:
    nominal_mm = column["nominal_mm"]
    rows = []
    for key, use in (("excitation", "excitation"), ("refocusing", "refocusing")):
        a = column[key]
        rows.append(
            [
                f"G{a['axis']}",
                use,
                _blocks_cell(a["blocks"]),
                f"{nominal_mm:g}",
                f"{a['fwhm_mm']:.2f}",
                f"{a['edge_width_mm']:.2f}",
            ]
        )
    return rows


def _column_html(column: dict) -> str:
    """The body of the "Column cross-section" card: the tables, the map and its
    explanation, or a note that there is no cross-section."""
    if column["reason"] is not None:
        return f'<p class="muted">No column cross-section: {html.escape(column["reason"])}.</p>'

    table = _table(
        ["Axis", "Pulse", "Blocks", "W (mm)", "FWHM (mm)", "Edge 10–90% (mm)"],
        _column_table_rows(column),
    )
    half_width_mm = column["half_width_mm"]
    summary = _table(
        ["Quantity", "Value"],
        [
            ["Signal fraction inside W × W", f"{column['signal_fraction']:.3f}"],
            ["Signal at the center", f"{column['center_signal']:.3f}"],
            ["Simulated area (mm)", f"±{half_width_mm:g} × ±{half_width_mm:g}"],
        ],
    )
    exc, ref = column["excitation"], column["refocusing"]
    aria = (
        f"Column cross-section map: excitation |Mxy| along G{exc['axis']} "
        f"(FWHM {exc['fwhm_mm']:.2f} mm) times refocusing |β|² along G{ref['axis']} "
        f"(FWHM {ref['fwhm_mm']:.2f} mm); signal fraction {column['signal_fraction']:.3f} "
        "inside W × W."
    )
    chart = (
        '<div class="chart" id="column-chart">'
        '<canvas id="column-canvas"></canvas>'
        f'<svg id="column-axes" tabindex="0" role="img" aria-label="{html.escape(aria)}"></svg>'
        '<div class="tip" id="column-tip" hidden></div>'
        "</div>"
    )
    note = (
        '<p class="muted">The map is the product of the excitation |Mxy| profile and the '
        "refocusing |β|² profile from the RF pulse profiles card. The dashed square is "
        "W × W, from the SliceThickness definition. The signal fraction is the signal "
        "inside the square divided by the signal in the simulated area. The horizontal "
        "axis is the refocusing pulse's select axis; the vertical axis is the excitation "
        "pulse's select axis.</p>"
    )
    return table + summary + chart + note


_SPECTRUM_UNIT = "mT/m/√Hz"
_SPECTRUM_DB_FLOOR = -80  # the lowest value drawn on the spectrum's dB scale


def _sig(v: float) -> float:
    return float(f"{v:.4g}")


def spectrum_data(seq: pp.Sequence) -> dict:
    """Gradient spectrum (`grad_spectrum.gradient_spectrum`) as JSON-ready data, in Hz and
    mT/m/√Hz. All lanes share the RSS lane's value range."""
    s = grad_spectrum.gradient_spectrum(seq)
    out = {
        "reason": s.reason,
        "max_frequency_hz": grad_spectrum.MAX_FREQUENCY_HZ,
        "db_floor": _SPECTRUM_DB_FLOOR,
        "resonances": [
            {"frequency_hz": r.frequency_hz, "bandwidth_hz": r.bandwidth_hz} for r in s.resonances
        ],
        "lanes": [],
        "bands": [],
    }
    if s.reason is not None:
        return out

    peak = float(s.rss.max())
    if peak > 0:
        domain, ticks, labels = [0.0, 1.1 * peak], [0.0, peak], ["0", _fmt(peak)]
    else:
        domain, ticks, labels = [0.0, 1.0], [0.0], ["0"]
    series = [(f"g{a}", f"G{a}", _AXIS_COLOR[a], s.axes[a]) for a in "xyz"]
    series.append(("rss", "RSS", "ink-2", s.rss))
    out["lanes"] = [
        {
            "id": lane_id,
            "title": title,
            "unit": _SPECTRUM_UNIT,
            "color": color,
            "kind": "line",
            "segments": [
                [[round(float(f), 3), _sig(float(v))] for f, v in zip(s.frequency_hz, values)]
            ],
            "domain": domain,
            "ticks": ticks,
            "tick_labels": labels,
            "empty": False,
            "fill": None,
        }
        for lane_id, title, color, values in series
    ]
    out["bands"] = [
        {
            "low_hz": b.resonance.low_hz,
            "high_hz": b.resonance.high_hz,
            "peak": _sig(b.peak),
            "peak_frequency_hz": round(b.frequency_hz, 3),
            "relative": round(b.relative, 4),
        }
        for b in s.band_peaks
    ]
    return out


def _spectrum_html(spectrum: dict) -> str:
    """The body of the "Gradient spectrum" card: the band table, the chart and its
    explanation, or a note that there is no spectrum."""
    if spectrum["reason"] is not None:
        return f'<p class="muted">No gradient spectrum: {html.escape(spectrum["reason"])}.</p>'

    table = _table(
        [
            "Prisma forbidden band (Hz)",
            f"Largest RSS in band ({_SPECTRUM_UNIT})",
            "At (Hz)",
            "Relative to spectrum peak",
        ],
        [
            [
                f"{b['low_hz']:g}–{b['high_hz']:g}",
                _fmt(b["peak"]),
                f"{b['peak_frequency_hz']:.0f}",
                f"{b['relative']:.3f}",
            ]
            for b in spectrum["bands"]
        ],
    )
    bands = ", ".join(f"{b['low_hz']:g}–{b['high_hz']:g} Hz" for b in spectrum["bands"])
    controls = (
        '<div class="controls" role="group" aria-label="Spectrum scale">'
        '<button type="button" data-scale="linear" aria-pressed="true">Linear</button>'
        '<button type="button" data-scale="db" aria-pressed="false">dB</button>'
        "</div>"
    )
    chart = (
        '<div class="chart" id="spectrum-chart">'
        '<svg id="spectrum-diagram" tabindex="0" role="img" aria-label="'
        + html.escape(
            f"Gradient spectrum: Gx, Gy, Gz and RSS against frequency, 0 to "
            f"{spectrum['max_frequency_hz']:g} Hz, with the Prisma forbidden bands {bands} shaded"
        )
        + '"></svg><div class="tip" id="spectrum-tip" hidden></div></div>'
    )
    window_ms = grad_spectrum.WINDOW_S * 1e3
    note = (
        '<p class="muted">The spectra use the method of pypulseq '
        f"<code>calculate_gradient_spectrum</code> over the whole sequence: {window_ms:g} ms "
        "Hann windows with 50% overlap, the magnitude spectrum (amplitude spectral density) of "
        "each window, and the maximum over windows. The gradients are padded with half a window "
        "of zeros at each end. RSS is the root-sum-of-squares of the three axes in each window. "
        "A band's largest value can be at its edge, from the tail of lower-frequency content. The red "
        "bands are the acoustic resonances of the MAGNETOM Prisma gradient coil (AS82): "
        "590 ± 50 Hz and 1140 ± 110 Hz. These are published values, not read from a scanner; "
        "check them against the gradient .asc file of the scanner you use. On the dB scale, "
        "each value is 20 log10 of its ratio to the largest RSS value, and values below "
        f"{_fmt(_SPECTRUM_DB_FLOOR)} dB are drawn at {_fmt(_SPECTRUM_DB_FLOOR)} dB.</p>"
    )
    return table + controls + chart + note


def rf_exposure_data(seq: pp.Sequence) -> dict:
    """RF exposure (`rf_exposure.rf_exposure`) as JSON-ready data, in ms and µT."""
    e = rf_exposure(seq)
    return {
        "duration_ms": round(e.duration_s * 1e3, 4),
        "num_pulses": e.num_pulses,
        "peak_b1_ut": round(e.peak_b1_ut, 4),
        "peak_block": e.peak_block,
        "energy_ut2_ms": round(e.energy_ut2_s * 1e3, 4),
        "b1rms_ut": round(e.b1rms_ut, 4),
        "window_s": e.window_s,
        "b1rms_window_ut": round(e.b1rms_window_ut, 4),
    }


def _rf_exposure_html(exposure: dict) -> str:
    """The body of the "RF exposure" card: the table and its explanation, or a note that
    the sequence has no RF pulses."""
    if exposure["num_pulses"] == 0:
        return '<p class="muted">No RF pulses.</p>'
    table = _table(
        ["Quantity", "Value"],
        [
            ["RF pulses", exposure["num_pulses"]],
            ["Peak B1 (µT)", f"{exposure['peak_b1_ut']:.2f} (block {exposure['peak_block']})"],
            ["∫B1² dt over the sequence (µT²·ms)", f"{exposure['energy_ut2_ms']:.1f}"],
            ["Sequence duration (ms)", f"{exposure['duration_ms']:g}"],
            ["B1+rms, sequence repeated (µT)", f"{exposure['b1rms_ut']:.3f}"],
            [
                f"B1+rms, highest {exposure['window_s']:g} s window (µT)",
                f"{exposure['b1rms_window_ut']:.3f}",
            ],
        ],
    )
    note = (
        '<p class="muted">B1 comes from the RF amplitudes in the sequence, for the flip angles '
        "as written; the scanner scales them with the transmitter calibration. B1+rms treats "
        "the sequence as one period that repeats, for example one TR, so a window can include "
        "the end of one repetition and the start of the next. SAR in W/kg depends on the "
        "patient and the transmit coil, and the scanner computes it: compare B1+rms with the "
        "value that the scanner predicts.</p>"
    )
    return table + note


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


def _pns_lane(lane_id: str, title: str, color: str, top: float, t, values) -> dict:
    return {
        "id": lane_id,
        "title": title,
        "unit": "%",
        "color": color,
        "kind": "line",
        "segments": [_points(t, values, digits=2)],
        "domain": [0.0, top],
        "ticks": [0.0, 100.0],
        "tick_labels": ["0", "100"],
        "empty": False,
        "fill": None,
    }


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


def render_report(
    seq: pp.Sequence, title: str, gradient_asc: str | Path | None = None
) -> tuple[str, list[dict]]:
    """The report HTML, and the timing errors it lists."""
    errors = timing_errors(seq)
    data = sequence_data(seq)
    data["spectrum"] = spectrum_data(seq)
    data["pns"] = pns_data(seq, gradient_asc)
    data["pulses"] = pulse_profile_data(seq)
    data["column"] = column_data(seq)
    blocks = data["blocks"]
    block_note = (
        f'<p class="muted">First {MAX_BLOCK_ROWS} of {len(blocks)} blocks.</p>'
        if len(blocks) > MAX_BLOCK_ROWS
        else ""
    )
    block_table = _table(
        ["Block", "Start (ms)", "Duration (ms)", "Events"],
        [
            [b["block"], f"{b['start_ms']:g}", f"{b['duration_ms']:g}", b["events"]]
            for b in blocks[:MAX_BLOCK_ROWS]
        ],
    )
    definitions = _table(
        ["Definition", "Value"],
        [
            [k, " ".join(map(str, v)) if isinstance(v, (list, tuple)) else v]
            for k, v in seq.definitions.items()
        ],
    )
    pulse_table = _table(_PULSE_TABLE_HEADERS, _pulse_table_rows(data["pulses"]))
    pulse_charts = "".join(
        _pulse_chart_html(i, p) for i, p in enumerate(data["pulses"]) if p["lanes"]
    )
    column_html = _column_html(data["column"])
    exposure_html = _rf_exposure_html(rf_exposure_data(seq))
    subtitle = (
        f"Duration {data['duration_ms']:g} ms · {len(blocks)} blocks · "
        f"pypulseq {version('pypulseq')}"
    )
    peak_tr = data["pns"]["peak_tr_ms"]
    peak_tr_button = (
        '\n<button type="button" data-view="peak-tr" aria-pressed="false">'
        f"TR with the highest PNS ({peak_tr[0]:g}–{peak_tr[1]:g} ms)</button>"
        if peak_tr is not None
        else ""
    )
    payload = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
    page = (
        _TEMPLATE.replace("__TITLE__", html.escape(title))
        .replace("__SUBTITLE__", html.escape(subtitle))
        .replace("__TIMING__", _timing_html(errors))
        .replace("__RF_EXPOSURE__", exposure_html)
        .replace("__FIRST_ADC_MS__", f"{data['first_adc_window_ms']:.3g}")
        .replace("__FULL_MS__", f"{data['duration_ms']:g}")
        .replace("__PEAK_TR_BUTTON__", peak_tr_button)
        .replace("__SPECTRUM__", _spectrum_html(data["spectrum"]))
        .replace("__PNS__", _pns_html(data["pns"]))
        .replace("__DEFINITIONS__", definitions)
        .replace("__PULSE_TABLE__", pulse_table)
        .replace("__PULSE_CHARTS__", pulse_charts)
        .replace("__COLUMN__", column_html)
        .replace("__BLOCK_NOTE__", block_note)
        .replace("__BLOCKS__", block_table)
        .replace("__JS__", _SCRIPT)
        .replace("__DATA__", payload)
    )
    return page, errors


def write_report(
    seq: pp.Sequence, path: Path | str, title: str, gradient_asc: str | Path | None = None
) -> list[dict]:
    """Write the report to `path`. Returns the timing errors. `gradient_asc` is the
    scanner's gradient .asc file for the PNS prediction, or None for the example hardware."""
    page, errors = render_report(seq, title, gradient_asc)
    Path(path).write_text(page, encoding="utf-8")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Write an HTML review report (diagram and timing check) for a sequence."
    )
    parser.add_argument("sequence", choices=sorted(SEQUENCES))
    parser.add_argument("output", nargs="?", help="default: <sequence>.report.html")
    parser.add_argument(
        "--gradient-asc",
        type=Path,
        metavar="PATH",
        help="the scanner's gradient .asc file for the PNS prediction "
        "(default: pypulseq's example hardware, not a real scanner)",
    )
    args = parser.parse_args(argv)

    out = Path(args.output or f"{args.sequence}.report.html")
    errors = write_report(
        SEQUENCES[args.sequence](), out, title=args.sequence, gradient_asc=args.gradient_asc
    )
    status = "passed" if not errors else f"failed with {len(errors)} errors"
    print(f"Wrote {out} (timing check {status})")
    return 1 if errors else 0


_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__ sequence report</title>
<style>
:root {
  color-scheme: light;
  --page: #f9f9f7; --surface: #fcfcfb; --ink: #0b0b0b; --ink-2: #52514e; --muted: #898781;
  --grid: #e1e0d9; --axis: #c3c2b7; --border: rgba(11, 11, 11, 0.10);
  --good: #006300; --critical: #d03b3b;
  --rf: #2a78d6; --adc: #eb6834; --gx: #1baf7a; --gy: #eda100; --gz: #e87ba4;
  --col-seq-0: #86b6ef; --col-seq-1: #5598e7; --col-seq-2: #2a78d6; --col-seq-3: #1c5cab;
}
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    color-scheme: dark;
    --page: #0d0d0d; --surface: #1a1a19; --ink: #ffffff; --ink-2: #c3c2b7; --muted: #898781;
    --grid: #2c2c2a; --axis: #383835; --border: rgba(255, 255, 255, 0.10);
    --good: #0ca30c; --critical: #d03b3b;
    --rf: #3987e5; --adc: #d95926; --gx: #199e70; --gy: #c98500; --gz: #d55181;
    --col-seq-0: #1c5cab; --col-seq-1: #2a78d6; --col-seq-2: #5598e7; --col-seq-3: #86b6ef;
  }
}
:root[data-theme="dark"] {
  color-scheme: dark;
  --page: #0d0d0d; --surface: #1a1a19; --ink: #ffffff; --ink-2: #c3c2b7; --muted: #898781;
  --grid: #2c2c2a; --axis: #383835; --border: rgba(255, 255, 255, 0.10);
  --good: #0ca30c; --critical: #d03b3b;
  --rf: #3987e5; --adc: #d95926; --gx: #199e70; --gy: #c98500; --gz: #d55181;
  --col-seq-0: #1c5cab; --col-seq-1: #2a78d6; --col-seq-2: #5598e7; --col-seq-3: #86b6ef;
}
body { margin: 0; background: var(--page); color: var(--ink);
  font: 14px/1.45 system-ui, -apple-system, "Segoe UI", sans-serif; }
main { max-width: 1040px; margin: 0 auto; padding: 24px 20px 48px; }
h1 { font-size: 22px; margin: 0 0 4px; }
h2 { font-size: 15px; margin: 0 0 10px; }
.sub { color: var(--ink-2); margin: 0 0 20px; }
.card { background: var(--surface); border: 1px solid var(--border); border-radius: 10px;
  padding: 16px 18px; margin-bottom: 16px; }
.status { font-weight: 600; margin: 0 0 8px; }
.status.good { color: var(--good); }
.status.bad { color: var(--critical); }
.scroll { overflow-x: auto; }
table { border-collapse: collapse; width: 100%; font-variant-numeric: tabular-nums; }
th, td { text-align: left; padding: 5px 12px 5px 0; border-bottom: 1px solid var(--grid);
  vertical-align: top; }
th { color: var(--ink-2); font-weight: 600; }
.controls { display: flex; gap: 8px; margin-bottom: 10px; flex-wrap: wrap; }
button { font: inherit; padding: 4px 10px; border-radius: 6px; border: 1px solid var(--axis);
  background: transparent; color: var(--ink); cursor: pointer; }
button[aria-pressed="true"] { background: var(--ink); color: var(--surface); border-color: var(--ink); }
.chart { position: relative; }
.chart svg { display: block; width: 100%; height: auto; }
.chart svg:focus-visible { outline: 2px solid var(--rf); outline-offset: 2px; }
.chart .lbl { fill: var(--ink-2); font-size: 12px; font-weight: 600; }
.chart .tick { fill: var(--muted); font-size: 11px; font-variant-numeric: tabular-nums; }
.chart .grid { stroke: var(--grid); stroke-width: 1; }
.chart .base { stroke: var(--axis); stroke-width: 1; }
.chart .trace { fill: none; stroke-width: 2; stroke-linejoin: round; stroke-linecap: round; }
.chart .cross { stroke: var(--ink-2); stroke-width: 1; }
.tip { position: absolute; top: 8px; pointer-events: none; background: var(--surface);
  border: 1px solid var(--border); border-radius: 8px; padding: 8px 10px; font-size: 12px;
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.12); font-variant-numeric: tabular-nums;
  white-space: nowrap; }
.tip[hidden] { display: none; }
.tip .t { font-weight: 600; margin-bottom: 4px; }
.tip .row { display: flex; justify-content: space-between; gap: 16px; }
.tip .key { display: inline-block; width: 10px; height: 2px; margin-right: 6px;
  vertical-align: middle; }
.muted { color: var(--muted); }
#pulse-profiles .pulse-block { margin-top: 20px; }
#pulse-profiles h3 { font-size: 13px; font-weight: 600; margin: 0 0 8px; color: var(--ink-2); }
details summary { cursor: pointer; font-weight: 600; }
#column-cross-section table { margin-bottom: 16px; }
#column-chart { aspect-ratio: 570 / 580; max-width: 620px; width: 100%; margin: 12px auto 0; }
#column-canvas { position: absolute; }
#column-axes { position: absolute; inset: 0; width: 100%; height: 100%; }
.chart .nominal { fill: none; stroke: var(--axis); stroke-width: 1.5; stroke-dasharray: 5,4; }
</style>
</head>
<body>
<main>
<h1>__TITLE__</h1>
<p class="sub">__SUBTITLE__</p>

<section class="card">
<h2>Timing check</h2>
__TIMING__
</section>

<section class="card" id="rf-exposure">
<h2>RF exposure</h2>
__RF_EXPOSURE__
</section>

<section class="card">
<h2>Sequence diagram</h2>
<div class="controls" role="group" aria-label="Time window">
<button type="button" data-view="first-adc" aria-pressed="true">First ADC (0–__FIRST_ADC_MS__ ms)</button>
<button type="button" data-view="full" aria-pressed="false">Full sequence (0–__FULL_MS__ ms)</button>__PEAK_TR_BUTTON__
</div>
<div class="chart" id="chart">
<svg id="diagram" tabindex="0" role="img"
  aria-label="Sequence diagram: RF magnitude and phase, ADC, Gx, Gy and Gz against time"></svg>
<div class="tip" id="tip" hidden></div>
</div>
<p class="muted">Hover the diagram, or focus it and use the arrow keys, to read values.
RF phase is drawn where |B1| is above 1% of that pulse's peak.</p>
</section>

<section class="card" id="gradient-spectrum">
<h2>Gradient spectrum</h2>
__SPECTRUM__
</section>

<section class="card" id="pns">
<h2>PNS prediction</h2>
__PNS__
</section>

<section class="card" id="pulse-profiles">
<h2>RF pulse profiles</h2>
__PULSE_TABLE__
<p class="muted">The profiles come from a Bloch (Cayley-Klein) simulation of each unique RF
pulse with its select gradient, at 401 positions over ±2 W, where W is the SliceThickness
definition. They are relative to the slice center; RF frequency and phase offsets are not
simulated. |Mxy| and Mz are for M0 = 1; |β|² is the refocusing profile of a crushed spin
echo. The phase is Mxy after the gradient area from the RF end to the end of the next
block, relative to its phase at the slice center (given as the center phase), so a
rephaser that works leaves it flat at 0. It is drawn where |Mxy| is at least 10% of its
maximum. The shaded band in each
chart is the nominal thickness W, centered on 0.</p>
__PULSE_CHARTS__
</section>

<section class="card" id="column-cross-section">
<h2>Column cross-section</h2>
__COLUMN__
</section>

<section class="card">
<h2>Definitions</h2>
__DEFINITIONS__
</section>

<section class="card">
<details>
<summary>Blocks (table view)</summary>
__BLOCK_NOTE__
__BLOCKS__
</details>
</section>
</main>
<script type="application/json" id="seq-data">__DATA__</script>
<script>
__JS__
</script>
</body>
</html>
"""

_SCRIPT = """
(() => {
  const DATA = JSON.parse(document.getElementById("seq-data").textContent);
  const NS = "http://www.w3.org/2000/svg";
  const W = 960, LEFT = 128, RIGHT = 20, TOP = 10, LANE_H = 64, LANE_GAP = 18, AXIS_H = 38;
  const PLOT_W = W - LEFT - RIGHT;

  const el = (name, attrs, parent) => {
    const node = document.createElementNS(NS, name);
    for (const k in attrs) node.setAttribute(k, attrs[k]);
    parent.appendChild(node);
    return node;
  };
  const text = (attrs, content, parent) => { el("text", attrs, parent).textContent = content; };
  const fmt = v => {
    if (v === null || v === undefined) return "\\u2014";
    if (typeof v === "string") return v;
    if (Math.abs(v) < 5e-4) return "0";
    return Number(v.toPrecision(3)).toString().replace("-", "\\u2212");
  };

  function niceTicks(lo, hi, n) {
    const raw = (hi - lo) / n, p = Math.pow(10, Math.floor(Math.log10(raw)));
    const step = [1, 2, 5, 10].map(m => m * p).find(s => s >= raw);
    const out = [];
    for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-9; v += step) {
      out.push(Number(v.toFixed(9)));
    }
    return out;
  }

  function valueAt(lane, t) {
    if (lane.kind === "gate") {
      return lane.windows.some(([a, b]) => t >= a && t <= b) ? "on" : "off";
    }
    for (const seg of lane.segments) {
      if (seg.length && t >= seg[0][0] && t <= seg[seg.length - 1][0]) {
        let lo = 0, hi = seg.length - 1;
        while (hi - lo > 1) {
          const mid = (lo + hi) >> 1;
          if (seg[mid][0] <= t) lo = mid; else hi = mid;
        }
        const [t0, v0] = seg[lo], [t1, v1] = seg[hi];
        return t1 === t0 ? v1 : v0 + (v1 - v0) * (t - t0) / (t1 - t0);
      }
    }
    return lane.fill;
  }

  // One lane chart: the grid, the x axis, the lanes, the crosshair and tooltip, and
  // arrow-key/Escape navigation. `svg`, `chart` and `tip` are existing DOM elements;
  // `svg` needs a unique id (used to make its clip path id unique on a page with
  // several charts). `bands` is a list of [lo, hi] x ranges, shaded with `bandStyle`.
  // Returns {setView} to change the x-axis window later.
  function laneChart({svg, chart, tip, lanes, xDomain, xLabel, cursorText, bands = [],
                      bandStyle = "fill:var(--ink);fill-opacity:0.05"}) {
    const H = TOP + lanes.length * (LANE_H + LANE_GAP) - LANE_GAP + AXIS_H;
    const PLOT_BOTTOM = H - AXIS_H;
    const clipId = `${svg.id}-clip`;
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);

    let view = xDomain;
    let cursor = null;
    let cross = null;

    const x = t => LEFT + (t - view[0]) / (view[1] - view[0]) * PLOT_W;

    function render() {
      svg.replaceChildren();
      const clip = el("clipPath", {id: clipId}, el("defs", {}, svg));
      el("rect", {x: LEFT, y: 0, width: PLOT_W, height: H}, clip);

      for (const t of niceTicks(view[0], view[1], 8)) {
        el("line", {x1: x(t), x2: x(t), y1: TOP, y2: PLOT_BOTTOM, class: "grid"}, svg);
        text({x: x(t), y: PLOT_BOTTOM + 16, class: "tick", "text-anchor": "middle"}, String(t), svg);
      }
      text({x: LEFT + PLOT_W / 2, y: H - 4, class: "lbl", "text-anchor": "middle"}, xLabel, svg);

      const bg = el("g", {"clip-path": `url(#${clipId})`}, svg);
      for (const [lo, hi] of bands) {
        const x0 = x(lo), x1 = x(hi);
        el("rect", {x: Math.min(x0, x1), y: TOP, width: Math.abs(x1 - x0),
          height: PLOT_BOTTOM - TOP, style: bandStyle}, bg);
      }

      lanes.forEach((lane, i) => {
        const top = TOP + i * (LANE_H + LANE_GAP);
        const [lo, hi] = lane.domain;
        const y = v => top + LANE_H - (v - lo) / (hi - lo) * LANE_H;
        text({x: 0, y: top + LANE_H / 2 - 2, class: "lbl"}, lane.title, svg);
        if (lane.unit) text({x: 0, y: top + LANE_H / 2 + 14, class: "tick"}, lane.unit, svg);
        lane.ticks.forEach((v, k) => {
          el("line", {x1: LEFT, x2: LEFT + PLOT_W, y1: y(v), y2: y(v),
            class: v === 0 ? "base" : "grid"}, svg);
          text({x: LEFT - 8, y: y(v) + 4, class: "tick", "text-anchor": "end"},
            lane.tick_labels[k], svg);
        });
        const g = el("g", {"clip-path": `url(#${clipId})`}, svg);
        const stroke = `stroke:var(--${lane.color})`;
        if (lane.kind === "gate") {
          for (const [a, b] of lane.windows) {
            el("rect", {x: x(a), y: y(1), width: Math.max(x(b) - x(a), 0), height: y(0) - y(1),
              style: `fill:var(--${lane.color});fill-opacity:0.1`}, g);
            el("path", {d: `M${x(a)},${y(0)}V${y(1)}H${x(b)}V${y(0)}`, class: "trace",
              style: stroke}, g);
          }
        } else {
          for (const seg of lane.segments) {
            if (seg.length < 2) continue;
            const d = "M" + seg.map(([t, v]) => `${x(t).toFixed(2)},${y(v).toFixed(2)}`).join("L");
            el("path", {d, class: "trace", style: stroke}, g);
          }
        }
        if (lane.empty) {
          text({x: LEFT + PLOT_W / 2, y: top + LANE_H / 2 - 8, class: "tick",
            "text-anchor": "middle"}, "no events", svg);
        }
      });

      cross = el("line", {y1: TOP, y2: PLOT_BOTTOM, class: "cross", visibility: "hidden"}, svg);
      const hit = el("rect", {x: LEFT, y: TOP, width: PLOT_W, height: PLOT_BOTTOM - TOP,
        fill: "transparent"}, svg);
      hit.addEventListener("pointermove", ev => {
        const r = svg.getBoundingClientRect();
        const px = (ev.clientX - r.left) * W / r.width;
        setCursor(view[0] + (px - LEFT) / PLOT_W * (view[1] - view[0]));
      });
      hit.addEventListener("pointerleave", () => setCursor(null));
      setCursor(cursor);
    }

    function setCursor(t) {
      cursor = t === null ? null : Math.min(view[1], Math.max(view[0], t));
      if (cursor === null) {
        cross.setAttribute("visibility", "hidden");
        tip.hidden = true;
        return;
      }
      const cx = x(cursor);
      cross.setAttribute("x1", cx);
      cross.setAttribute("x2", cx);
      cross.setAttribute("visibility", "visible");

      tip.replaceChildren();
      const head = document.createElement("div");
      head.className = "t";
      head.textContent = cursorText(cursor);
      tip.appendChild(head);
      for (const lane of lanes) {
        const row = document.createElement("div");
        row.className = "row";
        const name = document.createElement("span");
        const key = document.createElement("span");
        key.className = "key";
        key.style.background = `var(--${lane.color})`;
        name.append(key, lane.title);
        const value = document.createElement("span");
        const v = valueAt(lane, cursor);
        value.textContent = lane.unit && typeof v !== "string" && v !== null
          ? `${fmt(v)} ${lane.unit}` : fmt(v);
        row.append(name, value);
        tip.appendChild(row);
      }
      tip.hidden = false;
      const r = svg.getBoundingClientRect(), wrap = chart.getBoundingClientRect();
      const left = cx * r.width / W + (r.left - wrap.left);
      const width = tip.offsetWidth;
      tip.style.left = `${left + 12 + width > wrap.width ? left - 12 - width : left + 12}px`;
    }

    svg.addEventListener("keydown", ev => {
      const step = (view[1] - view[0]) / 100;
      if (ev.key === "ArrowRight" || ev.key === "ArrowLeft") {
        const start = cursor === null ? (view[0] + view[1]) / 2 : cursor;
        setCursor(start + (ev.key === "ArrowRight" ? step : -step));
        ev.preventDefault();
      } else if (ev.key === "Escape") {
        setCursor(null);
      }
    });
    svg.addEventListener("blur", () => setCursor(null));

    render();

    return {
      setView(newView) {
        view = newView;
        cursor = null;
        render();
      },
      // Replace the lanes with the same number of lanes, for example on another scale.
      setLanes(newLanes) {
        lanes = newLanes;
        render();
      },
    };
  }

  const seqChart = laneChart({
    svg: document.getElementById("diagram"),
    chart: document.getElementById("chart"),
    tip: document.getElementById("tip"),
    lanes: DATA.lanes,
    xDomain: [0, DATA.first_adc_window_ms],
    xLabel: "Time (ms)",
    cursorText: v => `t = ${v.toFixed(3)} ms`,
  });

  const seqViews = {
    "first-adc": [0, DATA.first_adc_window_ms],
    full: [0, DATA.duration_ms],
    "peak-tr": DATA.pns.peak_tr_ms,
  };
  for (const button of document.querySelectorAll("[data-view]")) {
    button.addEventListener("click", () => {
      for (const b of document.querySelectorAll("[data-view]")) {
        b.setAttribute("aria-pressed", String(b === button));
      }
      seqChart.setView(seqViews[button.dataset.view]);
    });
  }

  DATA.pulses.forEach((pulse, i) => {
    if (!pulse.lanes.length) return;
    const xs = pulse.lanes[0].segments[0];
    laneChart({
      svg: document.getElementById(`pulse-diagram-${i}`),
      chart: document.getElementById(`pulse-chart-${i}`),
      tip: document.getElementById(`pulse-tip-${i}`),
      lanes: pulse.lanes,
      xDomain: [xs[0][0], xs[xs.length - 1][0]],
      xLabel: `Position along G${pulse.axis} (mm)`,
      cursorText: v => `x = ${v.toFixed(3)} mm`,
      bands: pulse.nominal_mm === null ? [] : [[-pulse.nominal_mm / 2, pulse.nominal_mm / 2]],
    });
  });

  if (DATA.spectrum.reason === null) {
    const bands = DATA.spectrum.resonances.map(
      r => [r.frequency_hz - r.bandwidth_hz / 2, r.frequency_hz + r.bandwidth_hz / 2]);
    // The dB scale: 20 log10 of each value relative to the largest RSS value, with a floor.
    const DB_FLOOR = DATA.spectrum.db_floor;
    const linearLanes = DATA.spectrum.lanes;
    const rssPoints = linearLanes[linearLanes.length - 1].segments[0];
    const peak = Math.max(...rssPoints.map(([, v]) => v));
    const toDb = v => (peak > 0 && v > 0
      ? Math.max(DB_FLOOR, 20 * Math.log10(v / peak)) : DB_FLOOR);
    const dbTicks = [DB_FLOOR, DB_FLOOR / 2, 0];
    const dbLanes = linearLanes.map(lane => ({
      ...lane,
      unit: "dB",
      segments: lane.segments.map(seg => seg.map(([f, v]) => [f, toDb(v)])),
      domain: [DB_FLOOR, 0.05 * -DB_FLOOR],
      ticks: dbTicks,
      tick_labels: dbTicks.map(fmt),
    }));

    const svg = document.getElementById("spectrum-diagram");
    const ariaLabel = svg.getAttribute("aria-label");
    const spectrumChart = laneChart({
      svg,
      chart: document.getElementById("spectrum-chart"),
      tip: document.getElementById("spectrum-tip"),
      lanes: linearLanes,
      xDomain: [0, DATA.spectrum.max_frequency_hz],
      xLabel: "Frequency (Hz)",
      cursorText: f => {
        const band = bands.find(([lo, hi]) => f >= lo && f <= hi);
        return `f = ${f.toFixed(0)} Hz` + (band ? ` \\u00b7 forbidden ${band[0]}\\u2013${band[1]} Hz` : "");
      },
      bands,
      bandStyle: "fill:var(--critical);fill-opacity:0.14",
    });

    for (const button of document.querySelectorAll("[data-scale]")) {
      button.addEventListener("click", () => {
        for (const b of document.querySelectorAll("[data-scale]")) {
          b.setAttribute("aria-pressed", String(b === button));
        }
        const db = button.dataset.scale === "db";
        spectrumChart.setLanes(db ? dbLanes : linearLanes);
        svg.setAttribute("aria-label", db ? `${ariaLabel}, in dB relative to the RSS peak` : ariaLabel);
      });
    }
  }

  if (DATA.pns.reason === null) {
    const pnsChart = laneChart({
      svg: document.getElementById("pns-diagram"),
      chart: document.getElementById("pns-chart"),
      tip: document.getElementById("pns-tip"),
      lanes: DATA.pns.lanes,
      xDomain: [0, DATA.pns.end_ms],
      xLabel: "Time (ms)",
      cursorText: v => `t = ${v.toFixed(3)} ms`,
    });

    for (const button of document.querySelectorAll("[data-pns-view]")) {
      button.addEventListener("click", () => {
        for (const b of document.querySelectorAll("[data-pns-view]")) {
          b.setAttribute("aria-pressed", String(b === button));
        }
        const peakTr = button.dataset.pnsView === "peak-tr";
        pnsChart.setLanes(peakTr ? DATA.pns.peak_tr_lanes : DATA.pns.lanes);
        pnsChart.setView(peakTr ? DATA.pns.peak_tr_ms : [0, DATA.pns.end_ms]);
      });
    }
  }

  // The column cross-section map: a canvas raster (the product of the two profiles) with
  // an SVG overlay for axes, the nominal-square outline, the legend and the hover layer.
  function columnChart() {
    const col = DATA.column;
    const canvas = document.getElementById("column-canvas");
    if (!canvas || col.reason !== null) return;

    const svg = document.getElementById("column-axes");
    const chart = document.getElementById("column-chart");
    const tip = document.getElementById("column-tip");
    const exc = col.excitation, ref = col.refocusing;
    const n = exc.x_mm.length;

    const CW = 570, CH = 580, CLEFT = 70, CRIGHT = 20, CTOP = 16, CAXIS_H = 34;
    const CPLOT = CW - CLEFT - CRIGHT;
    svg.setAttribute("viewBox", `0 0 ${CW} ${CH}`);

    canvas.width = n;
    canvas.height = n;
    canvas.style.left = `${(CLEFT / CW * 100).toFixed(4)}%`;
    canvas.style.top = `${(CTOP / CH * 100).toFixed(4)}%`;
    canvas.style.width = `${(CPLOT / CW * 100).toFixed(4)}%`;
    canvas.style.height = `${(CPLOT / CH * 100).toFixed(4)}%`;

    const refLo = ref.x_mm[0], refHi = ref.x_mm[n - 1];
    const excLo = exc.x_mm[0], excHi = exc.x_mm[n - 1];
    const x = v => CLEFT + (v - refLo) / (refHi - refLo) * CPLOT;
    const y = v => CTOP + (excHi - v) / (excHi - excLo) * CPLOT;

    // The raw product matrix, theme-independent. Row 0 is the top of the image, which is
    // the highest excitation position (the vertical axis runs bottom-to-top in value).
    const raw = new Float64Array(n * n);
    for (let r = 0; r < n; r++) {
      const j = n - 1 - r;
      for (let i = 0; i < n; i++) raw[r * n + i] = ref.profile[i] * exc.profile[j];
    }

    function hexToRgb(hex) {
      const h = hex.trim().replace("#", "");
      return [0, 2, 4].map(k => parseInt(h.slice(k, k + 2), 16));
    }

    function buildLut() {
      const style = getComputedStyle(document.documentElement);
      const stops = [0, 1, 2, 3].map(i => hexToRgb(style.getPropertyValue(`--col-seq-${i}`)));
      const lut = new Array(256);
      for (let k = 0; k < 256; k++) {
        const t = k / 255 * (stops.length - 1);
        const lo = Math.floor(t), hi = Math.min(lo + 1, stops.length - 1), f = t - lo;
        lut[k] = [0, 1, 2].map(c => Math.round(stops[lo][c] + (stops[hi][c] - stops[lo][c]) * f));
      }
      return lut;
    }

    function themeKey() {
      const attr = document.documentElement.getAttribute("data-theme");
      if (attr === "light" || attr === "dark") return attr;
      return matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
    }

    const imageCache = {};
    function imageDataForTheme() {
      const key = themeKey();
      if (!imageCache[key]) {
        const lut = buildLut();
        const pixels = new Uint8ClampedArray(n * n * 4);
        for (let p = 0; p < n * n; p++) {
          const v = Math.max(0, Math.min(1, raw[p]));
          const [r, g, b] = lut[Math.round(v * 255)];
          pixels[p * 4] = r;
          pixels[p * 4 + 1] = g;
          pixels[p * 4 + 2] = b;
          pixels[p * 4 + 3] = 255;
        }
        imageCache[key] = new ImageData(pixels, n, n);
      }
      return imageCache[key];
    }

    function drawCanvas() {
      canvas.getContext("2d").putImageData(imageDataForTheme(), 0, 0);
    }

    let cross = null, cursorX = null, cursorY = null;

    function nearestIndex(arr, v) {
      const idx = Math.round((v - arr[0]) / (arr[arr.length - 1] - arr[0]) * (arr.length - 1));
      return Math.max(0, Math.min(arr.length - 1, idx));
    }

    function setCursor(xmm, ymm) {
      if (xmm === null) {
        cursorX = cursorY = null;
        cross.v.setAttribute("visibility", "hidden");
        cross.h.setAttribute("visibility", "hidden");
        tip.hidden = true;
        return;
      }
      cursorX = Math.min(refHi, Math.max(refLo, xmm));
      cursorY = Math.min(excHi, Math.max(excLo, ymm));
      const i = nearestIndex(ref.x_mm, cursorX), j = nearestIndex(exc.x_mm, cursorY);
      const signal = ref.profile[i] * exc.profile[j];

      cross.v.setAttribute("x1", x(cursorX));
      cross.v.setAttribute("x2", x(cursorX));
      cross.v.setAttribute("visibility", "visible");
      cross.h.setAttribute("y1", y(cursorY));
      cross.h.setAttribute("y2", y(cursorY));
      cross.h.setAttribute("visibility", "visible");

      tip.replaceChildren();
      for (const line of [
        `G${ref.axis} = ${cursorX.toFixed(3)} mm`,
        `G${exc.axis} = ${cursorY.toFixed(3)} mm`,
        `Signal = ${signal.toFixed(3)}`,
      ]) {
        const row = document.createElement("div");
        row.className = "row";
        row.textContent = line;
        tip.appendChild(row);
      }
      tip.hidden = false;
      const r = svg.getBoundingClientRect(), wrap = chart.getBoundingClientRect();
      const left = x(cursorX) * r.width / CW + (r.left - wrap.left);
      const width = tip.offsetWidth;
      tip.style.left = `${left + 12 + width > wrap.width ? left - 12 - width : left + 12}px`;
    }

    function renderAxes() {
      svg.replaceChildren();
      const refLabel = `G${ref.axis}`, excLabel = `G${exc.axis}`;

      for (const t of niceTicks(refLo, refHi, 6)) {
        el("line", {x1: x(t), x2: x(t), y1: CTOP, y2: CTOP + CPLOT, class: "grid"}, svg);
        text({x: x(t), y: CTOP + CPLOT + 16, class: "tick", "text-anchor": "middle"}, String(t), svg);
      }
      for (const t of niceTicks(excLo, excHi, 6)) {
        el("line", {x1: CLEFT, x2: CLEFT + CPLOT, y1: y(t), y2: y(t), class: "grid"}, svg);
        text({x: CLEFT - 8, y: y(t) + 4, class: "tick", "text-anchor": "end"}, String(t), svg);
      }
      el("rect", {x: CLEFT, y: CTOP, width: CPLOT, height: CPLOT, fill: "none", class: "base"}, svg);
      text({x: CLEFT + CPLOT / 2, y: CTOP + CPLOT + CAXIS_H - 2, class: "lbl",
        "text-anchor": "middle"}, `Position along ${refLabel} (mm)`, svg);
      const vLabel = el("text", {x: 14, y: CTOP + CPLOT / 2, class: "lbl", "text-anchor": "middle",
        transform: `rotate(-90 14 ${CTOP + CPLOT / 2})`}, svg);
      vLabel.textContent = `Position along ${excLabel} (mm)`;

      const half = col.nominal_mm / 2;
      const nx0 = x(-half), nx1 = x(half), ny0 = y(half), ny1 = y(-half);
      el("rect", {x: Math.min(nx0, nx1), y: Math.min(ny0, ny1), width: Math.abs(nx1 - nx0),
        height: Math.abs(ny1 - ny0), class: "nominal"}, svg);

      const lx = CLEFT, ly = CTOP + CPLOT + CAXIS_H + 8, lw = CPLOT, lh = 10;
      const grad = el("linearGradient",
        {id: "column-legend-grad", x1: "0%", x2: "100%", y1: "0%", y2: "0%"},
        el("defs", {}, svg));
      [0, 1, 2, 3].forEach((i, k) => {
        el("stop", {offset: `${k / 3 * 100}%`, style: `stop-color:var(--col-seq-${i})`}, grad);
      });
      el("rect", {x: lx, y: ly, width: lw, height: lh, fill: "url(#column-legend-grad)"}, svg);
      el("rect", {x: lx, y: ly, width: lw, height: lh, fill: "none", class: "base"}, svg);
      text({x: lx - 8, y: ly + lh / 2 + 4, class: "tick", "text-anchor": "end"}, "Signal", svg);
      [0, 0.5, 1].forEach(v => {
        const tx = lx + v * lw;
        el("line", {x1: tx, x2: tx, y1: ly + lh, y2: ly + lh + 4, class: "base"}, svg);
        text({x: tx, y: ly + lh + 15, class: "tick",
          "text-anchor": v === 0 ? "start" : v === 1 ? "end" : "middle"}, String(v), svg);
      });

      cross = {
        v: el("line", {y1: CTOP, y2: CTOP + CPLOT, class: "cross", visibility: "hidden"}, svg),
        h: el("line", {x1: CLEFT, x2: CLEFT + CPLOT, class: "cross", visibility: "hidden"}, svg),
      };
      const hit = el("rect", {x: CLEFT, y: CTOP, width: CPLOT, height: CPLOT, fill: "transparent"}, svg);
      hit.addEventListener("pointermove", ev => {
        const r = svg.getBoundingClientRect();
        const px = (ev.clientX - r.left) * CW / r.width;
        const py = (ev.clientY - r.top) * CH / r.height;
        setCursor(
          refLo + (px - CLEFT) / CPLOT * (refHi - refLo),
          excHi - (py - CTOP) / CPLOT * (excHi - excLo)
        );
      });
      hit.addEventListener("pointerleave", () => setCursor(null, null));
      setCursor(cursorX, cursorY);
    }

    svg.addEventListener("keydown", ev => {
      const stepX = (refHi - refLo) / 100, stepY = (excHi - excLo) / 100;
      const startX = cursorX === null ? (refLo + refHi) / 2 : cursorX;
      const startY = cursorY === null ? (excLo + excHi) / 2 : cursorY;
      if (ev.key === "ArrowRight") { setCursor(startX + stepX, startY); ev.preventDefault(); }
      else if (ev.key === "ArrowLeft") { setCursor(startX - stepX, startY); ev.preventDefault(); }
      else if (ev.key === "ArrowUp") { setCursor(startX, startY + stepY); ev.preventDefault(); }
      else if (ev.key === "ArrowDown") { setCursor(startX, startY - stepY); ev.preventDefault(); }
      else if (ev.key === "Escape") { setCursor(null, null); }
    });
    svg.addEventListener("blur", () => setCursor(null, null));

    renderAxes();
    drawCanvas();

    matchMedia("(prefers-color-scheme: dark)").addEventListener("change", drawCanvas);
    new MutationObserver(drawCanvas).observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["data-theme"],
    });
  }

  columnChart();
})();
"""


if __name__ == "__main__":
    raise SystemExit(main())
