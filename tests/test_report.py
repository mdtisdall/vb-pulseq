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


@pytest.fixture(scope="module")
def pulse_data():
    return report.pulse_profile_data(spin_echo.build_sequence())


def test_pulse_profile_data_for_spin_echo(pulse_data):
    assert len(pulse_data) == 2
    ex, ref = pulse_data
    assert [p["use"] for p in pulse_data] == ["excitation", "refocusing"]
    assert [p["axis"] for p in pulse_data] == ["z", "y"]
    assert ex["reason"] is None
    assert ref["reason"] is None
    assert len(ex["blocks"]) == 1
    assert len(ref["blocks"]) == 1
    assert ex["nominal_mm"] == pytest.approx(5)
    assert ref["nominal_mm"] == pytest.approx(5)
    assert ex["flip_deg"] == pytest.approx(90, abs=0.5)
    assert ref["flip_deg"] == pytest.approx(180, abs=0.5)
    assert ex["metrics"]["fwhm_mm"] == pytest.approx(5, rel=0.1)
    assert ref["metrics"]["fwhm_mm"] == pytest.approx(5, rel=0.1)

    ex_by_id = {lane["id"]: lane for lane in ex["lanes"]}
    ref_by_id = {lane["id"]: lane for lane in ref["lanes"]}
    assert list(ex_by_id) == ["mxy_abs", "mz", "phase"]
    assert list(ref_by_id) == ["beta_sq"]
    for lane in ex["lanes"]:
        assert lane["kind"] == "line"
        assert lane["color"] == "gz"
    for lane in (ex_by_id["mxy_abs"], ex_by_id["mz"]):
        assert len(lane["segments"]) == 1
        assert len(lane["segments"][0]) == 401
        xs = [pt[0] for pt in lane["segments"][0]]
        assert xs[0] == pytest.approx(-10, abs=0.5)
        assert xs[-1] == pytest.approx(10, abs=0.5)
    # The phase is drawn only where |Mxy| is at least 10% of its maximum.
    mxy = dict(map(tuple, ex_by_id["mxy_abs"]["segments"][0]))
    peak = max(mxy.values())
    phase_points = [pt for seg in ex_by_id["phase"]["segments"] for pt in seg]
    assert 0 < len(phase_points) < 401
    assert all(mxy[x] >= 0.1 * peak - 1e-4 for x, _ in phase_points)  # values have 4 decimals
    for lane in ref["lanes"]:
        assert lane["kind"] == "line"
        assert lane["color"] == "gy"
        assert len(lane["segments"]) == 1
        assert len(lane["segments"][0]) == 401

    assert "residual_phase_rad" in ex["metrics"]
    assert ex["metrics"]["residual_phase_rad"] < 1


def test_report_has_pulse_profiles_card(tmp_path):
    out = tmp_path / "se.report.html"
    report.write_report(spin_echo.build_sequence(), out, title="vb-spin-echo")
    page = out.read_text()

    assert 'id="pulse-profiles"' in page
    assert "<h2>RF pulse profiles</h2>" in page
    for header in (
        "Blocks",
        "Use",
        "Axis",
        "Flip (°)",
        "Peak B1 (µT)",
        "RF energy (µT²·ms)",
        "W (mm)",
        "FWHM (mm)",
        "Edge 10–90% (mm)",
        "Passband ripple",
        "Stopband level",
        "Residual phase (rad)",
        "Notes",
    ):
        assert f"<th>{header}</th>" in page
    assert 'id="pulse-chart-0"' in page
    assert 'id="pulse-chart-1"' in page

    payload = re.search(
        r'<script type="application/json" id="seq-data">(.*?)</script>', page, re.DOTALL
    )
    data = json.loads(payload.group(1))
    assert len(data["pulses"]) == 2

    assert page.index('id="pulse-profiles"') > page.index("Sequence diagram")


def test_pulse_with_no_select_gradient(tmp_path):
    system = spin_echo.prisma_system()
    seq = pp.Sequence(system)
    rf = pp.make_block_pulse(
        flip_angle=math.pi / 2, duration=1e-3, delay=system.rf_dead_time, system=system
    )
    seq.add_block(rf)

    data = report.pulse_profile_data(seq)
    assert len(data) == 1
    assert data[0]["reason"] == "no select gradient"
    assert data[0]["lanes"] == []
    assert data[0]["metrics"] == {}

    out = tmp_path / "no_gradient.report.html"
    report.write_report(seq, out, title="no gradient")
    page = out.read_text()
    assert "<td>no select gradient</td>" in page
    assert 'id="pulse-chart-0"' not in page


def test_pulse_without_slice_thickness_definition(tmp_path):
    system = spin_echo.prisma_system()
    seq = pp.Sequence(system)
    rf, gz, gz_reph = pp.make_sinc_pulse(
        flip_angle=math.pi / 2,
        duration=2e-3,
        slice_thickness=4e-3,
        time_bw_product=4,
        delay=system.rf_dead_time,
        system=system,
        return_gz=True,
        use="excitation",
    )
    seq.add_block(rf, gz)
    seq.add_block(gz_reph)

    data = report.pulse_profile_data(seq)
    assert len(data) == 1
    pulse = data[0]
    assert pulse["nominal_mm"] is None
    assert "no SliceThickness definition" in pulse["notes"]
    assert "fwhm_mm" in pulse["metrics"]
    assert "edge_width_mm" in pulse["metrics"]
    assert "passband_ripple" not in pulse["metrics"]
    assert "stopband_level" not in pulse["metrics"]
    assert "residual_phase_rad" not in pulse["metrics"]

    out = tmp_path / "no_slice_thickness.report.html"
    report.write_report(seq, out, title="no slice thickness")
    page = out.read_text()
    assert "<td>no SliceThickness definition</td>" in page
    assert 'id="pulse-chart-0"' in page
