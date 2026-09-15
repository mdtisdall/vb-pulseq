import math

import numpy as np
import pypulseq as pp
import pytest

from vb_pulseq import grad_spectrum, spin_echo

# A Hann window's amplitude spectral density of a 1 mT/m sine on a frequency bin:
# A/2 * sum(w) / sqrt(fs * sum(w^2)), with 5000 samples at 100 kHz.
SINE_1MT_PEAK = 0.5 * 0.5 / math.sqrt(1e5 * 0.375 / 5000)


def _sine_sequence(frequency_hz: float, duration_s: float = 0.5, delay_s: float = 0.0):
    system = spin_echo.prisma_system()
    seq = pp.Sequence(system)
    t = np.arange(round(duration_s / system.grad_raster_time)) * system.grad_raster_time
    waveform = 1e-3 * system.gamma * np.sin(2 * np.pi * frequency_hz * t)  # 1 mT/m
    seq.add_block(
        pp.make_arbitrary_grad("x", waveform, first=0, last=0, delay=delay_s, system=system)
    )
    return seq


def test_prisma_resonances():
    bands = [(r.low_hz, r.high_hz) for r in grad_spectrum.PRISMA_ACOUSTIC_RESONANCES]
    assert bands == [(540, 640), (1030, 1250)]


def test_spin_echo_spectrum():
    s = grad_spectrum.gradient_spectrum(spin_echo.build_sequence())
    assert s.reason is None
    assert s.frequency_hz[0] == 0
    assert s.frequency_hz[-1] == pytest.approx(grad_spectrum.MAX_FREQUENCY_HZ)
    assert list(s.axes) == ["x", "y", "z"]
    for spectrum in s.axes.values():
        assert spectrum.shape == s.frequency_hz.shape
        assert spectrum.max() > 0
        assert np.all(s.rss >= spectrum - 1e-12)
    assert [b.resonance for b in s.band_peaks] == list(grad_spectrum.PRISMA_ACOUSTIC_RESONANCES)
    for b in s.band_peaks:
        assert b.resonance.low_hz <= b.frequency_hz <= b.resonance.high_hz
        assert 0 <= b.relative < 1


def test_sine_in_the_first_band():
    s = grad_spectrum.gradient_spectrum(_sine_sequence(600))
    assert s.frequency_hz[np.argmax(s.rss)] == pytest.approx(600)
    assert s.rss.max() == pytest.approx(SINE_1MT_PEAK, rel=0.01)
    first, second = s.band_peaks
    assert first.relative == pytest.approx(1)
    # The windows that hold the abrupt start and end of the sine leak about 1% into the
    # second band.
    assert second.relative < 0.05


def test_sine_outside_the_bands():
    s = grad_spectrum.gradient_spectrum(_sine_sequence(300))
    assert all(b.relative < 0.05 for b in s.band_peaks)  # about 2% from the start and end


def test_short_sequence_is_padded_to_one_window():
    s = grad_spectrum.gradient_spectrum(_sine_sequence(600, duration_s=0.02))
    assert s.reason is None
    assert abs(s.frequency_hz[np.argmax(s.rss)] - 600) <= 20


def test_gradients_at_the_end_are_not_attenuated():
    # 60 ms of sine after 440 ms of nothing: the last sample is at the sequence end.
    s = grad_spectrum.gradient_spectrum(_sine_sequence(600, duration_s=0.06, delay_s=0.44))
    assert s.rss.max() == pytest.approx(SINE_1MT_PEAK, rel=0.02)


def test_no_gradients():
    system = spin_echo.prisma_system()
    seq = pp.Sequence(system)
    seq.add_block(
        pp.make_block_pulse(
            flip_angle=math.pi / 2, duration=1e-3, delay=system.rf_dead_time, system=system
        )
    )
    s = grad_spectrum.gradient_spectrum(seq)
    assert s.reason == grad_spectrum.NO_GRADIENTS
    assert s.band_peaks == ()
