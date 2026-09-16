import functools

import pytest
from pypulseq.utils.safe_pns_prediction import safe_example_hw
from sigpy.mri.rf import slr


def pytest_addoption(parser):
    """Add `--collected-tests-file`, so the TESTS.md check can read this run's test
    IDs instead of collecting the test files a second time in `scripts/check`."""
    parser.addoption(
        "--collected-tests-file",
        action="store",
        default=None,
        help="write the node ID of each collected test, one per line, to this path",
    )


def pytest_collection_finish(session):
    """Write the collected node IDs to `--collected-tests-file`, if it was given."""
    path = session.config.getoption("--collected-tests-file")
    if path is None:
        return
    with open(path, "w", encoding="utf-8") as f:
        f.writelines(f"{item.nodeid}\n" for item in session.items)


@pytest.fixture(scope="session", autouse=True)
def _cache_slr_pulse_designs():
    """Cache sigpy's SLR pulse design (`dzrf`) for the session.

    The tests design the same few pulses over and over, which was most of the
    pytest time. `dzrf` gives the same result for the same arguments, so this
    patches it with a wrapper that designs each pulse once and returns a copy
    of the cached array on every call.
    """
    real_dzrf = slr.dzrf
    cache = {}

    @functools.wraps(real_dzrf)
    def cached_dzrf(*args, **kwargs):
        key = (args, tuple(sorted(kwargs.items())))
        try:
            hash(key)
        except TypeError:
            return real_dzrf(*args, **kwargs)
        if key not in cache:
            cache[key] = real_dzrf(*args, **kwargs)
        return cache[key].copy()

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(slr, "dzrf", cached_dzrf)
        yield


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
