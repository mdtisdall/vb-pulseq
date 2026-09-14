"""Slice-selective spin echo with one ADC and no readout or phase encoding.

Each repetition: 90° slice-selective excitation, slice rephaser, crusher,
180° slice-selective refocusing pulse, matched crusher, then an ADC window
centered on the spin echo. Only the slice (z) axis has gradients.
"""

import argparse
import math
from dataclasses import dataclass

import pypulseq as pp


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
    slice_thickness: float = 5e-3  # m
    rf_duration: float = 3e-3  # s, both pulses
    time_bw_product: float = 4.0
    crusher_cycles: float = 4.0  # phase cycles across the slice, each crusher
    num_samples: int = 256
    adc_duration: float = 6.4e-3  # s
    num_repetitions: int = 1


def _round_to_raster(t: float, raster: float) -> float:
    return round(t / raster) * raster


def build_sequence(
    params: SpinEchoParams | None = None, system: pp.Opts | None = None
) -> pp.Sequence:
    params = params or SpinEchoParams()
    system = system or prisma_system()
    seq = pp.Sequence(system)

    rf_ex, gz_ex, gz_reph = pp.make_sinc_pulse(
        flip_angle=math.pi / 2,
        system=system,
        duration=params.rf_duration,
        delay=system.rf_dead_time,
        slice_thickness=params.slice_thickness,
        apodization=0.5,
        time_bw_product=params.time_bw_product,
        return_gz=True,
        use="excitation",
    )
    rf_ref, gz_ref, _ = pp.make_sinc_pulse(
        flip_angle=math.pi,
        phase_offset=math.pi / 2,
        system=system,
        duration=params.rf_duration,
        delay=system.rf_dead_time,
        slice_thickness=params.slice_thickness,
        apodization=0.5,
        time_bw_product=params.time_bw_product,
        return_gz=True,
        use="refocusing",
    )
    crusher = pp.make_trapezoid(
        channel="z",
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
        - (pp.calc_duration(rf_ref, gz_ref) - ref_center)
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
        (rf_ref, gz_ref),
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

    for _ in range(params.num_repetitions):
        for block in blocks:
            seq.add_block(*block)

    seq.set_definition("Name", "se_slice_fid")
    seq.set_definition("TE", params.te)
    seq.set_definition("TR", params.tr)
    seq.set_definition("SliceThickness", params.slice_thickness)
    return seq


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("output", nargs="?", default="spin_echo.seq")
    args = parser.parse_args(argv)

    seq = build_sequence()
    ok, report = seq.check_timing()
    if not ok:
        raise SystemExit("Timing check failed:\n" + "\n".join(report))
    seq.write(args.output)
    print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()
