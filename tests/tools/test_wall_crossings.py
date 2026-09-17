"""Tests for vb_pulseq.wall_crossings (the `vb-wall-crossings` command).

Against the specification in docs/plans/wall-crossings.md (Phase A3,
"Interface" and Task A3.2) and the command line it defines:

    vb-wall-crossings RUN [RUN ...] --phantom-centre HEAD LEFT ANTERIOR
        [--phantom-tilt SAGITTAL CORONAL] [--readout-sign {1,-1}]
        [--window-mm MM] [--plateau-mm FROM TO] [--noise NOISE.dat [...]]

Every run here is a transverse slice (`sNormal.dTra = 1`, no in-plane
rotation). For that geometry, `orientation.logical_matrix` gives eP along
+dSag (the console "Left" direction): a phantom centred at console Left L
and a UI position at the isocentre give predicted crossings of a centred,
untilted phantom at s_mm = L - 95 and s_mm = L + 95 (radius 95 mm, from the
ACR Large Phantom Guidance, as used throughout docs/plans/wall-crossings.md
and tests/tools/test_acr_phantom.py).

For a raw data (`.dat`) run, the profile is built from a target magnitude
profile on the 512-sample grid (pixel i at physical position (i - 256) *
0.5 mm, matching a 128 mm readout FOV, 2x oversampling and `readout_sign`
+1, the convention `vb_pulseq.twix.profile` uses): k-space is recovered with
`np.fft.fftshift(np.fft.ifft(np.fft.ifftshift(profile)))`, which is the
algebraic inverse of `twix.profile`'s `fftshift(fft(ifftshift(.)))`. The
target profile is a rectangle (1 inside, 0 outside) with edges smoothed by
an erf of 0.8 mm FWHM, so each edge's 50% point sits exactly at the
rectangle's nominal edge position. In the raw data tests the rectangle is
0.6 mm from the predicted position, so a measured wall is not the same number
as its prediction.
"""

import re
from pathlib import Path

import numpy as np
import pytest
from fake_twix import write_fake_twix
from scipy.special import erf

from vb_pulseq.wall_crossings import main

NUM_SAMPLES = 512
READOUT_FOV_MM = 128.0
PIXEL_MM = 0.5  # READOUT_FOV_MM * 2 (oversampling) / NUM_SAMPLES
RADIUS_MM = 95.0  # ACR phantom wall radius, from docs/plans/wall-crossings.md
EDGE_FWHM_MM = 0.8
OFFSET_MM = 0.6  # rectangle centre - phantom centre, in the raw data tests

_FLOAT = re.compile(r"-?\d+\.\d+")


def _transverse_protocol(**overrides) -> dict:
    """A flat MrProt mapping for a transverse slice at the isocentre, no
    in-plane rotation, 128 mm readout FOV, head first supine, table position
    0. `overrides` replaces or adds keys."""
    values = {
        "sSliceArray.asSlice[0].sNormal.dTra": 1.0,
        "sSliceArray.asSlice[0].sPosition.dSag": 0.0,
        "sSliceArray.asSlice[0].sPosition.dCor": 0.0,
        "sSliceArray.asSlice[0].sPosition.dTra": 0.0,
        "sSliceArray.asSlice[0].dInPlaneRot": 0.0,
        "sSliceArray.asSlice[0].dThickness": 5.0,
        "sSliceArray.asSlice[0].dReadoutFOV": READOUT_FOV_MM,
        "tPatientPosition": "HFS",
        "lPtabAbsStartPosZ": 0.0,
    }
    values.update(overrides)
    return values


def _write_protocol_file(path: Path, protocol: dict) -> None:
    """A protocol text file with an ASCCONV block of `protocol`, in the
    format `vb_pulseq.twix.read_protocol_file` parses (one `key = value`
    line for each item; strings quoted, numbers as plain text)."""
    lines = ["### ASCCONV BEGIN object=MrProtDataImpl@MrProtocolData ###"]
    for key, value in protocol.items():
        if isinstance(value, str):
            lines.append(f'{key} = "{value}"')
        else:
            lines.append(f"{key} = {float(value)}")
    lines.append("### ASCCONV END ###")
    path.write_text("\n".join(lines) + "\n")


def _rectangle_profile(centre_mm: float, half_width_mm: float) -> np.ndarray:
    """The target magnitude profile (512-sample grid, pixel i at physical
    position (i - 256) * 0.5 mm): 1 inside [centre - half_width, centre +
    half_width], 0 outside, with each edge smoothed by an erf of
    `EDGE_FWHM_MM` FWHM, so the 50% point sits exactly at the nominal edge."""
    n = np.arange(NUM_SAMPLES)
    x_mm = (n - NUM_SAMPLES // 2) * PIXEL_MM
    sigma_mm = EDGE_FWHM_MM / (2.0 * np.sqrt(2.0 * np.log(2.0)))
    left_edge_mm = centre_mm - half_width_mm
    right_edge_mm = centre_mm + half_width_mm
    rising = 0.5 * (1.0 + erf((x_mm - left_edge_mm) / (sigma_mm * np.sqrt(2.0))))
    falling = 0.5 * (1.0 + erf((right_edge_mm - x_mm) / (sigma_mm * np.sqrt(2.0))))
    return rising * falling


def _rectangle_kspace(centre_mm: float, half_width_mm: float) -> np.ndarray:
    """ADC data (1 average, 1 channel, `NUM_SAMPLES` samples) whose profile,
    read with `readout_sign` +1, is `_rectangle_profile`. Inverts
    `twix.profile`'s `fftshift(fft(ifftshift(.)))` with
    `fftshift(ifft(ifftshift(.)))`."""
    profile = _rectangle_profile(centre_mm, half_width_mm)
    kspace = np.fft.fftshift(np.fft.ifft(np.fft.ifftshift(profile)))
    return kspace.reshape(1, 1, NUM_SAMPLES)


def _numbers_near(text: str, expected_mm: float, abs_tol: float = 0.1) -> bool:
    """True when some `-?\\d+\\.\\d+` number in `text` is within `abs_tol` of
    `expected_mm`. Used instead of a fixed-column check, since the exact
    layout of the command's output is not specified."""
    return any(abs(float(token) - expected_mm) <= abs_tol for token in _FLOAT.findall(text))


def test_protocol_file_prints_predictions_only(tmp_path, capsys):
    """A transverse protocol file at the isocentre, with the phantom centred
    at the isocentre, prints predicted crossings at -95 mm and +95 mm. A
    protocol file gives no raw data, so the output should not report a
    measured wall; this is checked with the weaker, wording-based test that
    "measured" (case-insensitive) does not appear, since the exact layout of
    the output is not specified."""
    path = tmp_path / "protocol.pro"
    _write_protocol_file(path, _transverse_protocol())

    main([str(path), "--phantom-centre", "0", "0", "0"])

    out = capsys.readouterr().out
    assert _numbers_near(out, -95.0, abs_tol=0.05)
    assert _numbers_near(out, 95.0, abs_tol=0.05)
    assert "measured" not in out.lower()


def test_raw_data_file_prints_measured_walls(tmp_path, capsys):
    """A fake twix file of a centred transverse column, with k-space data of
    a 190 mm rectangle profile (radius 95 mm) centred at +0.6 mm, and the
    phantom centre given at the isocentre: the predictions are -95 mm and
    +95 mm, and the measured walls are within 0.1 mm of -94.4 mm and
    +95.6 mm."""
    path = tmp_path / "scan.dat"
    write_fake_twix(path, _transverse_protocol(), _rectangle_kspace(OFFSET_MM, RADIUS_MM))

    main([str(path), "--phantom-centre", "0", "0", "0"])

    out = capsys.readouterr().out
    assert "measured" in out.lower()
    assert _numbers_near(out, -95.0, abs_tol=0.01)
    assert _numbers_near(out, 95.0, abs_tol=0.01)
    assert _numbers_near(out, -95.0 + OFFSET_MM, abs_tol=0.1)
    assert _numbers_near(out, 95.0 + OFFSET_MM, abs_tol=0.1)


def test_other_patient_position_stops(tmp_path):
    """A patient position other than "HFS" or empty makes `main` stop with
    `SystemExit`."""
    path = tmp_path / "protocol.pro"
    _write_protocol_file(path, _transverse_protocol(tPatientPosition="FFS"))

    with pytest.raises(SystemExit):
        main([str(path), "--phantom-centre", "0", "0", "0"])


def test_different_table_positions_warn(tmp_path, capsys):
    """Two runs with different `lPtabAbsStartPosZ` values print a warning,
    since the phantom centre is valid for one table position only."""
    path_a = tmp_path / "run_a.pro"
    path_b = tmp_path / "run_b.pro"
    _write_protocol_file(path_a, _transverse_protocol(lPtabAbsStartPosZ=0.0))
    _write_protocol_file(path_b, _transverse_protocol(lPtabAbsStartPosZ=100.0))

    main([str(path_a), str(path_b), "--phantom-centre", "0", "0", "0"])

    out = capsys.readouterr().out
    assert "warning" in out.lower()


def test_readout_sign_mirrors_the_profile(tmp_path, capsys):
    """The same raw data file, a 190 mm rectangle profile centred at +20.6 mm
    along the readout (pixel positions with readout sign +1), is measured
    according to `--readout-sign`.

    Run A (`--phantom-centre 0 20 0 --readout-sign 1`): the predictions are
    -75 mm and +115 mm, and the edges are read at -74.4 mm and +115.6 mm.

    Run B, same file (`--phantom-centre 0 -20 0 --readout-sign -1`): the
    predictions are -115 mm and +75 mm. Readout sign -1 mirrors the profile
    about 0, so the edges are read at -115.6 mm and +74.4 mm. Without the
    mirror, no edge would be within the 10 mm window of these predictions.
    """
    path = tmp_path / "scan.dat"
    write_fake_twix(path, _transverse_protocol(), _rectangle_kspace(20.0 + OFFSET_MM, RADIUS_MM))

    main([str(path), "--phantom-centre", "0", "20", "0", "--readout-sign", "1"])
    out_a = capsys.readouterr().out
    assert _numbers_near(out_a, -75.0 + OFFSET_MM, abs_tol=0.1)
    assert _numbers_near(out_a, 115.0 + OFFSET_MM, abs_tol=0.1)

    main([str(path), "--phantom-centre", "0", "-20", "0", "--readout-sign", "-1"])
    out_b = capsys.readouterr().out
    assert _numbers_near(out_b, -115.0 - OFFSET_MM, abs_tol=0.1)
    assert _numbers_near(out_b, 75.0 - OFFSET_MM, abs_tol=0.1)
