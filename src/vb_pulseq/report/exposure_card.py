"""RF exposure card: B1 energy and B1+rms over the sequence."""

import pypulseq as pp

from vb_pulseq.rf_exposure import rf_exposure

from .markup import _table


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
