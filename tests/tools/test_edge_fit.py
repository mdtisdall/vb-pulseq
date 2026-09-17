"""Edge fit against synthetic data made from `edge_model`.

The synthetic scan follows docs/plans/edge-fit.md, Task B1.5 and Task B1.3: the
signal is `amplitude * edge_signal(model, u_mm, wall_mm, scale, side) + baseline`,
for a wall at +1.3 mm, scale 1.05, amplitude 100 and baseline 5. Positions are
0.5 mm steps over +/-8 mm around the wall unless a test says otherwise.
"""

import numpy as np
import pytest

from vb_pulseq import spin_echo as se
from vb_pulseq.edge_fit import coarse_fits, data_widths, fit_edge
from vb_pulseq.edge_model import edge_model, edge_signal

TRUE_WALL_MM = 1.3
TRUE_SCALE = 1.05
AMPLITUDE = 100.0
BASELINE = 5.0


@pytest.fixture(scope="module")
def seq():
    return se.build_sequence(se.VARIANTS["5mm_bw260"])


@pytest.fixture(scope="module")
def model(seq):
    return edge_model(seq, "S")


def _u_mm(step_mm: float, span_mm: float = 8.0, wall_mm: float = TRUE_WALL_MM) -> np.ndarray:
    """Positions `step_mm` apart, spanning +/-`span_mm` around `wall_mm`."""
    n = round(2 * span_mm / step_mm) + 1
    return wall_mm + np.linspace(-span_mm, span_mm, n)


def _clean_signal(
    model,
    u_mm,
    wall_mm: float = TRUE_WALL_MM,
    scale: float = TRUE_SCALE,
    amplitude: float = AMPLITUDE,
    baseline: float = BASELINE,
    side: int = 1,
) -> np.ndarray:
    fraction = edge_signal(model, u_mm, wall_mm, scale, side)
    return amplitude * fraction + baseline


def test_fit_recovers_the_parameters_without_noise(model):
    u_mm = _u_mm(0.5)
    signal = _clean_signal(model, u_mm)
    fit = fit_edge(model, u_mm, signal)
    assert fit.wall_mm == pytest.approx(TRUE_WALL_MM, abs=0.01)
    assert fit.scale == pytest.approx(TRUE_SCALE, abs=0.005)


def test_fit_recovers_the_wall_with_noise(model):
    u_mm = _u_mm(0.5)
    clean = _clean_signal(model, u_mm)
    noise_sd = 2.0
    n_seeds = 20

    wall_estimates = []
    reported_sds = []
    for seed in range(n_seeds):
        rng = np.random.default_rng(seed)
        noisy = clean + rng.normal(0.0, noise_sd, size=clean.shape)
        fit = fit_edge(model, u_mm, noisy)
        wall_estimates.append(fit.wall_mm)
        reported_sds.append(fit.wall_sd_mm)

    wall_estimates = np.array(wall_estimates)
    assert np.all(np.abs(wall_estimates - TRUE_WALL_MM) < 0.1)

    spread_mm = float(np.std(wall_estimates, ddof=1))
    mean_reported_sd_mm = float(np.mean(reported_sds))
    assert 0.3 * spread_mm <= mean_reported_sd_mm <= 3 * spread_mm


def test_fit_finds_the_side(model):
    u_mm = _u_mm(0.5)
    signal = _clean_signal(model, u_mm, side=-1)
    fit = fit_edge(model, u_mm, signal)
    assert fit.side == -1


def test_data_widths_match_the_model(model):
    u_mm = _u_mm(0.25)
    signal = _clean_signal(model, u_mm)
    fwhm_mm, _edge_width_mm = data_widths(u_mm, signal)
    assert fwhm_mm == pytest.approx(model.fwhm_mm * TRUE_SCALE, abs=0.25)


def test_coarse_fits_agree_with_the_full_fit(model):
    u_mm = _u_mm(0.5)
    signal = _clean_signal(model, u_mm)
    full_fit = fit_edge(model, u_mm, signal)
    every = 2
    fits = coarse_fits(model, u_mm, signal, every)
    assert len(fits) == every
    for fit in fits:
        assert fit.wall_mm == pytest.approx(full_fit.wall_mm, abs=0.02)

    # The subsets follow the step positions, not the order of the steps.
    order = np.random.default_rng(0).permutation(u_mm.size)
    shuffled = coarse_fits(model, u_mm[order], signal[order], every)
    assert [f.wall_mm for f in shuffled] == pytest.approx([f.wall_mm for f in fits], abs=1e-9)


def test_too_few_steps_raises(model):
    u_mm = _u_mm(0.5)[:5]
    signal = _clean_signal(model, u_mm)
    with pytest.raises(ValueError):
        fit_edge(model, u_mm, signal)


def test_repeated_positions_raise(model):
    u_mm = _u_mm(0.5)[:7].copy()
    u_mm[1] = u_mm[0]
    signal = _clean_signal(model, u_mm)
    with pytest.raises(ValueError):
        fit_edge(model, u_mm, signal)
