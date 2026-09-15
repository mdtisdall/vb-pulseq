import json
import math
import re

import numpy as np
import pypulseq as pp
import pytest

from vb_pulseq import column, pns, report, spin_echo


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
    assert ex["metrics"]["residual_phase_rad"] < 0.2  # 0.140 rad with cancel_alpha_phs
    assert ex["metrics"]["center_phase_rad"] == pytest.approx(-math.pi / 2, abs=1e-3)
    assert "center_phase_rad" not in ref["metrics"]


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
        "Center phase (rad)",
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


@pytest.fixture(scope="module")
def default_seq():
    return spin_echo.build_sequence()


@pytest.fixture(scope="module")
def column_payload(default_seq):
    return report.column_data(default_seq)


def test_column_data_for_spin_echo(column_payload, default_seq):
    data = column_payload
    assert data["reason"] is None
    assert data["nominal_mm"] == pytest.approx(5)
    assert data["excitation"]["axis"] == "z"
    assert data["refocusing"]["axis"] == "y"
    for axis in (data["excitation"], data["refocusing"]):
        assert len(axis["x_mm"]) == 401
        assert len(axis["profile"]) == 401
        assert axis["x_mm"][0] == pytest.approx(-10, abs=0.5)
        assert axis["x_mm"][-1] == pytest.approx(10, abs=0.5)
        assert axis["fwhm_mm"] == pytest.approx(5, rel=0.1)
    assert data["half_width_mm"] == pytest.approx(10)
    assert data["signal_fraction"] == round(
        column.column_cross_section(default_seq).signal_fraction, 4
    )
    assert 0 < data["signal_fraction"] < 1
    assert 0 < data["center_signal"] <= 1  # about 1.0 after rounding to 4 decimals


def test_report_has_column_cross_section_card(default_seq, tmp_path):
    out = tmp_path / "se.report.html"
    report.write_report(default_seq, out, title="vb-spin-echo")
    page = out.read_text()

    assert 'id="column-cross-section"' in page
    # The pulse profiles table has some of the same headers, so check inside this card only.
    card = page[page.index('id="column-cross-section"') : page.index("<h2>Definitions</h2>")]
    assert "<h2>Column cross-section</h2>" in card
    for header in ("Axis", "Pulse", "Blocks", "W (mm)", "FWHM (mm)", "Edge 10–90% (mm)"):
        assert f"<th>{header}</th>" in card
    for header in ("Quantity", "Value"):
        assert f"<th>{header}</th>" in card
    assert "<td>Signal fraction inside W × W</td>" in card
    assert "<td>Signal at the center</td>" in card
    assert "<td>Simulated area (mm)</td>" in card
    assert 'id="column-canvas"' in card
    assert 'id="column-axes"' in card
    assert 'id="column-tip"' in card

    payload = re.search(
        r'<script type="application/json" id="seq-data">(.*?)</script>', page, re.DOTALL
    )
    data = json.loads(payload.group(1))
    assert data["column"]["reason"] is None

    assert page.index('id="pulse-profiles"') < page.index('id="column-cross-section"')
    assert page.index('id="column-cross-section"') < page.index("<h2>Definitions</h2>")


def test_column_data_no_slice_thickness_definition(tmp_path):
    system = spin_echo.prisma_system()
    seq = pp.Sequence(system)
    rf = pp.make_block_pulse(
        flip_angle=math.pi / 2, duration=1e-3, delay=system.rf_dead_time, system=system
    )
    seq.add_block(rf)

    data = report.column_data(seq)
    assert data["reason"] == "no SliceThickness definition"
    assert data["nominal_mm"] is None
    for key in ("excitation", "refocusing", "half_width_mm", "signal_fraction", "center_signal"):
        assert data[key] is None

    out = tmp_path / "no_slice_thickness_column.report.html"
    report.write_report(seq, out, title="no slice thickness column")
    page = out.read_text()
    assert '<p class="muted">No column cross-section: no SliceThickness definition.</p>' in page
    assert 'id="column-canvas"' not in page


def test_column_data_no_refocusing_reason(tmp_path):
    system = spin_echo.prisma_system()
    rf, gz, gzr = pp.make_sinc_pulse(
        flip_angle=math.pi / 2,
        duration=3e-3,
        slice_thickness=4e-3,
        system=system,
        return_gz=True,
        delay=system.rf_dead_time,
        use="excitation",
    )
    seq = pp.Sequence(system)
    seq.add_block(rf, gz)
    seq.add_block(gzr)
    seq.set_definition("SliceThickness", 4e-3)

    data = report.column_data(seq)
    assert data["reason"] == "no refocusing pulse with a profile on a different axis"

    out = tmp_path / "no_refocusing_column.report.html"
    report.write_report(seq, out, title="no refocusing column")
    page = out.read_text()
    assert (
        '<p class="muted">No column cross-section: '
        "no refocusing pulse with a profile on a different axis.</p>" in page
    )


def test_spectrum_data_for_spin_echo(default_seq):
    data = report.spectrum_data(default_seq)
    assert data["reason"] is None
    assert data["resonances"] == [
        {"frequency_hz": 590.0, "bandwidth_hz": 100.0},
        {"frequency_hz": 1140.0, "bandwidth_hz": 220.0},
    ]
    assert [lane["id"] for lane in data["lanes"]] == ["gx", "gy", "gz", "rss"]
    for lane in data["lanes"]:
        assert lane["unit"] == "mT/m/√Hz"
        assert lane["domain"] == data["lanes"][-1]["domain"]  # one shared value range
        (points,) = lane["segments"]
        assert points[0][0] == 0
        assert points[-1][0] == pytest.approx(data["max_frequency_hz"])
    assert [(b["low_hz"], b["high_hz"]) for b in data["bands"]] == [(540, 640), (1030, 1250)]


def test_report_has_gradient_spectrum_card(default_seq, tmp_path):
    out = tmp_path / "se.report.html"
    report.write_report(default_seq, out, title="vb-spin-echo")
    page = out.read_text()

    card = page[page.index('id="gradient-spectrum"') : page.index('id="pulse-profiles"')]
    assert "<h2>Gradient spectrum</h2>" in card
    assert "<td>540–640</td>" in card
    assert "<td>1030–1250</td>" in card
    assert 'id="spectrum-diagram"' in card
    assert '<button type="button" data-scale="linear" aria-pressed="true">Linear</button>' in card
    assert '<button type="button" data-scale="db" aria-pressed="false">dB</button>' in card
    assert "drawn at −80 dB" in card
    assert page.index("Sequence diagram") < page.index('id="gradient-spectrum"')


def test_report_without_gradients_has_no_spectrum_chart(tmp_path):
    system = spin_echo.prisma_system()
    seq = pp.Sequence(system)
    rf = pp.make_block_pulse(
        flip_angle=math.pi / 2, duration=1e-3, delay=system.rf_dead_time, system=system
    )
    seq.add_block(rf)

    out = tmp_path / "no_gradients.report.html"
    report.write_report(seq, out, title="no gradients")
    page = out.read_text()
    assert '<p class="muted">No gradient spectrum: no gradients.</p>' in page
    assert 'id="spectrum-diagram"' not in page


def test_rf_exposure_data_for_spin_echo(default_seq, pulse_data):
    data = report.rf_exposure_data(default_seq)
    assert data["num_pulses"] == 2
    assert data["duration_ms"] == pytest.approx(500)
    ex, ref = pulse_data
    assert data["peak_b1_ut"] == pytest.approx(ref["peak_b1_ut"], abs=1e-3)
    assert data["peak_block"] == ref["blocks"][0]
    assert data["energy_ut2_ms"] == pytest.approx(
        ex["energy_ut2_ms"] + ref["energy_ut2_ms"], rel=1e-3
    )
    assert data["b1rms_ut"] == pytest.approx(math.sqrt(data["energy_ut2_ms"] / 500), rel=1e-3)
    # 500 ms divides 10 s, so the highest 10 s window has the same B1+rms.
    assert data["b1rms_window_ut"] == pytest.approx(data["b1rms_ut"], rel=1e-3)


def test_report_has_rf_exposure_card(default_seq, tmp_path):
    out = tmp_path / "se.report.html"
    report.write_report(default_seq, out, title="vb-spin-echo")
    page = out.read_text()

    card = page[page.index('id="rf-exposure"') : page.index("<h2>Sequence diagram</h2>")]
    assert "<h2>RF exposure</h2>" in card
    for label in (
        "RF pulses",
        "Peak B1 (µT)",
        "∫B1² dt over the sequence (µT²·ms)",
        "Sequence duration (ms)",
        "B1+rms, sequence repeated (µT)",
        "B1+rms, highest 10 s window (µT)",
    ):
        assert f"<td>{label}</td>" in card
    assert page.index("<h2>Timing check</h2>") < page.index('id="rf-exposure"')


def test_rf_exposure_card_without_rf(tmp_path):
    seq = pp.Sequence(spin_echo.prisma_system())
    seq.add_block(pp.make_delay(0.1))

    out = tmp_path / "no_rf.report.html"
    report.write_report(seq, out, title="no rf")
    assert '<p class="muted">No RF pulses.</p>' in out.read_text()


def test_pns_data_for_spin_echo(default_seq):
    data = report.pns_data(default_seq)
    assert data["reason"] is None
    assert data["example"] is True
    assert data["asc_file"] is None
    assert data["hardware"] == pns.EXAMPLE_HARDWARE
    assert 0 < data["peak_percent"] < 100
    assert data["peak_percent"] >= max(data["axis_peaks_percent"].values())
    assert [lane["id"] for lane in data["lanes"]] == ["pns", "gx", "gy", "gz"]
    for lane in data["lanes"]:
        assert lane["unit"] == "%"
        assert lane["domain"] == [0.0, pytest.approx(110)]
        assert 0 < len(lane["segments"][0]) <= report._PNS_MAX_POINTS
    all_axes = data["lanes"][0]["segments"][0]
    assert max(v for _, v in all_axes) == pytest.approx(data["peak_percent"], abs=0.01)
    assert all_axes[-1][0] == data["end_ms"]


def test_max_envelope_keeps_the_maximum_of_each_run():
    t = np.arange(10_001) * 1e-5
    values = np.zeros(10_001)
    values[7_777] = 3.0
    et, ev = report._max_envelope(t, values, 4000)
    assert len(ev) == len(et) <= 4000
    assert ev.max() == 3.0
    assert et[0] == 0


def test_report_has_pns_card(default_seq, tmp_path):
    out = tmp_path / "se.report.html"
    report.write_report(default_seq, out, title="vb-spin-echo")
    page = out.read_text()

    card = page[page.index('id="pns"') : page.index('id="pulse-profiles"')]
    assert "<h2>PNS prediction</h2>" in card
    assert "is below the 100 % limit" in card
    assert "Example hardware, not a real scanner." in card
    assert f"<td>{pns.EXAMPLE_HARDWARE}</td>" in card
    for label in ("Peak, all axes (%)", "Peak, Gx (%)", "Peak, Gy (%)", "Peak, Gz (%)"):
        assert f"<td>{label}</td>" in card
    assert 'id="pns-diagram"' in card
    assert (
        page.index('id="gradient-spectrum"')
        < page.index('id="pns"')
        < page.index('id="pulse-profiles"')
    )


def test_main_with_gradient_asc_over_the_limit(tmp_path, write_gradient_asc):
    asc = write_gradient_asc(limit_scale=0.1)
    out = tmp_path / "se.report.html"
    # PNS over the limit is reported in the card; it does not change the exit code.
    assert report.main(["vb-spin-echo-5mm-bw260", str(out), "--gradient-asc", str(asc)]) == 0
    page = out.read_text()
    card = page[page.index('id="pns"') : page.index('id="pulse-profiles"')]
    assert "is at or above the 100 % limit" in card
    assert f"<td>MP_GPA_TEST ({asc.name})</td>" in card
    assert "Example hardware" not in card


def test_report_without_gradients_has_no_pns_chart(tmp_path):
    seq = pp.Sequence(spin_echo.prisma_system())
    seq.add_block(pp.make_delay(0.1))
    out = tmp_path / "no_gradients_pns.report.html"
    report.write_report(seq, out, title="no gradients")
    page = out.read_text()
    assert '<p class="muted">No PNS prediction: no gradients.</p>' in page
    assert 'id="pns-diagram"' not in page
