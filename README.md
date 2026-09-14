# vb-pulseq

Pulseq sequences written with pypulseq.

## Sequences

| Command | Sequence |
|---|---|
| `se-slice-fid [out.seq]` | Slice-selective spin echo (90°, crushed 180°) with one ADC centered on the echo. No readout or phase encoding. Siemens 3T limits; TE 20 ms, TR 500 ms, 5 mm slice. The slice is positioned on the scanner UI: the interpreter applies the UI rotation, shift and scaling (NOPOS, NOROT and NOSCL are set to 0; FOV definition 256 × 256 × 5 mm). |

## Review report

`seq-report <sequence> [out.html]` builds a sequence, runs the pypulseq
timing check, and writes one self-contained HTML file: the timing-check
result (with each error), a sequence diagram (RF magnitude and phase, ADC,
Gx, Gy, Gz; hover for values), the definitions, and a block table. The
default output is `<sequence>.report.html`. The command exits 1 when the
timing check reports errors.

Run a command in the devShell, for example
`nix develop --command uv run se-slice-fid spin_echo.seq`.
