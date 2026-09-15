"""Tests for vb_pulseq.rf_sim, checked against independently derived physics.

No dependency on pypulseq or the sigpy pulse design code: every expected value
here comes from a closed-form rotation or a Fourier sum computed directly with
numpy, not from the simulator itself.
"""

import numpy as np
import pytest

from vb_pulseq.rf_sim import cayley_klein


def _hard_pulse_signal(flip_rad, n, dt, phase=0.0):
    """A constant-amplitude signal whose total rotation angle is flip_rad."""
    amplitude = flip_rad / (2 * np.pi * n * dt)
    return np.full(n, amplitude * np.exp(1j * phase))


@pytest.mark.parametrize("flip_deg", [30, 90, 180])
def test_hard_pulse_zero_gradient_flip_angle(flip_deg):
    flip = np.deg2rad(flip_deg)
    dt = 1e-6
    n = 1000  # 1 ms hard pulse
    signal = _hard_pulse_signal(flip, n, dt)

    a, b = cayley_klein(signal, dt, 0.0, np.array([0.0]))
    mz = np.abs(a) ** 2 - np.abs(b) ** 2
    mxy = 2 * np.conj(a) * b

    assert mz[0] == pytest.approx(np.cos(flip), abs=1e-9)
    assert abs(mxy[0]) == pytest.approx(abs(np.sin(flip)), abs=1e-9)


def _rodrigues(axis, theta, v):
    """Right-handed rotation of v by theta about the unit vector axis."""
    return (
        v * np.cos(theta)
        + np.cross(axis, v) * np.sin(theta)
        + axis * np.dot(axis, v) * (1 - np.cos(theta))
    )


def test_hard_pulse_with_gradient_matches_rodrigues_rotation():
    # cayley_klein rotates M by +angle (right-handed) about the effective field
    # (Re b1, Im b1, off-resonance). A simulation with the reversed direction
    # fails this test.
    dt = 1e-6
    n = 1000
    duration = n * dt
    amplitude = 300.0  # Hz
    phase = 0.3  # rad, nonzero so the rotation axis tilts off the x-axis
    signal = np.full(n, amplitude * np.exp(1j * phase))
    gradient = 1.0e5  # Hz/m
    # Off-resonance at these positions: 0, 100, 200, 300, -250 Hz, comparable
    # to the 300 Hz B1 amplitude from x = 0.002 m up.
    x = np.array([0.0, 0.001, 0.002, 0.003, -0.0025])

    a, b = cayley_klein(signal, dt, gradient, x)
    mz_sim = np.abs(a) ** 2 - np.abs(b) ** 2
    mxy_sim = 2 * np.conj(a) * b

    b1 = 2 * np.pi * amplitude * np.exp(1j * phase)  # rad/s
    off_resonance = 2 * np.pi * gradient * x  # rad/s
    field = np.stack([np.full_like(x, b1.real), np.full_like(x, b1.imag), off_resonance], axis=1)
    angle = np.linalg.norm(field, axis=1) * duration
    axis = field / np.linalg.norm(field, axis=1, keepdims=True)

    m0 = np.array([0.0, 0.0, 1.0])
    m_expected = np.array([_rodrigues(axis[i], angle[i], m0) for i in range(len(x))])

    np.testing.assert_allclose(mz_sim, m_expected[:, 2], atol=1e-9)
    np.testing.assert_allclose(mxy_sim.real, m_expected[:, 0], atol=1e-9)
    np.testing.assert_allclose(mxy_sim.imag, m_expected[:, 1], atol=1e-9)


def test_small_flip_angle_matches_fourier_prediction():
    duration = 4e-3
    time_bw_product = 4
    n = 400
    dt = duration / n
    t = np.arange(n) * dt
    bandwidth = time_bw_product / duration  # Hz
    t_centered = t - (n - 1) * dt / 2
    shape = np.sinc(bandwidth * t_centered) * np.hanning(n)

    flip = np.deg2rad(5)
    signal = shape * (flip / (2 * np.pi * dt * np.sum(shape)))

    thickness = 0.005  # m, nominal (bandwidth / gradient)
    gradient = bandwidth / thickness  # Hz/m
    x = np.linspace(-0.010, 0.010, 201)

    a, b = cayley_klein(signal, dt, gradient, x)
    mxy_sim = np.abs(2 * np.conj(a) * b)

    phase = 2 * np.pi * gradient * x[:, None] * t[None, :]
    mxy_predicted = np.abs(2 * np.pi * dt * np.sum(signal[None, :] * np.exp(1j * phase), axis=1))

    tolerance = 0.02 * mxy_sim.max()
    np.testing.assert_allclose(mxy_sim, mxy_predicted, atol=tolerance)
