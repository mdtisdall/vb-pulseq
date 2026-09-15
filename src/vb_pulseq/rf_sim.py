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


def magnetization(a, b):
    """Mxy (complex, Mx + i*My) and Mz from Cayley-Klein alpha, beta, for M0 = (0, 0, 1)."""
    return 2 * np.conj(a) * b, np.abs(a) ** 2 - np.abs(b) ** 2


def crushed_echo(b):
    """Refocusing profile |beta|^2 of a crushed spin echo, from Cayley-Klein beta."""
    return np.abs(b) ** 2


def precess(mxy, area, x):
    """Mxy after free precession under a gradient of total area (1/m) at positions x (m).

    The sign matches cayley_klein with zero RF: Mxy gains the phase +2*pi*area*x.
    """
    return mxy * np.exp(2j * np.pi * area * x)
