"""Tests for vb_pulseq.edge_scan (the `vb-edge-fit` command).

Against the specification in docs/plans/edge-fit.md (Phase B2, "Interface"
and Task B2.2).

The fake edge scan is sagittal (normal (1, 0, 0)), 17 files, Left shifts -4 to
+4 mm in 0.5 mm steps (dSag = Left). Readout FOV 128 mm, thickness 5 mm,
"HFS", table position 0, one channel, one ADC, 512 samples. For a sagittal
slice, `orientation.logical_matrix` gives eS = -X, so the step axis is S, with
S = -Left.

Each file's readout profile is flat: with a single non-zero sample at the
raw-data index `N // 2` (the DC index, `vb_pulseq.twix.profile` puts k = 0
there after its `ifftshift`), the FFT gives a constant image-domain magnitude
profile equal to that sample's value at every position (`twix.profile` applies
no normalization).

The flat amplitude of each file follows `edge_signal` of the 5 mm "S" model
(`edge_model(seq, "S")`, the default complex profile) at the file's S
position, for a wall at 1.3 mm and side +1, scaled and with a small baseline
added, matching how tests/tools/test_edge_fit.py builds its synthetic scans.
"""

import re

import numpy as np
import pytest
from fake_twix import write_fake_twix

from vb_pulseq import orientation
from vb_pulseq import spin_echo as se
from vb_pulseq.edge_model import edge_model, edge_signal
from vb_pulseq.edge_scan import EdgeScan, main, read_edge_scan, wall_console_position

NUM_SAMPLES = 512
READOUT_FOV_MM = 128.0
THICKNESS_MM = 5.0
LEFT_VALUES_MM = np.round(np.arange(-4.0, 4.0 + 1e-9, 0.5), 6)  # 17 files, -4 to +4 mm
REGION_MM = (-5.0, 5.0)
WALL_MM = 1.3
BASE_AMPLITUDE = 100.0
BASELINE = 5.0
DEFAULT_KSPACE_AMPLITUDE = 10.0  # used by tests that do not care about the shape


def _protocol(
    left_mm: float,
    dcor_mm: float = 0.0,
    dtra_mm: float = 0.0,
    normal=(1.0, 0.0, 0.0),
    table_mm: float = 0.0,
) -> dict:
    """A flat MrProt mapping for a sagittal slice at Left = `left_mm`, 128 mm
    readout FOV, 5 mm thick, head first supine. `dcor_mm` and `dtra_mm` move
    the slice position along dCor and dTra; `normal` overrides the slice
    normal; `table_mm` sets the table position."""
    return {
        "sSliceArray.asSlice[0].sNormal.dSag": normal[0],
        "sSliceArray.asSlice[0].sNormal.dCor": normal[1],
        "sSliceArray.asSlice[0].sNormal.dTra": normal[2],
        "sSliceArray.asSlice[0].sPosition.dSag": left_mm,
        "sSliceArray.asSlice[0].sPosition.dCor": dcor_mm,
        "sSliceArray.asSlice[0].sPosition.dTra": dtra_mm,
        "sSliceArray.asSlice[0].dReadoutFOV": READOUT_FOV_MM,
        "sSliceArray.asSlice[0].dThickness": THICKNESS_MM,
        "tPatientPosition": "HFS",
        "lPtabAbsStartPosZ": table_mm,
    }


def _flat_kspace(amplitude: float, num_samples: int = NUM_SAMPLES) -> np.ndarray:
    """Raw ADC data (1 average, 1 channel, `num_samples` samples) whose
    `twix.profile` magnitude is the constant `amplitude` at every position:
    a single non-zero sample at the DC index `num_samples // 2`."""
    kspace = np.zeros((1, 1, num_samples), dtype=complex)
    kspace[0, 0, num_samples // 2] = amplitude
    return kspace


@pytest.fixture(scope="module")
def seq():
    return se.build_sequence(se.VARIANTS["5mm_bw260"])


@pytest.fixture(scope="module")
def model(seq):
    return edge_model(seq, "S")


@pytest.fixture(scope="module")
def sagittal_matrix():
    return orientation.logical_matrix(np.array([1.0, 0.0, 0.0]), 0.0)


@pytest.fixture(scope="module")
def s_positions_mm(sagittal_matrix):
    """S position (logical shift) of each file, in file order, from
    `orientation.logical_shift` directly (not assumed to be -Left, although
    that is the expected result for this geometry)."""
    return np.array(
        [
            orientation.logical_shift(sagittal_matrix, np.array([left_mm, 0.0, 0.0]))[2]
            for left_mm in LEFT_VALUES_MM
        ]
    )


@pytest.fixture(scope="module")
def amplitudes(model, s_positions_mm):
    """The flat readout amplitude of each file: `edge_signal` of the 5 mm "S"
    model at the file's S position, wall at `WALL_MM`, scale 1, side +1."""
    fraction = edge_signal(model, s_positions_mm, WALL_MM, 1.0, 1)
    return BASE_AMPLITUDE * fraction + BASELINE


@pytest.fixture(scope="module")
def scan_files(tmp_path_factory, amplitudes):
    """17 fake twix files of the edge scan, one for each Left step."""
    directory = tmp_path_factory.mktemp("edge_scan_files")
    paths = []
    for i, left_mm in enumerate(LEFT_VALUES_MM):
        path = directory / f"step_{i:02d}.dat"
        write_fake_twix(path, _protocol(left_mm), _flat_kspace(amplitudes[i]))
        paths.append(path)
    return paths


def _write_files_with_one_change(tmp_path, **protocol_override_at_index_5) -> list:
    """17 fake twix files like `scan_files`, but file index 5 uses
    `_protocol(left_mm, **protocol_override_at_index_5)` instead of the
    plain sagittal protocol. The readout shape is a fixed flat amplitude,
    since these tests check that `read_edge_scan` raises before it would use
    the shape."""
    paths = []
    for i, left_mm in enumerate(LEFT_VALUES_MM):
        overrides = protocol_override_at_index_5 if i == 5 else {}
        path = tmp_path / f"step_{i:02d}.dat"
        write_fake_twix(
            path, _protocol(left_mm, **overrides), _flat_kspace(DEFAULT_KSPACE_AMPLITUDE)
        )
        paths.append(path)
    return paths


def test_read_edge_scan_finds_the_slice_axis_and_positions(
    scan_files, s_positions_mm, sagittal_matrix
):
    """A sagittal Left shift is a shift along S. The positions agree with
    `orientation.logical_shift` within 0.001 mm, the matrix is the sagittal
    logical matrix, and the first position is that of the first file."""
    scan = read_edge_scan(scan_files, REGION_MM)

    assert scan.axis == "S"
    assert scan.u_mm.shape == (len(scan_files),)
    np.testing.assert_allclose(scan.u_mm, s_positions_mm, atol=0.001)
    np.testing.assert_allclose(scan.matrix, sagittal_matrix, atol=1e-9)
    np.testing.assert_allclose(scan.first_position_mm, [LEFT_VALUES_MM[0], 0.0, 0.0])


def test_read_edge_scan_rejects_a_changed_orientation(tmp_path):
    """A file whose slice normal differs from the first file's normal makes
    `read_edge_scan` raise `ValueError` (the logical matrix would differ)."""
    paths = _write_files_with_one_change(tmp_path, normal=(1.0, 0.1, 0.0))
    with pytest.raises(ValueError):
        read_edge_scan(paths, REGION_MM)


def test_read_edge_scan_rejects_a_changed_readout_shift(tmp_path):
    """A file with a different dTra position, at a fixed sagittal normal, has
    a different readout (P) shift, and `read_edge_scan` raises `ValueError`."""
    paths = _write_files_with_one_change(tmp_path, dtra_mm=2.0)
    with pytest.raises(ValueError):
        read_edge_scan(paths, REGION_MM)


def test_read_edge_scan_rejects_different_table_positions(tmp_path):
    """A file with a different table position makes `read_edge_scan` raise
    `ValueError`."""
    paths = _write_files_with_one_change(tmp_path, table_mm=5.0)
    with pytest.raises(ValueError):
        read_edge_scan(paths, REGION_MM)


def test_region_outside_the_profile_raises(scan_files):
    """A region entirely outside the profile's position range (about -128 to
    +127.5 mm, for a 128 mm readout FOV, 2x oversampling and 512 samples)
    makes `read_edge_scan` raise `ValueError`."""
    with pytest.raises(ValueError):
        read_edge_scan(scan_files, (200.0, 210.0))


def test_command_prints_the_fitted_wall(scan_files, seq, tmp_path_factory, capsys):
    """`main`, run on the fake files and the `.seq` file of the same
    sequence, prints the fitted wall position within 0.05 mm of the true
    wall (1.3 mm). The wall value is found with a regex for the number after
    a "wall" label, so the test does not depend on the exact column layout
    of the printed step table and fit report."""
    seq_path = tmp_path_factory.mktemp("edge_scan_seq") / "5mm_bw260.seq"
    seq.write(str(seq_path))

    main([*(str(p) for p in scan_files), "--seq", str(seq_path), "--region", "-5", "5"])

    out = capsys.readouterr().out
    match = re.search(r"(?i)wall[^\n]*?(-?\d+\.\d+)", out)
    assert match is not None, f"no number found after a 'wall' label in the output:\n{out}"
    wall_value = float(match.group(1))
    assert wall_value == pytest.approx(WALL_MM, abs=0.05)


def test_wall_console_position_for_a_sagittal_scan():
    """Sagittal eS = -X, so S = -Left. With Head 0 and Anterior 0 at the
    first step (S = 0), the wall at S = +1.3 mm gives Head 0, Left -1.3,
    Anterior 0."""
    matrix = orientation.logical_matrix(np.array([1.0, 0.0, 0.0]), 0.0)
    scan = EdgeScan(
        axis="S",
        u_mm=np.array([0.0]),
        signal=np.array([1.0]),
        matrix=matrix,
        first_position_mm=np.array([0.0, 0.0, 0.0]),
    )

    head_mm, left_mm, anterior_mm = wall_console_position(scan, WALL_MM)

    assert head_mm == pytest.approx(0.0, abs=1e-6)
    assert left_mm == pytest.approx(-WALL_MM, abs=1e-6)
    assert anterior_mm == pytest.approx(0.0, abs=1e-6)
