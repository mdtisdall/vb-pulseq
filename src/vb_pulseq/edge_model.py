"""Predicted signal of an edge scan: a spin-echo column stepped across a flat phantom wall.

The column profile along the step axis comes from the RF pulses of the `.seq`
file, simulated by `rf_profiles.pulse_profiles`. Axis "S" (the `.seq` z axis)
uses the excitation pulse. Axis "R" (the `.seq` y axis) uses the refocusing
pulse. The pulse choice is the same as in `column.column_cross_section`.

The crushed spin-echo signal is -beta^2 * conj(Mxy), with Mxy from the
excitation pulse and beta from the refocusing pulse. It is separable, so the
edge-scan signal along one axis needs the profile along that axis only. The
magnitude profile is |beta|^2 for "R" and |Mxy| for "S". The complex profile is
beta^2 for "R" and conj(Mxy) for "S", with the phase of Mxy after the slice
rephaser. The constant factor -1 is left out, because the model uses only
ratios of magnitudes.

The model is valid only if the other select slab is inside the phantom at
every step. It ignores relaxation and the receive coil sensitivity across the
step range.
"""

from dataclasses import dataclass

import numpy as np
import pypulseq as pp

from vb_pulseq.rf_profiles import PulseProfile, pulse_profiles
from vb_pulseq.rf_sim import cayley_klein
from vb_pulseq.seq_utils import hold_samples

# Logical axis -> (.seq axis, pulse use).
AXES = {"R": ("y", "refocusing"), "S": ("z", "excitation")}
# Largest step (mm) of the integration grid, in profile positions. With scale <= 2
# the step in scanner positions is 0.01 mm or less.
GRID_STEP_MM = 0.005


@dataclass(frozen=True)
class EdgeModel:
    axis: str  # "R" (refocusing, .seq y) or "S" (excitation, .seq z)
    x_mm: np.ndarray  # positions across the column, relative to its centre
    profile: np.ndarray  # complex or real; the model uses it as given
    fwhm_mm: float  # of |profile|, interpolated half-maximum crossings
    edge_width_mm: float  # 10-90 % of |profile|, mean of the two edges, interpolated
    nominal_mm: float  # W, from the SliceThickness definition


def _crossings(x: np.ndarray, values: np.ndarray, level: float) -> tuple[float, float]:
    """Outermost left and right positions where `values` crosses `level`.

    Each crossing is linearly interpolated between the outermost sample at or above
    `level` and its outer neighbour. At the end of the grid, the end sample is used.
    """
    above = np.flatnonzero(values >= level)
    if above.size == 0:
        raise ValueError("the profile is never at or above the level")

    def crossing(inner: int, outer: int) -> float:
        if outer < 0 or outer >= len(x):
            return float(x[inner])
        v_in, v_out = values[inner], values[outer]
        return float(x[outer] + (level - v_out) / (v_in - v_out) * (x[inner] - x[outer]))

    first, last = above[0], above[-1]
    return crossing(first, first - 1), crossing(last, last + 1)


def _widths(x: np.ndarray, magnitude: np.ndarray) -> tuple[float, float]:
    """FWHM and mean 10-90 % edge width, with interpolated crossings."""
    peak = magnitude.max()
    left_50, right_50 = _crossings(x, magnitude, 0.5 * peak)
    left_10, right_10 = _crossings(x, magnitude, 0.1 * peak)
    left_90, right_90 = _crossings(x, magnitude, 0.9 * peak)
    edge = ((left_90 - left_10) + (right_10 - right_90)) / 2
    return right_50 - left_50, edge


def _select_pulses(seq: pp.Sequence) -> tuple[PulseProfile, PulseProfile]:
    """Excitation and refocusing pulses of the column, as in `column_cross_section`."""
    pulses = pulse_profiles(seq)
    excitation = next((p for p in pulses if p.use == "excitation" and p.reason is None), None)
    if excitation is None:
        raise ValueError("no excitation pulse with a profile")
    refocusing = next(
        (
            p
            for p in pulses
            if p.use == "refocusing" and p.reason is None and p.axis != excitation.axis
        ),
        None,
    )
    if refocusing is None:
        raise ValueError("no refocusing pulse with a profile on a different axis")
    return excitation, refocusing


def _beta_squared(seq: pp.Sequence, pulse: PulseProfile) -> np.ndarray:
    """Complex beta^2 of `pulse` at its profile positions, from the same simulation
    inputs as `rf_profiles.pulse_profiles`."""
    block = seq.get_block(pulse.blocks[0])
    signal, dt = hold_samples(block.rf, seq.system.rf_raster_time)
    gradient = getattr(block, "g" + pulse.axis).amplitude
    _, b = cayley_klein(signal, dt, gradient, pulse.x_m)
    return b**2


def edge_model(seq: pp.Sequence, axis: str, complex_profile: bool = True) -> EdgeModel:
    """Column profile of `seq` along the logical step axis "R" or "S".

    The complex profile is the default. With the magnitude profile, a fit to the complex
    edge along "S" gives a FWHM that is 0.03 to 0.05 mm too small. The complex profile
    uses the phase of the ideal waveforms; gradient delays on the scanner can change it.

    Raises ValueError for an unknown axis, for a sequence without a SliceThickness
    definition, or when the column pulses are missing or select a different axis.
    """
    if axis not in AXES:
        raise ValueError(f"unknown axis {axis!r}: use 'R' or 'S'")
    seq_axis, use = AXES[axis]
    excitation, refocusing = _select_pulses(seq)
    pulse = excitation if use == "excitation" else refocusing
    if pulse.axis != seq_axis:
        raise ValueError(f"the {use} pulse selects .seq axis {pulse.axis}, not {seq_axis}")
    if pulse.nominal_m is None:
        raise ValueError("no SliceThickness definition")

    if use == "excitation":
        magnitude = pulse.profiles["mxy_abs"]
        profile = (
            magnitude * np.exp(-1j * pulse.profiles["phase"]) if complex_profile else magnitude
        )
    else:
        magnitude = pulse.profiles["beta_sq"]
        profile = _beta_squared(seq, pulse) if complex_profile else magnitude

    x_mm = pulse.x_m * 1e3
    fwhm_mm, edge_width_mm = _widths(x_mm, np.abs(profile))
    return EdgeModel(
        axis=axis,
        x_mm=x_mm,
        profile=profile,
        fwhm_mm=fwhm_mm,
        edge_width_mm=edge_width_mm,
        nominal_mm=pulse.nominal_m * 1e3,
    )


def _cumulative(model: EdgeModel) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Fine grid of profile positions (mm), the profile on it, and the trapezoid integral
    of the profile from the start of the grid to each position.

    The grid divides each step of `model.x_mm` into equal parts of GRID_STEP_MM or
    less. The profile is interpolated linearly onto it.
    """
    x = model.x_mm
    parts = int(np.ceil(np.max(np.diff(x)) / GRID_STEP_MM))
    fine = np.interp(np.arange((len(x) - 1) * parts + 1) / parts, np.arange(len(x)), x)
    profile = model.profile
    values = np.interp(fine, x, profile.real)
    if np.iscomplexobj(profile):
        values = values + 1j * np.interp(fine, x, profile.imag)
    steps = np.diff(fine) * (values[1:] + values[:-1]) / 2
    return fine, values, np.concatenate(([0], np.cumsum(steps)))


def edge_signal(model: EdgeModel, u_mm, wall_mm: float, scale: float, side: int) -> np.ndarray:
    """Fraction of the column signal inside the phantom, 0 to 1, for column centres u_mm.
    side +1: the phantom is at positions above wall_mm. side -1: below.
    The profile is scaled in width by `scale`. The fraction is
    |integral of the profile over the part inside| / |integral of the whole profile|.

    The scaled profile at offset d from the column centre is profile(d / scale), so
    the wall is at profile position t = (wall_mm - u_mm) / scale. The integral up to t
    is the trapezoid integral on the fine grid to the grid position below t, plus the
    trapezoid from that grid position to t. The profile is 0 outside the simulated
    range.

    Raises ValueError when side is not +1 or -1, or when scale is not positive.
    """
    if side not in (1, -1):
        raise ValueError("side must be +1 or -1")
    if not scale > 0:
        raise ValueError("scale must be positive")
    fine, values, cumulative = _cumulative(model)
    t = np.clip((wall_mm - np.asarray(u_mm, dtype=float)) / scale, fine[0], fine[-1])
    k = np.clip(np.searchsorted(fine, t, side="right") - 1, 0, len(fine) - 2)
    x0, v0, v1 = fine[k], values[k], values[k + 1]
    value_t = v0 + (t - x0) / (fine[k + 1] - x0) * (v1 - v0)
    below = cumulative[k] + (t - x0) * (v0 + value_t) / 2
    inside = cumulative[-1] - below if side == 1 else below
    return np.abs(inside) / np.abs(cumulative[-1])
