"""Build a fake Siemens twix (VE-format `.dat`) file for tests of `vb_pulseq.twix`.

Writes a real twix file with `twixtools.write_twix`: one measurement, with one
protocol buffer ("MeasYaps") of ASCCONV text, and one image-scan ADC for each
row of the given data. `vb_pulseq.twix.read_scan` reads the file back with
`twixtools.read_twix`.

`twixtools.twixtools.parse_twix_hdr` needs a specific binary layout for the
protocol buffers of a measurement's header (`hdr_str`): two little-endian
uint32 (the total header length, then the number of buffers), then for each
buffer its name, a null byte, a little-endian uint32 giving the length of the
buffer text, and the text itself. This module builds that layout by hand,
because `twixtools` has no function that does it.
"""

import struct
from collections.abc import Mapping
from pathlib import Path

import numpy as np
import twixtools
from twixtools.mdb import Mdb_local


def write_fake_twix(path: Path, protocol: Mapping[str, float | str], adc_data: np.ndarray) -> None:
    """Write a fake twix file at `path`.

    `protocol` is a flat MrProt values mapping, in the format that
    `vb_pulseq.twix.geometry_from_protocol` expects, for example
    `{"sSliceArray.asSlice[0].sNormal.dTra": 1.0, "tPatientPosition": "HFS"}`
    (a plain string, not one already quoted for ASCCONV text).

    `adc_data` is complex, shape (num_adcs, num_channels, num_samples). Each row
    becomes one image-scan ADC of the file, in order.
    """
    hdr_str = _header_bytes(_ascconv_text(protocol))
    mdbs = [Mdb_local(data=np.asarray(adc), version_is_ve=True) for adc in adc_data]
    scan = {"hdr_str": hdr_str, "mdb": mdbs}
    twixtools.write_twix([scan], str(path), version_is_ve=True)


def _ascconv_text(protocol: Mapping[str, float | str]) -> str:
    """ASCCONV text with one line for each item of `protocol`, between the
    `### ASCCONV BEGIN ###` and `### ASCCONV END ###` markers."""
    lines = ["### ASCCONV BEGIN object=MrProtDataImpl@MrProtocolData ###"]
    for key, value in protocol.items():
        if isinstance(value, str):
            lines.append(f'{key}\t = "{value}"')
        else:
            lines.append(f"{key}\t = {float(value)}")
    lines.append("### ASCCONV END ###")
    return "\n".join(lines) + "\n"


def _header_bytes(ascconv_text: str) -> np.ndarray:
    """The `hdr_str` bytes of a measurement with one protocol buffer, "MeasYaps",
    holding `ascconv_text`. See the module docstring for the layout."""
    text_bytes = ascconv_text.encode("latin1")
    entry = b"MeasYaps" + b"\x00" + struct.pack("<I", len(text_bytes)) + text_bytes
    header = struct.pack("<II", 8 + len(entry), 1) + entry
    return np.frombuffer(header, dtype="<S1")
