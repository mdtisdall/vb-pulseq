"""Slice profiles and numbers for each unique RF pulse in a Pulseq sequence.

A unique pulse is one combination of RF and gradient event IDs. A pulse gets a
Bloch-simulated profile only if its select gradient is a trapezoid on one axis
and the RF is inside its flat top. The nominal thickness W is the
`SliceThickness` definition of the sequence; the profile is simulated from -2W
to +2W.
"""

from dataclasses import dataclass, field

import numpy as np
import pypulseq as pp

from vb_pulseq import profile_metrics as pm
from vb_pulseq.rf_sim import cayley_klein, crushed_echo, magnetization, precess

GAMMA = 42.576e6  # Hz/T
NUM_POSITIONS = 401
SPECTRUM_PADDING = 64
TIME_TOLERANCE = 1e-9  # s
AXES = ("x", "y", "z")


@dataclass(frozen=True)
class PulseProfile:
    blocks: tuple[int, ...]
    use: str
    axis: str | None  # select axis
    reason: str | None  # why there is no profile
    notes: tuple[str, ...]
    flip_deg: float
    peak_b1_ut: float
    energy_ut2_ms: float  # integral of B1^2
    nominal_m: float | None  # W, from the SliceThickness definition
    rephaser_area: float | None  # 1/m, excitation pulses only
    x_m: np.ndarray | None  # positions along the select axis
    profiles: dict[str, np.ndarray] = field(default_factory=dict)
    metrics: dict[str, float] = field(default_factory=dict)


def unique_pulses(seq: pp.Sequence) -> list[tuple[int, ...]]:
    """Block IDs of each unique pulse, in sequence order. Blocks with the same RF and
    gradient event IDs are one pulse."""
    groups: dict[tuple, list[int]] = {}
    for block_id in seq.block_events:
        events = seq.block_events[block_id]
        if events[1] != 0:
            groups.setdefault(tuple(int(e) for e in events[1:5]), []).append(int(block_id))
    return [tuple(ids) for ids in groups.values()]


def _hold_samples(rf, raster: float) -> tuple[np.ndarray, float]:
    """RF samples (Hz, complex), each held for dt (s).

    A shape with uniform samples that fill shape_dur is used as it is. Other shapes,
    for example a block pulse with samples at its start and end, are interpolated
    linearly at the centers of raster intervals.
    """
    t = np.asarray(rf.t, dtype=float)
    signal = np.asarray(rf.signal, dtype=complex)
    if len(t) > 1:
        dt = t[1] - t[0]
        uniform = np.allclose(np.diff(t), dt, rtol=1e-6, atol=TIME_TOLERANCE)
        if uniform and abs(len(t) * dt - rf.shape_dur) <= TIME_TOLERANCE:
            return signal, dt
    n = max(1, round(rf.shape_dur / raster))
    dt = rf.shape_dur / n
    centers = (np.arange(n) + 0.5) * dt
    return np.interp(centers, t, signal.real) + 1j * np.interp(centers, t, signal.imag), dt


def _trap_area_after(g, t: float) -> float:
    """Area (1/m) of a trapezoid after time t (s) from its block start."""
    corners = g.delay + np.cumsum([0.0, g.rise_time, g.flat_time, g.fall_time])
    values = np.array([0.0, g.amplitude, g.amplitude, 0.0])
    times = np.unique(np.clip(np.append(corners, t), t, corners[-1]))
    return float(np.trapezoid(np.interp(times, corners, values), times))


def rephaser_area(seq: pp.Sequence, block_id: int, axis: str) -> float:
    """Gradient area (1/m) on the select axis from the RF end to the end of the next block.

    The select gradient in block_id must be a trapezoid.
    """
    block = seq.get_block(block_id)
    rf_end = block.rf.delay + block.rf.shape_dur
    area = _trap_area_after(getattr(block, "g" + axis), rf_end)
    ids = list(seq.block_events)
    position = ids.index(block_id)
    if position + 1 < len(ids):
        following = getattr(seq.get_block(ids[position + 1]), "g" + axis)
        if following is not None:
            area += float(following.area)
    return area


def _is_on(g) -> bool:
    """True when the gradient event exists and is not zero everywhere."""
    if g is None:
        return False
    if g.type == "trap":
        return g.amplitude != 0
    return bool(np.any(np.asarray(g.waveform) != 0))


def _select_gradient(block) -> tuple[str | None, str | None]:
    """Select axis and the reason for no profile (None when the pulse gets a profile)."""
    axes = [axis for axis in AXES if _is_on(getattr(block, "g" + axis))]
    if not axes:
        return None, "no select gradient"
    if len(axes) > 1:
        return None, "select gradient on more than one axis"
    axis = axes[0]
    g = getattr(block, "g" + axis)
    if g.type != "trap":
        return axis, "select gradient is not a trapezoid"
    flat_start = g.delay + g.rise_time
    rf_end = block.rf.delay + block.rf.shape_dur
    if (
        flat_start > block.rf.delay + TIME_TOLERANCE
        or rf_end > flat_start + g.flat_time + TIME_TOLERANCE
    ):
        return axis, "RF is not inside the flat top of the select gradient"
    return axis, None


def _spectrum_thickness(signal: np.ndarray, dt: float, gradient: float) -> float:
    """Thickness (m) from the FWHM of the RF spectrum and the select gradient (Hz/m).

    Used only for the simulation range. The spectrum matches the profile only at small
    flip angles: for the vb-spin-echo 180° pulse this estimate is 39% too wide.
    """
    n = SPECTRUM_PADDING * len(signal)
    spectrum = np.abs(np.fft.fftshift(np.fft.fft(signal, n)))
    freqs = np.fft.fftshift(np.fft.fftfreq(n, dt))
    return pm.fwhm(freqs, spectrum) / abs(gradient)


def _pulse_profile(seq: pp.Sequence, blocks: tuple[int, ...], nominal: float | None):
    block = seq.get_block(blocks[0])
    rf = block.rf
    use = getattr(rf, "use", "")
    signal, dt = _hold_samples(rf, seq.system.rf_raster_time)
    b1_ut = np.abs(signal) / GAMMA * 1e6
    axis, reason = _select_gradient(block)
    common = {
        "blocks": blocks,
        "use": use,
        "axis": axis,
        "reason": reason,
        "flip_deg": float(np.degrees(2 * np.pi * abs(signal.sum() * dt))),
        "peak_b1_ut": float(b1_ut.max()),
        "energy_ut2_ms": float(np.sum(b1_ut**2) * dt * 1e3),
        "nominal_m": nominal,
    }
    if reason is not None:
        return PulseProfile(notes=(), rephaser_area=None, x_m=None, **common)

    gradient = getattr(block, "g" + axis).amplitude
    notes = []
    if nominal is None:
        notes.append("no SliceThickness definition")
        half_range = 2 * _spectrum_thickness(signal, dt, gradient)
    else:
        half_range = 2 * nominal
    x = np.linspace(-half_range, half_range, NUM_POSITIONS)
    a, b = cayley_klein(signal, dt, gradient, x)

    area = None
    metrics = {}
    if use == "refocusing":
        profiles = {"beta_sq": crushed_echo(b)}
        main = profiles["beta_sq"]
    else:
        mxy, mz = magnetization(a, b)
        profiles = {"mxy_abs": np.abs(mxy), "mz": mz}
        main = profiles["mxy_abs"]
        if use == "excitation":
            area = rephaser_area(seq, blocks[0], axis)
            rephased = precess(mxy, area, x)
            # Relative to the slice center, so a rephaser that works leaves it flat at 0.
            center = np.angle(rephased[np.argmin(np.abs(x))])
            profiles["phase"] = np.angle(rephased * np.exp(-1j * center))
            metrics["center_phase_rad"] = float(center)
            if nominal is not None:
                metrics["residual_phase_rad"] = float(pm.phase_peak_to_peak(x, rephased, nominal))

    metrics["fwhm_m"] = float(pm.fwhm(x, main))
    metrics["edge_width_m"] = float(pm.edge_width(x, main))
    if nominal is not None:
        metrics["passband_ripple"] = float(pm.passband_ripple(x, main, nominal))
        metrics["stopband_level"] = float(pm.stopband_level(x, main, nominal))
    return PulseProfile(
        notes=tuple(notes),
        rephaser_area=area,
        x_m=x,
        profiles=profiles,
        metrics=metrics,
        **common,
    )


def pulse_profiles(seq: pp.Sequence) -> list[PulseProfile]:
    """One PulseProfile for each unique pulse, in the order of its first block."""
    nominal = seq.definitions.get("SliceThickness")
    nominal = None if nominal is None else float(nominal)
    return [_pulse_profile(seq, blocks, nominal) for blocks in unique_pulses(seq)]
