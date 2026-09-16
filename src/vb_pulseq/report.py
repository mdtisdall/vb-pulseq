"""HTML review report for a Pulseq sequence: diagram, timing check, gradient spectrum,
PNS prediction and RF pulse profiles.

`seq-report NAME [OUTPUT]` builds a sequence from this package, runs the
pypulseq timing check, and writes one self-contained HTML file. The diagram
is inline SVG, drawn by an inline script, with a hover crosshair.
"""

import argparse
import dataclasses
import html
import importlib.resources
import json
import math
import re
from collections.abc import Callable
from functools import partial
from importlib.metadata import version
from pathlib import Path

import numpy as np
import pypulseq as pp

from vb_pulseq import grad_spectrum, pns, rf_profiles, spin_echo
from vb_pulseq.column import ColumnAxis, column_cross_section
from vb_pulseq.rf_exposure import rf_exposure
from vb_pulseq.seq_utils import GAMMA, iter_blocks

MAX_BLOCK_ROWS = 500

SEQUENCES: dict[str, Callable[[], pp.Sequence]] = {
    f"vb-spin-echo-{name.replace('_', '-')}": partial(spin_echo.build_sequence, params)
    for name, params in spin_echo.VARIANTS.items()
}

_REPORT_ASSETS = importlib.resources.files("vb_pulseq").joinpath("report_assets")
_TEMPLATE = _REPORT_ASSETS.joinpath("template.html").read_text(encoding="utf-8")
_CSS = _REPORT_ASSETS.joinpath("report.css").read_text(encoding="utf-8")
_SCRIPT = _REPORT_ASSETS.joinpath("report.js").read_text(encoding="utf-8")

_PLACEHOLDER_RE = re.compile(r"__[A-Z_]+__")


def _substitute(template: str, replacements: dict[str, str]) -> str:
    """Replace each `__NAME__` placeholder in `template` with its value from
    `replacements`. Raises ValueError if a `__NAME__`-shaped placeholder is still
    present afterward."""
    page = template
    for placeholder, value in replacements.items():
        page = page.replace(placeholder, value)
    leftover = _PLACEHOLDER_RE.search(page)
    if leftover is not None:
        raise ValueError(f"unresolved placeholder {leftover.group()!r} in report template")
    return page


@dataclasses.dataclass(frozen=True, kw_only=True)
class Lane:
    """One chart lane (a waveform, an RF pulse profile, a spectrum trace or a PNS trace).
    Field order is the JSON key order that `dataclasses.asdict` gives."""

    id: str
    title: str
    unit: str
    color: str
    kind: str = "line"
    segments: list
    domain: list
    ticks: list
    tick_labels: list
    empty: bool = False
    fill: float | None = None


def _lanes_json(lanes: list) -> list[dict]:
    """Each lane as a JSON-ready dict: a `Lane` via `dataclasses.asdict`, or a dict (the ADC
    gate lane) unchanged."""
    return [dataclasses.asdict(lane) if isinstance(lane, Lane) else lane for lane in lanes]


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


def _value_lane(lane_id, title, unit, color, segments, symmetric, has_events, fill=0.0) -> Lane:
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
    return Lane(
        id=lane_id,
        title=title,
        unit=unit,
        color=color,
        segments=segments,
        domain=domain,
        ticks=ticks,
        tick_labels=labels,
        empty=not has_events,
        fill=fill,
    )


def sequence_data(seq: pp.Sequence) -> dict:
    """Waveforms, ADC windows and the block table, in ms, µT, rad and mT/m."""
    grads: dict[str, list] = {"gx": [], "gy": [], "gz": []}
    rf_mag: list = []
    rf_phase: list = []
    adc_windows: list = []
    blocks: list = []

    end = 0.0
    for block_id, t, duration, block in iter_blocks(seq):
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
                "block": block_id,
                "start_ms": round(t * 1e3, 4),
                "duration_ms": round(duration * 1e3, 4),
                "events": ", ".join(events) or "delay",
            }
        )
        end = t + duration

    duration_ms = round(end * 1e3, 4)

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
        dataclasses.replace(
            _value_lane(
                "rf_phase",
                "RF phase",
                "rad",
                "rf",
                rf_phase,
                symmetric=True,
                has_events=bool(rf_phase),
            ),
            domain=[-1.1 * math.pi, 1.1 * math.pi],
            ticks=[-math.pi, 0.0, math.pi],
            tick_labels=["−π", "0", "π"],
            fill=None,
        ),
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
        "lanes": _lanes_json(lanes),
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


def _pulse_lane(lane_id: str, x_mm: np.ndarray, values: np.ndarray, color: str, keep=None) -> Lane:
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
    return Lane(
        id=lane_id,
        title=title,
        unit=unit,
        color=color,
        segments=segments,
        domain=domain,
        ticks=ticks,
        tick_labels=tick_labels,
    )


def pulse_profile_data(seq: pp.Sequence) -> list[dict]:
    """Table numbers and chart lanes for each unique RF pulse (`rf_profiles.pulse_profiles`),
    in that order. `x` is given in mm; other values keep their `rf_profiles` units."""
    out = []
    for p in rf_profiles.pulse_profiles(seq):
        lanes: list[Lane] = []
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
                "lanes": _lanes_json(lanes),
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


def _mm(value_m: float | None) -> float | None:
    """`value_m` in millimeters, rounded, or None."""
    return round(value_m * 1e3, 4) if value_m is not None else None


def _round4(value: float | None) -> float | None:
    """`value` rounded to 4 digits, or None."""
    return round(value, 4) if value is not None else None


def column_data(seq: pp.Sequence) -> dict:
    """Column cross-section (`column.column_cross_section`) as JSON-ready data, in mm."""
    cs = column_cross_section(seq)
    return {
        "reason": cs.reason,
        "nominal_mm": _mm(cs.nominal_m),
        "excitation": _column_axis_json(cs.excitation) if cs.excitation is not None else None,
        "refocusing": _column_axis_json(cs.refocusing) if cs.refocusing is not None else None,
        "half_width_mm": _mm(cs.half_width_m),
        "signal_fraction": _round4(cs.signal_fraction),
        "center_signal": _round4(cs.center_signal),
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
    out["lanes"] = _lanes_json(
        [
            Lane(
                id=lane_id,
                title=title,
                unit=_SPECTRUM_UNIT,
                color=color,
                segments=[
                    [[round(float(f), 3), _sig(float(v))] for f, v in zip(s.frequency_hz, values)]
                ],
                domain=domain,
                ticks=ticks,
                tick_labels=labels,
            )
            for lane_id, title, color, values in series
        ]
    )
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
    page = _substitute(
        _TEMPLATE,
        {
            "__TITLE__": html.escape(title),
            "__SUBTITLE__": html.escape(subtitle),
            "__TIMING__": _timing_html(errors),
            "__RF_EXPOSURE__": exposure_html,
            "__FIRST_ADC_MS__": f"{data['first_adc_window_ms']:.3g}",
            "__FULL_MS__": f"{data['duration_ms']:g}",
            "__PEAK_TR_BUTTON__": peak_tr_button,
            "__SPECTRUM__": _spectrum_html(data["spectrum"]),
            "__PNS__": _pns_html(data["pns"]),
            "__DEFINITIONS__": definitions,
            "__PULSE_TABLE__": pulse_table,
            "__PULSE_CHARTS__": pulse_charts,
            "__COLUMN__": column_html,
            "__BLOCK_NOTE__": block_note,
            "__BLOCKS__": block_table,
            "__CSS__": _CSS,
            "__JS__": _SCRIPT,
            "__DATA__": payload,
        },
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


if __name__ == "__main__":
    raise SystemExit(main())
