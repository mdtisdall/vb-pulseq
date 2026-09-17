"""Fit of a measured edge-scan signal to the `edge_model` prediction.

`fit_edge` fits the wall position, a width scale, the amplitude and the
baseline of `edge_model.edge_signal` to a measured signal against step
position, with `scipy.optimize.least_squares`. It tries the phantom on each
side of the wall and keeps the fit with the smaller sum of squares.

`data_widths` gives a model-free FWHM and 10-90 % edge width from the data
alone, from the derivative of the signal against the step position.

`coarse_fits` repeats the fit on evenly spaced subsets of the steps, to check
whether a coarse step spacing gives the same wall position as the full set.
"""

import math
from dataclasses import dataclass

import numpy as np
from scipy.optimize import least_squares

from vb_pulseq.edge_model import EdgeModel, edge_signal

MIN_STEPS = 6
NUM_PARAMS = 4  # wall, scale, amplitude, baseline
SCALE_BOUNDS = (0.5, 2.0)
AMPLITUDE_FLOOR = 1e-9  # amplitude bound is "above 0"


@dataclass(frozen=True)
class EdgeFit:
    wall_mm: float
    wall_sd_mm: float
    scale: float
    scale_sd: float
    amplitude: float
    baseline: float
    side: int
    rms_residual: float
    fwhm_mm: float  # model.fwhm_mm * scale
    edge_width_mm: float  # model.edge_width_mm * scale
    steps: int


def _check_steps(u_mm: np.ndarray) -> None:
    if u_mm.size < MIN_STEPS:
        raise ValueError(f"fit_edge needs at least {MIN_STEPS} steps, got {u_mm.size}")
    if np.unique(u_mm).size != u_mm.size:
        raise ValueError("fit_edge: two steps have the same position")


def _residuals(
    params: np.ndarray, model: EdgeModel, u_mm: np.ndarray, signal: np.ndarray, side: int
) -> np.ndarray:
    wall, scale, amplitude, baseline = params
    predicted = amplitude * edge_signal(model, u_mm, wall, scale, side) + baseline
    return predicted - signal


def _fit_one_side(
    model: EdgeModel, u_mm: np.ndarray, signal: np.ndarray, side: int
) -> tuple[np.ndarray, np.ndarray, float]:
    wall0 = float(u_mm[np.argmin(np.abs(signal - (signal.min() + signal.max()) / 2))])
    amplitude0 = max(float(signal.max() - signal.min()), AMPLITUDE_FLOOR)
    baseline0 = float(signal.min())
    x0 = np.array([wall0, 1.0, amplitude0, baseline0])

    lower = np.array([u_mm.min(), SCALE_BOUNDS[0], AMPLITUDE_FLOOR, -np.inf])
    upper = np.array([u_mm.max(), SCALE_BOUNDS[1], np.inf, np.inf])

    result = least_squares(_residuals, x0, args=(model, u_mm, signal, side), bounds=(lower, upper))
    ssq = float(np.sum(result.fun**2))
    return result.x, result.jac, ssq


def fit_edge(model: EdgeModel, u_mm, signal) -> EdgeFit:
    """Fit `amplitude * edge_signal(model, u_mm, wall, scale, side) + baseline` to `signal`.

    The fit tries side +1 and -1 and keeps the smaller sum of squares. The standard
    deviations come from the Jacobian at the solution. Raises ValueError with fewer
    than MIN_STEPS steps or when two steps have the same position.
    """
    u_mm = np.asarray(u_mm, dtype=float)
    signal = np.asarray(signal, dtype=float)
    _check_steps(u_mm)

    fits = {side: _fit_one_side(model, u_mm, signal, side) for side in (1, -1)}
    side = min(fits, key=lambda s: fits[s][2])
    params, jac, ssq = fits[side]
    wall, scale, amplitude, baseline = params

    steps = u_mm.size
    dof = steps - NUM_PARAMS
    sigma2 = ssq / dof
    # pinv: a parameter at a bound can make J^T J singular.
    covariance = np.linalg.pinv(jac.T @ jac) * sigma2
    wall_sd = math.sqrt(covariance[0, 0])
    scale_sd = math.sqrt(covariance[1, 1])

    return EdgeFit(
        wall_mm=float(wall),
        wall_sd_mm=float(wall_sd),
        scale=float(scale),
        scale_sd=float(scale_sd),
        amplitude=float(amplitude),
        baseline=float(baseline),
        side=side,
        rms_residual=math.sqrt(ssq / steps),
        fwhm_mm=model.fwhm_mm * float(scale),
        edge_width_mm=model.edge_width_mm * float(scale),
        steps=steps,
    )


def data_profile(u_mm, signal) -> tuple[np.ndarray, np.ndarray]:
    """Midpoints and |d signal / d u| of the sorted steps."""
    u_mm = np.asarray(u_mm, dtype=float)
    signal = np.asarray(signal, dtype=float)
    order = np.argsort(u_mm)
    u_sorted = u_mm[order]
    signal_sorted = signal[order]
    midpoints = (u_sorted[:-1] + u_sorted[1:]) / 2
    derivative = np.abs(np.diff(signal_sorted) / np.diff(u_sorted))
    return midpoints, derivative


def _crossing_left(x: np.ndarray, y: np.ndarray, start: int, level: float) -> float:
    """Interpolated position, moving from `start` towards index 0, where `y` first
    drops below `level`. NaN when `y` never drops below `level` in that range."""
    for i in range(start, 0, -1):
        y0, y1 = y[i], y[i - 1]
        if y0 >= level > y1:
            x0, x1 = x[i], x[i - 1]
            frac = (y0 - level) / (y0 - y1)
            return x0 + frac * (x1 - x0)
    return math.nan


def _crossing_right(x: np.ndarray, y: np.ndarray, start: int, level: float) -> float:
    """Interpolated position, moving from `start` towards the last index, where `y`
    first drops below `level`. NaN when `y` never drops below `level` in that range."""
    n = len(x)
    for i in range(start, n - 1):
        y0, y1 = y[i], y[i + 1]
        if y0 >= level > y1:
            x0, x1 = x[i], x[i + 1]
            frac = (y0 - level) / (y0 - y1)
            return x0 + frac * (x1 - x0)
    return math.nan


def data_widths(u_mm, signal) -> tuple[float, float]:
    """FWHM and 10-90 % edge width (mm) of `data_profile`, with interpolated
    crossings. NaN when a crossing is outside the steps."""
    x, y = data_profile(u_mm, signal)
    peak = int(np.argmax(y))
    max_val = y[peak]

    half = max_val / 2
    left_half = _crossing_left(x, y, peak, half)
    right_half = _crossing_right(x, y, peak, half)
    fwhm = right_half - left_half

    low, high = 0.1 * max_val, 0.9 * max_val
    left_high = _crossing_left(x, y, peak, high)
    left_low = _crossing_left(x, y, peak, low)
    right_high = _crossing_right(x, y, peak, high)
    right_low = _crossing_right(x, y, peak, low)
    left_edge = left_high - left_low
    right_edge = right_low - right_high
    edge_width = (left_edge + right_edge) / 2

    return fwhm, edge_width


def coarse_fits(model: EdgeModel, u_mm, signal, every: int) -> list[EdgeFit]:
    """One fit for each start offset 0 to every - 1, with every `every`-th step in order
    of position. Skips a start offset whose subset has fewer than `MIN_STEPS` steps."""
    u_mm = np.asarray(u_mm, dtype=float)
    signal = np.asarray(signal, dtype=float)
    order = np.argsort(u_mm)
    u_mm, signal = u_mm[order], signal[order]
    fits = []
    for offset in range(every):
        indices = np.arange(offset, u_mm.size, every)
        if indices.size < MIN_STEPS:
            continue
        fits.append(fit_edge(model, u_mm[indices], signal[indices]))
    return fits
