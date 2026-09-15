import json
import math
import re

import pypulseq as pp
import pytest

from vb_pulseq import report, spin_echo


@pytest.fixture(scope="module")
def lanes():
    data = report.sequence_data(spin_echo.build_sequence())
    return data, {lane["id"]: lane for lane in data["lanes"]}


def test_spin_echo_lanes(lanes):
    data, by_id = lanes
    assert data["duration_ms"] == pytest.approx(500)
    for axis in ("gx", "gy", "gz"):
        assert not by_id[axis]["empty"]
        assert max(abs(v) for _, v in by_id[axis]["segments"][0]) <= 20.001  # mT/m
    (window,) = by_id["adc"]["windows"]
    adc_ms = 1e3 / spin_echo.SpinEchoParams().bandwidth_per_pixel
    assert window[1] - window[0] == pytest.approx(adc_ms, abs=0.01)
    assert len(by_id["rf_phase"]["segments"]) == 2  # excitation and refocusing
    assert data["first_adc_window_ms"] > window[1]


def test_block_table(lanes):
    data, _ = lanes
    events = [b["events"] for b in data["blocks"]]
    assert events[0].startswith("RF") and "Gz trap" in events[0]
    assert any(e.startswith("RF (refocusing)") and "Gy trap" in e for e in events)
    assert any("Gx trap" in e and "ADC 512" in e for e in events)
    assert events[-1] == "delay"


def test_report_for_valid_sequence(tmp_path):
    out = tmp_path / "se.report.html"
    errors = report.write_report(spin_echo.build_sequence(), out, title="vb-spin-echo")
    page = out.read_text()
    assert errors == []
    assert "Timing check passed" in page
    payload = re.search(
        r'<script type="application/json" id="seq-data">(.*?)</script>', page, re.DOTALL
    )
    assert json.loads(payload.group(1))["lanes"]
    assert "__" not in re.sub(r"<script.*?</script>", "", page, flags=re.DOTALL)  # no placeholders


def test_report_lists_timing_errors(tmp_path):
    system = spin_echo.prisma_system()
    seq = pp.Sequence(system)
    rf = pp.make_block_pulse(flip_angle=math.pi / 2, duration=1e-3, system=system)
    rf.delay = 0  # below the RF dead time
    seq.add_block(rf)

    out = tmp_path / "bad.report.html"
    errors = report.write_report(seq, out, title="bad")
    page = out.read_text()
    assert any(e.get("error_type") == "RF_DEAD_TIME" for e in errors)
    assert "Timing check failed" in page
    assert "RF_DEAD_TIME" in page


def test_main_exit_code(tmp_path, capsys):
    assert sorted(report.SEQUENCES) == [
        f"vb-spin-echo-{w}-bw{bw}" for w in ("3mm", "5mm") for bw in (100, 260, 400)
    ]
    out = tmp_path / "se.report.html"
    assert report.main(["vb-spin-echo-3mm-bw400", str(out)]) == 0
    assert out.exists()
    assert "timing check passed" in capsys.readouterr().out


def test_zero_phase_rf_and_zero_gradient_are_events():
    system = spin_echo.prisma_system()
    seq = pp.Sequence(system)
    rf = pp.make_block_pulse(flip_angle=math.pi / 2, duration=1e-3, system=system)
    seq.add_block(rf, pp.make_trapezoid("x", amplitude=0, duration=1e-3, system=system))
    by_id = {lane["id"]: lane for lane in report.sequence_data(seq)["lanes"]}
    assert not by_id["rf_phase"]["empty"]
    assert not by_id["gx"]["empty"]
    assert by_id["gy"]["empty"]
