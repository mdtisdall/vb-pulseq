"""Gradient spectrum of a Pulseq sequence, checked against the Siemens Prisma
acoustic resonances.

The gradient coil vibrates strongly at its mechanical resonances. Siemens
lists these in the gradient system's .asc file (aflAcousticResonanceFrequency
and aflAcousticResonanceBandwidth) and forbids protocols, such as EPI echo
spacings, that put gradient energy in those bands.

`gradient_spectrum` uses the same method as pypulseq's
`calculate_gradient_spectrum`: 50 ms Hann windows with 50% overlap, the
magnitude spectrum of each window, and the maximum over windows. pypulseq
stops sampling at the last gradient point and starts the first window at 0.
Here the gradients are sampled to the end of the sequence and padded with half
a window of zeros at each end, so a sequence shorter than one window still has
a spectrum and gradients near either end are not attenuated by the window.
"""

import math
from dataclasses import dataclass

import numpy as np
import pypulseq as pp
from scipy.signal import spectrogram

MAX_FREQUENCY_HZ = 2000.0
WINDOW_S = 0.05
FREQUENCY_OVERSAMPLING = 3

NO_GRADIENTS = "no gradients"


@dataclass(frozen=True)
class AcousticResonance:
    frequency_hz: float
    bandwidth_hz: float

    @property
    def low_hz(self) -> float:
        return self.frequency_hz - self.bandwidth_hz / 2

    @property
    def high_hz(self) -> float:
        return self.frequency_hz + self.bandwidth_hz / 2


# MAGNETOM Prisma, AS82 gradient coil (MP_GPA_K2309_2250V_951A_AS82.asc). The .asc
# file is not public; these are the values in the QIS-MRI Pulseq workshop safety
# check for its Prisma. Check them against the .asc file of the scanner you use.
PRISMA_ACOUSTIC_RESONANCES = (
    AcousticResonance(frequency_hz=590.0, bandwidth_hz=100.0),
    AcousticResonance(frequency_hz=1140.0, bandwidth_hz=220.0),
)


@dataclass(frozen=True)
class BandPeak:
    resonance: AcousticResonance
    peak: float  # largest RSS spectrum value in the band, mT/m/sqrt(Hz)
    frequency_hz: float  # where that value is
    relative: float  # peak / the largest RSS spectrum value at any frequency


@dataclass(frozen=True)
class GradientSpectrum:
    reason: str | None  # why there is no spectrum, or None
    resonances: tuple[AcousticResonance, ...]
    frequency_hz: np.ndarray
    axes: dict[str, np.ndarray]  # "x", "y", "z": spectrum, mT/m/sqrt(Hz)
    rss: np.ndarray  # root-sum-of-squares of the axes in each window, then the maximum
    band_peaks: tuple[BandPeak, ...]


def gradient_spectrum(
    seq: pp.Sequence,
    resonances: tuple[AcousticResonance, ...] = PRISMA_ACOUSTIC_RESONANCES,
) -> GradientSpectrum:
    """The spectrum of each gradient axis up to `MAX_FREQUENCY_HZ`, and the largest
    RSS value in each resonance band."""
    gradients = seq.get_gradients()
    if all(g is None for g in gradients):
        empty = np.zeros(0)
        return GradientSpectrum(NO_GRADIENTS, resonances, empty, {}, empty, ())

    dt = seq.system.grad_raster_time
    nwin = round(WINDOW_S / dt)
    pad = nwin // 2
    nt = math.ceil(sum(seq.block_durations.values()) / dt)
    t = (np.arange(nt) + 0.5) * dt
    to_mt = 1e3 / seq.system.gamma  # Hz/m to mT/m

    axes = {}
    rss_sq = 0.0
    for axis, g in zip("xyz", gradients):
        w = np.zeros(nt + 2 * pad)
        if g is not None:
            inside = (t >= g.x[0]) & (t <= g.x[-1])
            w[pad : pad + nt][inside] = g(t[inside]) * to_mt
        freq, _, sxx = spectrogram(
            w,
            fs=1 / dt,
            mode="magnitude",
            nperseg=nwin,
            noverlap=nwin // 2,
            nfft=FREQUENCY_OVERSAMPLING * nwin,
            detrend="constant",
            window=("tukey", 1),
        )
        keep = freq <= MAX_FREQUENCY_HZ + 1e-6
        sxx = sxx[keep]
        axes[axis] = sxx.max(axis=1)
        rss_sq = rss_sq + sxx**2
    freq = freq[keep]
    rss = np.sqrt(rss_sq).max(axis=1)
    peak = float(rss.max())

    band_peaks = []
    for r in resonances:
        inside = np.flatnonzero((freq >= r.low_hz) & (freq <= r.high_hz))
        if inside.size == 0:
            continue
        i = inside[np.argmax(rss[inside])]
        band_peaks.append(
            BandPeak(
                resonance=r,
                peak=float(rss[i]),
                frequency_hz=float(freq[i]),
                relative=float(rss[i]) / peak if peak > 0 else 0.0,
            )
        )
    return GradientSpectrum(None, resonances, freq, axes, rss, tuple(band_peaks))
