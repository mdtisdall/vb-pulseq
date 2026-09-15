# vb-pulseq

Pulseq sequences written with pypulseq.

## Sequences

| Command | Sequence |
|---|---|
| `vb-spin-echo [out_dir]` | Spin echo that refocuses one column: 90° selective along the slice axis, crushed 180° selective along the phase-encode axis, one ADC centered on the echo. Both pulses are SLR designs from sigpy (6 ms, TBW 6, same nominal thickness), and the column runs along the readout axis. Writes two versions to compare on the scanner: `vb_spin_echo_5mm.seq` (column about 5.1 × 4.7 mm, simulated FWHM) and `vb_spin_echo_3mm.seq` (about 3.1 × 2.8 mm). No readout or phase encoding. Siemens 3T limits; TE 20 ms, TR 500 ms. The column is positioned on the scanner UI: the interpreter applies the UI rotation, shift and scaling (NOPOS, NOROT and NOSCL are set to 0; FOV definition 256 mm readout × column width × column width). Scanner checks still to do: [docs/scanner-test-plan.md](docs/scanner-test-plan.md). |

## Review report

`seq-report <sequence> [out.html]` (`<sequence>` is `vb-spin-echo-5mm` or
`vb-spin-echo-3mm`) builds a sequence, runs the pypulseq
timing check, and writes one self-contained HTML file: the timing-check
result (with each error), a sequence diagram (RF magnitude and phase, ADC,
Gx, Gy, Gz; hover for values), the definitions, and a block table. The
default output is `<sequence>.report.html`. The command exits 1 when the
timing check reports errors.

Run a command in the devShell, for example
`nix develop --command uv run vb-spin-echo seq/`.

Planned work: [TODO.md](TODO.md).
