"""Column cross-section card: the excitation/refocusing slice profile product."""

import html

import pypulseq as pp

from vb_pulseq.column import ColumnAxis, column_cross_section

from .markup import _blocks_cell, _table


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
