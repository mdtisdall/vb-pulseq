"""Peripheral nerve stimulation (PNS) prediction for a Pulseq sequence with the SAFE model.

`pns_prediction` runs pypulseq's `Sequence.calculate_pns`, a port of the
safe_pns_prediction code by Szczepankiewicz and Witzel for the SAFE model of
Hebrank and Gebhardt. The model needs the scanner's gradient hardware
parameters, which Siemens keeps in the gradient system's .asc file
(MP_GPA_*.asc). The file is confidential and is not in this repository.
Without it, the prediction uses pypulseq's example hardware, which is not a
real scanner.
"""

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pypulseq as pp
from pypulseq.utils.safe_pns_prediction import safe_example_hw
from pypulseq.utils.siemens.asc_to_hw import asc_to_hw
from pypulseq.utils.siemens.readasc import readasc

EXAMPLE_HARDWARE = "pypulseq example hardware (not a real scanner)"
NO_GRADIENTS = "no gradients"
# Samples within this fraction of the peak count as the peak. Identical TRs differ only by
# rounding, so the peak time is in the first of them.
PEAK_TOLERANCE = 1e-6


@dataclass(frozen=True)
class PnsPrediction:
    reason: str | None  # why there is no prediction, or None
    hardware: str  # the hardware name in the .asc file, or EXAMPLE_HARDWARE
    asc_file: str | None  # the .asc file name, or None for the example hardware
    t_s: np.ndarray  # sample times
    norm: np.ndarray  # root-sum-of-squares of the axes; 1 is the stimulation limit
    axes: dict[str, np.ndarray] = field(default_factory=dict)  # "x", "y", "z"

    @property
    def peak(self) -> float:
        return float(self.norm.max()) if self.norm.size else 0.0

    @property
    def peak_time_s(self) -> float | None:
        """The first sample time within PEAK_TOLERANCE of the peak."""
        if not self.norm.size:
            return None
        first = np.flatnonzero(self.norm >= self.peak * (1 - PEAK_TOLERANCE))[0]
        return float(self.t_s[first])

    @property
    def axis_peaks(self) -> dict[str, float]:
        return {axis: float(values.max()) for axis, values in self.axes.items()}


def pns_prediction(seq: pp.Sequence, asc_path: str | Path | None = None) -> PnsPrediction:
    """The SAFE PNS prediction for `seq`, with the hardware in the .asc file `asc_path`,
    or pypulseq's example hardware when it is None."""
    if asc_path is None:
        hw, hardware, asc_file = safe_example_hw(), EXAMPLE_HARDWARE, None
    else:
        asc, _ = readasc(str(asc_path))
        hw = asc_to_hw(asc)
        hardware, asc_file = hw.name, Path(asc_path).name

    if all(g is None for g in seq.get_gradients()):
        empty = np.zeros(0)
        return PnsPrediction(NO_GRADIENTS, hardware, asc_file, empty, empty)

    _, norm, components, t = seq.calculate_pns(hw, do_plots=False)
    axes = {axis: components[:, i] for i, axis in enumerate("xyz")}
    return PnsPrediction(None, hardware, asc_file, t, norm, axes)
