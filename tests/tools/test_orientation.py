"""Tests for vb_pulseq.orientation, against the Siemens geometry facts of
docs/plans/wall-crossings.md and the IDEA simulator reference values in
tests/tools/idea_orientations.py.
"""

import numpy as np
import pytest
from idea_orientations import ORIENTATIONS, SHIFTS

from vb_pulseq import orientation


@pytest.mark.parametrize(
    ("normal", "inplane_rot_rad", "expected_matrix"),
    [pytest.param(n, r, m, id=name) for name, (n, r, m) in ORIENTATIONS.items()],
)
def test_logical_matrix_matches_idea_simulator(normal, inplane_rot_rad, expected_matrix):
    """`logical_matrix` agrees with the IDEA simulator's event-block matrix, within
    1e-4 for every element, for every orientation in idea_orientations.ORIENTATIONS."""
    matrix = orientation.logical_matrix(np.asarray(normal), inplane_rot_rad)
    np.testing.assert_allclose(matrix, np.asarray(expected_matrix), rtol=0, atol=1e-4)


def test_logical_matrix_is_a_rotation():
    """For 50 random normals and in-plane angles from a seeded generator, the matrix
    is orthonormal within 1e-12, has determinant +1, and its eS row follows the fact
    list: eS = -(dSag, -dCor, -dTra) of the normalized normal."""
    rng = np.random.default_rng(0)
    normals = rng.normal(size=(50, 3))
    normals /= np.linalg.norm(normals, axis=1, keepdims=True)
    inplane_rot_rads = rng.uniform(0, 2 * np.pi, size=50)

    for normal, inplane_rot_rad in zip(normals, inplane_rot_rads):
        matrix = orientation.logical_matrix(normal, inplane_rot_rad)

        np.testing.assert_allclose(matrix @ matrix.T, np.eye(3), rtol=0, atol=1e-12)
        assert np.linalg.det(matrix) == pytest.approx(1.0, rel=0, abs=1e-12)

        expected_es = np.array([-normal[0], normal[1], normal[2]])
        np.testing.assert_allclose(matrix[2], expected_es, rtol=0, atol=1e-12)


@pytest.mark.parametrize(
    ("normal", "inplane_rot_rad", "position_mm", "expected_shift"),
    [pytest.param(n, r, p, s, id=name) for name, (n, r, p, s) in SHIFTS.items()],
)
def test_logical_shift_matches_idea_prs_shift(normal, inplane_rot_rad, position_mm, expected_shift):
    """`logical_shift` agrees with the IDEA simulator's P/R/S shift, within 0.001 mm,
    for every run in idea_orientations.SHIFTS."""
    matrix = orientation.logical_matrix(np.asarray(normal), inplane_rot_rad)
    shift = orientation.logical_shift(matrix, np.asarray(position_mm))
    np.testing.assert_allclose(shift, np.asarray(expected_shift), rtol=0, atol=0.001)


def test_console_position_round_trip():
    """Head 1, Left 2, Anterior 3 gives (dSag, dCor, dTra) = (2, -3, 1), and
    `position_to_console` gives the input back."""
    position_mm = orientation.console_to_position(1.0, 2.0, 3.0)
    np.testing.assert_allclose(position_mm, [2.0, -3.0, 1.0], rtol=0, atol=1e-12)
    assert orientation.position_to_console(position_mm) == pytest.approx((1.0, 2.0, 3.0))


def test_phase_encode_swap_is_inplane_90_degrees():
    """A transverse orientation (normal = (0, 0, 1)) with dInPlaneRot = pi/2, the
    phase-encode swap, gives eP = Y and eR = -X."""
    matrix = orientation.logical_matrix(np.array([0.0, 0.0, 1.0]), np.pi / 2)
    np.testing.assert_allclose(matrix[0], [0.0, 1.0, 0.0], rtol=0, atol=1e-9)
    np.testing.assert_allclose(matrix[1], [-1.0, 0.0, 0.0], rtol=0, atol=1e-9)
