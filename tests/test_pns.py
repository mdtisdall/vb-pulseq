import numpy as np
import pypulseq as pp
import pytest

from vb_pulseq import pns, spin_echo


@pytest.fixture(scope="module")
def default_seq():
    return spin_echo.build_sequence()


@pytest.fixture(scope="module")
def example(default_seq):
    return pns.pns_prediction(default_seq)


def test_example_hardware_for_spin_echo(example):
    assert example.reason is None
    assert example.hardware == pns.EXAMPLE_HARDWARE
    assert example.asc_file is None
    assert list(example.axes) == ["x", "y", "z"]
    assert 0 < example.peak < 1
    assert max(example.axis_peaks, key=example.axis_peaks.get) == "y"  # the crushers
    for values in example.axes.values():
        assert values.shape == example.norm.shape
        assert np.all(example.norm >= values - 1e-12)
    assert example.t_s[0] <= example.peak_time_s <= example.t_s[-1]


def test_asc_file_with_the_example_parameters(default_seq, example, write_gradient_asc):
    path = write_gradient_asc()
    p = pns.pns_prediction(default_seq, path)
    assert p.reason is None
    assert p.hardware == "MP_GPA_TEST"
    assert p.asc_file == path.name
    np.testing.assert_allclose(p.norm, example.norm, rtol=1e-9)


def test_prediction_scales_with_the_stimulation_limit(default_seq, example, write_gradient_asc):
    p = pns.pns_prediction(default_seq, write_gradient_asc(limit_scale=0.1))
    assert p.peak == pytest.approx(10 * example.peak, rel=1e-9)
    assert p.peak > 1


def test_no_gradients():
    seq = pp.Sequence(spin_echo.prisma_system())
    seq.add_block(pp.make_delay(0.1))
    p = pns.pns_prediction(seq)
    assert p.reason == pns.NO_GRADIENTS
    assert p.hardware == pns.EXAMPLE_HARDWARE
    assert p.peak == 0
    assert p.peak_time_s is None
