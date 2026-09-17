"""Read the slice geometry and the ADC data of a Siemens twix raw data file.

Uses `twixtools` (PyPI, MIT) to read the file and to give the ASCCONV protocol
text. `read_protocol_file` reads the same ASCCONV text from a stand-alone
protocol file (`.pro`), for example a POET export, with no raw data. Both go
through `geometry_from_protocol`, so a `.dat` file and a `.pro` file give a
`SliceGeometry` the same way.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
import twixtools

# The line "key = value" or "key  = value" inside an ASCCONV block. The key is
# a run of non-space characters, for example "sSliceArray.asSlice[0].sNormal.dTra".
_ASCCONV_LINE = re.compile(r"^(?P<key>\S+)\s*=\s*(?P<value>.*?)\s*$")
# The ASCCONV block of a Siemens protocol text, from twixtools.twixprot.parse_buffer
# (`### ASCCONV BEGIN ###` to `### ASCCONV END ###`; the text after "BEGIN" on the
# same line is version information and is not part of the block).
_ASCCONV_BLOCK = re.compile(
    r"### ASCCONV BEGIN[^\n]*\n(?P<body>.*?)\n### ASCCONV END ###", re.DOTALL
)


@dataclass(frozen=True)
class SliceGeometry:
    normal: np.ndarray  # (dSag, dCor, dTra), unit vector
    position_mm: np.ndarray  # (dSag, dCor, dTra)
    inplane_rot_rad: float
    thickness_mm: float
    readout_fov_mm: float
    phase_fov_mm: float
    patient_position: str  # for example "HFS"; "" when the file has no value
    table_position_mm: float  # table position along z; 0 when the file has no value


@dataclass(frozen=True)
class Scan:
    path: Path
    geometry: SliceGeometry
    data: np.ndarray  # complex, shape (averages, channels, samples)


def _parse_ascconv(text: str) -> dict[str, float | str]:
    """The flat MrProt values of the ASCCONV block of `text`: numbers to float, strings
    without their quotes, other values as text. Empty when `text` has no ASCCONV
    block. Lines that do not match `key = value` are skipped."""
    match = _ASCCONV_BLOCK.search(text)
    if match is None:
        return {}
    values: dict[str, float | str] = {}
    for line in match.group("body").splitlines():
        line_match = _ASCCONV_LINE.match(line.strip())
        if line_match is None:
            continue
        key = line_match.group("key")
        raw_value = line_match.group("value")
        if raw_value.startswith('"') and raw_value.endswith('"'):
            values[key] = raw_value[1:-1]
        else:
            try:
                values[key] = float(raw_value)
            except ValueError:
                values[key] = raw_value
    return values


def read_protocol_file(path: Path) -> dict[str, float | str]:
    """The flat MrProt values of the ASCCONV block of a protocol text file."""
    return _parse_ascconv(Path(path).read_text(encoding="latin1"))


def geometry_from_protocol(values: Mapping[str, float | str]) -> SliceGeometry:
    """The slice geometry of slice 0, from the flat MrProt `values` of an ASCCONV
    block. A missing numeric key is 0, because MrProt does not write zero values."""

    def number(key: str) -> float:
        value = values.get(key, 0.0)
        return float(value) if isinstance(value, (int, float)) else 0.0

    normal = np.array(
        [
            number("sSliceArray.asSlice[0].sNormal.dSag"),
            number("sSliceArray.asSlice[0].sNormal.dCor"),
            number("sSliceArray.asSlice[0].sNormal.dTra"),
        ]
    )
    norm_length = np.linalg.norm(normal)
    if norm_length > 0:
        normal = normal / norm_length
    position_mm = np.array(
        [
            number("sSliceArray.asSlice[0].sPosition.dSag"),
            number("sSliceArray.asSlice[0].sPosition.dCor"),
            number("sSliceArray.asSlice[0].sPosition.dTra"),
        ]
    )
    # twixtools (geometry.py) reads the patient position from these keys of the "Meas"
    # buffer. `read_scan` looks there when the ASCCONV block has no value.
    patient_position = values.get("tPatientPosition") or values.get("sPatPosition") or ""
    # lPtabAbsStartPosZ is in the ASCCONV block of the IDEA simulator protocols. Its
    # unit is not verified: compare it only between runs.
    table_position_mm = number("lPtabAbsStartPosZ")
    return SliceGeometry(
        normal=normal,
        position_mm=position_mm,
        inplane_rot_rad=number("sSliceArray.asSlice[0].dInPlaneRot"),
        thickness_mm=number("sSliceArray.asSlice[0].dThickness"),
        readout_fov_mm=number("sSliceArray.asSlice[0].dReadoutFOV"),
        phase_fov_mm=number("sSliceArray.asSlice[0].dPhaseFOV"),
        patient_position=str(patient_position),
        table_position_mm=table_position_mm,
    )


def read_scan(path: Path) -> Scan:
    """Read the slice geometry and the image-scan ADCs of a twix file.

    Uses the last measurement of a multi-measurement file (`twixtools.read_twix`
    reads the earlier measurements too, for example calibration scans, but the
    last one is usually the imaging scan). Keeps only the ADCs where
    `Mdb.is_image_scan()` is true, in the order `twixtools` reads them.
    """
    path = Path(path)
    measurements = twixtools.read_twix(
        str(path), parse_geometry=False, parse_pmu=False, verbose=False
    )
    last = measurements[-1]
    ascconv_text = str(last["hdr"].get("MeasYaps_raw", ""))
    geometry = geometry_from_protocol(_parse_ascconv(ascconv_text))
    if not geometry.patient_position:
        for buffer in ("Meas", "Dicom"):
            header = last["hdr"].get(buffer)
            if isinstance(header, Mapping):
                found = header.get("tPatientPosition") or header.get("sPatPosition")
                if found:
                    geometry = replace(geometry, patient_position=str(found).strip('" '))
                    break
    image_mdbs = [mdb for mdb in last["mdb"] if mdb.is_image_scan()]
    if not image_mdbs:
        raise ValueError(f"no image-scan ADCs in {path}")
    sample_counts = {mdb.data.shape[-1] for mdb in image_mdbs}
    channel_counts = {mdb.data.shape[0] for mdb in image_mdbs}
    if len(sample_counts) > 1:
        raise ValueError(f"the image-scan ADCs of {path} do not all have the same samples")
    if len(channel_counts) > 1:
        raise ValueError(f"the image-scan ADCs of {path} do not all have the same channels")
    data = np.stack([mdb.data for mdb in image_mdbs], axis=0)
    return Scan(path=path, geometry=geometry, data=data)


def profile(
    scan: Scan, readout_sign: int = 1, oversampling: int = 2
) -> tuple[np.ndarray, np.ndarray]:
    """Positions along the readout (mm, relative to the UI position) and the magnitude
    profile of all samples: average the ADCs, Fourier transform with sample N/2 as
    k = 0, root-sum-of-squares over the channels."""
    averaged = scan.data.mean(axis=0)  # (channels, samples)
    num_samples = averaged.shape[-1]
    spectrum = np.fft.fftshift(np.fft.fft(np.fft.ifftshift(averaged, axes=-1), axis=-1), axes=-1)
    magnitude = np.sqrt(np.sum(np.abs(spectrum) ** 2, axis=0))
    pixel_size_mm = scan.geometry.readout_fov_mm * oversampling / num_samples
    pixel_index = np.arange(num_samples) - num_samples // 2
    positions_mm = readout_sign * pixel_index * pixel_size_mm
    return positions_mm, magnitude
