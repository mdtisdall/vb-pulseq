"""Column cross-section of a spin echo whose excitation and refocusing pulses
select different axes.

Only the column where the two selected slabs cross gives an echo. The
cross-section map is the product of the 90 degree |Mxy| profile along one
axis and the 180 degree |beta|^2 profile along the other axis, both simulated
by `rf_profiles.pulse_profiles`.
"""

from dataclasses import dataclass

import numpy as np
import pypulseq as pp

from vb_pulseq.rf_profiles import PulseProfile, pulse_profiles

NO_SLICE_THICKNESS = "no SliceThickness definition"
NO_EXCITATION = "no excitation pulse with a profile"
NO_REFOCUSING = "no refocusing pulse with a profile on a different axis"


@dataclass(frozen=True)
class ColumnAxis:
    axis: str
    use: str
    blocks: tuple[int, ...]
    x_m: np.ndarray
    profile: np.ndarray  # |Mxy| for excitation, |beta|^2 for refocusing
    fwhm_m: float
    edge_width_m: float


@dataclass(frozen=True)
class ColumnCrossSection:
    reason: str | None
    nominal_m: float | None  # W, from the SliceThickness definition
    excitation: ColumnAxis | None
    refocusing: ColumnAxis | None
    half_width_m: float | None  # 2W, half-width of the simulated area on each axis
    signal_fraction: float | None  # signal inside the nominal square / signal in the whole area
    center_signal: float | None  # excitation * refocusing profile at x = 0


def _empty(reason: str, nominal: float | None) -> ColumnCrossSection:
    return ColumnCrossSection(
        reason=reason,
        nominal_m=nominal,
        excitation=None,
        refocusing=None,
        half_width_m=None,
        signal_fraction=None,
        center_signal=None,
    )


def _to_axis(pulse: PulseProfile) -> ColumnAxis:
    key = "mxy_abs" if pulse.use == "excitation" else "beta_sq"
    return ColumnAxis(
        axis=pulse.axis,
        use=pulse.use,
        blocks=pulse.blocks,
        x_m=pulse.x_m,
        profile=pulse.profiles[key],
        fwhm_m=pulse.metrics["fwhm_m"],
        edge_width_m=pulse.metrics["edge_width_m"],
    )


def _fraction_inside(x: np.ndarray, profile: np.ndarray, half_nominal: float) -> float:
    inside = np.abs(x) <= half_nominal
    return float(profile[inside].sum() / profile.sum())


def column_cross_section(seq: pp.Sequence) -> ColumnCrossSection:
    """Cross-section of the column where the excitation and refocusing slabs cross.

    Selects the first excitation pulse with a profile, then the first refocusing
    pulse with a profile on a different axis. `reason` is None on success; every
    field but `reason` and `nominal_m` is None otherwise.
    """
    nominal = seq.definitions.get("SliceThickness")
    nominal = None if nominal is None else float(nominal)
    if nominal is None:
        return _empty(NO_SLICE_THICKNESS, None)

    pulses = pulse_profiles(seq)
    excitation = next((p for p in pulses if p.use == "excitation" and p.reason is None), None)
    if excitation is None:
        return _empty(NO_EXCITATION, nominal)

    refocusing = next(
        (
            p
            for p in pulses
            if p.use == "refocusing" and p.reason is None and p.axis != excitation.axis
        ),
        None,
    )
    if refocusing is None:
        return _empty(NO_REFOCUSING, nominal)

    excitation_axis = _to_axis(excitation)
    refocusing_axis = _to_axis(refocusing)
    half_nominal = nominal / 2
    signal_fraction = _fraction_inside(
        excitation_axis.x_m, excitation_axis.profile, half_nominal
    ) * _fraction_inside(refocusing_axis.x_m, refocusing_axis.profile, half_nominal)
    center_signal = float(np.interp(0, excitation_axis.x_m, excitation_axis.profile)) * float(
        np.interp(0, refocusing_axis.x_m, refocusing_axis.profile)
    )

    return ColumnCrossSection(
        reason=None,
        nominal_m=nominal,
        excitation=excitation_axis,
        refocusing=refocusing_axis,
        half_width_m=2 * nominal,
        signal_fraction=signal_fraction,
        center_signal=center_signal,
    )
