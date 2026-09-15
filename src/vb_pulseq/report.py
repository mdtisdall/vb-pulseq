"""HTML review report for a Pulseq sequence: diagram and timing check.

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

from vb_pulseq import spin_echo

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


def render_report(seq: pp.Sequence, title: str) -> tuple[str, list[dict]]:
    """The report HTML, and the timing errors it lists."""
    errors = timing_errors(seq)
    data = sequence_data(seq)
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
    subtitle = (
        f"Duration {data['duration_ms']:g} ms · {len(blocks)} blocks · "
        f"pypulseq {version('pypulseq')}"
    )
    payload = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
    page = (
        _TEMPLATE.replace("__TITLE__", html.escape(title))
        .replace("__SUBTITLE__", html.escape(subtitle))
        .replace("__TIMING__", _timing_html(errors))
        .replace("__FIRST_ADC_MS__", f"{data['first_adc_window_ms']:.3g}")
        .replace("__FULL_MS__", f"{data['duration_ms']:g}")
        .replace("__DEFINITIONS__", definitions)
        .replace("__BLOCK_NOTE__", block_note)
        .replace("__BLOCKS__", block_table)
        .replace("__JS__", _SCRIPT)
        .replace("__DATA__", payload)
    )
    return page, errors


def write_report(seq: pp.Sequence, path: Path | str, title: str) -> list[dict]:
    """Write the report to `path`. Returns the timing errors."""
    page, errors = render_report(seq, title)
    Path(path).write_text(page, encoding="utf-8")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Write an HTML review report (diagram and timing check) for a sequence."
    )
    parser.add_argument("sequence", choices=sorted(SEQUENCES))
    parser.add_argument("output", nargs="?", help="default: <sequence>.report.html")
    args = parser.parse_args(argv)

    out = Path(args.output or f"{args.sequence}.report.html")
    errors = write_report(SEQUENCES[args.sequence](), out, title=args.sequence)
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
}
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    color-scheme: dark;
    --page: #0d0d0d; --surface: #1a1a19; --ink: #ffffff; --ink-2: #c3c2b7; --muted: #898781;
    --grid: #2c2c2a; --axis: #383835; --border: rgba(255, 255, 255, 0.10);
    --good: #0ca30c; --critical: #d03b3b;
    --rf: #3987e5; --adc: #d95926; --gx: #199e70; --gy: #c98500; --gz: #d55181;
  }
}
:root[data-theme="dark"] {
  color-scheme: dark;
  --page: #0d0d0d; --surface: #1a1a19; --ink: #ffffff; --ink-2: #c3c2b7; --muted: #898781;
  --grid: #2c2c2a; --axis: #383835; --border: rgba(255, 255, 255, 0.10);
  --good: #0ca30c; --critical: #d03b3b;
  --rf: #3987e5; --adc: #d95926; --gx: #199e70; --gy: #c98500; --gz: #d55181;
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
details summary { cursor: pointer; font-weight: 600; }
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

<section class="card">
<h2>Sequence diagram</h2>
<div class="controls" role="group" aria-label="Time window">
<button type="button" data-view="first-adc" aria-pressed="true">First ADC (0–__FIRST_ADC_MS__ ms)</button>
<button type="button" data-view="full" aria-pressed="false">Full sequence (0–__FULL_MS__ ms)</button>
</div>
<div class="chart" id="chart">
<svg id="diagram" tabindex="0" role="img"
  aria-label="Sequence diagram: RF magnitude and phase, ADC, Gx, Gy and Gz against time"></svg>
<div class="tip" id="tip" hidden></div>
</div>
<p class="muted">Hover the diagram, or focus it and use the arrow keys, to read values.
RF phase is drawn where |B1| is above 1% of that pulse's peak.</p>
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
  const lanes = DATA.lanes;
  const H = TOP + lanes.length * (LANE_H + LANE_GAP) - LANE_GAP + AXIS_H;
  const PLOT_BOTTOM = H - AXIS_H;
  const svg = document.getElementById("diagram");
  const chart = document.getElementById("chart");
  const tip = document.getElementById("tip");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);

  let view = [0, DATA.first_adc_window_ms];
  let cursor = null;
  let cross = null;

  const el = (name, attrs, parent) => {
    const node = document.createElementNS(NS, name);
    for (const k in attrs) node.setAttribute(k, attrs[k]);
    parent.appendChild(node);
    return node;
  };
  const text = (attrs, content, parent) => { el("text", attrs, parent).textContent = content; };
  const x = t => LEFT + (t - view[0]) / (view[1] - view[0]) * PLOT_W;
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

  function render() {
    svg.replaceChildren();
    const clip = el("clipPath", {id: "plot-clip"}, el("defs", {}, svg));
    el("rect", {x: LEFT, y: 0, width: PLOT_W, height: H}, clip);

    for (const t of niceTicks(view[0], view[1], 8)) {
      el("line", {x1: x(t), x2: x(t), y1: TOP, y2: PLOT_BOTTOM, class: "grid"}, svg);
      text({x: x(t), y: PLOT_BOTTOM + 16, class: "tick", "text-anchor": "middle"}, String(t), svg);
    }
    text({x: LEFT + PLOT_W / 2, y: H - 4, class: "lbl", "text-anchor": "middle"}, "Time (ms)", svg);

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
      const g = el("g", {"clip-path": "url(#plot-clip)"}, svg);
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
    head.textContent = `t = ${cursor.toFixed(3)} ms`;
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

  for (const button of document.querySelectorAll("[data-view]")) {
    button.addEventListener("click", () => {
      view = button.dataset.view === "full" ? [0, DATA.duration_ms] : [0, DATA.first_adc_window_ms];
      for (const b of document.querySelectorAll("[data-view]")) {
        b.setAttribute("aria-pressed", String(b === button));
      }
      cursor = null;
      render();
    });
  }

  render();
})();
"""


if __name__ == "__main__":
    raise SystemExit(main())
