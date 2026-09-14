# vb-pulseq

Pulseq sequences written with pypulseq.

## Sequences

| Command | Sequence |
|---|---|
| `se-slice-fid [out.seq]` | Slice-selective spin echo (90°, crushed 180°) with one ADC centered on the echo. No readout or phase encoding. Siemens 3T limits; TE 20 ms, TR 500 ms, 5 mm slice. |

Run a command in the devShell, for example
`nix develop --command uv run se-slice-fid spin_echo.seq`.
