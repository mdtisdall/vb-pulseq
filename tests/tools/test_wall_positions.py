"""Tests for vb_pulseq.wall_positions, against the specification in
docs/plans/wall-crossings.md (Phase A3, "Interface" and Task A3.3).
"""

import math
from pathlib import Path

import numpy as np
import pytest
from scipy.special import erf
from scipy.stats import norm

from vb_pulseq.acr_phantom import Crossing
from vb_pulseq.twix import Scan, geometry_from_protocol
from vb_pulseq.wall_positions import filter_response, measure_walls

# A 190 mm ACR phantom section (wall at +-95 mm), on the 0.5 mm grid of the
# 512-pixel profile: position 0 is pixel 256, so +-95 mm falls exactly on a
# grid point.
_NUM_PIXELS = 512
_PIXEL_SIZE_MM = 0.5
_HALF_WIDTH_MM = 95.0
_PLATEAU = 1.0
_BACKGROUND = 0.0

# Gaussian blur of the rectangle edges, given as a FWHM in the task
# specification, converted to the sigma of the erf edge.
_FWHM_MM = 0.8
_SIGMA_MM = _FWHM_MM / (2.0 * math.sqrt(2.0 * math.log(2.0)))

# The two crossings of a centred transverse column with the phantom wall:
# entering at -95 mm (the phantom, and so the plateau, is at larger s), and
# leaving at +95 mm (the plateau is at smaller s). incidence_deg is not used
# by measure_walls, so it is set to a plausible value for a straight,
# perpendicular crossing.
_ENTERING_WALL = Crossing(s_mm=-_HALF_WIDTH_MM, surface="wall", entering=True, incidence_deg=0.0)
_LEAVING_WALL = Crossing(s_mm=_HALF_WIDTH_MM, surface="wall", entering=False, incidence_deg=0.0)
_WALL_CROSSINGS = [_ENTERING_WALL, _LEAVING_WALL]


def _grid_positions_mm():
    """The 512 positions of the profile grid, in ascending order: (i - 256) *
    0.5 mm, as in Task A3.3 (so that the rectangle edges below fall exactly on
    a grid point)."""
    pixel_index = np.arange(_NUM_PIXELS) - _NUM_PIXELS // 2
    return pixel_index * _PIXEL_SIZE_MM


def _erf_rectangle_profile(x_mm, half_width_mm, plateau, background, sigma_mm):
    """A rectangle from -`half_width_mm` to +`half_width_mm`, `plateau` inside
    and `background` outside, blurred by a Gaussian of standard deviation
    `sigma_mm`. Uses the analytic erf edge of a Gaussian-blurred step, not a
    discrete convolution, so the 50 % point of each edge is exactly at
    +-`half_width_mm`."""

    def rising_edge(x, centre_mm):
        return 0.5 * (1.0 + erf((x - centre_mm) / (sigma_mm * math.sqrt(2.0))))

    inside_fraction = rising_edge(x_mm, -half_width_mm) - rising_edge(x_mm, half_width_mm)
    return background + (plateau - background) * inside_fraction


def _blurred_wall_profile():
    """The positions and the blurred-rectangle profile of a centred 190 mm
    phantom section, for the two wall crossings in _WALL_CROSSINGS."""
    x_mm = _grid_positions_mm()
    profile = _erf_rectangle_profile(
        x_mm, _HALF_WIDTH_MM, plateau=_PLATEAU, background=_BACKGROUND, sigma_mm=_SIGMA_MM
    )
    return x_mm, profile


def test_measure_walls_finds_the_50_percent_points():
    """The 50 % point of each wall edge is at +-95 mm, within 0.05 mm, for the
    ascending grid and again when both the positions and the profile are
    reversed (as with readout_sign -1 in twix.profile)."""
    x_mm, profile = _blurred_wall_profile()

    edges = measure_walls(x_mm, profile, _WALL_CROSSINGS)
    assert edges[0].measured_mm == pytest.approx(-_HALF_WIDTH_MM, abs=0.05)
    assert edges[1].measured_mm == pytest.approx(_HALF_WIDTH_MM, abs=0.05)

    reversed_edges = measure_walls(x_mm[::-1], profile[::-1], _WALL_CROSSINGS)
    assert reversed_edges[0].measured_mm == pytest.approx(-_HALF_WIDTH_MM, abs=0.05)
    assert reversed_edges[1].measured_mm == pytest.approx(_HALF_WIDTH_MM, abs=0.05)


def test_measure_walls_gives_the_edge_width():
    """The 10-90 % edge width of the blurred rectangle agrees with the
    analytic width of a Gaussian-blurred step, within 0.1 mm.

    The erf edge is the CDF of a normal distribution with standard deviation
    _SIGMA_MM, so its 10 % and 90 % points are at +-norm.ppf(0.9) * _SIGMA_MM
    from the edge centre.
    """
    x_mm, profile = _blurred_wall_profile()
    edges = measure_walls(x_mm, profile, _WALL_CROSSINGS)

    expected_width_mm = 2.0 * norm.ppf(0.9) * _SIGMA_MM
    assert edges[0].edge_width_mm == pytest.approx(expected_width_mm, abs=0.1)
    assert edges[1].edge_width_mm == pytest.approx(expected_width_mm, abs=0.1)


def test_measure_walls_with_noise():
    """With seeded Gaussian noise at 2 % of the plateau added to the profile,
    the 50 % points are still within 0.2 mm of +-95 mm."""
    x_mm, profile = _blurred_wall_profile()
    rng = np.random.default_rng(0)
    noisy_profile = profile + rng.normal(0.0, 0.02 * _PLATEAU, size=profile.shape)

    edges = measure_walls(x_mm, noisy_profile, _WALL_CROSSINGS)
    assert edges[0].measured_mm == pytest.approx(-_HALF_WIDTH_MM, abs=0.2)
    assert edges[1].measured_mm == pytest.approx(_HALF_WIDTH_MM, abs=0.2)


def test_background_outside_the_profile_is_zero_with_a_note():
    """When the background window (3 to 15 mm outside the phantom) falls
    outside the profile, the background is 0 and the note says why.

    The profile here spans -97 to 97 mm, 2 mm beyond each wall at +-95 mm.
    The background window of each crossing is 3 to 15 mm further outside the
    wall than that (at most -110 to -98 mm, or 98 to 110 mm), so it is
    entirely outside the profile for both crossings.
    """
    x_mm = np.arange(-97.0, 97.0 + 1e-9, _PIXEL_SIZE_MM)
    profile = _erf_rectangle_profile(
        x_mm, _HALF_WIDTH_MM, plateau=_PLATEAU, background=_BACKGROUND, sigma_mm=_SIGMA_MM
    )

    edges = measure_walls(x_mm, profile, _WALL_CROSSINGS)
    for edge in edges:
        assert edge.background == 0.0
        assert edge.note != ""


def test_missing_edge_gives_nan_with_a_note():
    """A flat profile has no plateau-to-background step anywhere, so no 50 %
    point can be found near either predicted crossing: measured_mm is NaN,
    with a non-empty note."""
    x_mm = _grid_positions_mm()
    flat_profile = np.full_like(x_mm, _PLATEAU)

    edges = measure_walls(x_mm, flat_profile, _WALL_CROSSINGS)
    for edge in edges:
        assert math.isnan(edge.measured_mm)
        assert edge.note != ""


def _roll_off_amplitude(distance_from_centre_px):
    """1 in the central half of the profile (distance from the centre pixel up
    to a quarter of the profile), a cosine taper from 1 to 0.5 across the
    outer half, and 0.5 beyond that (does not occur within a 512-pixel
    profile, where the largest distance from the centre is exactly a
    quarter-taper short of the far edge)."""
    quarter = _NUM_PIXELS // 4
    half = _NUM_PIXELS // 2
    tapered = 0.75 + 0.25 * np.cos(np.pi * (distance_from_centre_px - quarter) / quarter)
    return np.where(
        distance_from_centre_px <= quarter,
        1.0,
        np.where(distance_from_centre_px <= half, tapered, 0.5),
    )


def _noise_scan(amplitude_px, num_adcs, num_channels, rng):
    """A Scan of seeded white noise in the image domain, scaled by
    `amplitude_px` (one value per profile pixel), transformed to k-space data
    with the inverse of twix.profile's transform, as in Task A3.3."""
    num_samples = len(amplitude_px)
    data = np.empty((num_adcs, num_channels, num_samples), dtype=complex)
    for adc in range(num_adcs):
        for channel in range(num_channels):
            image_noise = (
                rng.normal(size=num_samples) + 1j * rng.normal(size=num_samples)
            ) / math.sqrt(2.0)
            image = amplitude_px * image_noise
            data[adc, channel, :] = np.fft.fftshift(np.fft.ifft(np.fft.ifftshift(image)))
    geometry = geometry_from_protocol(
        {
            "sSliceArray.asSlice[0].sNormal.dTra": 1.0,
            "sSliceArray.asSlice[0].dReadoutFOV": 128.0,
        }
    )
    return Scan(path=Path("noise.dat"), geometry=geometry, data=data)


def test_filter_response_is_one_at_the_centre():
    """The filter response follows a known amplitude roll-off: 1 in the
    central half of the profile, then a cosine taper to 0.5 at the ends.

    Built from seeded white noise in the image domain, scaled by the known
    roll-off and transformed to k-space, with enough ADCs and channels (50
    ADCs, 4 channels) for a stable power estimate. The response is within 10
    % of 1 at the centre, and within 10 % of the roll-off elsewhere, except
    the last 5 pixels at each end (where the 9-pixel moving average and the
    Fourier transform have edge effects).
    """
    pixel_index = np.arange(_NUM_PIXELS) - _NUM_PIXELS // 2
    distance_from_centre_px = np.abs(pixel_index)
    amplitude_px = _roll_off_amplitude(distance_from_centre_px)

    rng = np.random.default_rng(0)
    scan = _noise_scan(amplitude_px, num_adcs=50, num_channels=4, rng=rng)

    response = filter_response([scan], oversampling=2)
    assert len(response) == _NUM_PIXELS

    centre = _NUM_PIXELS // 2
    assert response[centre] == pytest.approx(1.0, abs=0.1)

    margin = 5
    inner = slice(margin, _NUM_PIXELS - margin)
    np.testing.assert_allclose(response[inner], amplitude_px[inner], rtol=0.1, atol=0.1 * 0.5)
