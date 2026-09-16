"""RF pulse profiles card: per-pulse table numbers and chart lanes."""

import html
import math

import numpy as np
import pypulseq as pp

from vb_pulseq import rf_profiles

from .markup import _AXIS_COLOR, Lane, _blocks_cell, _fmt, _lanes_json, _zoom_controls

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
        f"{_zoom_controls(f'pulse-diagram-{index}')}"
        f'<div class="chart" id="pulse-chart-{index}">'
        f'<svg id="pulse-diagram-{index}" tabindex="0" role="img" '
        f'aria-label="{html.escape(aria)}"></svg>'
        f'<div class="tip" id="pulse-tip-{index}" hidden></div>'
        "</div></div>"
    )
