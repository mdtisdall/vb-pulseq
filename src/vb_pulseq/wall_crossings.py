"""The `vb-wall-crossings` command: predict and, for raw data, measure where the
column line crosses the ACR phantom walls and end faces.

For each run (a raw data file, `.dat`, or a protocol file, `.pro`), the command
reads the slice geometry, computes the logical axes and the logical shift
(`vb_pulseq.orientation`), and finds where the column line crosses the phantom
(`vb_pulseq.acr_phantom`). The column line goes through the UI position along
eP. For a raw data file, it also computes the profile (`vb_pulseq.twix.profile`)
and measures the walls in it (`vb_pulseq.wall_positions`).
"""

import argparse
from pathlib import Path

import numpy as np

from vb_pulseq import orientation, twix
from vb_pulseq.acr_phantom import Phantom, crossing_sensitivities
from vb_pulseq.wall_positions import filter_response, measure_walls

# The sequence puts 512 samples in the full (oversampled) profile, with sample 256
# (0-based) at k = 0. The pixel size is the readout FOV times the oversampling,
# divided by the number of samples (twix.profile, docs/plans/wall-crossings.md).
_NUM_SAMPLES = 512
_OVERSAMPLING = 2

# Table positions of different runs closer than this count as the same position.
_TABLE_POSITION_TOLERANCE_MM = 1e-6


def _pixel(s_mm: float, readout_fov_mm: float, readout_sign: int) -> float:
    """Pixel index of `s_mm` in the 512-sample profile, 256 at s_mm = 0."""
    pixel_size_mm = readout_fov_mm * _OVERSAMPLING / _NUM_SAMPLES
    return _NUM_SAMPLES / 2 + readout_sign * s_mm / pixel_size_mm


def _load_geometry(path: Path) -> tuple[twix.SliceGeometry, twix.Scan | None]:
    """The slice geometry of one run, and its `Scan` for a `.dat` file (`None` for a
    protocol file)."""
    if path.suffix == ".dat":
        scan = twix.read_scan(path)
        return scan.geometry, scan
    values = twix.read_protocol_file(path)
    return twix.geometry_from_protocol(values), None


def _process_run(
    path: Path,
    phantom: Phantom,
    args: argparse.Namespace,
    noise_response: np.ndarray | None,
) -> float:
    """Print the block for one run. Returns its table position, for the warning
    printed after all runs."""
    is_dat = path.suffix == ".dat"
    geometry, scan = _load_geometry(path)

    if geometry.patient_position not in ("HFS", ""):
        raise ValueError(f"{path}: patient position {geometry.patient_position!r} is not HFS")

    matrix = orientation.logical_matrix(geometry.normal, geometry.inplane_rot_rad)
    shift = orientation.logical_shift(matrix, geometry.position_mm)
    # + 0.0 turns -0.0 into 0.0 for printing.
    head_mm, left_mm, anterior_mm = (
        v + 0.0 for v in orientation.position_to_console(geometry.position_mm)
    )
    inplane_deg = np.degrees(geometry.inplane_rot_rad)
    sag, cor, tra = (float(v) for v in geometry.normal)

    print(path)
    if geometry.patient_position == "":
        print("  warning: no patient position in the file; assuming HFS")
    print(
        f"  normal (dSag, dCor, dTra) = ({sag:.4f}, {cor:.4f}, {tra:.4f})  "
        f"in-plane rotation {inplane_deg:.2f} deg"
    )
    print(f"  UI position: Head {head_mm:.2f}  Left {left_mm:.2f}  Anterior {anterior_mm:.2f} mm")
    print(f"  logical shift: P {shift[0]:.2f}  R {shift[1]:.2f}  S {shift[2]:.2f} mm")
    print(f"  table position: {geometry.table_position_mm:.2f} mm")

    pairs = crossing_sensitivities(phantom, geometry)
    if not pairs:
        print("  no crossing")
        return geometry.table_position_mm

    crossings = [crossing for crossing, _ in pairs]
    pixels = [
        _pixel(crossing.s_mm, geometry.readout_fov_mm, args.readout_sign) for crossing in crossings
    ]
    print(
        f"  {'surface':<10} {'':<9} {'s_mm':>9} {'pixel':>8} "
        f"{'per_mm_r':>10} {'per_mm_s':>10} {'per_deg':>9}  note"
    )
    for (crossing, sensitivity), pixel in zip(pairs, pixels):
        direction = "entering" if crossing.entering else "leaving"
        print(
            f"  {crossing.surface:<10} {direction:<9} {crossing.s_mm:>9.2f} {pixel:>8.1f} "
            f"{sensitivity.per_mm_r:>10.4f} {sensitivity.per_mm_s:>10.4f} "
            f"{sensitivity.per_deg_inplane:>9.4f}  {sensitivity.note}"
        )

    length_mm = crossings[-1].s_mm - crossings[0].s_mm
    print(f"  length inside: {length_mm:.2f} mm")

    has_end_face = any(crossing.surface != "wall" for crossing in crossings)
    if is_dat and has_end_face:
        print("  note: the plateau next to an end face can include internal structures")

    if is_dat:
        x_mm, profile_values = twix.profile(scan, args.readout_sign)
        if noise_response is not None:
            profile_values = profile_values / noise_response
        walls = measure_walls(
            x_mm,
            profile_values,
            crossings,
            args.window_mm,
            tuple(args.plateau_mm),
        )
        print(
            f"  {'surface':<10} {'predicted':>10} {'measured':>10} {'diff':>8} {'width':>8}  note"
        )
        for crossing, wall in zip(crossings, walls):
            diff_mm = wall.measured_mm - wall.predicted_mm
            print(
                f"  {crossing.surface:<10} {wall.predicted_mm:>10.2f} "
                f"{wall.measured_mm:>10.2f} {diff_mm:>+8.2f} {wall.edge_width_mm:>8.2f}  "
                f"{wall.note}"
            )

    return geometry.table_position_mm


def _build_parser() -> argparse.ArgumentParser:
    description = (__doc__ or "").strip().splitlines()[0]
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument(
        "runs",
        nargs="+",
        type=Path,
        metavar="RUN",
        help="raw data files (.dat) or protocol files (.pro)",
    )
    parser.add_argument(
        "--phantom-centre",
        required=True,
        nargs=3,
        type=float,
        metavar=("HEAD", "LEFT", "ANTERIOR"),
        help="phantom centre, console Head, Left, Anterior, mm",
    )
    parser.add_argument(
        "--phantom-tilt",
        nargs=2,
        type=float,
        default=(0.0, 0.0),
        metavar=("SAGITTAL", "CORONAL"),
        help="phantom tilt, sagittal and coronal, degrees (default 0 0)",
    )
    parser.add_argument("--readout-sign", type=int, choices=(1, -1), default=1)
    parser.add_argument(
        "--window-mm",
        type=float,
        default=10.0,
        help="window around the predicted crossing to look for the wall (default 10 mm)",
    )
    parser.add_argument(
        "--plateau-mm",
        nargs=2,
        type=float,
        default=(3.0, 15.0),
        metavar=("FROM", "TO"),
        help="distance range for the plateau and background medians (default 3 15 mm)",
    )
    parser.add_argument(
        "--noise",
        nargs="+",
        type=Path,
        default=None,
        metavar="NOISE.dat",
        help="raw data files to measure the filter response; divides each profile by it",
    )
    return parser


def main(argv: list[str] | None = None) -> None:
    parser = _build_parser()
    args = parser.parse_args(argv)

    try:
        noise_response = None
        if args.noise:
            noise_scans = [twix.read_scan(path) for path in args.noise]
            noise_response = filter_response(noise_scans)

        phantom = Phantom(
            centre_console_mm=tuple(args.phantom_centre),
            tilt_deg=tuple(args.phantom_tilt),
        )

        table_positions = []
        for run_path in args.runs:
            table_positions.append(_process_run(run_path, phantom, args, noise_response))
            print()
    except ValueError as err:
        raise SystemExit(str(err))

    if len(table_positions) > 1:
        spread = max(table_positions) - min(table_positions)
        if spread > _TABLE_POSITION_TOLERANCE_MM:
            print(
                "warning: the runs have different table positions; the phantom centre "
                "is valid for one table position only"
            )
