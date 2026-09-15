"""Spin echo that refocuses one column, with one ADC and no readout or phase encoding.

Each repetition: 90° excitation selective along the slice axis (z), slice
rephaser, crusher, 180° refocusing pulse selective along the phase-encode axis
(y), matched crusher, then an ADC window centered on the spin echo. Only the
column where the two selected slabs cross forms the echo. The column runs along
the readout axis (x), which has no gradients.

Both pulses are Shinnar-Le Roux (SLR) designs from sigpy with the same
duration, time-bandwidth product and thickness: a linear-phase excitation
pulse for the 90° and a spin-echo refocusing pulse for the 180°. SLR keeps both
actual profiles close to the nominal thickness, so the column cross-section is
roughly square (simulated FWHM about 5.1 mm × 4.7 mm for the 5 mm version and
3.1 mm × 2.8 mm for the 3 mm version). The command writes both versions.

The slice is positioned on the scanner UI. Gradients are in logical
coordinates (x = readout, y = phase encode, z = slice) and the RF pulses have
no frequency offset. The interpreter rotates the gradients of every block with
the UI orientation and sets the frequency of each pulse from its own select
gradient and the UI position, so the column follows the UI rotation and shift.
The first block sets the NOPOS, NOROT and NOSCL flags to 0 to record that
intent. docs/scanner-test-plan.md lists what still has to be checked on the
scanner.
"""

import argparse
import math
from dataclasses import dataclass
from pathlib import Path

import pypulseq as pp
from pypulseq.make_sigpy_pulse import sigpy_n_seq
from pypulseq.sigpy_pulse_opts import SigpyPulseOpts

# Label flags that, when 1, make the interpreter ignore the UI FOV position,
# rotation or scaling.
UI_POSITIONING_FLAGS = ("NOPOS", "NOROT", "NOSCL")


def prisma_system() -> pp.Opts:
    """Siemens 3T (Prisma-like) system limits."""
    return pp.Opts(
        max_grad=32,
        grad_unit="mT/m",
        max_slew=130,
        slew_unit="T/m/s",
        rf_ringdown_time=100e-6,
        rf_dead_time=100e-6,
        adc_dead_time=10e-6,
        B0=2.89,
    )


@dataclass(frozen=True)
class SpinEchoParams:
    te: float = 20e-3  # s
    tr: float = 500e-3  # s
    slice_thickness: float = 5e-3  # m, both pulses: the column width along y and z
    fov_readout: float = 256e-3  # m; only the FOV definition for the scanner UI uses it
    rf_duration: float = 6e-3  # s, both pulses
    time_bw_product: float = 6.0  # both pulses
    crusher_cycles: float = 4.0  # phase cycles across the column width, each crusher
    num_samples: int = 256
    adc_duration: float = 6.4e-3  # s
    num_repetitions: int = 1


# The column widths to compare on the scanner. `main` writes one
# vb_spin_echo_<width>.seq file for each.
VARIANTS = {
    "5mm": SpinEchoParams(slice_thickness=5e-3),
    "3mm": SpinEchoParams(slice_thickness=3e-3),
}


def _round_to_raster(t: float, raster: float) -> float:
    return round(t / raster) * raster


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
    """
    return sigpy_n_seq(
        flip_angle=flip_angle,
        phase_offset=phase_offset,
        system=system,
        duration=params.rf_duration,
        delay=system.rf_dead_time,
        slice_thickness=params.slice_thickness,
        time_bw_product=params.time_bw_product,
        pulse_cfg=SigpyPulseOpts(pulse_type="slr", ptype=ptype, ftype="ls"),
        return_gz=True,
        use=use,
        plot=False,
    )


def build_sequence(
    params: SpinEchoParams | None = None, system: pp.Opts | None = None
) -> pp.Sequence:
    params = params or SpinEchoParams()
    system = system or prisma_system()
    seq = pp.Sequence(system)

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

    # Echo timing: excitation center -> refocusing center -> ADC center,
    # each interval TE/2.
    ex_center = rf_ex.delay + pp.calc_rf_center(rf_ex)[0]
    ref_center = rf_ref.delay + pp.calc_rf_center(rf_ref)[0]
    raster = system.block_duration_raster

    delay_before_ref = _round_to_raster(
        params.te / 2
        - (pp.calc_duration(rf_ex, gz_ex) - ex_center)
        - pp.calc_duration(gz_reph)
        - pp.calc_duration(crusher)
        - ref_center,
        raster,
    )
    adc_delay = _round_to_raster(
        params.te / 2
        - (pp.calc_duration(rf_ref, gy_ref) - ref_center)
        - pp.calc_duration(crusher)
        - params.adc_duration / 2,
        raster,
    )
    if delay_before_ref < 0 or adc_delay < system.adc_dead_time:
        raise ValueError(
            f"TE {params.te * 1e3:g} ms is too short for these RF and crusher settings"
        )

    adc = pp.make_adc(
        num_samples=params.num_samples,
        duration=params.adc_duration,
        delay=adc_delay,
        system=system,
    )

    blocks = [
        (rf_ex, gz_ex),
        (gz_reph,),
        (pp.make_delay(delay_before_ref),) if delay_before_ref > 0 else None,
        (crusher,),
        (rf_ref, gy_ref),
        (crusher,),
        (adc,),
    ]
    blocks = [b for b in blocks if b is not None]
    repetition_duration = sum(pp.calc_duration(*b) for b in blocks)
    tr_fill = _round_to_raster(params.tr - repetition_duration, raster)
    if tr_fill < 0:
        raise ValueError(f"TR {params.tr * 1e3:g} ms is shorter than one repetition")
    if tr_fill > 0:
        blocks.append((pp.make_delay(tr_fill),))

    # Flags persist until set again, so setting them once in the first block
    # covers the whole sequence.
    ui_positioning = [
        pp.make_label(label=flag, type="SET", value=False) for flag in UI_POSITIONING_FLAGS
    ]
    for rep in range(params.num_repetitions):
        for i, block in enumerate(blocks):
            labels = ui_positioning if rep == 0 and i == 0 else []
            seq.add_block(*block, *labels)

    seq.set_definition("Name", f"vb_spin_echo_{params.slice_thickness * 1e3:g}mm")
    # Readout, phase encode, slice. The phase-encode FOV is the column width, so
    # UI scaling (NOSCL = 0) of the y select gradient starts from 1.
    seq.set_definition("FOV", [params.fov_readout, params.slice_thickness, params.slice_thickness])
    seq.set_definition("TE", params.te)
    seq.set_definition("TR", params.tr)
    seq.set_definition("SliceThickness", params.slice_thickness)
    return seq


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "output_dir",
        nargs="?",
        default=".",
        help="directory for the vb_spin_echo_<width>.seq files",
    )
    args = parser.parse_args(argv)

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for width, params in VARIANTS.items():
        seq = build_sequence(params)
        ok, report = seq.check_timing()
        if not ok:
            raise SystemExit(f"Timing check failed for {width}:\n" + "\n".join(report))
        out = out_dir / f"vb_spin_echo_{width}.seq"
        seq.write(str(out))
        print(f"Wrote {out}")


if __name__ == "__main__":
    main()
