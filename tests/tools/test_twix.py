"""Tests for vb_pulseq.twix, against the interface and behaviour in
docs/plans/wall-crossings.md (Phase A1, "Interface" and Task A1.2).
"""

from pathlib import Path

import numpy as np
import pytest
from fake_twix import write_fake_twix

from vb_pulseq import twix


def _protocol(**overrides):
    """A minimal valid flat MrProt mapping for slice 0: a transverse slice at
    the isocentre, 128 mm readout FOV, head first supine. `overrides` replaces
    or adds keys."""
    values = {
        "sSliceArray.asSlice[0].sNormal.dTra": 1.0,
        "sSliceArray.asSlice[0].sPosition.dSag": 0.0,
        "sSliceArray.asSlice[0].sPosition.dCor": 0.0,
        "sSliceArray.asSlice[0].sPosition.dTra": 0.0,
        "sSliceArray.asSlice[0].dInPlaneRot": 0.0,
        "sSliceArray.asSlice[0].dThickness": 5.0,
        "sSliceArray.asSlice[0].dReadoutFOV": 128.0,
        "sSliceArray.asSlice[0].dPhaseFOV": 128.0,
        "tPatientPosition": "HFS",
    }
    values.update(overrides)
    return values


def test_read_protocol_file_parses_ascconv(tmp_path):
    """`read_protocol_file` reads the flat MrProt values between the ASCCONV
    markers: a normal (float), a position (float), a string kept without its
    quotes, tab-separated `key\t = \tvalue` lines like the IDEA files, and it
    ignores a line outside the block."""
    text = (
        "some line before the block, must be ignored\n"
        "### ASCCONV BEGIN object=MrProtDataImpl@MrProtocolData ###\n"
        "sSliceArray.asSlice[0].sNormal.dTra\t = \t1.0\n"
        "sSliceArray.asSlice[0].sPosition.dSag\t = \t-5.5\n"
        'tPatientPosition\t = \t"HFS"\n'
        "### ASCCONV END ###\n"
        "some line after the block, must be ignored\n"
    )
    path = tmp_path / "protocol.txt"
    path.write_text(text)

    values = twix.read_protocol_file(path)

    assert values == {
        "sSliceArray.asSlice[0].sNormal.dTra": 1.0,
        "sSliceArray.asSlice[0].sPosition.dSag": -5.5,
        "tPatientPosition": "HFS",
    }


def test_geometry_from_protocol_defaults_missing_values_to_zero():
    """A missing numeric key gives a geometry field of 0, and a missing
    patient position gives "". Only the normal is given, since normalizing an
    all-zero normal is undefined; every other field is left out."""
    values = {"sSliceArray.asSlice[0].sNormal.dTra": 1.0}

    geometry = twix.geometry_from_protocol(values)

    np.testing.assert_allclose(geometry.position_mm, [0.0, 0.0, 0.0])
    assert geometry.inplane_rot_rad == 0.0
    assert geometry.thickness_mm == 0.0
    assert geometry.readout_fov_mm == 0.0
    assert geometry.phase_fov_mm == 0.0
    assert geometry.patient_position == ""
    assert geometry.table_position_mm == 0.0


def test_geometry_reads_patient_and_table_position():
    """`tPatientPosition` and `lPtabAbsStartPosZ` are read into
    `patient_position` and `table_position_mm`."""
    values = _protocol(lPtabAbsStartPosZ=-120.0)

    geometry = twix.geometry_from_protocol(values)

    assert geometry.patient_position == "HFS"
    assert geometry.table_position_mm == -120.0


def test_read_scan_keeps_image_adcs_in_order(tmp_path):
    """`read_scan` returns the image-scan ADCs in acquisition order, as a
    complex array of shape (averages, channels, samples). Each of 10 ADCs (2
    channels, 512 samples) carries a different constant, so the order can be
    checked directly."""
    num_adcs, num_channels, num_samples = 10, 2, 512
    adc_data = np.empty((num_adcs, num_channels, num_samples), dtype=complex)
    for i in range(num_adcs):
        adc_data[i] = (i + 1) + 0j

    path = tmp_path / "scan.dat"
    write_fake_twix(path, _protocol(), adc_data)

    scan = twix.read_scan(path)

    assert scan.path == path
    assert scan.data.shape == (num_adcs, num_channels, num_samples)
    assert np.iscomplexobj(scan.data)
    for i in range(num_adcs):
        expected = np.full((num_channels, num_samples), i + 1, dtype=complex)
        np.testing.assert_allclose(scan.data[i], expected)


def test_read_scan_rejects_adcs_of_different_sizes(tmp_path):
    """`read_scan` raises `ValueError` when the image-scan ADCs do not all
    have the same number of samples.

    `write_fake_twix` takes `adc_data` as a single array, which forces a
    uniform shape for every ADC. To write ADCs of different sizes, this test
    builds an object-dtype array instead: `write_fake_twix` only iterates
    over its first axis and converts each row with `np.asarray`, so an
    object array of differently shaped rows still works.
    """
    adc_data = np.empty(2, dtype=object)
    adc_data[0] = np.ones((2, 512), dtype=complex)
    adc_data[1] = np.ones((2, 256), dtype=complex)

    path = tmp_path / "uneven.dat"
    write_fake_twix(path, _protocol(), adc_data)

    with pytest.raises(ValueError):
        twix.read_scan(path)


def _scan_with_kspace(kspace, geometry=None):
    """A `Scan` built directly from a given k-space array (averages, channels,
    samples), using the `Scan`/`SliceGeometry` dataclasses of the interface.
    This avoids writing a twix file when only `profile` is under test."""
    if geometry is None:
        geometry = twix.geometry_from_protocol(_protocol())
    return twix.Scan(path=Path("fake"), geometry=geometry, data=kspace)


def test_profile_puts_a_point_at_its_position():
    """A point object at +20 mm along the readout gives a profile peak at
    +20 mm with `readout_sign` 1, and at -20 mm with `readout_sign` -1. The
    pixel size is 0.5 mm (128 mm readout FOV, 2x oversampling, 512 samples).

    The k-space samples are `exp(2j*pi*k*x0)` with `k = (n - N/2) / (N *
    pixel_mm)`, for n = 0..N-1: the discrete Fourier transform of a pure
    complex exponential is a single peak at the matching position. This
    matches the interface's FFT convention (`ifftshift` before the forward
    FFT so that sample N/2 is k = 0, then `fftshift` so that position 0 is
    pixel N/2). With `np.fft.fft`, the peak is at +x0 with `readout_sign` 1.
    """
    num_samples = 512
    pixel_mm = 0.5
    oversampling = 2
    readout_fov_mm = num_samples * pixel_mm / oversampling
    x0_mm = 20.0

    n = np.arange(num_samples)
    k_per_mm = (n - num_samples // 2) / (num_samples * pixel_mm)
    kspace = np.exp(2j * np.pi * k_per_mm * x0_mm)
    kspace = kspace.reshape(1, 1, num_samples)  # 1 average, 1 channel

    geometry = twix.geometry_from_protocol(
        _protocol(**{"sSliceArray.asSlice[0].dReadoutFOV": readout_fov_mm})
    )
    scan = _scan_with_kspace(kspace, geometry)

    positions, magnitude = twix.profile(scan, readout_sign=1, oversampling=oversampling)
    assert positions[num_samples // 2] == pytest.approx(0.0, abs=1e-9)
    assert positions[1] - positions[0] == pytest.approx(pixel_mm)
    peak_position = positions[np.argmax(magnitude)]
    assert peak_position == pytest.approx(x0_mm, abs=pixel_mm / 2)

    positions_neg, magnitude_neg = twix.profile(scan, readout_sign=-1, oversampling=oversampling)
    peak_position_neg = positions_neg[np.argmax(magnitude_neg)]
    assert peak_position_neg == pytest.approx(-x0_mm, abs=pixel_mm / 2)


def test_profile_averages_before_the_magnitude():
    """Averaging 10 ADCs of the same signal plus independent noise, before
    taking the magnitude, lowers the noise level (away from the signal peak)
    by about sqrt(10), within 20%. This checks that `profile` averages the
    complex ADCs (which cancels independent noise) rather than averaging
    already-computed magnitudes (which would not)."""
    num_samples = 512
    num_adcs = 10
    oversampling = 2
    readout_fov_mm = num_samples * 0.5 / oversampling

    signal = np.ones(num_samples, dtype=complex)  # a point at position 0
    rng = np.random.default_rng(0)
    noise = rng.normal(size=(num_adcs, 1, num_samples)) + 1j * rng.normal(
        size=(num_adcs, 1, num_samples)
    )
    adc_data = signal[None, None, :] + noise

    geometry = twix.geometry_from_protocol(
        _protocol(**{"sSliceArray.asSlice[0].dReadoutFOV": readout_fov_mm})
    )

    positions, magnitude_one = twix.profile(
        _scan_with_kspace(adc_data[:1], geometry), oversampling=oversampling
    )
    _, magnitude_ten = twix.profile(
        _scan_with_kspace(adc_data, geometry), oversampling=oversampling
    )

    background = np.abs(positions) > 2.0  # away from the peak at position 0
    noise_one = magnitude_one[background].std()
    noise_ten = magnitude_ten[background].std()

    assert noise_ten == pytest.approx(noise_one / np.sqrt(num_adcs), rel=0.2)


def test_profile_combines_channels_by_root_sum_of_squares():
    """Two channels, each with a point signal of a different constant
    amplitude at the same position, combine as the root-sum-of-squares of
    their magnitudes: 3 and 4 combine to 5."""
    num_samples = 512
    oversampling = 2
    readout_fov_mm = num_samples * 0.5 / oversampling

    channel0 = 3.0 * np.ones(num_samples, dtype=complex)
    channel1 = 4.0 * np.ones(num_samples, dtype=complex)
    kspace = np.stack([channel0, channel1], axis=0).reshape(1, 2, num_samples)

    geometry = twix.geometry_from_protocol(
        _protocol(**{"sSliceArray.asSlice[0].dReadoutFOV": readout_fov_mm})
    )
    scan = _scan_with_kspace(kspace, geometry)

    positions, magnitude = twix.profile(scan, oversampling=oversampling)

    peak_index = num_samples // 2
    assert positions[peak_index] == pytest.approx(0.0, abs=1e-9)
    assert magnitude[peak_index] == pytest.approx(5.0 * num_samples)
    assert magnitude[0] == pytest.approx(0.0, abs=1e-6 * num_samples)
