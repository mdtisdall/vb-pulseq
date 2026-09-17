"""Where a column line crosses the ACR phantom, and how the crossings change.

The phantom is a cylinder. Dimensions from the ACR Large Phantom Guidance:
inside diameter 190 mm (radius 95 mm), inside length 148 mm (half-length
74 mm).
"""

from dataclasses import dataclass

import numpy as np

from vb_pulseq.orientation import console_to_position, logical_matrix, scanner_position
from vb_pulseq.twix import SliceGeometry

RADIUS_MM = 95.0
HALF_LENGTH_MM = 74.0

_WALL = "wall"
_HEAD_END = "head end"
_FEET_END = "feet end"

# Below this, a·a (the squared length of the direction component perpendicular
# to the axis) counts as zero: the line is parallel to the axis.
_PARALLEL_TOL = 1e-9
# A margin on the combined lower/upper bound, so that rounding error does not
# turn a grazing line into a false "no crossing".
_BOUND_TOL = 1e-6

_SHIFT_STEP_MM = 0.5
_ROTATION_STEP_DEG = 0.5


@dataclass(frozen=True)
class Phantom:
    centre_console_mm: tuple[float, float, float]  # Head, Left, Anterior
    # Sagittal tilt (+: head end anterior), coronal tilt (+: head end left).
    tilt_deg: tuple[float, float] = (0.0, 0.0)
    radius_mm: float = RADIUS_MM
    half_length_mm: float = HALF_LENGTH_MM

    def centre_scanner_mm(self) -> np.ndarray:
        """The phantom centre in scanner coordinates."""
        head_mm, left_mm, anterior_mm = self.centre_console_mm
        return scanner_position(console_to_position(head_mm, left_mm, anterior_mm))

    def axis_scanner(self) -> np.ndarray:
        """Unit vector along the phantom axis, toward the head end.

        In console directions the axis toward the head end is (Head 1, Left
        tan(coronal tilt), Anterior tan(sagittal tilt)), normalized. This
        function converts it to scanner coordinates with `orientation`.
        """
        sagittal_deg, coronal_deg = self.tilt_deg
        direction_console = (
            1.0,
            np.tan(np.radians(coronal_deg)),
            np.tan(np.radians(sagittal_deg)),
        )
        axis = scanner_position(console_to_position(*direction_console))
        return axis / np.linalg.norm(axis)


@dataclass(frozen=True)
class Crossing:
    s_mm: float  # along +eP from the UI position
    surface: str  # "wall", "head end" or "feet end"
    entering: bool  # True where the line goes into the phantom as s increases
    incidence_deg: float  # angle between the line and the surface normal


def _end_axial_values(centre, axis, half_length_mm):
    """The axial coordinate (distance along `axis` from `centre`) of the head-end
    and the feet-end plane: +-`half_length_mm`, in the order (head, feet).

    Finds the head end by comparing the Head coordinate of the two candidate
    points, so this does not depend on the sign of `axis`. Scanner z is
    -dTra, so Head = -z.
    """
    head_point = centre + half_length_mm * axis
    feet_point = centre - half_length_mm * axis
    if -head_point[2] >= -feet_point[2]:
        return half_length_mm, -half_length_mm
    return -half_length_mm, half_length_mm


def line_crossings(phantom: Phantom, point_scanner_mm, direction) -> list[Crossing]:
    """The 0 or 2 crossings of the line with the phantom, in order of s.

    The line goes through `point_scanner_mm` (scanner coordinates, mm) along
    `direction` (need not be a unit vector). `s_mm` of each `Crossing` is the
    distance from `point_scanner_mm` along the unit direction. Intersects the
    infinite cylinder first, then clips the result with the two end planes.
    When the line is parallel to the axis, only the end planes bound it.
    Returns an empty list when the line misses the phantom.
    """
    centre = phantom.centre_scanner_mm()
    axis = phantom.axis_scanner()
    radius_mm = phantom.radius_mm
    half_length_mm = phantom.half_length_mm

    d = np.asarray(direction, dtype=float)
    d = d / np.linalg.norm(d)
    point = np.asarray(point_scanner_mm, dtype=float)
    w = point - centre

    d_axial = float(np.dot(d, axis))
    w_axial = float(np.dot(w, axis))
    a_perp = d - d_axial * axis
    b_perp = w - w_axial * axis
    a_coef = float(np.dot(a_perp, a_perp))

    if a_coef < _PARALLEL_TOL:
        # The line is parallel to the axis: the radial offset is constant.
        if float(np.dot(b_perp, b_perp)) > radius_mm**2:
            return []
        cyl_lo, cyl_hi = -np.inf, np.inf
    else:
        b_coef = 2.0 * float(np.dot(a_perp, b_perp))
        c_coef = float(np.dot(b_perp, b_perp)) - radius_mm**2
        discriminant = b_coef**2 - 4.0 * a_coef * c_coef
        if discriminant < 0.0:
            return []
        sqrt_disc = np.sqrt(discriminant)
        roots = sorted(
            [(-b_coef - sqrt_disc) / (2.0 * a_coef), (-b_coef + sqrt_disc) / (2.0 * a_coef)]
        )
        cyl_lo, cyl_hi = roots

    head_axial, feet_axial = _end_axial_values(centre, axis, half_length_mm)
    if abs(d_axial) < _PARALLEL_TOL:
        # The line does not move along the axis: the end planes do not bound
        # it, unless the line's constant axial position is already outside them.
        if abs(w_axial) > half_length_mm:
            return []
        plane_lo, plane_hi = -np.inf, np.inf
        plane_lo_surface, plane_hi_surface = None, None
    else:
        s_head = (head_axial - w_axial) / d_axial
        s_feet = (feet_axial - w_axial) / d_axial
        if s_head <= s_feet:
            plane_lo, plane_lo_surface = s_head, _HEAD_END
            plane_hi, plane_hi_surface = s_feet, _FEET_END
        else:
            plane_lo, plane_lo_surface = s_feet, _FEET_END
            plane_hi, plane_hi_surface = s_head, _HEAD_END

    total_lo = max(cyl_lo, plane_lo)
    total_hi = min(cyl_hi, plane_hi)
    if total_lo > total_hi + _BOUND_TOL:
        return []

    lower_surface = _WALL if plane_lo <= cyl_lo + _BOUND_TOL else plane_lo_surface
    upper_surface = _WALL if plane_hi >= cyl_hi - _BOUND_TOL else plane_hi_surface

    return [
        _crossing(point, d, centre, axis, total_lo, lower_surface, entering=True),
        _crossing(point, d, centre, axis, total_hi, upper_surface, entering=False),
    ]


def _crossing(point, d, centre, axis, s_mm, surface, entering: bool) -> Crossing:
    position = point + s_mm * d
    if surface == _WALL:
        radial = (position - centre) - float(np.dot(position - centre, axis)) * axis
        radial_length = np.linalg.norm(radial)
        normal = radial / radial_length if radial_length > 0 else axis
    else:
        normal = axis
    cosine = min(1.0, max(-1.0, abs(float(np.dot(d, normal)))))
    incidence_deg = float(np.degrees(np.arccos(cosine)))
    return Crossing(
        s_mm=float(s_mm), surface=surface, entering=entering, incidence_deg=incidence_deg
    )


@dataclass(frozen=True)
class Sensitivity:
    per_mm_r: float  # change of s_mm for 1 mm of shift along eR
    per_mm_s: float  # change of s_mm for 1 mm of shift along eS
    per_deg_inplane: float
    note: str  # "" or why a value is NaN


def _match_by_entering(crossings: list[Crossing], entering: bool) -> Crossing | None:
    matches = [c for c in crossings if c.entering == entering]
    return matches[0] if len(matches) == 1 else None


def _central_difference(
    plus_crossings: list[Crossing],
    minus_crossings: list[Crossing],
    base: Crossing,
    step,
    change: str,
) -> tuple[float, str]:
    plus = _match_by_entering(plus_crossings, base.entering)
    minus = _match_by_entering(minus_crossings, base.entering)
    if plus is None or minus is None:
        return float("nan"), f"no matching crossing after {change}"
    if plus.surface != base.surface or minus.surface != base.surface:
        return float("nan"), f"the surface changes within {change}"
    return (plus.s_mm - minus.s_mm) / (2.0 * step), ""


def crossing_sensitivities(phantom, geometry: SliceGeometry) -> list[tuple[Crossing, Sensitivity]]:
    """The sensitivity of each crossing of the column line of `geometry`.

    The column line goes through the UI position along eP. Central
    differences of 0.5 mm (shift of the UI position along eR and along eS)
    and 0.5 degrees (in-plane rotation, with the matrix recomputed). Matches
    a shifted or rotated crossing to the base crossing by `entering`.
    """
    matrix = logical_matrix(geometry.normal, geometry.inplane_rot_rad)
    e_p, e_r, e_s = matrix
    ui_position = scanner_position(geometry.position_mm)
    base_crossings = line_crossings(phantom, ui_position, e_p)

    shift_step = _SHIFT_STEP_MM
    rotation_step_rad = np.radians(_ROTATION_STEP_DEG)
    plus_matrix = logical_matrix(geometry.normal, geometry.inplane_rot_rad + rotation_step_rad)
    minus_matrix = logical_matrix(geometry.normal, geometry.inplane_rot_rad - rotation_step_rad)

    results = []
    for base in base_crossings:
        per_mm_r, note_r = _central_difference(
            line_crossings(phantom, ui_position + shift_step * e_r, e_p),
            line_crossings(phantom, ui_position - shift_step * e_r, e_p),
            base,
            shift_step,
            "the shift along eR",
        )
        per_mm_s, note_s = _central_difference(
            line_crossings(phantom, ui_position + shift_step * e_s, e_p),
            line_crossings(phantom, ui_position - shift_step * e_s, e_p),
            base,
            shift_step,
            "the shift along eS",
        )
        per_deg_inplane, note_rot = _central_difference(
            line_crossings(phantom, ui_position, plus_matrix[0]),
            line_crossings(phantom, ui_position, minus_matrix[0]),
            base,
            _ROTATION_STEP_DEG,
            "the in-plane rotation",
        )
        note = "; ".join(dict.fromkeys(n for n in (note_r, note_s, note_rot) if n))
        results.append(
            (
                base,
                Sensitivity(
                    per_mm_r=per_mm_r,
                    per_mm_s=per_mm_s,
                    per_deg_inplane=per_deg_inplane,
                    note=note,
                ),
            )
        )
    return results
