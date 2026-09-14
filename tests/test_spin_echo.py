import numpy as np
import pytest

from vb_pulseq import spin_echo as se


@pytest.fixture(scope="module")
def params():
    return se.SpinEchoParams(num_repetitions=2)


@pytest.fixture(scope="module")
def seq(params):
    return se.build_sequence(params)


def test_timing_check_passes(seq):
    ok, report = seq.check_timing()
    assert ok, report


def test_tr(seq, params):
    assert seq.duration()[0] == pytest.approx(params.num_repetitions * params.tr)


def test_echo_is_centered_in_adc_at_te(seq, params):
    _, _, t_ex, t_ref, t_adc = seq.calculate_kspace()
    t_adc = np.asarray(t_adc).reshape(params.num_repetitions, params.num_samples)
    for ex, ref, adc in zip(t_ex, t_ref, t_adc):
        echo = (adc[0] + adc[-1]) / 2
        assert ref - ex == pytest.approx(params.te / 2, abs=1e-6)
        assert echo - ref == pytest.approx(params.te / 2, abs=1e-6)


def test_no_readout_or_phase_encoding_and_slice_refocused(seq):
    k_adc = seq.calculate_kspace()[0]
    assert np.abs(k_adc[:2]).max() == 0
    assert np.abs(k_adc[2]).max() < 1e-6  # 1/m


def test_short_te_is_rejected():
    with pytest.raises(ValueError, match="too short"):
        se.build_sequence(se.SpinEchoParams(te=5e-3))


def test_main_writes_seq_file(tmp_path):
    out = tmp_path / "se.seq"
    se.main([str(out)])
    assert "[BLOCKS]" in out.read_text()
