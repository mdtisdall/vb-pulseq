from dataclasses import replace

import pytest

from vb_pulseq import bandwidths
from vb_pulseq import spin_echo as se


def test_bandwidth_table_limits():
    rows = {row["requested"]: row for row in bandwidths.bandwidth_table((50, 260, 400, 450))}
    assert "error" in rows[450]  # readout gradient above 20 mT/m
    assert all(te <= 20e-3 for te in rows[400]["shortest_te"].values())
    assert rows[50]["shortest_te"]["5mm"] > 20e-3
    assert rows[260]["shortest_te"]["3mm"] < 20e-3
    assert rows[260]["dwell"] == pytest.approx(7.5e-6)


def test_shortest_te_from_table_builds_and_one_step_shorter_does_not():
    te = bandwidths.bandwidth_table((260,))[0]["shortest_te"]["5mm"]
    params = se.SpinEchoParams(bandwidth_per_pixel_hz=260, te_s=te)
    ok, report = se.build_sequence(params).check_timing()
    assert ok, report
    with pytest.raises(ValueError, match="too short"):
        se.build_sequence(replace(params, te_s=te - 20e-6))


def test_main_prints_table(capsys):
    bandwidths.main(["100", "450"])
    out = capsys.readouterr().out
    assert "exceeds the system limit" in out
    assert "     100 " in out
