import pytest
from pypulseq.utils.safe_pns_prediction import safe_example_hw


@pytest.fixture
def write_gradient_asc(tmp_path):
    """A function that writes a gradient .asc file with the PNS parameters of pypulseq's
    example hardware, with the stimulation limits and thresholds multiplied by
    `limit_scale`, and returns its path. The real .asc files are confidential."""

    def write(limit_scale: float = 1.0, name: str = "MP_GPA_TEST"):
        hw = safe_example_hw()
        lines = [f'asCOMP.tName = "{name}"']
        for axis in "xyz":
            a, suffix = getattr(hw, axis), axis.upper()
            lines += [f"flGSWDTau{suffix}[{i}] = {getattr(a, f'tau{i + 1}')!r}" for i in range(3)]
            lines += [f"flGSWDA{suffix}[{i}] = {getattr(a, f'a{i + 1}')!r}" for i in range(3)]
            lines += [
                f"flGSWDStimulationLimit{suffix} = {a.stim_limit * limit_scale!r}",
                f"flGSWDStimulationThreshold{suffix} = {a.stim_thresh * limit_scale!r}",
                f"asGPAParameters[0].sGCParameters.flGScaleFactor{suffix} = {a.g_scale!r}",
            ]
        path = tmp_path / f"{name}_{limit_scale:g}.asc"
        path.write_text("\n".join(lines) + "\n")
        return path

    return write
