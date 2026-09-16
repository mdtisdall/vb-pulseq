"""Tests for the session-scoped SLR design cache fixture in tests/conftest.py."""

import numpy as np
from sigpy.mri.rf import slr

EXCITATION_KWARGS = {
    "n": 600,
    "tb": 6,
    "ptype": "ex",
    "ftype": "ls",
    "d1": 0.01,
    "d2": 0.01,
    "cancel_alpha_phs": True,
}


def test_slr_design_cache_matches_sigpy():
    first = slr.dzrf(**EXCITATION_KWARGS)
    second = slr.dzrf(**EXCITATION_KWARGS)
    real = slr.dzrf.__wrapped__(**EXCITATION_KWARGS)
    np.testing.assert_array_equal(first, real)
    np.testing.assert_array_equal(second, real)


def test_slr_design_cache_returns_a_copy():
    first = slr.dzrf(**EXCITATION_KWARGS)
    original = first.copy()
    first[0] = first[0] + 1
    second = slr.dzrf(**EXCITATION_KWARGS)
    np.testing.assert_array_equal(second, original)
