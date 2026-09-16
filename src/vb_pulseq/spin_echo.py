"""Spin echo that refocuses one column and reads out a profile along it.

Each repetition: 90° excitation selective along the slice axis (z), slice
rephaser and readout prephaser, crusher, 180° refocusing pulse selective along
the phase-encode axis (y), matched crusher, then a readout gradient (x) with
the spin echo (k = 0) on ADC sample N/2 (0-based), where FFT-based
reconstruction and ISMRMRD expect k = 0. Only the column where the two selected slabs
cross forms the echo. The column runs along the readout axis, so the readout
encodes a 1-D profile along it: 128 mm FOV at 0.5 mm (256 pixels), sampled with
2x oversampling (512 ADC samples) so that the edges of the Siemens receive
bandpass filter fall outside the encoded FOV.

Both pulses are Shinnar-Le Roux (SLR) designs from sigpy with the same
duration, time-bandwidth product and thickness: a linear-phase excitation
pulse for the 90° and a spin-echo refocusing pulse for the 180°. The excitation
cancels the phase of sigpy's minimum-phase alpha, so the slice rephaser leaves
only about 0.14 rad of phase across the slice. SLR keeps both actual profiles
close to the nominal thickness, so the column cross-section is roughly square
(simulated FWHM about 5.1 mm × 4.7 mm for the 5 mm version and 3.1 mm × 2.8 mm
for the 3 mm version).

Gradients are capped at 20 mT/m and 50 T/m/s (`design_system`), below the
hardware limits. This caps the readout bandwidth at about 426 Hz/pixel, and the
crushers use 3 cycles so that every version fits TE 20 ms.

`vb-spin-echo` writes one file for each column width (5 mm, 3 mm) and readout
bandwidth (100, 260, 400 Hz/pixel), all at TE 20 ms and TR 5 s with 10 averages.
Each average is one TR. The block with the ADC of average i sets the AVG
counter to i (0-based), so the raw data header of each ADC gives its average.
`shortest_tr` gives the shortest TR. `vb-spin-echo-bandwidths` prints the readout
bandwidths that fit, with the shortest TE for each.

The column is positioned on the scanner UI. Gradients are in logical
coordinates (x = readout, y = phase encode, z = slice) and the RF pulses and
ADC have no frequency offset. The interpreter rotates the gradients of every
block with the UI orientation and derives the RF and ADC frequencies from the
gradients and the UI position, so the column and its readout follow the UI
rotation and shift. The first block sets the NOPOS, NOROT and NOSCL flags to 0
to record that intent. docs/scanner-test-plan.md lists what still has to be
checked on the scanner.
"""

import argparse
import math
from dataclasses import dataclass
from itertools import accumulate
from pathlib import Path
from types import SimpleNamespace

import pypulseq as pp
from pypulseq.make_sigpy_pulse import sigpy_n_seq
from pypulseq.sigpy_pulse_opts import SigpyPulseOpts

from vb_pulseq.seq_utils import TIME_TOLERANCE, sample_time

# Label flags that, when 1, make the interpreter ignore the UI FOV position,
# rotation or scaling.
UI_POSITIONING_FLAGS = ("NOPOS", "NOROT", "NOSCL")

FAT_SHIFT_PPM = 3.4
ADC_DELAY_RASTER = 1e-6  # s, the .seq file stores ADC delays in µs


def _siemens_3t(max_grad: float, max_slew: float) -> pp.Opts:
    """Siemens 3T timing and field, with gradient limits in mT/m and T/m/s."""
    return pp.Opts(
        max_grad=max_grad,
        grad_unit="mT/m",
        max_slew=max_slew,
        slew_unit="T/m/s",
        rf_ringdown_time=100e-6,
        rf_dead_time=100e-6,
        adc_dead_time=10e-6,
        B0=2.89,
    )


def prisma_system() -> pp.Opts:
    """Siemens 3T (Prisma-like) hardware limits."""
    return _siemens_3t(max_grad=32, max_slew=130)


def design_system() -> pp.Opts:
    """Limits that vb-spin-echo is built with: gradients capped at 20 mT/m and 50 T/m/s."""
    return _siemens_3t(max_grad=20, max_slew=50)


@dataclass(frozen=True)
class SpinEchoParams:
    te: float = 20e-3  # s
    tr: float = 5.0  # s
    slice_thickness: float = 5e-3  # m, both pulses: the column width along y and z
    rf_duration: float = 6e-3  # s, both pulses
    time_bw_product: float = 6.0  # both pulses
    crusher_cycles: float = 3.0  # phase cycles across the column width, each crusher
    fov_readout: float = 128e-3  # m, encoded FOV along the column
    readout_matrix: int = 256  # pixels: 0.5 mm at 128 mm
    readout_oversampling: int = 2  # ADC samples for each pixel
    bandwidth_per_pixel: float = 260.0  # Hz, 1 / ADC duration
    num_averages: int = 10  # one TR each; the AVG counter of each ADC gives its average


# The versions to compare on the scanner. `main` writes one
# vb_spin_echo_<name>.seq file for each.
COLUMN_WIDTHS = {"5mm": 5e-3, "3mm": 3e-3}
BANDWIDTHS = (100, 260, 400)  # Hz/pixel


def variant_name(params: SpinEchoParams) -> str:
    return f"{params.slice_thickness * 1e3:g}mm_bw{params.bandwidth_per_pixel:g}"


VARIANTS = {
    variant_name(params): params
    for params in (
        SpinEchoParams(slice_thickness=thickness, bandwidth_per_pixel=bandwidth)
        for thickness in COLUMN_WIDTHS.values()
        for bandwidth in BANDWIDTHS
    )
}

# Bandwidths that `vb-spin-echo-bandwidths` prints by default, Hz/pixel.
TABLE_BANDWIDTHS = (50, 75, 100, 125, 150, 200, 260, 300, 350, 400, 425, 450)


def _round_to_raster(t: float, raster: float) -> float:
    return round(t / raster) * raster


def _ceil_to_raster(t: float, raster: float) -> float:
    """Smallest multiple of `raster` that is at least `t`.

    `t / raster` is rounded to 6 decimals first, so that a value such as
    3.0000000001 rasters does not give 4.
    """
    return math.ceil(round(t / raster, 6)) * raster


def echo_sample(num_samples: int) -> int:
    """0-based ADC sample at k = 0: N/2, where FFT-based reconstruction and ISMRMRD expect it."""
    return num_samples // 2


def _slr_pulse(
    flip_angle: float,
    ptype: str,
    use: str,
    params: SpinEchoParams,
    system: pp.Opts,
    phase_offset: float = 0.0,
):
    """SLR pulse with its select gradient (on z) and rephaser.

    ptype "ex" designs the |Mxy| profile of a linear-phase excitation; "se"
    designs the |beta|^2 profile that a crushed spin-echo refocusing pulse
    needs.

    For "ex", cancel_alpha_phs removes the phase of sigpy's minimum-phase
    alpha from Mxy = 2 conj(alpha) beta. Without it, the rephaser (half the
    flat-top area) leaves about 0.7 rad of phase across the slice.
    """
    return sigpy_n_seq(
        flip_angle=flip_angle,
        phase_offset=phase_offset,
        system=system,
        duration=params.rf_duration,
        delay=system.rf_dead_time,
        slice_thickness=params.slice_thickness,
        time_bw_product=params.time_bw_product,
        pulse_cfg=SigpyPulseOpts(
            pulse_type="slr", ptype=ptype, ftype="ls", cancel_alpha_phs=ptype == "ex"
        ),
        return_gz=True,
        use=use,
        plot=False,
    )


@dataclass(frozen=True)
class ColumnEvents:
    """Excitation with its select gradient, slice rephaser, refocusing pulse with its
    select gradient, and crusher."""

    rf_ex: SimpleNamespace
    gz_ex: SimpleNamespace
    gz_reph: SimpleNamespace
    rf_ref: SimpleNamespace
    gy_ref: SimpleNamespace
    crusher: SimpleNamespace


@dataclass(frozen=True)
class ReadoutEvents:
    """Readout gradient, its ADC, and the prephaser that goes before the 180°."""

    gx: SimpleNamespace
    adc: SimpleNamespace
    gx_pre: SimpleNamespace


@dataclass(frozen=True)
class EchoTiming:
    """Echo timing of one TR with no TE fill: the two halves and the TE they allow."""

    first: float  # s, excitation center -> refocusing center
    second: float  # s, refocusing center -> echo sample
    shortest_te: float  # s


def _column_events(params: SpinEchoParams, system: pp.Opts) -> ColumnEvents:
    """Excitation, slice rephaser, refocusing pulse and crusher. Designs the SLR pulses."""
    # Same duration, time-bandwidth product and thickness for both pulses, so
    # both select gradients have the same amplitude.
    rf_ex, gz_ex, gz_reph = _slr_pulse(math.pi / 2, "ex", "excitation", params, system)
    rf_ref, gy_ref, _ = _slr_pulse(
        math.pi, "se", "refocusing", params, system, phase_offset=math.pi / 2
    )
    gy_ref.channel = "y"  # sigpy_n_seq always returns the select gradient on z
    crusher = pp.make_trapezoid(
        channel="y",
        system=system,
        area=params.crusher_cycles / params.slice_thickness,
    )
    return ColumnEvents(
        rf_ex=rf_ex, gz_ex=gz_ex, gz_reph=gz_reph, rf_ref=rf_ref, gy_ref=gy_ref, crusher=crusher
    )


def _readout_gradient_and_adc(
    params: SpinEchoParams, system: pp.Opts
) -> tuple[SimpleNamespace, SimpleNamespace]:
    """Readout gradient and its ADC, from the readout bandwidth.

    The echo (k = 0) is on ADC sample N/2, at the flat-top center to within the
    1 µs raster of the ADC delay.

    Raises ValueError when the readout gradient is above the system limit.
    """
    num_samples = params.readout_matrix * params.readout_oversampling
    dwell = _round_to_raster(1 / (params.bandwidth_per_pixel * num_samples), system.adc_raster_time)
    adc_time = num_samples * dwell
    # pypulseq puts sample i at (i + 0.5) dwell after the ADC delay.
    echo_offset = (echo_sample(num_samples) + 0.5) * dwell
    # The ADC starts half a dwell before it would if centered on the flat top, and
    # its delay is rounded to 1 µs, so the flat top is one dwell and 1 µs longer
    # than the ADC. A flat top on a 2 * gradient raster puts its center on the raster.
    flat_time = _ceil_to_raster(adc_time + dwell + ADC_DELAY_RASTER, 2 * system.grad_raster_time)
    # k-space covered while the ADC samples: readout_matrix / fov_readout.
    amplitude = params.readout_matrix / params.fov_readout / adc_time
    gx = pp.make_trapezoid(
        channel="x", system=system, flat_time=flat_time, flat_area=amplitude * flat_time
    )
    adc = pp.make_adc(
        num_samples=num_samples,
        dwell=dwell,
        delay=_round_to_raster(gx.rise_time + flat_time / 2 - echo_offset, ADC_DELAY_RASTER),
        system=system,
    )
    return gx, adc


def _readout_prephaser(
    gx: SimpleNamespace, adc: SimpleNamespace, system: pp.Opts
) -> SimpleNamespace:
    """Readout prephaser gradient."""
    # Same sign as the readout: the 180° inverts it. The area is the readout area
    # up to the echo sample, so k = 0 is exactly on that sample.
    echo_time = sample_time(adc, echo_sample(adc.num_samples))
    gx_pre = pp.make_trapezoid(
        channel="x", system=system, area=gx.amplitude * (echo_time - gx.rise_time / 2)
    )
    return gx_pre


def _readout_events(params: SpinEchoParams, system: pp.Opts) -> ReadoutEvents:
    """Readout gradient, its ADC, and the prephaser that goes before the 180°."""
    gx, adc = _readout_gradient_and_adc(params, system)
    gx_pre = _readout_prephaser(gx, adc, system)
    return ReadoutEvents(gx=gx, adc=adc, gx_pre=gx_pre)


def _tr_blocks(
    column: ColumnEvents, readout: ReadoutEvents, te_fills: tuple[float, float]
) -> dict[str, tuple]:
    """The blocks of one TR in play order, from the excitation to the end of the readout,
    without the delay that fills the TR.

    `te_fills` are the two delays that set TE: before the refocusing pulse and before
    the readout. A block of zero duration is not written, so a TE fill of 0 is left out.
    """
    fill_before_ref, fill_before_readout = te_fills
    blocks = {
        "excitation": (column.rf_ex, column.gz_ex),
        "rephase_prephase": (column.gz_reph, readout.gx_pre),
        "te_fill_1": (pp.make_delay(fill_before_ref),),
        "crusher_before": (column.crusher,),
        "refocusing": (column.rf_ref, column.gy_ref),
        "crusher_after": (column.crusher,),
        "te_fill_2": (pp.make_delay(fill_before_readout),),
        "readout": (readout.gx, readout.adc),
    }
    return {name: events for name, events in blocks.items() if pp.calc_duration(*events) > 0}


def _block_starts(blocks: dict[str, tuple]) -> dict[str, float]:
    """Start time (s) of each block, from the start of the first one."""
    durations = (pp.calc_duration(*events) for events in blocks.values())
    return dict(zip(blocks, accumulate(durations, initial=0.0)))


def _rf_center(rf: SimpleNamespace) -> float:
    """Time (s) of the center of `rf` from the start of its block."""
    return rf.delay + pp.calc_rf_center(rf)[0]


def _echo_timing(column: ColumnEvents, readout: ReadoutEvents, system: pp.Opts) -> EchoTiming:
    """Shortest excitation center -> refocusing center and refocusing center -> echo sample
    times, from the block start times of a TR with no TE fill, and the shortest TE they
    allow: twice the longer half, rounded up so that TE/2 stays on the block raster."""
    blocks = _tr_blocks(column, readout, (0.0, 0.0))
    starts = _block_starts(blocks)
    excitation = starts["excitation"] + _rf_center(column.rf_ex)
    refocusing = starts["refocusing"] + _rf_center(column.rf_ref)
    echo = starts["readout"] + sample_time(readout.adc, echo_sample(readout.adc.num_samples))
    first, second = refocusing - excitation, echo - refocusing
    return EchoTiming(
        first=first,
        second=second,
        shortest_te=_ceil_to_raster(2 * max(first, second), 2 * system.block_duration_raster),
    )


def _repetition_blocks(
    params: SpinEchoParams, column: ColumnEvents, readout: ReadoutEvents, system: pp.Opts
) -> dict[str, tuple]:
    """The blocks of one TR at this TE, without the delay that fills the TR.

    Raises ValueError when TE is too short for these settings.
    """
    echo = _echo_timing(column, readout, system)
    if params.te < echo.shortest_te - TIME_TOLERANCE:
        raise ValueError(
            f"TE {params.te * 1e3:g} ms is too short for these RF, crusher and readout "
            f"settings; the shortest is {echo.shortest_te * 1e3:g} ms"
        )
    # Echo timing: excitation center -> refocusing center -> echo sample, each
    # interval TE/2. The two fills make up what the blocks themselves are short of.
    raster = system.block_duration_raster
    te_fills = (
        _round_to_raster(params.te / 2 - echo.first, raster),
        _round_to_raster(params.te / 2 - echo.second, raster),
    )
    return _tr_blocks(column, readout, te_fills)


def shortest_tr(params: SpinEchoParams | None = None, system: pp.Opts | None = None) -> float:
    """Shortest TR (s) for these settings: each TR ends with its readout, with no delay."""
    params = params or SpinEchoParams()
    system = system or design_system()
    blocks = _repetition_blocks(
        params, _column_events(params, system), _readout_events(params, system), system
    )
    duration = sum(pp.calc_duration(*b) for b in blocks.values())
    return _ceil_to_raster(duration, system.block_duration_raster)


def build_sequence(
    params: SpinEchoParams | None = None, system: pp.Opts | None = None
) -> pp.Sequence:
    params = params or SpinEchoParams()
    system = system or design_system()
    seq = pp.Sequence(system)

    column = _column_events(params, system)
    readout = _readout_events(params, system)
    blocks = _repetition_blocks(params, column, readout, system)
    raster = system.block_duration_raster
    repetition_duration = sum(pp.calc_duration(*b) for b in blocks.values())
    if params.tr < repetition_duration - TIME_TOLERANCE:
        shortest = _ceil_to_raster(repetition_duration, raster)
        raise ValueError(
            f"TR {params.tr * 1e3:g} ms is shorter than one repetition; the shortest is "
            f"{shortest * 1e3:g} ms"
        )
    tr_fill = _round_to_raster(params.tr - repetition_duration, raster)
    if tr_fill > 0:
        blocks["tr_fill"] = (pp.make_delay(tr_fill),)

    # Flags persist until set again, so setting them once in the first block
    # covers the whole sequence.
    ui_positioning = [
        pp.make_label(label=flag, type="SET", value=False) for flag in UI_POSITIONING_FLAGS
    ]
    first_block_key = next(iter(blocks))
    for avg in range(params.num_averages):
        for block_name, block in blocks.items():
            labels = ui_positioning if avg == 0 and block_name == first_block_key else []
            if block_name == "readout":
                # Labels in a block apply before its ADC.
                labels = [*labels, pp.make_label(label="AVG", type="SET", value=avg)]
            seq.add_block(*block, *labels)

    seq.set_definition("Name", f"vb_spin_echo_{variant_name(params)}")
    # Readout, phase encode, slice. Along x the FOV is the encoded FOV (the ADC
    # samples twice that); along y and z it is the column width. UI scaling
    # (NOSCL = 0) of each gradient starts from 1.
    seq.set_definition("FOV", [params.fov_readout, params.slice_thickness, params.slice_thickness])
    seq.set_definition("TE", params.te)
    seq.set_definition("TR", params.tr)
    seq.set_definition("SliceThickness", params.slice_thickness)
    seq.set_definition("ReadoutOversamplingFactor", params.readout_oversampling)
    seq.set_definition("BandwidthPerPixel", 1 / (readout.adc.num_samples * readout.adc.dwell))
    return seq


def bandwidth_table(bandwidths=TABLE_BANDWIDTHS, system: pp.Opts | None = None) -> list[dict]:
    """Readout timing and the shortest TE for each column width, one row for each bandwidth.

    A row for a bandwidth whose readout gradient is above the system limit has
    only "requested" and "error".
    """
    system = system or design_system()
    columns = {
        width: _column_events(SpinEchoParams(slice_thickness=thickness), system)
        for width, thickness in COLUMN_WIDTHS.items()
    }
    fat_shift_hz = FAT_SHIFT_PPM * 1e-6 * system.gamma * system.B0
    rows = []
    for requested in bandwidths:
        params = SpinEchoParams(bandwidth_per_pixel=requested)
        try:
            readout = _readout_events(params, system)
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
                    width: _echo_timing(column, readout, system).shortest_te
                    for width, column in columns.items()
                },
                "fat_shift_pixels": fat_shift_hz / bandwidth,
            }
        )
    return rows


def bandwidths_main(argv: list[str] | None = None) -> None:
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
    te = params.te
    widths = list(COLUMN_WIDTHS)
    print(
        f"FOV {params.fov_readout * 1e3:g} mm, {params.readout_matrix} pixels, "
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


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "output_dir",
        nargs="?",
        default=".",
        help="directory for the vb_spin_echo_<name>.seq files",
    )
    args = parser.parse_args(argv)

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, params in VARIANTS.items():
        seq = build_sequence(params)
        ok, report = seq.check_timing()
        if not ok:
            raise SystemExit(f"Timing check failed for {name}:\n" + "\n".join(report))
        out = out_dir / f"vb_spin_echo_{name}.seq"
        seq.write(str(out))
        print(f"Wrote {out}")


if __name__ == "__main__":
    main()
