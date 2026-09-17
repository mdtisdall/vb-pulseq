"""Measure the ACR phantom walls in a reconstructed readout profile.

Compares the profile to the predicted crossings of `acr_phantom.line_crossings`:
the 50 % point of a wall's edge, and its 10-90 % width. Also computes the
relative response of the receive filter from noise-only runs, so a profile can
be corrected for it before measurement.
"""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from scipy.ndimage import uniform_filter1d

from vb_pulseq.acr_phantom import Crossing
from vb_pulseq.twix import Scan

# The width of the moving average that smooths the noise power spectrum, in pixels.
_SMOOTH_PIXELS = 9
# The number of pixels around the centre (sample N/2, as in `twix.profile`) used
# to normalize the noise power spectrum.
_CENTRAL_PIXELS = 32


@dataclass(frozen=True)
class WallEdge:
    predicted_mm: float
    measured_mm: float  # 50 % point, NaN if not found
    edge_width_mm: float  # 10-90 %, NaN if not found
    plateau: float
    background: float
    note: str


def filter_response(noise_scans: Sequence[Scan], oversampling: int = 2) -> np.ndarray:
    """Relative amplitude response for each profile pixel, 1 at the centre.

    For each noise scan and each ADC and channel, the Fourier transform is the
    same as in `twix.profile`, but with no averaging of the ADCs first:
    averaging would remove the noise. The power (the squared magnitude) is
    averaged over the scans, the ADCs and the channels, smoothed with a
    9-pixel moving average, and normalized to the mean of the central 32
    pixels (around sample N/2, as in `twix.profile`). Returns the square root
    of the normalized power.

    Raises `ValueError` when `noise_scans` is empty, or when the scans do not
    all have the same number of samples.
    """
    if not noise_scans:
        raise ValueError("filter_response: no noise scans")
    sample_counts = {scan.data.shape[-1] for scan in noise_scans}
    if len(sample_counts) > 1:
        raise ValueError("filter_response: the noise scans do not all have the same samples")

    powers = []
    for scan in noise_scans:
        # scan.data has shape (adcs, channels, samples).
        spectrum = np.fft.fftshift(
            np.fft.fft(np.fft.ifftshift(scan.data, axes=-1), axis=-1), axes=-1
        )
        power = np.abs(spectrum) ** 2
        powers.append(power.reshape(-1, power.shape[-1]))
    mean_power = np.mean(np.concatenate(powers, axis=0), axis=0)

    smoothed = uniform_filter1d(mean_power, size=_SMOOTH_PIXELS, mode="nearest")
    num_samples = smoothed.shape[-1]
    centre = num_samples // 2
    half = _CENTRAL_PIXELS // 2
    central = smoothed[centre - half : centre + half]
    return np.sqrt(smoothed / central.mean())


def measure_walls(
    x_mm,
    profile,
    crossings: Sequence[Crossing],
    window_mm: float = 10.0,
    plateau_mm: tuple[float, float] = (3.0, 15.0),
) -> list[WallEdge]:
    """The measured 50 % point and 10-90 % width of the edge at each crossing.

    `x_mm` and `profile` are the output of `twix.profile`: `x_mm` is the
    position along the readout, in the same coordinates as `Crossing.s_mm`,
    and is not assumed to be sorted. For a crossing with `entering` True, the
    phantom is at larger `s` than the crossing; for `entering` False, at
    smaller `s`.

    The plateau is the median of `profile` from `plateau_mm[0]` to
    `plateau_mm[1]` past the crossing, into the phantom. The background is
    the median of `profile` over the same distances, out of the phantom. When
    the background range has no sample of `x_mm` inside it, the background is 0
    and `note` says so. When the plateau range has none, the wall is not
    measured.

    The 50 % point (halfway between the background and the plateau) is the
    level crossing nearest to the prediction, inside `window_mm`, by linear
    interpolation between consecutive samples of the window, sorted by
    `x_mm`. The 10 % and 90 % points are the level crossings nearest to the
    50 % point, in the same window. When a point is not found, its value is
    NaN and `note` says so.
    """
    x_mm = np.asarray(x_mm, dtype=float)
    profile = np.asarray(profile, dtype=float)
    return [
        _measure_one_wall(x_mm, profile, crossing, window_mm, plateau_mm) for crossing in crossings
    ]


def _measure_one_wall(
    x_mm: np.ndarray,
    profile: np.ndarray,
    crossing: Crossing,
    window_mm: float,
    plateau_mm: tuple[float, float],
) -> WallEdge:
    predicted_mm = crossing.s_mm
    near_mm, far_mm = plateau_mm
    if crossing.entering:
        plateau_lo, plateau_hi = predicted_mm + near_mm, predicted_mm + far_mm
        background_lo, background_hi = predicted_mm - far_mm, predicted_mm - near_mm
    else:
        plateau_lo, plateau_hi = predicted_mm - far_mm, predicted_mm - near_mm
        background_lo, background_hi = predicted_mm + near_mm, predicted_mm + far_mm

    notes = []
    plateau_mask = (x_mm >= plateau_lo) & (x_mm <= plateau_hi)
    if plateau_mask.any():
        plateau = float(np.median(profile[plateau_mask]))
    else:
        plateau = 0.0
        notes.append("the plateau range is outside the profile")

    background_mask = (x_mm >= background_lo) & (x_mm <= background_hi)
    if background_mask.any():
        background = float(np.median(profile[background_mask]))
    else:
        background = 0.0
        notes.append("the background range is outside the profile")

    window_mask = (x_mm >= predicted_mm - window_mm) & (x_mm <= predicted_mm + window_mm)
    order = np.argsort(x_mm[window_mask])
    s_window = x_mm[window_mask][order]
    y_window = profile[window_mask][order]

    measured_mm = None
    if plateau_mask.any() and s_window.size >= 2:
        level_50 = (plateau + background) / 2.0
        measured_mm = _nearest_level_crossing(s_window, y_window, level_50, predicted_mm)
        if measured_mm is None:
            notes.append("no 50 % crossing found within window_mm of the prediction")

    edge_width_mm = float("nan")
    if measured_mm is not None:
        level_10 = background + 0.1 * (plateau - background)
        level_90 = background + 0.9 * (plateau - background)
        mm_10 = _nearest_level_crossing(s_window, y_window, level_10, measured_mm)
        mm_90 = _nearest_level_crossing(s_window, y_window, level_90, measured_mm)
        if mm_10 is None or mm_90 is None:
            notes.append("the 10 % or 90 % point was not found near the 50 % point")
        else:
            edge_width_mm = abs(mm_90 - mm_10)

    return WallEdge(
        predicted_mm=float(predicted_mm),
        measured_mm=float(measured_mm) if measured_mm is not None else float("nan"),
        edge_width_mm=float(edge_width_mm),
        plateau=plateau,
        background=background,
        note="; ".join(dict.fromkeys(notes)),
    )


def _nearest_level_crossing(
    s_sorted: np.ndarray, y_sorted: np.ndarray, level: float, reference_mm: float
) -> float | None:
    """The position where `y_sorted` crosses `level`, linearly interpolated between
    consecutive samples of `s_sorted` (ascending), nearest to `reference_mm`.
    `None` when no consecutive pair of samples brackets `level`."""
    diff = y_sorted - level
    best = None
    best_distance = np.inf
    for i in range(len(s_sorted) - 1):
        d0, d1 = diff[i], diff[i + 1]
        if d0 == d1 or not (d0 <= 0.0 <= d1 or d1 <= 0.0 <= d0):
            continue
        frac = d0 / (d0 - d1)
        candidate = s_sorted[i] + frac * (s_sorted[i + 1] - s_sorted[i])
        distance = abs(candidate - reference_mm)
        if distance < best_distance:
            best_distance = distance
            best = float(candidate)
    return best
