"""Tests for vb_pulseq.acr_phantom, against the ACR phantom dimensions and the
line-crossing and sensitivity interface in docs/plans/wall-crossings.md
(Phase A2, "Interface" and Task A2.2).
"""

import math

import numpy as np
import pytest

from vb_pulseq import orientation
from vb_pulseq.acr_phantom import Phantom, crossing_sensitivities, line_crossings
from vb_pulseq.twix import SliceGeometry

TRANSVERSE = (0.0, 0.0, 1.0)  # sNormal (dSag, dCor, dTra); eP = X with no in-plane rotation
SAGITTAL = (1.0, 0.0, 0.0)  # sNormal (dSag, dCor, dTra); eP = Z with no in-plane rotation


def _scanner_point(head_mm=0.0, left_mm=0.0, anterior_mm=0.0):
    """A console (Head, Left, Anterior) position, in scanner coordinates."""
    position_mm = orientation.console_to_position(head_mm, left_mm, anterior_mm)
    return orientation.scanner_position(position_mm)


def _logical_axes(normal, inplane_rot_rad=0.0):
    """(eP, eR) of `normal` and `inplane_rot_rad`, in scanner coordinates."""
    matrix = orientation.logical_matrix(np.asarray(normal, dtype=float), inplane_rot_rad)
    return matrix[0], matrix[1]


def _geometry(normal, inplane_rot_rad, point_scanner_mm):
    """A SliceGeometry whose UI position is `point_scanner_mm`. thickness_mm,
    readout_fov_mm, phase_fov_mm, patient_position and table_position_mm do not
    affect the phantom crossings and are set to plausible ACR-protocol values.
    `orientation.scanner_position` is its own inverse (it multiplies elementwise
    by (1, -1, -1) both ways), so it also converts scanner coordinates back to
    (dSag, dCor, dTra)."""
    return SliceGeometry(
        normal=np.asarray(normal, dtype=float),
        position_mm=orientation.scanner_position(point_scanner_mm),
        inplane_rot_rad=inplane_rot_rad,
        thickness_mm=5.0,
        readout_fov_mm=128.0,
        phase_fov_mm=128.0,
        patient_position="HFS",
        table_position_mm=0.0,
    )


def test_centred_transverse_column_crosses_both_walls():
    """A transverse column (eP = X) through the centre of an untilted, centred
    phantom crosses the wall at -95 mm and +95 mm."""
    phantom = Phantom(centre_console_mm=(0.0, 0.0, 0.0))
    eP, _ = _logical_axes(TRANSVERSE)
    crossings = line_crossings(phantom, _scanner_point(), eP)

    assert len(crossings) == 2
    by_s = sorted(crossings, key=lambda c: c.s_mm)
    np.testing.assert_allclose([c.s_mm for c in by_s], [-95.0, 95.0], rtol=0, atol=1e-6)
    assert by_s[0].surface == "wall"
    assert by_s[1].surface == "wall"


def test_centred_sagittal_column_crosses_both_end_faces():
    """A sagittal column (eP = Z) through the centre of an untilted, centred
    phantom crosses the end faces at -74 mm and +74 mm. Scanner +z is toward
    the feet, so the head end (larger Head) is the crossing at -74 mm."""
    phantom = Phantom(centre_console_mm=(0.0, 0.0, 0.0))
    eP, _ = _logical_axes(SAGITTAL)
    crossings = line_crossings(phantom, _scanner_point(), eP)

    assert len(crossings) == 2
    by_s = sorted(crossings, key=lambda c: c.s_mm)
    np.testing.assert_allclose([c.s_mm for c in by_s], [-74.0, 74.0], rtol=0, atol=1e-6)
    assert by_s[0].surface == "head end"
    assert by_s[1].surface == "feet end"


def test_offset_column_length_and_sensitivity():
    """A transverse column 60 mm from the axis, along eR, is a chord of the 95 mm
    circle at 60 mm from its centre: length 2 * sqrt(95**2 - 60**2) = 147.31 mm.
    Its length changes by -1.629 mm for each further mm of shift along eR (the
    exit crossing's per_mm_r minus the entry crossing's per_mm_r)."""
    phantom = Phantom(centre_console_mm=(0.0, 0.0, 0.0))
    eP, eR = _logical_axes(TRANSVERSE)
    point = _scanner_point() + 60.0 * eR

    crossings = line_crossings(phantom, point, eP)
    assert len(crossings) == 2
    by_s = sorted(crossings, key=lambda c: c.s_mm)
    length = by_s[1].s_mm - by_s[0].s_mm
    assert length == pytest.approx(147.31, abs=0.01)

    geometry = _geometry(TRANSVERSE, 0.0, point)
    pairs = crossing_sensitivities(phantom, geometry)
    assert len(pairs) == 2
    by_s_pairs = sorted(pairs, key=lambda pair: pair[0].s_mm)
    assert by_s_pairs[0][0].entering is True
    assert by_s_pairs[1][0].entering is False
    entry_sensitivity = by_s_pairs[0][1].per_mm_r
    exit_sensitivity = by_s_pairs[1][1].per_mm_r
    assert exit_sensitivity - entry_sensitivity == pytest.approx(-1.629, abs=0.005)


def test_sagittal_inplane_rotation_length_and_sensitivity():
    """A sagittal column with a 20 degree in-plane rotation has a chord length
    of 157.50 mm. The length's sensitivity to the in-plane rotation has a
    magnitude of 1.00 mm per degree; the sign depends on the rotation
    direction (a positive rotation here lengthens the column, a negative one
    shortens it by the same amount), so this checks the absolute value."""
    phantom = Phantom(centre_console_mm=(0.0, 0.0, 0.0))
    inplane_rot_rad = math.radians(20.0)
    eP, _ = _logical_axes(SAGITTAL, inplane_rot_rad)
    point = _scanner_point()

    crossings = line_crossings(phantom, point, eP)
    assert len(crossings) == 2
    by_s = sorted(crossings, key=lambda c: c.s_mm)
    length = by_s[1].s_mm - by_s[0].s_mm
    assert length == pytest.approx(157.50, abs=0.01)

    geometry = _geometry(SAGITTAL, inplane_rot_rad, point)
    pairs = crossing_sensitivities(phantom, geometry)
    assert len(pairs) == 2
    by_s_pairs = sorted(pairs, key=lambda pair: pair[0].s_mm)
    assert by_s_pairs[0][0].entering is True
    assert by_s_pairs[1][0].entering is False
    entry_sensitivity = by_s_pairs[0][1].per_deg_inplane
    exit_sensitivity = by_s_pairs[1][1].per_deg_inplane
    assert abs(exit_sensitivity - entry_sensitivity) == pytest.approx(1.00, abs=0.01)


def test_line_outside_the_phantom_has_no_crossing():
    """A sagittal column at Left 110, Anterior 110 is more than 95 mm from the
    axis and misses the phantom."""
    phantom = Phantom(centre_console_mm=(0.0, 0.0, 0.0))
    eP, _ = _logical_axes(SAGITTAL)
    point = _scanner_point(left_mm=110.0, anterior_mm=110.0)

    assert line_crossings(phantom, point, eP) == []


def test_tilted_phantom_lengthens_the_axial_line():
    """A phantom with a 5 degree sagittal tilt, with a centred sagittal column,
    has a chord length of 148.56 mm: longer than the 148 mm inside length,
    because the column no longer runs parallel to the tilted axis."""
    phantom = Phantom(centre_console_mm=(0.0, 0.0, 0.0), tilt_deg=(5.0, 0.0))
    eP, _ = _logical_axes(SAGITTAL)

    crossings = line_crossings(phantom, _scanner_point(), eP)
    assert len(crossings) == 2
    by_s = sorted(crossings, key=lambda c: c.s_mm)
    length = by_s[1].s_mm - by_s[0].s_mm
    assert length == pytest.approx(148.56, abs=0.01)


def test_phantom_centre_moves_the_crossings():
    """A phantom centred at Left 10, with a transverse column (eP = X) through
    the scanner isocentre (not re-centred on the phantom), crosses the wall at
    -85 mm and +105 mm: the 95 mm radius circle offset by 10 mm."""
    phantom = Phantom(centre_console_mm=(0.0, 10.0, 0.0))
    eP, _ = _logical_axes(TRANSVERSE)

    crossings = line_crossings(phantom, _scanner_point(), eP)
    assert len(crossings) == 2
    s_values = sorted(c.s_mm for c in crossings)
    np.testing.assert_allclose(s_values, [-85.0, 105.0], rtol=0, atol=1e-6)


def test_surface_change_gives_nan_sensitivity():
    """A sagittal column through the centre, rotated in-plane by atan(95 / 74)
    (about 52.08 degrees), meets the rim where the wall and an end face join.
    A +-0.5 degree change moves the crossing between the end face and the wall,
    so its per_deg_inplane sensitivity is NaN, with a reason in `note`."""
    phantom = Phantom(centre_console_mm=(0.0, 0.0, 0.0))
    inplane_rot_rad = math.atan2(95.0, 74.0)
    point = _scanner_point()

    geometry = _geometry(SAGITTAL, inplane_rot_rad, point)
    pairs = crossing_sensitivities(phantom, geometry)
    assert len(pairs) == 2
    nan_notes = [
        sensitivity.note for _, sensitivity in pairs if math.isnan(sensitivity.per_deg_inplane)
    ]
    assert len(nan_notes) >= 1
    assert all(note != "" for note in nan_notes)


def test_sagittal_tilt_moves_the_head_end_anterior():
    """A phantom with a 2 degree sagittal tilt, with a transverse column with
    the phase encode swapped (eP = Y, in-plane rotation pi/2) at Head +50, has
    its crossings at Anterior -93.31 mm and +96.80 mm. The tilt moves the
    section's circle off-centre along A/P."""
    phantom = Phantom(centre_console_mm=(0.0, 0.0, 0.0), tilt_deg=(2.0, 0.0))
    eP, _ = _logical_axes(TRANSVERSE, math.pi / 2)
    point = _scanner_point(head_mm=50.0)

    crossings = line_crossings(phantom, point, eP)
    assert len(crossings) == 2
    s_values = sorted(c.s_mm for c in crossings)
    np.testing.assert_allclose(s_values, [-93.31, 96.80], rtol=0, atol=0.01)


def test_coronal_tilt_moves_the_head_end_left():
    """The same as the sagittal-tilt test, with a 2 degree coronal tilt and a
    transverse column along L/R (eP = X, no in-plane rotation) instead: the
    crossings are at Left -93.31 mm and +96.80 mm."""
    phantom = Phantom(centre_console_mm=(0.0, 0.0, 0.0), tilt_deg=(0.0, 2.0))
    eP, _ = _logical_axes(TRANSVERSE)
    point = _scanner_point(head_mm=50.0)

    crossings = line_crossings(phantom, point, eP)
    assert len(crossings) == 2
    s_values = sorted(c.s_mm for c in crossings)
    np.testing.assert_allclose(s_values, [-93.31, 96.80], rtol=0, atol=0.01)
