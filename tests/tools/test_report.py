import html
import json
import math
import re
from dataclasses import replace
from functools import partial
from types import SimpleNamespace

import numpy as np
import pypulseq as pp
import pytest
from synthetic import (
    CENTER,
    DWELL,
    NUM_SAMPLES,
    SYSTEM,
    WIDTH,
    block_pulse,
    readout,
    spin_echo_sequence,
)

from vb_pulseq import column, pns, report, spin_echo
from vb_pulseq.report import markup, pns_card
from vb_pulseq.report.pathways_card import _pathways_html, pathway_data

ONE_TR = spin_echo.SpinEchoParams(num_averages=1)


@pytest.fixture(scope="module")
def lanes():
    data = report.sequence_data(spin_echo.build_sequence(ONE_TR))
    return data, {lane["id"]: lane for lane in data["lanes"]}


def test_spin_echo_lanes(lanes):
    data, by_id = lanes
    assert data["duration_ms"] == pytest.approx(5000)
    for axis in ("gx", "gy", "gz"):
        assert not by_id[axis]["empty"]
        assert max(abs(v) for _, v in by_id[axis]["segments"][0]) <= 20.001  # mT/m
    (window,) = by_id["adc"]["windows"]
    adc_ms = 1e3 / spin_echo.SpinEchoParams().bandwidth_per_pixel_hz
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


def test_substitute_replaces_every_placeholder():
    page = report._substitute("__A__-__B__", {"__A__": "1", "__B__": "2"})
    assert page == "1-2"


def test_substitute_raises_on_unresolved_placeholder():
    with pytest.raises(ValueError, match="__MISSING__"):
        report._substitute("before __MISSING__ after", {"__A__": "1"})


def test_report_for_valid_sequence(tmp_path):
    out = tmp_path / "se.report.html"
    errors = report.write_report(spin_echo.build_sequence(ONE_TR), out, title="vb-spin-echo")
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


def test_main_exit_code(tmp_path, capsys, monkeypatch):
    assert sorted(report.SEQUENCES) == [
        f"vb-spin-echo-{w}-bw{bw}" for w in ("3mm", "5mm") for bw in (100, 260, 400)
    ]
    # The whole .seq file: 10 averages at TR 5 s.
    full = report.SEQUENCES["vb-spin-echo-5mm-bw260"]()
    assert full.duration()[0] == pytest.approx(50.0)
    assert len([i for i in full.block_events if full.get_block(i).adc is not None]) == 10
    # One TR keeps the PNS prediction fast; the report_at_tr tests cover whole files.
    one_tr = replace(spin_echo.VARIANTS["3mm_bw400"], num_averages=1)
    monkeypatch.setitem(
        report.SEQUENCES, "vb-spin-echo-3mm-bw400", partial(spin_echo.build_sequence, one_tr)
    )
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
    return report.pulse_profile_data(spin_echo.build_sequence(ONE_TR))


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
    report.write_report(spin_echo.build_sequence(ONE_TR), out, title="vb-spin-echo")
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
    return spin_echo.build_sequence(ONE_TR)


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
    card = page[page.index('id="column-cross-section"') : page.index('id="pathways"')]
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
    assert page.index('id="column-cross-section"') < page.index('id="pathways"')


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


@pytest.mark.parametrize("position", ["before", "after"])
def test_pathway_data_follows_the_prephaser_position(position):
    gx, _, balance = readout()
    delta_k = gx.amplitude * DWELL
    seq = spin_echo_sequence(prephaser_position=position)
    seq.set_definition("SliceThickness", WIDTH)

    data = pathway_data(seq)
    assert data["reason"] is None
    assert data["readout_axis"] == "x"
    assert data["echo_zero_found"] is True
    assert data["echo_sample"] == pytest.approx(CENTER, abs=1e-3)
    assert data["delta_k_per_m"] == pytest.approx(delta_k, rel=1e-3)
    assert data["units"] == {"x": "Δk", "y": "cycles/W", "z": "cycles/W"}
    assert [p["name"] for p in data["pathways"]] == [
        "echo",
        "not refocused",
        "refocusing FID 1",
    ]

    by_name = {p["name"]: p for p in data["pathways"]}
    # Rounding noise in the moments is given as exactly 0.
    assert by_name["echo"]["at_echo"] == {"x": 0, "y": 0, "z": 0}
    expected_fid1_x = {"before": balance / delta_k, "after": 0}[position]
    assert by_name["refocusing FID 1"]["at_echo"]["x"] == pytest.approx(expected_fid1_x, abs=1e-2)
    expected_not_refocused_x = {"before": 2 * balance / delta_k, "after": 0}[position]
    assert by_name["not refocused"]["at_echo"]["x"] == pytest.approx(
        expected_not_refocused_x, abs=1e-2
    )
    assert by_name["not refocused"]["at_echo"]["y"] == pytest.approx(6, abs=1e-3)
    assert by_name["echo"]["min_abs"]["x"]["sample"] == CENTER

    assert len(data["lanes"]) == 3
    for lane in data["lanes"]:
        assert 0 in lane["ticks"]
        assert len(lane["segments"][0]) == NUM_SAMPLES


def test_pathway_data_without_refocusing():
    gx, adc, balance = readout()
    seq = pp.Sequence(SYSTEM)
    seq.add_block(block_pulse("excitation", math.pi / 2))
    seq.add_block(pp.make_trapezoid(channel="x", area=-balance, system=SYSTEM))
    seq.add_block(gx, adc)

    data = pathway_data(seq)
    assert [p["name"] for p in data["pathways"]] == ["echo"]
    assert len(data["lanes"]) == 1
    echo = data["pathways"][0]
    assert echo["inversion_blocks"] == []
    assert echo["start_block"] == 1


def test_pathway_data_without_slice_thickness_definition():
    data = pathway_data(spin_echo_sequence())
    assert data["width_mm"] is None
    assert data["units"] == {"x": "Δk", "y": "1/m", "z": "1/m"}
    by_name = {p["name"]: p for p in data["pathways"]}
    assert by_name["not refocused"]["at_echo"]["y"] == pytest.approx(6 / WIDTH, rel=1e-3)
    assert "The other axes are in 1/m" in _pathways_html(data)


def _sequence_with_no_adc():
    return pp.Sequence(SYSTEM)


def _sequence_with_adc_before_excitation():
    _, adc, _ = readout()
    seq = pp.Sequence(SYSTEM)
    seq.add_block(adc)
    seq.add_block(block_pulse("excitation", math.pi / 2))
    return seq


def _sequence_with_no_readout_gradient():
    _, adc, _ = readout()
    seq = pp.Sequence(SYSTEM)
    seq.add_block(block_pulse("excitation", math.pi / 2))
    seq.add_block(adc)
    return seq


@pytest.mark.parametrize(
    ("build", "reason"),
    [
        (_sequence_with_no_adc, "no ADC"),
        (_sequence_with_adc_before_excitation, "no excitation pulse before an ADC"),
        (_sequence_with_no_readout_gradient, "no readout gradient during the ADC"),
    ],
    ids=["no ADC", "no excitation pulse before an ADC", "no readout gradient during the ADC"],
)
def test_pathway_data_reasons(build, reason):
    data = pathway_data(build())
    assert data["reason"] == reason
    assert data["pathways"] == []
    assert data["lanes"] == []
    assert data["num_differ"] == 0


def test_pathway_data_counts_adcs_that_differ():
    def two_spin_echoes(second_fraction):
        seq = spin_echo_sequence()
        other = spin_echo_sequence(prephaser_fraction=second_fraction)
        for block_id in other.block_events:
            seq.add_block(other.get_block(block_id))
        return seq

    differing = pathway_data(two_spin_echoes(0.9))
    assert differing["num_adcs"] == 2
    assert differing["num_differ"] == 1

    same = pathway_data(two_spin_echoes(1.0))
    assert same["num_adcs"] == 2
    assert same["num_differ"] == 0


def test_report_has_pathways_card(default_seq, tmp_path):
    out = tmp_path / "se.report.html"
    report.write_report(default_seq, out, title="vb-spin-echo")
    page = out.read_text()

    assert 'id="pathways"' in page
    card = page[page.index('id="pathways"') : page.index("<h2>Definitions</h2>")]
    assert "<h2>Coherence pathways</h2>" in card
    for header in ("Pathway", "Start block", "Inversion blocks"):
        assert f"<th>{header}</th>" in card
    for name in ("echo", "not refocused", "refocusing FID 1"):
        assert f"<td>{name}</td>" in card
    assert 'id="pathways-chart"' in card
    assert 'id="pathways-diagram"' in card
    assert 'id="pathways-tip"' in card

    payload = re.search(
        r'<script type="application/json" id="seq-data">(.*?)</script>', page, re.DOTALL
    )
    data = json.loads(payload.group(1))
    assert data["pathways"]["reason"] is None
    assert len(data["pathways"]["lanes"]) == 3

    assert page.index('id="column-cross-section"') < page.index('id="pathways"')
    assert page.index('id="pathways"') < page.index("<h2>Definitions</h2>")


def test_report_without_adc_has_no_pathways_chart(tmp_path):
    system = spin_echo.prisma_system()
    seq = pp.Sequence(system)
    rf = pp.make_block_pulse(
        flip_angle=math.pi / 2, duration=1e-3, delay=system.rf_dead_time, system=system
    )
    seq.add_block(rf)

    out = tmp_path / "no_adc_pathways.report.html"
    report.write_report(seq, out, title="no adc")
    page = out.read_text()
    assert '<p class="muted">No coherence pathways: no ADC.</p>' in page
    assert 'id="pathways-diagram"' not in page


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
    assert data["duration_ms"] == pytest.approx(5000)
    ex, ref = pulse_data
    assert data["peak_b1_ut"] == pytest.approx(ref["peak_b1_ut"], abs=1e-3)
    assert data["peak_block"] == ref["blocks"][0]
    assert data["energy_ut2_ms"] == pytest.approx(
        ex["energy_ut2_ms"] + ref["energy_ut2_ms"], rel=1e-3
    )
    assert data["b1rms_ut"] == pytest.approx(math.sqrt(data["energy_ut2_ms"] / 5000), rel=1e-3)
    # 5 s divides 10 s, so the highest 10 s window has the same B1+rms.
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
        assert 0 < len(lane["segments"][0]) <= pns_card._PNS_MAX_POINTS
    all_axes = data["lanes"][0]["segments"][0]
    assert max(v for _, v in all_axes) == pytest.approx(data["peak_percent"], abs=0.01)
    assert all_axes[-1][0] == data["end_ms"]
    # One TR: nothing to zoom to.
    assert data["peak_tr_ms"] is None
    assert "peak_tr_lanes" not in data


def test_max_envelope_keeps_the_maximum_of_each_run():
    t = np.arange(10_001) * 1e-5
    values = np.zeros(10_001)
    values[7_777] = 3.0
    et, ev = pns_card._max_envelope(t, values, 4000)
    assert len(ev) == len(et) <= 4000
    assert ev.max() == 3.0
    assert et[0] == 0


def _three_trs(peak_tr: int) -> pp.Sequence:
    """Three 50 ms TRs, each a Gy trapezoid and a delay. TR `peak_tr` has the fastest slew."""
    system = spin_echo.prisma_system()
    seq = pp.Sequence(system)
    for i in range(3):
        g = pp.make_trapezoid(
            channel="y",
            amplitude=0.3 * system.max_grad,
            rise_time=0.1e-3 if i == peak_tr else 0.4e-3,
            flat_time=2e-3,
            system=system,
        )
        seq.add_block(g)
        seq.add_block(pp.make_delay(50e-3 - pp.calc_duration(g)))
    seq.set_definition("TR", 50e-3)
    return seq


@pytest.mark.parametrize("peak_tr", [0, 1, 2])
def test_pns_data_zooms_to_the_tr_with_the_highest_pns(peak_tr):
    data = report.pns_data(_three_trs(peak_tr))
    lo, hi = 50 * peak_tr, 50 * (peak_tr + 1)
    assert data["peak_tr_ms"] == pytest.approx([lo, hi])
    assert lo <= data["peak_time_ms"] <= hi


def test_pns_data_without_a_tr_definition_has_no_zoom():
    seq = _three_trs(1)
    del seq.definitions["TR"]
    data = report.pns_data(seq)
    assert data["peak_tr_ms"] is None
    assert "peak_tr_lanes" not in data


def test_pns_lanes_keep_every_sample_above_the_floor():
    seq = _three_trs(1)
    p = pns.pns_prediction(seq)
    data = report.pns_data(seq)
    by_id = {lane["id"]: lane for lane in data["lanes"]}
    lane_values = {"pns": p.norm, "gx": p.axes["x"], "gy": p.axes["y"], "gz": p.axes["z"]}
    for lane_id, values in lane_values.items():
        lane_points = set(map(tuple, by_id[lane_id]["segments"][0]))
        expected = {
            (round(float(t) * 1e3, 4), round(float(100 * v), 2))
            for t, v in zip(p.t_s, values)
            if 100 * v > pns_card._PNS_ZERO_PERCENT
        }
        assert expected <= lane_points
        assert len(lane_points) < p.t_s.size


def test_active_samples_keep_the_ends_of_zero_runs():
    t = np.arange(10.0)
    values = np.array([0, 0, 0, 1, 2, 0, 0, 0, 0, 0.0])
    kept_t, kept_v = pns_card._active_samples(t, values, 0.01)
    assert list(kept_t) == [0, 2, 3, 4, 5, 9]
    assert list(kept_v) == [0, 0, 1, 2, 0, 0]


def test_report_has_peak_tr_buttons(tmp_path):
    out = tmp_path / "trs.report.html"
    report.write_report(_three_trs(1), out, title="three TRs")
    page = out.read_text()
    label = "TR with the highest PNS (50–100 ms)</button>"
    diagram = page[page.index("<h2>Sequence diagram</h2>") : page.index('id="gradient-spectrum"')]
    assert f'<button type="button" data-view="peak-tr" aria-pressed="false">{label}' in diagram
    card = page[page.index('id="pns"') : page.index('id="pulse-profiles"')]
    assert '<button type="button" data-pns-view="full" aria-pressed="true">' in card
    assert f'<button type="button" data-pns-view="peak-tr" aria-pressed="false">{label}' in card
    assert "counted from the sequence start in steps of the TR definition" in card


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
    assert "data-pns-view" not in card  # one TR
    assert 'data-view="peak-tr"' not in page
    assert (
        page.index('id="gradient-spectrum"')
        < page.index('id="pns"')
        < page.index('id="pulse-profiles"')
    )


def test_main_with_gradient_asc_over_the_limit(tmp_path, write_gradient_asc, monkeypatch):
    # One TR keeps the PNS prediction fast; the report_at_tr tests cover whole files.
    one_tr = replace(spin_echo.VARIANTS["5mm_bw260"], num_averages=1)
    monkeypatch.setitem(
        report.SEQUENCES, "vb-spin-echo-5mm-bw260", partial(spin_echo.build_sequence, one_tr)
    )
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


def test_zoom_controls_markup():
    expected = (
        '<div class="controls" role="group" aria-label="Zoom" data-zoom-for="diagram">'
        '<button type="button" data-zoom="10" aria-label="Zoom in 10 times">×10</button>'
        '<button type="button" data-zoom="2" aria-label="Zoom in 2 times">×2</button>'
        '<button type="button" data-zoom="0.5" aria-label="Zoom out 2 times">×0.5</button>'
        '<button type="button" data-zoom="0.1" aria-label="Zoom out 10 times">×0.1</button>'
        '<button type="button" data-zoom="reset">Reset</button></div>'
    )
    assert markup._zoom_controls("diagram") == expected

    escaped_id = html.escape('a"b')
    assert markup._zoom_controls('a"b') == expected.replace(
        'data-zoom-for="diagram"', f'data-zoom-for="{escaped_id}"'
    )


_ZOOM_HELP_SENTENCE = (
    "Click the chart to mark the centre for the zoom buttons. Drag across the chart to zoom to "
    "that range. Hold Shift and drag, or scroll sideways, to pan."
)


def test_report_has_zoom_controls_on_each_line_chart(default_seq, tmp_path):
    out = tmp_path / "se.report.html"
    report.write_report(default_seq, out, title="vb-spin-echo")
    page = out.read_text()

    pulse_svg_ids = re.findall(r'id="(pulse-diagram-\d+)"', page)
    assert pulse_svg_ids  # the fixture has RF pulses with lanes
    svg_ids = ["diagram", "spectrum-diagram", "pns-diagram", *pulse_svg_ids, "pathways-diagram"]

    for svg_id in svg_ids:
        controls = markup._zoom_controls(svg_id)
        assert page.count(controls) == 1
        after = page[page.index(controls) + len(controls) :].removeprefix("\n")
        assert after.startswith('<div class="chart"')
        assert f'<svg id="{svg_id}"' in after[:400]

    column_card = page[
        page.index('id="column-cross-section"') : page.index(
            "<section", page.index('id="column-cross-section"')
        )
    ]
    assert "data-zoom-for" not in column_card

    diagram_card = page[: page.index('id="gradient-spectrum"')]
    spectrum_card = page[page.index('id="gradient-spectrum"') : page.index('id="pns"')]
    pns_card_html = page[page.index('id="pns"') : page.index('id="pulse-profiles"')]
    pulses_card = page[page.index('id="pulse-profiles"') : page.index('id="column-cross-section"')]
    pathways_card = page[page.index('id="pathways"') : page.index("<h2>Definitions</h2>")]
    for card in (diagram_card, spectrum_card, pns_card_html, pulses_card, pathways_card):
        assert card.count(_ZOOM_HELP_SENTENCE) == 1


@pytest.fixture(scope="module", params=["shortest TR", "TR 150 ms"])
def report_at_tr(request):
    """The report of a whole vb-spin-echo file (10 averages) at the shortest TR and at
    TR 150 ms, with the JSON data that the page's script reads. At 150 ms each TR ends
    with a delay block, as at the 5 s TR of the written files, but the PNS prediction
    over the whole file is much faster."""
    params = spin_echo.VARIANTS["5mm_bw260"]
    if request.param == "shortest TR":
        params = replace(params, tr_s=spin_echo.shortest_tr(params))
    else:
        params = replace(params, tr_s=150e-3)
    page, errors = report.render_report(spin_echo.build_sequence(params), title=request.param)
    payload = re.search(
        r'<script type="application/json" id="seq-data">(.*?)</script>', page, re.DOTALL
    )
    return SimpleNamespace(
        params=params, page=page, errors=errors, data=json.loads(payload.group(1))
    )


def test_report_at_tr_passes_the_timing_check(report_at_tr):
    assert report_at_tr.params.num_averages == 10
    assert report_at_tr.errors == []
    assert "Timing check passed" in report_at_tr.page


def test_report_at_tr_plots_the_whole_sequence(report_at_tr):
    p, data = report_at_tr.params, report_at_tr.data
    tr_ms = 1e3 * p.tr_s
    duration_ms = p.num_averages * tr_ms
    assert data["duration_ms"] == pytest.approx(duration_ms, abs=1e-3)
    by_id = {lane["id"]: lane for lane in data["lanes"]}
    for lane_id in ("rf_mag", "gx", "gy", "gz"):
        (segment,) = by_id[lane_id]["segments"]
        assert segment[0][0] == 0
        assert segment[-1][0] == pytest.approx(duration_ms, abs=1e-3)
    windows = by_id["adc"]["windows"]
    assert len(windows) == p.num_averages
    for k, (start, end) in enumerate(windows):
        assert k * tr_ms < start < end < (k + 1) * tr_ms
    full = f"Full sequence (0–{data['duration_ms']:g} ms)</button>"
    assert f'data-view="full" aria-pressed="false">{full}' in report_at_tr.page


def test_report_at_tr_excitations_start_every_tr(report_at_tr):
    # The TR zoom counts TRs from the TR definition, so it must be the real period.
    p = report_at_tr.params
    starts = [
        b["start_ms"]
        for b in report_at_tr.data["blocks"]
        if b["events"].startswith("RF (excitation)")
    ]
    expected = [1e3 * k * p.tr_s for k in range(p.num_averages)]
    assert starts == pytest.approx(expected, rel=0, abs=1e-3)


def test_report_at_tr_zooms_to_the_whole_tr_with_the_pns_peak(report_at_tr):
    p, data = report_at_tr.params, report_at_tr.data["pns"]
    tr_ms = 1e3 * p.tr_s
    lo, hi = data["peak_tr_ms"]
    k = round(lo / tr_ms)
    assert 0 <= k < p.num_averages
    assert (lo, hi) == pytest.approx((k * tr_ms, (k + 1) * tr_ms), abs=1e-3)
    assert lo <= data["peak_time_ms"] <= hi
    if p.tr_s == pytest.approx(150e-3):
        assert k == 0  # identical TRs: the first of them
    all_axes = data["lanes"][0]["segments"][0]
    in_window = [v for t, v in all_axes if lo <= t <= hi]
    assert max(in_window) == pytest.approx(data["peak_percent"], abs=0.01)

    page = report_at_tr.page
    label = f"TR with the highest PNS ({lo:g}–{hi:g} ms)</button>"
    assert f'data-view="peak-tr" aria-pressed="false">{label}' in page
    assert f'data-pns-view="peak-tr" aria-pressed="false">{label}' in page
    assert f"<td>{data['peak_percent']:.1f} at {data['peak_time_ms']:.3f} ms</td>" in page
