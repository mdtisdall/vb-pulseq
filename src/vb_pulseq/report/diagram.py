"""Sequence diagram card: waveforms, ADC windows, the block table and the timing check."""

import dataclasses
import html
import math

import numpy as np
import pypulseq as pp

from vb_pulseq.seq_utils import GAMMA, iter_blocks

from .markup import Lane, _fmt, _lanes_json, _points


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
