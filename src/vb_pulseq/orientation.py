"""Slice geometry conventions: logical axes and logical shift of a Siemens slice.

The logical axes are P (the `.seq` x axis, the readout), R (the `.seq` y axis,
the phase encode) and S (the `.seq` z axis, the slice). The matrix has the rows
eP, eR and eS. Each row is the physical direction of one logical axis, in
scanner coordinates, head first supine.

Positions and normals use the Siemens protocol axes (dSag, dCor, dTra).
+dSag is Left, +dCor is Posterior and +dTra is Head. Scanner coordinates, head
first supine, are (x, y, z) = (dSag, -dCor, -dTra).

The conventions come from the IDEA simulator runs of
docs/simulator-test-plan.md (S2, S3, S4). Scanner tests 8 and 9 check them on
the scanner.
"""

import numpy as np

_SAGITTAL = "sagittal"
_CORONAL = "coronal"
_TRANSVERSE = "transverse"

_TO_SCANNER = np.array([1.0, -1.0, -1.0])


def scanner_position(position_mm) -> np.ndarray:
    """(dSag, dCor, dTra) in mm to scanner (x, y, z) in mm, head first supine."""
    return np.asarray(position_mm, dtype=float) * _TO_SCANNER


def console_to_position(head_mm, left_mm, anterior_mm) -> np.ndarray:
    """Console Head, Left, Anterior to (dSag, dCor, dTra) = (left, -anterior, head)."""
    return np.array([float(left_mm), -float(anterior_mm), float(head_mm)])


def position_to_console(position_mm) -> tuple[float, float, float]:
    """(dSag, dCor, dTra) to console (Head, Left, Anterior)."""
    sag, cor, tra = (float(v) for v in position_mm)
    return tra, sag, -cor


def _main_orientation(normal) -> str:
    """Main orientation of a slice normal (dSag, dCor, dTra). See `logical_matrix`."""
    sag, cor, tra = np.abs(np.asarray(normal, dtype=float))
    largest = max(sag, cor, tra)
    if np.isclose(tra, largest):
        return _TRANSVERSE
    if np.isclose(cor, largest):
        return _CORONAL
    return _SAGITTAL


def logical_matrix(normal, inplane_rot_rad) -> np.ndarray:
    """3 x 3 matrix with rows eP, eR, eS in scanner coordinates, head first supine.

    The calculation is in (dSag, dCor, dTra). `normal` is normalized first.
    The largest absolute component of the normal gives the main orientation.
    Two components are equal when `np.isclose` is true for their absolute
    values. For equal largest components, transverse comes before coronal, and
    coronal comes before sagittal. This is the rule of the spec2nii port of the
    Siemens function fGSLClassOri. The IDEA runs do not test this case.

    The phase vector before the in-plane rotation depends on the main
    orientation, with (s, c, t) the normal:

    - transverse: (0, t, -c), normalized,
    - coronal: (c, -s, 0), normalized,
    - sagittal: (-c, s, 0), normalized.

    The in-plane rotation gives phase = cos(rot) phase - sin(rot) (normal x phase).
    Then read = normal x phase. The rows are eP = -scanner(read),
    eR = -scanner(phase) and eS = -scanner(normal).
    """
    gs = np.asarray(normal, dtype=float)
    gs = gs / np.linalg.norm(gs)
    s, c, t = gs
    orientation = _main_orientation(gs)
    if orientation == _TRANSVERSE:
        gp = np.array([0.0, t, -c])
    elif orientation == _CORONAL:
        gp = np.array([c, -s, 0.0])
    else:
        gp = np.array([-c, s, 0.0])
    gp = gp / np.linalg.norm(gp)
    rot = float(inplane_rot_rad)
    gp = np.cos(rot) * gp - np.sin(rot) * np.cross(gs, gp)
    gr = np.cross(gs, gp)
    return -np.vstack([gr, gp, gs]) * _TO_SCANNER


def logical_shift(matrix, position_mm) -> np.ndarray:
    """P/R/S shift in mm: matrix @ scanner_position(position_mm)."""
    return np.asarray(matrix, dtype=float) @ scanner_position(position_mm)
