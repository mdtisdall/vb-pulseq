"""Bloch simulation of RF pulses in the spin domain (Cayley-Klein parameters)."""

import numpy as np


def cayley_klein(signal, dt, gradient, x):
    """Cayley-Klein alpha, beta after a pulse, at positions x along its select gradient.

    signal: RF samples (Hz, complex), each one held for dt (s). gradient: select
    gradient amplitude (Hz/m), constant during the pulse. x: positions (m).
    """
    phi = 2 * np.pi * gradient * x * dt  # rad per sample, off-resonance
    a = np.ones(len(x), complex)
    b = np.zeros(len(x), complex)
    for sample in np.asarray(signal):
        b1 = 2 * np.pi * sample * dt  # rad, complex
        theta = np.hypot(abs(b1), phi)
        safe = np.where(theta == 0, 1.0, theta)
        s, c = np.sin(theta / 2), np.cos(theta / 2)
        ak = c - 1j * (phi / safe) * s
        bk = -1j * (b1 / safe) * s
        a, b = ak * a - np.conj(bk) * b, bk * a + np.conj(ak) * b
    return a, b
