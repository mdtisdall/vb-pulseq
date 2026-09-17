"""The `vb-edge-fit` command: fit one edge scan across a phantom wall.

An edge scan is one raw data file for each step of a spin-echo column across a
flat phantom wall, with the column stepped along the logical R or S axis while
the other logical shifts and the orientation stay the same. `read_edge_scan`
reads the files, finds the step axis, and sums each profile over a region of
the readout. `main` loads the `.seq` file that predicts the column shape,
fits the wall position with `vb_pulseq.edge_fit`, and prints the result.
"""

import argparse
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pypulseq as pp

from vb_pulseq import orientation, twix
from vb_pulseq.edge_fit import MIN_STEPS, coarse_fits, data_widths, fit_edge
from vb_pulseq.edge_model import edge_model
from vb_pulseq.seq_utils import slice_thickness

# Logical axis name -> index into a (P, R, S) shift array.
_AXIS_INDEX = {"R": 1, "S": 2}
_AXIS_NAMES = ("P", "R", "S")

# Each element of a later file's matrix must match the first file within this.
MATRIX_TOLERANCE = 1e-6
# The two logical shifts other than the step axis must not change by more than this.
STEP_TOLERANCE_MM = 0.01
# The .seq SliceThickness and the protocol thickness must agree within this to skip
# the warning; a difference this small is float round-trip, not a real mismatch.
THICKNESS_WARNING_TOLERANCE_MM = 1e-6


@dataclass(frozen=True)
class EdgeScan:
    axis: str  # "R" or "S"
    u_mm: np.ndarray  # step positions, in file order
    signal: np.ndarray  # sum of the profile over the region, for each file
    matrix: np.ndarray  # rows eP, eR, eS
    first_position_mm: np.ndarray  # (dSag, dCor, dTra) of the first file
    thickness_mm: float = float("nan")  # protocol slice thickness of the files


def read_edge_scan(
    paths: Sequence[Path], region_mm: tuple[float, float], readout_sign: int = 1
) -> EdgeScan:
    """Read the raw data files of one edge scan, one file for each step.

    Reads the geometry of each file with `twix.read_scan`, and the logical matrix and
    shift with `orientation.logical_matrix` and `orientation.logical_shift`. The step
    axis is "R" or "S", whichever logical shift has the larger range across the files.
    For each file, sums `twix.profile` over `region_mm` (mm along the readout, from the
    UI position). `region_mm` does not need to be sorted.

    Raises ValueError when a later file's orientation, slice thickness or table
    position differs from the first file, when the two logical shifts other than the
    step axis change by more than STEP_TOLERANCE_MM mm across the files, or when
    `region_mm` has no readout position inside a file's profile.
    """
    paths = [Path(p) for p in paths]
    scans = [twix.read_scan(p) for p in paths]
    first = scans[0]
    matrix = orientation.logical_matrix(first.geometry.normal, first.geometry.inplane_rot_rad)

    for scan in scans[1:]:
        other_matrix = orientation.logical_matrix(
            scan.geometry.normal, scan.geometry.inplane_rot_rad
        )
        if np.max(np.abs(other_matrix - matrix)) > MATRIX_TOLERANCE:
            raise ValueError(f"{scan.path}: the orientation differs from {first.path}")
        if scan.geometry.thickness_mm != first.geometry.thickness_mm:
            raise ValueError(f"{scan.path}: the slice thickness differs from {first.path}")
        if scan.geometry.table_position_mm != first.geometry.table_position_mm:
            raise ValueError(f"{scan.path}: the table position differs from {first.path}")

    shifts = np.array(
        [orientation.logical_shift(matrix, scan.geometry.position_mm) for scan in scans]
    )
    axis = "R" if np.ptp(shifts[:, 1]) >= np.ptp(shifts[:, 2]) else "S"
    for name, index in zip(_AXIS_NAMES, range(3)):
        if index == _AXIS_INDEX[axis]:
            continue
        if np.ptp(shifts[:, index]) > STEP_TOLERANCE_MM:
            raise ValueError(
                f"the {name} shift changes by more than {STEP_TOLERANCE_MM} mm across the files"
            )

    region_from, region_to = sorted(float(v) for v in region_mm)
    signal = np.empty(len(scans))
    for i, scan in enumerate(scans):
        positions_mm, magnitude = twix.profile(scan, readout_sign)
        mask = (positions_mm >= region_from) & (positions_mm <= region_to)
        if not np.any(mask):
            raise ValueError(
                f"{scan.path}: the region {region_from:g} to {region_to:g} mm has no readout "
                f"position in the profile ({positions_mm.min():g} to {positions_mm.max():g} mm)"
            )
        signal[i] = magnitude[mask].sum()

    return EdgeScan(
        axis=axis,
        u_mm=shifts[:, _AXIS_INDEX[axis]],
        signal=signal,
        matrix=matrix,
        first_position_mm=first.geometry.position_mm,
        thickness_mm=first.geometry.thickness_mm,
    )


def wall_console_position(scan: EdgeScan, wall_mm: float) -> tuple[float, float, float]:
    """Console Head, Left, Anterior of the column centre on the wall.

    Moves the first file's position along the row of the step axis by
    (wall_mm - the first file's step position), in scanner coordinates
    (`orientation.scanner_position`), then converts back with the same, self-inverse
    diagonal and `orientation.position_to_console`.
    """
    axis_index = _AXIS_INDEX[scan.axis]
    first_scanner_mm = orientation.scanner_position(scan.first_position_mm)
    wall_scanner_mm = first_scanner_mm + (wall_mm - float(scan.u_mm[0])) * scan.matrix[axis_index]
    wall_position_mm = orientation.scanner_position(wall_scanner_mm)
    return orientation.position_to_console(wall_position_mm)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Fit one edge scan across a phantom wall to the column profile that a "
        ".seq file predicts."
    )
    parser.add_argument(
        "files", nargs="+", type=Path, help="raw data files (.dat), one for each step"
    )
    parser.add_argument("--seq", required=True, type=Path, help="the .seq file that the scan ran")
    parser.add_argument(
        "--region",
        required=True,
        nargs=2,
        type=float,
        metavar=("FROM", "TO"),
        help="part of the profile to sum, mm along the readout from the UI position",
    )
    parser.add_argument("--readout-sign", type=int, choices=(1, -1), default=1)
    parser.add_argument(
        "--every", type=int, default=None, help="also print the fit of every N-th step"
    )
    profile_group = parser.add_mutually_exclusive_group()
    profile_group.add_argument(
        "--complex",
        dest="complex_profile",
        action="store_true",
        default=True,
        help="fit the complex column profile (default)",
    )
    profile_group.add_argument(
        "--magnitude",
        dest="complex_profile",
        action="store_false",
        help="fit the magnitude column profile",
    )
    args = parser.parse_args(argv)
    if args.every is not None and args.every < 2:
        parser.error("--every must be 2 or more")

    try:
        scan = read_edge_scan(args.files, tuple(args.region), args.readout_sign)
        seq = pp.Sequence()
        seq.read(str(args.seq))
        model = edge_model(seq, scan.axis, complex_profile=args.complex_profile)
        fit = fit_edge(model, scan.u_mm, scan.signal)
        data_fwhm_mm, data_edge_mm = data_widths(scan.u_mm, scan.signal)
        every_fits = coarse_fits(model, scan.u_mm, scan.signal, args.every) if args.every else []
    except ValueError as err:
        raise SystemExit(str(err))

    nominal_m = slice_thickness(seq)
    if (
        nominal_m is not None
        and abs(nominal_m * 1e3 - scan.thickness_mm) > THICKNESS_WARNING_TOLERANCE_MM
    ):
        print(
            f"warning: the .seq SliceThickness ({nominal_m * 1e3:g} mm) differs from the "
            f"protocol thickness ({scan.thickness_mm:g} mm)"
        )

    print(
        f"step axis {scan.axis}, {len(args.files)} files, region "
        f"{min(args.region):g} to {max(args.region):g} mm, readout sign "
        f"{args.readout_sign:+d}, {'complex' if args.complex_profile else 'magnitude'} profile"
    )
    print(f"{'file':<40} {'u_mm':>10} {'signal':>14}")
    for path, u, s in zip(args.files, scan.u_mm, scan.signal):
        print(f"{path!s:<40} {u:>10.4f} {s:>14.6g}")

    head_mm, left_mm, anterior_mm = wall_console_position(scan, fit.wall_mm)
    print()
    print(
        f"wall {fit.wall_mm:>10.4f} +/- {fit.wall_sd_mm:.4f} mm along {scan.axis}  "
        f"(Head {head_mm:.4f}, Left {left_mm:.4f}, Anterior {anterior_mm:.4f})"
    )
    print(
        f"scale {fit.scale:.4f} +/- {fit.scale_sd:.4f}  amplitude {fit.amplitude:.6g}  "
        f"baseline {fit.baseline:.6g}  side {fit.side:+d}  steps {fit.steps}"
    )
    print(f"FWHM (fit)   {fit.fwhm_mm:.4f} mm   edge width (fit)   {fit.edge_width_mm:.4f} mm")
    print(f"FWHM (data)  {data_fwhm_mm:.4f} mm   edge width (data)  {data_edge_mm:.4f} mm")
    print(f"RMS residual {fit.rms_residual:.6g}")

    if args.every:
        # Label each printed fit with its start offset (0 to every - 1). coarse_fits
        # skips an offset whose subset has fewer than MIN_STEPS steps, so the offsets
        # here are filtered the same way, to stay lined up with its returned list.
        offsets = [
            offset
            for offset in range(args.every)
            if np.arange(offset, scan.u_mm.size, args.every).size >= MIN_STEPS
        ]
        print()
        print(f"coarse fits, every {args.every} steps:")
        print(
            f"{'offset':>6} {'steps':>6} {'wall_mm':>10} {'d_wall_mm':>10} "
            f"{'scale':>8} {'rms_residual':>13}"
        )
        for offset, coarse in zip(offsets, every_fits):
            print(
                f"{offset:>6} {coarse.steps:>6} {coarse.wall_mm:>10.4f} "
                f"{coarse.wall_mm - fit.wall_mm:>+10.4f} {coarse.scale:>8.4f} "
                f"{coarse.rms_residual:>13.6g}"
            )
