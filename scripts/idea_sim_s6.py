"""S6 of docs/simulator-test-plan.md: Bloch simulation of the waveforms that the IDEA simulator played.

Run it in the devShell, with one or more simulator output directories (each one has
`SimulationProtocol.pro`, `SimulationProtocol_INF.dsv` and the waveform `.dsv` files):

    nix develop --command uv run python scripts/idea_sim_s6.py RUN_DIR [RUN_DIR ...]

For the first TR of each run, the script takes the played physical gradients, the RF of
both transmit channels, the NCO phase and the ADC timing from the simulator files. The
simulator does not play the frequency offsets of a UI shift (S2), so the script adds
them: the offset of an event is gamma x its logical gradient x its P/R/S shift in _INF.

When the offset phase starts is not known (S5), so each run is simulated two ways:

- "freq/phase event": the offset phase starts at the frequency/phase event (zSet),
  which opens before the RF pulse or ADC, on the gradient ramp;
- "RF/ADC event": the offset phase starts at the RF pulse or ADC itself.

The spin-echo pathway is simulated in the spin domain with vb_pulseq.rf_sim: the
Cayley-Klein parameters of each played RF pulse at each position, free precession under
the played gradients between the events, and only the spin-echo term -beta^2 conj(Mxy)
at the 180 degree pulse, which is the term that the crushers keep. Relaxation is ignored.

For each run and each way, the script prints:

- the column centre and FWHM along R and S, relative to the UI position: from the
  signal at the echo sample of a plane of positions across the column, summed along the
  other axis, with the half-maximum crossings interpolated;
- the echo sample (0-based): the peak of the signal of a uniform line along P;
- where a spin at the UI position appears in the readout profile, in mm and in pixels
  of the 256-pixel profile (0.5 mm);
- the echo phase: the phase of the plane's signal at the echo sample.
"""

import argparse
import re
from collections import Counter
from pathlib import Path

import numpy as np

from vb_pulseq.rf_sim import cayley_klein

GAMMA_HZ_PER_T = 42.576e6  # pypulseq's value; the interpreter uses it too (S1, S2)
HZ_PER_MT_M = GAMMA_HZ_PER_T * 1e-3  # Hz for 1 mT/m at 1 m
PRS_UNITS_PER_MM = 18286.07  # _INF P/R/S shift for each mm (S2)
REF_RECT_180_HZ = 500.0  # B1 (Hz) of the 1 ms rectangular 180 at the reference voltage
HFS = np.diag([1.0, -1.0, -1.0])  # (dSag, dCor, dTra) to scanner x, y, z, head first supine
PIXEL_MM = 0.5  # pixel of the 256-pixel readout profile
ECHO_SAMPLE = 256  # 0-based: where the sequence and ushKSpaceCentreColumn put k = 0
GRID_M = 0.1e-3  # spacing of the positions across the column


def read_dsv(path: Path, t_max: float) -> tuple[float, np.ndarray]:
    """Sample spacing (s) and values of a simulator .dsv file, from t = 0 to t_max (s).

    Each value in the file is the change from the previous sample; two equal values in
    a row are followed by the number of further repeats.
    """
    head, body = path.read_text(errors="replace").split("[VALUES]")
    defs = dict(re.findall(r"^(\w+)=(.*)$", head, re.MULTILINE))
    dt = float(defs["HORIDELTA"]) * 1e-6
    n = min(int(defs["SAMPLES"]), int(np.ceil(t_max / dt)) + 1)
    raw = [int(v) for v in body.split() if re.fullmatch(r"-?\d+", v)]
    deltas = np.zeros(n + 2, dtype=np.int64)
    i = k = 0
    while i < len(raw) and k < n:
        v = raw[i]
        if i + 1 < len(raw) and raw[i + 1] == v:
            count = 2 + raw[i + 2]
            deltas[k : min(k + count, n)] = v
            k += count
            i += 3
        else:
            deltas[k] = v
            k += 1
            i += 1
    return dt, np.cumsum(deltas[:n]) / float(defs["VERTFACTOR"])


class Run:
    """The first TR of one IDEA simulation."""

    def __init__(self, path: Path):
        self.path = path
        pro = (path / "SimulationProtocol.pro").read_text(errors="replace")
        inf = (path / "SimulationProtocol_INF.dsv").read_text(errors="replace")

        def pro_value(name: str) -> float:
            m = re.search(rf"^{re.escape(name)}\s*=\s*(\S+)", pro, re.MULTILINE)
            return float(m.group(1)) if m else 0.0

        slice0 = "sSliceArray.asSlice[0]"
        self.position_mm = np.array(
            [pro_value(f"{slice0}.sPosition.d{a}") for a in ("Sag", "Cor", "Tra")]
        )
        self.width_mm = pro_value(f"{slice0}.dThickness")
        self.vref = pro_value("sTXSPEC.asNucleusInfo[0].flReferenceAmplitude")
        self.r0 = HFS @ self.position_mm * 1e-3  # UI position in scanner coordinates (m)

        rows = (
            r"\| eP \|(.*?)\|(.*?)\|(.*?)\|\s*\n\| eR \|(.*?)\|(.*?)\|(.*?)\|\s*\n"
            r"\| eS \|(.*?)\|(.*?)\|(.*?)\|"
        )
        matrices = Counter(tuple(float(x) for x in g) for g in re.findall(rows, inf))
        self.matrix = np.array(matrices.most_common(1)[0][0]).reshape(3, 3)  # rows eP, eR, eS

        self._read_events(inf)
        t_max = (self.adc[1] + 1000) * 1e-6
        dt_g, gx = read_dsv(path / "SimulationProtocol_GRX.dsv", t_max)
        gy = read_dsv(path / "SimulationProtocol_GRY.dsv", t_max)[1]
        gz = read_dsv(path / "SimulationProtocol_GRZ.dsv", t_max)[1]
        g = np.array([gx, gy, gz])  # mT/m; sample k covers [k dt, (k + 1) dt) (S1, S5)
        self._edges = np.arange(g.shape[1] + 1) * dt_g
        self._area = np.concatenate([np.zeros((3, 1)), np.cumsum(g, axis=1) * dt_g], axis=1)
        self.dt_rf, v0 = read_dsv(path / "SimulationProtocol_RFD.dsv", t_max)
        v1 = read_dsv(path / "SimulationProtocol_RF2.dsv", t_max)[1]
        self.rf_volts = np.hypot(v0, v1)  # root-sum-of-squares of the channels (S11)
        self.rf_phase = np.deg2rad(read_dsv(path / "SimulationProtocol_RFP.dsv", t_max)[1])
        self.dt_nco, nco = read_dsv(path / "SimulationProtocol_NC1.dsv", t_max)
        self.nco = np.deg2rad(nco)

    def _read_events(self, inf: str) -> None:
        """The two RF pulses and the ADC of the first TR, and the P/R/S shift."""
        self.rf: list[tuple[float, float, float]] = []  # start, end, zSet (us)
        self.adc: tuple[float, float, float, int] | None = None  # start, end, zSet, samples
        shifts = set()
        block = r"\* EventBlock (\d+) \d+\n(.*?)(?=\n\* EventBlock |\Z)"
        blocks = re.finditer(block, inf, re.DOTALL)
        for m in blocks:
            zset, events = [], []
            for line in m.group(2).splitlines():
                if not re.match(r"^\|\s+\d+ \|", line):
                    continue
                cells = [c.strip() for c in line.strip().strip("|").split("|")]
                t = int(m.group(1)) + int(cells[0])
                if "zSet]" in cells[3]:
                    zset.append(t)
                    shifts.add(tuple(float(v) for v in cells[3].split(":")[1].split("/")))
                if cells[1]:
                    events.append(("rf", t, t + float(cells[1].split("/")[-1]), 0))
                if cells[4]:
                    samples, duration = cells[4].split(":")[1].split("/")
                    events.append(("adc", t, t + float(duration), int(samples)))
            for kind, start, end, samples in events:
                opened = max(z for z in zset if z <= start)
                if kind == "rf":
                    self.rf.append((start, end, opened))
                elif self.adc is None:
                    self.adc = (start, end, opened, samples)
            if len(self.rf) >= 2 and self.adc is not None:
                break
        shifts.discard((0.0, 0.0, 0.0))
        if len(shifts) > 1:
            raise ValueError(f"{self.path}: more than one P/R/S shift: {shifts}")
        prs = np.array(shifts.pop()) if shifts else np.zeros(3)
        self.shift_logical_m = prs / PRS_UNITS_PER_MM * 1e-3

    def area(self, t_us) -> np.ndarray:
        """Gradient area (mT/m * s) on the physical axes from 0 to t_us: shape (3, len)."""
        t = np.atleast_1d(np.asarray(t_us, float)) * 1e-6
        return np.array([np.interp(t, self._edges, a) for a in self._area])

    def offset_phase(self, start_us: float, t_us) -> np.ndarray:
        """NCO phase (rad) of the UI shift's offset frequency, from start_us to t_us."""
        logical = self.matrix @ (self.area(t_us) - self.area(start_us))
        return 2 * np.pi * HZ_PER_MT_M * (self.shift_logical_m @ logical)

    def event_phase(self, t_us: np.ndarray, width_us: float) -> np.ndarray:
        """Mean NCO phase (rad) of the frequency/phase events over each sample."""
        i0 = np.rint((t_us - width_us / 2) * 1e-6 / self.dt_nco).astype(int)
        i1 = np.rint((t_us + width_us / 2) * 1e-6 / self.dt_nco).astype(int)
        cumulative = np.concatenate([[0.0], np.cumsum(self.nco)])
        return (cumulative[i1] - cumulative[i0]) / (i1 - i0)

    def pulse(self, index: int, positions: np.ndarray, from_zset: bool):
        """Cayley-Klein alpha, beta of RF pulse `index` at positions (3, n) in metres."""
        start, end, opened = self.rf[index]
        step = self.dt_rf * 1e6
        k0, k1 = round(start * 1e-6 / self.dt_rf), round(end * 1e-6 / self.dt_rf)
        edges = start + np.arange(k1 - k0 + 1) * step
        mid = (edges[:-1] + edges[1:]) / 2
        gradient = np.diff(self.area(edges), axis=1) / (step * 1e-6)  # mT/m for each sample
        if np.any(np.ptp(gradient, axis=1) > 1e-3 * np.abs(gradient).max()):
            raise ValueError(f"{self.path}: the gradient changes during RF pulse {index}")
        phase = self.rf_phase[k0:k1] + self.event_phase(mid, step)
        phase = phase + self.offset_phase(opened if from_zset else start, mid)
        signal = self.rf_volts[k0:k1] / self.vref * REF_RECT_180_HZ * np.exp(1j * phase)
        frequency = HZ_PER_MT_M * (gradient.mean(axis=1) @ positions)  # Hz at each position
        return cayley_klein(signal, self.dt_rf, 1.0, frequency)

    def precession(self, t0_us: float, t_us, positions: np.ndarray) -> np.ndarray:
        """Free-precession phase (rad) from t0_us to each t_us, at positions (3, n)."""
        area = self.area(t_us) - self.area(t0_us)  # (3, m)
        return 2 * np.pi * HZ_PER_MT_M * (area.T @ positions)  # (m, n)

    def echo_signal(self, positions: np.ndarray, samples: np.ndarray, from_zset: bool):
        """Demodulated spin-echo Mxy at ADC samples and positions (3, n): shape (m, n)."""
        a90, b90 = self.pulse(0, positions, from_zset)
        mxy = 2 * np.conj(a90) * b90
        mxy = mxy * np.exp(1j * self.precession(self.rf[0][1], self.rf[1][0], positions)[0])
        _, b180 = self.pulse(1, positions, from_zset)
        mxy = -(b180**2) * np.conj(mxy)
        start, end, opened, n = self.adc
        dwell = (end - start) / n
        t = start + (samples + 0.5) * dwell
        mxy = mxy[None, :] * np.exp(1j * self.precession(self.rf[1][1], t, positions))
        demodulation = self.offset_phase(opened if from_zset else start, t)
        demodulation = demodulation + self.event_phase(t, dwell)
        return mxy * np.exp(-1j * demodulation)[:, None]


def half_max(x: np.ndarray, profile: np.ndarray) -> tuple[float, float]:
    """Centre and width of the outermost half-maximum crossings, interpolated.

    NaN when a crossing is not inside the grid: then the column is not at the UI position.
    """
    level = profile.max() / 2
    above = np.flatnonzero(profile >= level)
    lo, hi = above[0], above[-1]
    if lo == 0 or hi == len(profile) - 1:
        return float("nan"), float("nan")
    left = x[lo - 1] + (level - profile[lo - 1]) / (profile[lo] - profile[lo - 1]) * GRID_M
    right = x[hi] + (profile[hi] - level) / (profile[hi] - profile[hi + 1]) * GRID_M
    return (left + right) / 2, right - left


def simulate(run: Run, from_zset: bool) -> dict:
    m = run.matrix
    half = max(1.2 * run.width_mm, 3.0) * 1e-3
    q = np.arange(-round(half / GRID_M), round(half / GRID_M) + 1) * GRID_M  # along R and S
    rr, ss = np.meshgrid(q, q, indexing="ij")
    offsets = np.array([np.zeros(rr.size), rr.ravel(), ss.ravel()])
    plane = run.r0[:, None] + m.T @ offsets
    echo = run.echo_signal(plane, np.array([ECHO_SAMPLE]), from_zset)[0].reshape(rr.shape)
    centre_r, fwhm_r = half_max(q, np.abs(echo.sum(axis=1)))
    centre_s, fwhm_s = half_max(q, np.abs(echo.sum(axis=0)))

    p = np.arange(-1280, 1280) * 0.05e-3  # uniform line along P, 128 mm, through the UI position
    line = run.r0[:, None] + m.T @ np.array([p, np.zeros_like(p), np.zeros_like(p)])
    samples = np.arange(run.adc[3])
    signal = np.abs(run.echo_signal(line, samples, from_zset).sum(axis=1))
    peak = int(np.argmax(signal))
    y0, y1, y2 = np.log(signal[peak - 1 : peak + 2])
    echo_sample = peak + 0.5 * (y0 - y2) / (y0 - 2 * y1 + y2)

    spin = run.echo_signal(run.r0[:, None], samples, from_zset)[:, 0]
    start, end, _, n = run.adc
    time_s = (samples + 0.5) * (end - start) / n * 1e-6
    residual_hz = np.polyfit(time_s, np.unwrap(np.angle(spin)), 1)[0] / (2 * np.pi)
    readout = np.diff(run.area([start, end]), axis=1)[:, 0] / ((end - start) * 1e-6)
    profile_mm = residual_hz / (HZ_PER_MT_M * float(m[0] @ readout)) * 1e3

    return {
        "centre_r": centre_r * 1e3,
        "centre_s": centre_s * 1e3,
        "fwhm_r": fwhm_r * 1e3,
        "fwhm_s": fwhm_s * 1e3,
        "echo_sample": echo_sample,
        "profile_mm": profile_mm,
        "profile_px": profile_mm / PIXEL_MM,
        "echo_phase": float(np.degrees(np.angle(echo.sum()))),
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("runs", nargs="+", type=Path, help="IDEA simulator output directories")
    args = parser.parse_args(argv)
    print(
        f"{'run':<40} {'offset phase from':<17} {'centre R, S (mm)':>16} "
        f"{'FWHM R, S (mm)':>15} {'echo sample':>11} {'spin in profile':>20} {'echo phase':>10}"
    )
    for path in args.runs:
        run = Run(path)
        name = path.resolve().parent.name[:40]
        for from_zset, label in ((True, "freq/phase event"), (False, "RF/ADC event")):
            r = simulate(run, from_zset)
            print(
                f"{name:<40} {label:<17} {r['centre_r']:+7.3f} {r['centre_s']:+7.3f}  "
                f"{r['fwhm_r']:6.3f}  {r['fwhm_s']:6.3f}  {r['echo_sample']:10.3f}  "
                f"{r['profile_mm']:+7.3f} mm {r['profile_px']:+6.3f} px {r['echo_phase']:+9.1f}°"
            )
            name = ""
        print(
            f"{'':<40} UI position (Sag, Cor, Tra) {run.position_mm} mm; P/R/S shift "
            f"{np.round(run.shift_logical_m * 1e3, 3)} mm; width {run.width_mm:g} mm"
        )


if __name__ == "__main__":
    main()
