# vb-pulseq

Pulseq sequences written with pypulseq.

## Sequences

| Command | Sequence |
|---|---|
| `vb-spin-echo [out_dir]` | Spin echo that refocuses one column and reads out a profile along it: 90° selective along the slice axis, crushed 180° selective along the phase-encode axis, readout gradient along the column (128 mm FOV, 0.5 mm, 256 pixels, 2× oversampling to 512 ADC samples), echo (k = 0) on ADC sample 257 of 512 (0-based N/2 = 256). No phase encoding. Both pulses are SLR designs from sigpy (6 ms, TBW 6, same nominal thickness). Writes six versions to compare on the scanner, `vb_spin_echo_<width>_bw<bandwidth>.seq`: column width 5 mm (about 5.1 × 4.7 mm, simulated FWHM) or 3 mm (about 3.1 × 2.8 mm), and readout bandwidth 100, 260 or 400 Hz/pixel. Siemens 3T, gradients capped at 20 mT/m and 50 T/m/s; crushers 3 cycles across the column width; TE 20 ms, TR 5 s, 10 averages (one TR each; the ADC of average i sets the AVG counter to i, 0–9, in the raw data header). The column is positioned on the scanner UI: the interpreter applies the UI rotation, shift and scaling (NOPOS, NOROT and NOSCL are set to 0; FOV definition 128 mm readout × column width × column width). Simulator checks (done): [docs/simulator-test-plan.md](docs/simulator-test-plan.md). Scanner checks still to do: [docs/scanner-test-plan.md](docs/scanner-test-plan.md). |
| `vb-spin-echo-bandwidths [bandwidth ...]` | Prints, for each readout bandwidth (Hz/pixel), the dwell time, ADC bandwidth and duration, readout gradient, shortest TE for each column width, whether TE 20 ms fits, fat shift in pixels and relative SNR. Bandwidths whose readout gradient is above the 20 mT/m cap (about 426 Hz/pixel) are marked. |

## Review report

`seq-report <sequence> [out.html] [--gradient-asc PATH]` (`<sequence>` is
`vb-spin-echo-<width>-bw<bandwidth>`, for example `vb-spin-echo-5mm-bw260`)
builds a sequence, runs the pypulseq
timing check, and writes one self-contained HTML file: the timing-check
result (with each error), the RF exposure, a sequence diagram (RF magnitude and phase, ADC,
Gx, Gy, Gz; hover for values), the gradient spectrum, RF pulse profiles, the column
cross-section, the coherence pathways, the definitions, and a block table. The
default output is `<sequence>.report.html`. The command exits 1 when the timing
check reports errors.

The gradient spectrum card plots the spectrum of Gx, Gy, Gz and their
root-sum-of-squares up to 2 kHz (the pypulseq `calculate_gradient_spectrum`
method: 50 ms Hann windows, 50% overlap, maximum over windows). The acoustic
resonance bands of the MAGNETOM Prisma gradient coil, 590 ± 50 Hz and
1140 ± 110 Hz, are shaded red. A Linear/dB toggle switches the chart to
20 log10 of each value relative to the largest RSS value, drawn down to
−80 dB. A table gives the largest RSS value in each
band and its size relative to the spectrum peak. These band values are
published, not read from a scanner. Check them against the gradient `.asc` file
of the scanner you use.

The RF pulse profiles card has one table row for each unique RF pulse: flip
angle, peak B1, RF energy, FWHM, 10–90% edge width, passband ripple, stopband
level, and for an excitation pulse the residual phase after the rephaser (its
peak-to-peak spread) and the phase at the slice center. Each pulse with a
slice-selective trapezoid also gets a chart of its Bloch-simulated profile
across the slice: |Mxy|, Mz and phase for an excitation pulse, |β|² for a
refocusing pulse. The plotted phase is relative to the slice center. The nominal thickness is the `SliceThickness` definition.

The column cross-section card is for a sequence whose excitation and
refocusing pulses select different axes. It shows a map of the excitation
|Mxy| profile multiplied by the refocusing |β|² profile, with the nominal
W × W square. It gives the FWHM and edge width on each axis, the signal
fraction inside W × W, and the signal at the center.

The coherence pathways card shows the gradient moment of each coherence
pathway at the first ADC: the echo, the magnetization that no refocusing
pulse inverts, and the FID of each refocusing pulse. A table gives, for each
pathway and each axis, the moment at the echo sample and the smallest
|moment| during the ADC, with its sample. The readout axis is in Δk, which
is a distance from k = 0 in samples. The other axes are in cycles across W.
A chart plots the readout moment of each pathway against the ADC sample.
Compare the cards of two designs to see which unwanted pathways come near
k = 0. The moments do not give the signal level.

The RF exposure card gives the number of RF pulses, the peak B1, ∫B1² dt over
the sequence, and B1+rms: over the sequence repeated, and over the highest 10 s
window. The sequence is taken as one period that repeats, for example one TR.
The values come only from the RF amplitudes, so they do not depend on the
scanner. The card does not estimate SAR in W/kg, which depends on the patient
and the transmit coil.

The PNS prediction card runs the SAFE peripheral nerve stimulation model
(pypulseq `calculate_pns`). It gives the predicted peak for all axes and for
each axis, as a percent of the stimulation limit, with a chart against time.
Each lane of the chart has every sample above 0.01 %, up to 100,000 points.
Give the scanner's gradient `.asc` file with `--gradient-asc PATH`. The
prediction also reads the files that it includes with `$INCLUDE`, from the same
directory. The files are confidential: put them in `data/`, which git-ignores
`.asc` files (see [data/README.md](data/README.md)). Without the file, the card uses
pypulseq's example hardware, which is not a real scanner, and says so. A peak
at or above 100 % is shown in the card and does not change the exit code.
When the sequence has a TR definition and is longer than one TR, a button on
the PNS chart and one on the sequence diagram zoom to the TR that holds the PNS
peak. The model runs over the whole sequence, so effects that build up over
several TRs are included, and a vb-spin-echo report (10 averages, 50 s) takes
about 30 s.

Each line chart (the sequence diagram, the gradient spectrum, the PNS chart,
each RF pulse profile and the coherence pathways chart) has zoom buttons: ×10
and ×2 zoom in, ×0.5 and ×0.1 zoom out, and Reset goes back to the view that
the page opened with. A zoom button centres on the dashed marker that a click
on the chart puts down, or on the centre of the view when there is no marker.
The arrow keys move the marker. Drag across a chart to zoom to that range.
Hold Shift and drag, or scroll sideways, to pan. A vertical scroll still
scrolls the page. With a chart focused, `+` or `=` zooms in ×2, `-` zooms out
×0.5, and `0` resets.

A zoom out or a pan stops at the full range of the chart. A zoom in stops at a
smallest width: 0.01 ms for the sequence diagram, 0.1 ms for the PNS chart,
50 Hz for the spectrum, 1/80 of the full range for a pulse profile, and 4
samples for the coherence pathways chart. The column cross-section has no zoom.

## Scanner data analysis

| Command | What it does |
|---|---|
| `vb-wall-crossings RUN [RUN ...] --phantom-centre HEAD LEFT ANTERIOR [--phantom-tilt SAGITTAL CORONAL] [--readout-sign {1,-1}] [--window-mm MM] [--plateau-mm FROM TO] [--noise NOISE.dat ...]` | For each run, a raw data file (`.dat`) or a protocol file (`.pro`, to plan a session), computes where the column line crosses the walls and end faces of the ACR phantom (scanner tests 8 to 11). It uses the orientation and the UI position of the run, and the phantom centre and tilt measured on the reference images. Prints each crossing in mm along the readout and in pixels of the 512-pixel profile, the length inside the phantom, and how far each crossing moves for 1 mm of shift along R or S and for 1° of in-plane rotation. For a `.dat` file, it also measures the 50 % point and the 10–90 % width of each wall in the profile, and the difference from the prediction; `--noise` first divides the profile by the receive filter response from noise-only runs. Warns when the runs have different table positions. |
| `vb-edge-fit FILE.dat [FILE.dat ...] --seq SEQ.seq --region FROM TO [--readout-sign {1,-1}] [--every N] [--complex \| --magnitude]` | Fits one edge scan across a phantom wall (scanner tests 7, 9 and 11), from one raw data file for each step. Reads the step axis and the step positions from the files, sums each profile over the region (mm along the readout from the UI position; the scanner test plan uses −5 5), and fits the edge that the `.seq` file predicts. Prints the wall position (logical mm and Head, Left, Anterior), the column FWHM and 10–90 % edge width from the fit and from the data, and, with `--every N`, the fits of every N-th step. The edge model uses the complex column profile unless `--magnitude` is given. |

Run a command in the devShell, for example
`nix develop --command uv run vb-spin-echo seq/`.

What each CI check tests, and its assumptions: [TESTS.md](TESTS.md).

Planned work: [TODO.md](TODO.md).
