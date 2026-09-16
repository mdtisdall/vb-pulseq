"""Gradient spectrum card: the axis and RSS spectra against the Prisma forbidden bands."""

import html

import pypulseq as pp

from vb_pulseq import grad_spectrum

from .markup import _AXIS_COLOR, Lane, _fmt, _lanes_json, _sig, _table, _zoom_controls

_SPECTRUM_UNIT = "mT/m/√Hz"
_SPECTRUM_DB_FLOOR = -80  # the lowest value drawn on the spectrum's dB scale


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
        f"{_fmt(_SPECTRUM_DB_FLOOR)} dB are drawn at {_fmt(_SPECTRUM_DB_FLOOR)} dB. "
        "Click the chart to mark the centre for the zoom buttons. "
        "Drag across the chart to zoom to that range. Hold Shift and drag, or scroll "
        "sideways, to pan.</p>"
    )
    return table + controls + _zoom_controls("spectrum-diagram") + chart + note
