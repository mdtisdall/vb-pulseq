# vb-pulseq

Pulseq sequences written with pypulseq.

## Sequences

| Command | Sequence |
|---|---|
| `vb-spin-echo [out_dir]` | Spin echo that refocuses one column and reads out a profile along it: 90° selective along the slice axis, crushed 180° selective along the phase-encode axis, readout gradient along the column (128 mm FOV, 0.5 mm, 256 pixels, 2× oversampling to 512 ADC samples), echo centered in the ADC. No phase encoding. Both pulses are SLR designs from sigpy (6 ms, TBW 6, same nominal thickness). Writes six versions to compare on the scanner, `vb_spin_echo_<width>_bw<bandwidth>.seq`: column width 5 mm (about 5.1 × 4.7 mm, simulated FWHM) or 3 mm (about 3.1 × 2.8 mm), and readout bandwidth 100, 260 or 400 Hz/pixel. Siemens 3T, gradients capped at 20 mT/m and 50 T/m/s; crushers 3 cycles across the column width; TE 20 ms, TR 500 ms. The column is positioned on the scanner UI: the interpreter applies the UI rotation, shift and scaling (NOPOS, NOROT and NOSCL are set to 0; FOV definition 128 mm readout × column width × column width). Scanner checks still to do: [docs/scanner-test-plan.md](docs/scanner-test-plan.md). |
| `vb-spin-echo-bandwidths [bandwidth ...]` | Prints, for each readout bandwidth (Hz/pixel), the dwell time, ADC bandwidth and duration, readout gradient, shortest TE for each column width, whether TE 20 ms fits, fat shift in pixels and relative SNR. Bandwidths whose readout gradient is above the 20 mT/m cap (about 426 Hz/pixel) are marked. |

## Review report

`seq-report <sequence> [out.html]` (`<sequence>` is
`vb-spin-echo-<width>-bw<bandwidth>`, for example `vb-spin-echo-5mm-bw260`)
builds a sequence, runs the pypulseq
timing check, and writes one self-contained HTML file: the timing-check
result (with each error), a sequence diagram (RF magnitude and phase, ADC,
Gx, Gy, Gz; hover for values), RF pulse profiles, the column cross-section, the
definitions, and a block table. The default output is `<sequence>.report.html`. The command
exits 1 when the timing check reports errors.

The RF pulse profiles card has one table row for each unique RF pulse: flip
angle, peak B1, RF energy, FWHM, 10–90% edge width, passband ripple, stopband
level and the residual phase after the rephaser. Each pulse with a
slice-selective trapezoid also gets a chart of its Bloch-simulated profile
across the slice: |Mxy|, Mz and phase for an excitation pulse, |β|² for a
refocusing pulse. The nominal thickness is the `SliceThickness` definition.

The column cross-section card is for a sequence whose excitation and
refocusing pulses select different axes. It shows a map of the excitation
|Mxy| profile multiplied by the refocusing |β|² profile, with the nominal
W × W square. It gives the FWHM and edge width on each axis, the signal
fraction inside W × W, and the signal at the center.

Run a command in the devShell, for example
`nix develop --command uv run vb-spin-echo seq/`.

Planned work: [TODO.md](TODO.md).
