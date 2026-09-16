"""Readout-bandwidth design tool for vb-spin-echo.

For each candidate readout bandwidth, prints the dwell time, the ADC
bandwidth, the readout gradient, the shortest TE for each column width, the
fat shift and the relative SNR. Use it to pick a readout bandwidth for
`vb-spin-echo` before building any .seq files.
"""

import argparse
import math

import pypulseq as pp

from vb_pulseq.seq_utils import TIME_TOLERANCE
from vb_pulseq.spin_echo import (
    COLUMN_WIDTHS,
    SpinEchoParams,
    column_events,
    design_system,
    echo_timing,
    readout_events,
)

FAT_SHIFT_PPM = 3.4

# Bandwidths that `vb-spin-echo-bandwidths` prints by default, Hz/pixel.
TABLE_BANDWIDTHS = (50, 75, 100, 125, 150, 200, 260, 300, 350, 400, 425, 450)


def bandwidth_table(bandwidths=TABLE_BANDWIDTHS, system: pp.Opts | None = None) -> list[dict]:
    """Readout timing and the shortest TE for each column width, one row for each bandwidth.

    A row for a bandwidth whose readout gradient is above the system limit has
    only "requested" and "error".
    """
    system = system or design_system()
    columns = {
        width: column_events(SpinEchoParams(column_width_m=thickness), system)
        for width, thickness in COLUMN_WIDTHS.items()
    }
    fat_shift_hz = FAT_SHIFT_PPM * 1e-6 * system.gamma * system.B0
    rows = []
    for requested in bandwidths:
        params = SpinEchoParams(bandwidth_per_pixel_hz=requested)
        try:
            readout = readout_events(params, system)
        except ValueError as err:
            rows.append({"requested": requested, "error": str(err)})
            continue
        adc = readout.adc
        bandwidth = 1 / (adc.num_samples * adc.dwell)
        rows.append(
            {
                "requested": requested,
                "bandwidth_per_pixel": bandwidth,  # Hz
                "dwell": adc.dwell,  # s
                "adc_time": adc.num_samples * adc.dwell,  # s
                "readout_gradient": readout.gx.amplitude,  # Hz/m
                "shortest_te": {  # s
                    width: echo_timing(column, readout, system).shortest_te
                    for width, column in columns.items()
                },
                "fat_shift_pixels": fat_shift_hz / bandwidth,
            }
        )
    return rows


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Print the readout bandwidths that fit vb-spin-echo, with the shortest "
        "TE for each column width."
    )
    parser.add_argument(
        "bandwidths", nargs="*", type=float, default=list(TABLE_BANDWIDTHS), help="Hz/pixel"
    )
    args = parser.parse_args(argv)

    params = SpinEchoParams()
    system = design_system()
    te = params.te_s
    widths = list(COLUMN_WIDTHS)
    print(
        f"FOV {params.fov_readout_m * 1e3:g} mm, {params.readout_matrix} pixels, "
        f"{params.readout_oversampling}x oversampling, TE {te * 1e3:g} ms, gradients up to "
        f"{system.max_grad / system.gamma * 1e3:g} mT/m and {system.max_slew / system.gamma:g} T/m/s"
    )
    header = (
        f"{'BW/px Hz':>9} {'dwell us':>9} {'ADC BW kHz':>11} {'ADC ms':>7} {'Gx mT/m':>8} "
        + " ".join(f"{'TEmin ' + w + ' ms':>14}" for w in widths)
        + f" {'fits TE':>9} {'fat px':>7} {'rel SNR':>8}"
    )
    print(header)
    for row in bandwidth_table(args.bandwidths, system):
        if "error" in row:
            print(f"{row['requested']:>9g}  readout gradient exceeds the system limit")
            continue
        fits = [w for w in widths if te >= row["shortest_te"][w] - TIME_TOLERANCE]
        fits_text = "all" if len(fits) == len(widths) else (", ".join(fits) or "none")
        print(
            f"{row['bandwidth_per_pixel']:>9.0f} {row['dwell'] * 1e6:>9.2f} "
            f"{1 / row['dwell'] / 1e3:>11.1f} {row['adc_time'] * 1e3:>7.2f} "
            f"{row['readout_gradient'] / system.gamma * 1e3:>8.2f} "
            + " ".join(f"{row['shortest_te'][w] * 1e3:>14.2f}" for w in widths)
            + f" {fits_text:>9} {row['fat_shift_pixels']:>7.2f} "
            f"{math.sqrt(100 / row['bandwidth_per_pixel']):>8.2f}"
        )
    print("rel SNR: relative to 100 Hz/pixel. fat px: fat-water shift along the readout.")
