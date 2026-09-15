from dataclasses import replace

import numpy as np
import pytest

from vb_pulseq import spin_echo as se


@pytest.fixture(scope="module", params=sorted(se.VARIANTS))
def params(request):
    return replace(se.VARIANTS[request.param], num_repetitions=2)


def test_variants_are_5mm_and_3mm_columns():
    widths = {name: p.slice_thickness for name, p in se.VARIANTS.items()}
    assert widths == pytest.approx({"5mm": 5e-3, "3mm": 3e-3})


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


def test_no_readout_or_phase_encoding_and_column_refocused(seq):
    k_adc = seq.calculate_kspace()[0]
    assert np.abs(k_adc[0]).max() == 0
    assert np.abs(k_adc[1:]).max() < 1e-6  # 1/m


def _rf_blocks(seq):
    return [b for b in map(seq.get_block, seq.block_events) if b.rf is not None]


def test_pulses_select_orthogonal_axes_with_equal_thickness(seq, params):
    bandwidth = params.time_bw_product / params.rf_duration
    ex, ref = _rf_blocks(seq)[:2]
    assert (ex.rf.use, ref.rf.use) == ("excitation", "refocusing")
    assert ex.gx is None and ex.gy is None and ex.gz is not None
    assert ref.gx is None and ref.gz is None and ref.gy is not None
    # The logical axes stay orthogonal under any UI rotation.
    assert bandwidth / abs(ex.gz.amplitude) == pytest.approx(params.slice_thickness)
    assert bandwidth / abs(ref.gy.amplitude) == pytest.approx(params.slice_thickness)


def _cayley_klein(rf, grad, x):
    """Cayley-Klein alpha, beta after a pulse, at positions x (m) along its select gradient."""
    dt = rf.t[1] - rf.t[0]
    phi = 2 * np.pi * grad.amplitude * x * dt  # rad per sample, off-resonance
    a = np.ones(len(x), complex)
    b = np.zeros(len(x), complex)
    for sample in np.asarray(rf.signal):
        b1 = 2 * np.pi * sample * dt  # rad, complex
        theta = np.hypot(abs(b1), phi)
        safe = np.where(theta == 0, 1.0, theta)
        s, c = np.sin(theta / 2), np.cos(theta / 2)
        ak = c - 1j * (phi / safe) * s
        bk = -1j * (b1 / safe) * s
        a, b = ak * a - np.conj(bk) * b, bk * a + np.conj(ak) * b
    return a, b


def _fwhm(x, profile):
    above = x[profile >= profile.max() / 2]
    return above.max() - above.min()


def test_column_cross_section_is_roughly_square(seq, params):
    # Excitation |Mxy| along z and crushed refocusing |beta|^2 along y, both
    # from a Bloch simulation of the pulses in the sequence.
    x = np.linspace(-2, 2, 401) * params.slice_thickness
    ex, ref = _rf_blocks(seq)[:2]
    a, b = _cayley_klein(ex.rf, ex.gz, x)
    width_z = _fwhm(x, np.abs(2 * np.conj(a) * b))
    _, b = _cayley_klein(ref.rf, ref.gy, x)
    width_y = _fwhm(x, np.abs(b) ** 2)
    assert width_z == pytest.approx(params.slice_thickness, rel=0.1)
    assert width_y == pytest.approx(params.slice_thickness, rel=0.1)


def test_crushers_are_on_the_refocusing_axis(seq):
    block_ids = list(seq.block_events)
    ref_id = next(i for i in block_ids if seq.get_block(i).rf is not None and i > 1)
    pos = block_ids.index(ref_id)
    before, after = (seq.get_block(block_ids[pos + d]) for d in (-1, 1))
    for crusher in (before, after):
        assert crusher.gx is None and crusher.gz is None and crusher.gy is not None
    assert before.gy.area == pytest.approx(after.gy.area)


def test_name_definition_has_column_width(seq, params):
    assert seq.definitions["Name"] == f"vb_spin_echo_{params.slice_thickness * 1e3:g}mm"


def test_fov_definition(seq, params):
    fov = seq.definitions["FOV"]
    assert fov == pytest.approx(
        [params.fov_readout, params.slice_thickness, params.slice_thickness]
    )


def test_ui_positioning_is_enabled_from_the_first_block(seq):
    first = seq.get_block(1)
    assert {lab.label: lab.value for lab in first.label.values()} == {
        flag: 0 for flag in se.UI_POSITIONING_FLAGS
    }
    labels = seq.evaluate_labels(evolution="blocks")
    for flag in se.UI_POSITIONING_FLAGS:
        assert len(labels[flag]) == len(seq.block_events)
        assert not np.any(labels[flag])


def test_rf_has_no_frequency_offset(seq):
    # The interpreter derives the frequency of each pulse from its select
    # gradient and the UI position.
    for block in _rf_blocks(seq):
        assert block.rf.freq_offset == 0
        assert getattr(block.rf, "freq_ppm", 0) == 0


def test_short_te_is_rejected():
    with pytest.raises(ValueError, match="too short"):
        se.build_sequence(se.SpinEchoParams(te=5e-3))


def test_main_writes_both_column_widths(tmp_path):
    se.main([str(tmp_path / "out")])
    for width in se.VARIANTS:
        text = (tmp_path / "out" / f"vb_spin_echo_{width}.seq").read_text()
        assert "[BLOCKS]" in text
        assert f"Name vb_spin_echo_{width}" in text
        assert "extension LABELSET" in text
        for flag in se.UI_POSITIONING_FLAGS:
            assert f" 0 {flag}\n" in text
