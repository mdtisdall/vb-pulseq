"""HTML review report for a Pulseq sequence: diagram, timing check, gradient spectrum,
PNS prediction, RF pulse profiles and coherence pathways.

`seq-report NAME [OUTPUT]` builds a sequence from this package, runs the
pypulseq timing check, and writes one self-contained HTML file. The diagram
is inline SVG, drawn by an inline script, with a hover crosshair.
"""

import argparse
import html
import importlib.resources
import json
import re
from collections.abc import Callable
from functools import partial
from importlib.metadata import version
from pathlib import Path

import pypulseq as pp

from vb_pulseq import spin_echo

from .column_card import _column_html, column_data
from .diagram import _timing_html, sequence_data, timing_errors
from .exposure_card import _rf_exposure_html, rf_exposure_data
from .markup import _table
from .pathways_card import _pathways_html, pathway_data
from .pns_card import _pns_html, pns_data
from .pulses_card import (
    _PULSE_TABLE_HEADERS,
    _pulse_chart_html,
    _pulse_table_rows,
    pulse_profile_data,
)
from .spectrum_card import _spectrum_html, spectrum_data

MAX_BLOCK_ROWS = 500

SEQUENCES: dict[str, Callable[[], pp.Sequence]] = {
    f"vb-spin-echo-{name.replace('_', '-')}": partial(spin_echo.build_sequence, params)
    for name, params in spin_echo.VARIANTS.items()
}

_REPORT_ASSETS = importlib.resources.files("vb_pulseq.report").joinpath("assets")
_TEMPLATE = _REPORT_ASSETS.joinpath("template.html").read_text(encoding="utf-8")
_CSS = _REPORT_ASSETS.joinpath("report.css").read_text(encoding="utf-8")
_CHART_MATH = _REPORT_ASSETS.joinpath("chart_math.js").read_text(encoding="utf-8")
_REPORT_JS = _REPORT_ASSETS.joinpath("report.js").read_text(encoding="utf-8")
_SCRIPT = _CHART_MATH + "\n" + _REPORT_JS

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
    data["pathways"] = pathway_data(seq)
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
            "__PATHWAYS__": _pathways_html(data["pathways"]),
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
