from dataclasses import replace

import numpy as np
import pypulseq as pp
import pytest

from vb_pulseq import moments, seq_utils
from vb_pulseq import spin_echo as se
from vb_pulseq.column import column_cross_section
from vb_pulseq.profile_metrics import phase_peak_to_peak
from vb_pulseq.rf_profiles import rephaser_area
from vb_pulseq.rf_sim import cayley_klein, magnetization, precess


@pytest.fixture(scope="module", params=sorted(se.VARIANTS))
def params(request):
    return replace(se.VARIANTS[request.param], num_averages=3)


@pytest.fixture(scope="module")
def seq(params):
    return se.build_sequence(params)


def test_variants_cover_column_widths_and_bandwidths():
    expected = {f"{w}_bw{bw}" for w in ("5mm", "3mm") for bw in (100, 260, 400)}
    assert set(se.VARIANTS) == expected
    for name, p in se.VARIANTS.items():
        assert se.variant_name(p) == name
        assert p.te_s == pytest.approx(20e-3)
        assert p.tr_s == pytest.approx(5.0)
        assert p.num_averages == 10
        assert (p.fov_readout_m, p.readout_matrix, p.readout_oversampling) == (0.128, 256, 2)


def test_timing_check_passes(seq):
    ok, report = seq.check_timing()
    assert ok, report


def test_design_limits():
    system = se.design_system()
    assert system.max_grad / system.gamma == pytest.approx(20e-3)  # T/m
    assert system.max_slew / system.gamma == pytest.approx(50)  # T/m/s


def test_gradients_are_within_design_limits(seq):
    system = se.design_system()
    for block in _blocks(seq):
        for axis in ("gx", "gy", "gz"):
            g = getattr(block, axis)
            if g is None:
                continue
            assert g.type == "trap"
            amplitude = abs(g.amplitude)
            assert amplitude <= system.max_grad * (1 + 1e-9)
            if amplitude > 0:
                assert amplitude / g.rise_time <= system.max_slew * (1 + 1e-6)
                assert amplitude / g.fall_time <= system.max_slew * (1 + 1e-6)


def test_tr(seq, params):
    assert seq.duration()[0] == pytest.approx(params.num_averages * params.tr_s)


def _excitation_starts(seq) -> list[float]:
    """Start time (s) of each excitation block."""
    starts, t = [], 0.0
    for block_id in seq.block_events:
        block = seq.get_block(block_id)
        if block.rf is not None and block.rf.use == "excitation":
            starts.append(t)
        t += seq.block_durations[block_id]
    return starts


def _every_tr(params) -> list[float]:
    return [k * params.tr_s for k in range(params.num_averages)]


def test_excitations_start_every_tr_in_the_written_file(seq_from_file, params):
    # The block durations in the file are in raster units, so rounding could move later TRs.
    assert _excitation_starts(seq_from_file) == pytest.approx(_every_tr(params), rel=0, abs=1e-9)
    assert seq_from_file.duration()[0] == pytest.approx(
        params.num_averages * params.tr_s, rel=0, abs=1e-9
    )


@pytest.fixture(scope="module")
def shortest_tr_file(params, tmp_path_factory):
    """The version at its shortest TR, written to a .seq file and read back."""
    shortest = replace(params, tr_s=se.shortest_tr(params))
    path = tmp_path_factory.mktemp("seq") / f"{se.variant_name(params)}_shortest_tr.seq"
    se.build_sequence(shortest).write(str(path))
    read = pp.Sequence(se.design_system())
    read.read(str(path))
    return shortest, read


def test_shortest_tr_ends_each_tr_with_the_readout(shortest_tr_file):
    shortest, seq = shortest_tr_file
    assert 20e-3 < shortest.tr_s < 30e-3
    ok, report = seq.check_timing()
    assert ok, report
    assert _blocks(seq)[-1].adc is not None  # no delay after the last readout
    assert _excitation_starts(seq) == pytest.approx(_every_tr(shortest), rel=0, abs=1e-9)
    assert seq.duration()[0] == pytest.approx(
        shortest.num_averages * shortest.tr_s, rel=0, abs=1e-9
    )
    assert float(np.atleast_1d(seq.definitions["TR"])[0]) == pytest.approx(shortest.tr_s)


def test_tr_shorter_than_the_shortest_is_rejected(params):
    tr = se.shortest_tr(params) - se.design_system().block_duration_raster
    with pytest.raises(ValueError, match="shorter than one repetition"):
        se.build_sequence(replace(params, tr_s=tr))


def _num_samples(params):
    return params.readout_matrix * params.readout_oversampling


def test_spin_echo_is_on_sample_n_over_2_at_te(seq, params):
    _, _, t_ex, t_ref, t_adc = seq.calculate_kspace()
    t_adc = np.asarray(t_adc).reshape(params.num_averages, _num_samples(params))
    assert se.echo_sample(_num_samples(params)) == 256
    for ex, ref, adc in zip(t_ex, t_ref, t_adc):
        echo = adc[se.echo_sample(_num_samples(params))]
        assert ref - ex == pytest.approx(params.te_s / 2, abs=1e-6)
        # The ADC delay is stored in whole µs, so the sample can be up to 0.5 µs
        # from the RF spin echo.
        assert echo - ref == pytest.approx(params.te_s / 2, abs=0.5e-6 + 1e-9)


def test_readout_encodes_fov_at_resolution_with_oversampling(seq, params):
    k_adc = np.asarray(seq.calculate_kspace()[0])
    kx = k_adc[0].reshape(params.num_averages, _num_samples(params))
    dk = 1 / (params.readout_oversampling * params.fov_readout_m)  # 1/m, ADC FOV 256 mm
    center = se.echo_sample(_num_samples(params))
    for line in kx:
        assert np.diff(line) == pytest.approx(dk)
        assert line[-1] - line[0] + dk == pytest.approx(
            params.readout_matrix / params.fov_readout_m
        )
        assert abs(line[center]) < 1e-3 * dk  # k = 0 on sample N/2
    assert np.abs(k_adc[1:]).max() < 1e-6  # no phase encoding; column refocused


def _blocks(seq):
    return [seq.get_block(i) for i in seq.block_events]


def _readout_block(seq):
    return next(b for b in _blocks(seq) if b.adc is not None)


def test_bandwidth_per_pixel(seq, params):
    adc = _readout_block(seq).adc
    assert adc.num_samples == _num_samples(params)
    bandwidth = 1 / (adc.num_samples * adc.dwell)
    assert bandwidth == pytest.approx(params.bandwidth_per_pixel_hz, rel=0.01)
    assert seq.definitions["BandwidthPerPixel"] == pytest.approx(bandwidth)
    assert seq.definitions["ReadoutOversamplingFactor"] == pytest.approx(2)


def test_readout_prephaser_is_before_the_refocusing_pulse(seq):
    rephaser = next(
        b
        for b in _blocks(seq)
        if b.rf is None and b.adc is None and b.gz is not None and b.gx is not None
    )
    assert rephaser.rf is None and rephaser.gz is not None and rephaser.gx is not None
    # The readout area from the block start to sample N/2.
    gx, adc = _readout_block(seq).gx, _readout_block(seq).adc
    echo_time = seq_utils.sample_time(adc, se.echo_sample(adc.num_samples))
    assert rephaser.gx.area == pytest.approx(gx.amplitude * (echo_time - gx.rise_time / 2))


def test_adc_is_on_the_readout_flat_top(seq):
    block = _readout_block(seq)
    gx, adc = block.gx, block.adc
    flat_start = gx.delay + gx.rise_time
    assert adc.delay >= flat_start - 1e-9
    assert adc.delay + adc.num_samples * adc.dwell <= flat_start + gx.flat_time + 1e-9


def _rf_blocks(seq):
    return [b for b in _blocks(seq) if b.rf is not None]


def test_pulses_select_orthogonal_axes_with_equal_thickness(seq, params):
    bandwidth = params.time_bw_product / params.rf_duration_s
    ex, ref = _rf_blocks(seq)[:2]
    assert (ex.rf.use, ref.rf.use) == ("excitation", "refocusing")
    assert ex.gx is None and ex.gy is None and ex.gz is not None
    assert ref.gx is None and ref.gz is None and ref.gy is not None
    # The logical axes stay orthogonal under any UI rotation.
    assert bandwidth / abs(ex.gz.amplitude) == pytest.approx(params.column_width_m)
    assert bandwidth / abs(ref.gy.amplitude) == pytest.approx(params.column_width_m)


def test_column_cross_section_is_roughly_square(seq, params):
    cross = column_cross_section(seq)
    assert cross.excitation.axis == "z"
    assert cross.refocusing.axis == "y"
    assert cross.excitation.fwhm_m == pytest.approx(params.column_width_m, rel=0.1)
    assert cross.refocusing.fwhm_m == pytest.approx(params.column_width_m, rel=0.1)


def test_slice_rephaser_leaves_little_residual_phase(seq, params):
    # Excitation Mxy along z from a Bloch simulation of the pulse in the
    # sequence, after the select gradient that follows the RF and the slice
    # rephaser. A sigpy "ex" pulse without cancel_alpha_phs has a minimum-phase
    # alpha, which leaves about 0.7 rad across the slice.
    x = np.linspace(-2, 2, 401) * params.column_width_m
    ex_id, ex_bt = next(
        (bt.block_id, bt.block)
        for bt in seq_utils.iter_blocks(seq)
        if bt.block.rf is not None and bt.block.rf.use == "excitation"
    )
    a, b = cayley_klein(ex_bt.rf.signal, ex_bt.rf.t[1] - ex_bt.rf.t[0], ex_bt.gz.amplitude, x)
    mxy, _ = magnetization(a, b)
    rephased = precess(mxy, rephaser_area(seq, ex_id, "z"), x)
    residual = phase_peak_to_peak(x, rephased, params.column_width_m)
    assert residual < 0.2, f"{residual:.3f} rad"


def _effective_center(signal, dt, gradient, width, use):
    """Effective center (s from the pulse start) of an excitation or refocusing pulse,
    from a Bloch simulation along its select gradient.

    A pulse that acts at time tc of its duration T, with the gradient on throughout,
    gives the excitation Mxy = 2 conj(alpha) beta the phase 2*pi*gradient*x*(T - tc).
    The echo of a crushed spin echo is beta^2 times the conjugated Mxy before the
    pulse, and beta^2 gets the phase 2*pi*gradient*x*(T - 2*tc). Both add the phase of
    the rotation itself. A fit over the passband (|x| <= 0.4 * width) gives the slope.
    """
    x = np.linspace(-0.4, 0.4, 161) * width
    a, b = cayley_klein(signal, dt, gradient, x)
    phased, times = {"excitation": (magnetization(a, b)[0], 1), "refocusing": (b**2, 2)}[use]
    slope = np.polyfit(x, np.unwrap(np.angle(phased)), 1)[0]
    return (len(signal) * dt - slope / (2 * np.pi * gradient)) / times


def _pulse_block(seq, use):
    """The first block with an RF pulse of this use, and its select gradient."""
    block = next(b for b in _blocks(seq) if b.rf is not None and b.rf.use == use)
    return block, block.gz if use == "excitation" else block.gy


# An excitation offset moves the echo by the offset, a refocusing offset by twice it.
# Each limit leaves at most about 0.13 rad of echo phase across the column
# (2*pi * bandwidth * echo shift).
CENTER_TOLERANCE_S = {"excitation": 20e-6, "refocusing": 10e-6}


@pytest.mark.parametrize("use", sorted(CENTER_TOLERANCE_S))
def test_pulse_acts_at_its_center(seq, params, use):
    # The echo timing (TE/2 each side) and the moments use pp.calc_rf_center, which
    # is half the duration for a sigpy pulse. The excitation rephaser test checks the
    # rephaser area, not this center.
    block, gradient = _pulse_block(seq, use)
    rf = block.rf
    dt = rf.t[1] - rf.t[0]
    assert rf.delay == pytest.approx(gradient.delay + gradient.rise_time)  # gradient flat
    assert len(rf.signal) * dt == pytest.approx(params.rf_duration_s)
    center = _effective_center(rf.signal, dt, gradient.amplitude, params.column_width_m, use)
    assert center == pytest.approx(pp.calc_rf_center(rf)[0], abs=CENTER_TOLERANCE_S[use])


@pytest.mark.parametrize(
    "use, rf_name, gradient_name",
    [("excitation", "rf_ex", "gz_ex"), ("refocusing", "rf_ref", "gy_ref")],
)
def test_effective_center_finds_a_shifted_pulse(use, rf_name, gradient_name):
    params = se.SpinEchoParams()
    column = se.column_events(params, se.design_system())
    rf, gradient = getattr(column, rf_name), getattr(column, gradient_name).amplitude
    dt = rf.t[1] - rf.t[0]
    center = _effective_center(rf.signal, dt, gradient, params.column_width_m, use)
    padded = np.concatenate([np.zeros(300), rf.signal])
    shifted = _effective_center(padded, dt, gradient, params.column_width_m, use)
    assert shifted - center == pytest.approx(300 * dt, abs=1e-6)


def test_crushers_are_on_the_refocusing_axis(seq, params):
    blocks = _blocks(seq)
    pos = next(i for i, b in enumerate(blocks) if b.rf is not None and b.rf.use == "refocusing")
    before, after = blocks[pos - 1], blocks[pos + 1]
    for crusher in (before, after):
        assert crusher.gx is None and crusher.gz is None and crusher.gy is not None
        assert crusher.gy.area == pytest.approx(3 / params.column_width_m)  # 3 cycles


@pytest.fixture(scope="module")
def seq_from_file(seq, params, tmp_path_factory):
    """The sequence written to a .seq file and read back: what the scanner runs."""
    path = tmp_path_factory.mktemp("seq") / f"{se.variant_name(params)}.seq"
    seq.write(str(path))
    read = pp.Sequence(se.design_system())
    read.read(str(path))
    return read


@pytest.fixture(scope="module")
def adc_moments(seq_from_file, params):
    result = moments.adc_moments(seq_from_file)
    assert len(result) == params.num_averages
    return result


# The k-space centre column (0-based) that the raw data header is assumed to give for
# an ADC of n samples. The .seq file has no field for it; the interpreter writes it.
# TODO.md: confirm it in the twix header.
def _header_centre_column(n: int) -> int:
    return n // 2


def test_readout_zero_is_on_the_header_centre_column(adc_moments):
    for m in adc_moments:
        n = m.sample_times_s.size
        zero = moments.zero_crossing(m.pathways["echo"].at_samples[0])
        assert zero == pytest.approx(_header_centre_column(n), abs=0.01)
        assert se.echo_sample(n) == _header_centre_column(n)


def test_adc_labels_do_not_flag_a_reversed_readout(seq_from_file):
    # REV = 1 would tell the reconstruction that k runs from high to low.
    assert _readout_block(seq_from_file).gx.amplitude > 0
    labels = seq_from_file.evaluate_labels(evolution="adc")
    assert not np.any(labels.get("REV", 0))


def test_each_adc_sets_the_avg_counter_to_its_average(seq_from_file, params):
    blocks = _blocks(seq_from_file)
    adc_blocks = [b for b in blocks if b.adc is not None]
    assert len(adc_blocks) == params.num_averages
    for avg, block in enumerate(adc_blocks):
        assert {"label": "AVG", "type": "labelset", "value": avg} in [
            vars(lab) for lab in block.label.values()
        ]
    labels = seq_from_file.evaluate_labels(evolution="adc")
    assert list(labels["AVG"]) == list(range(params.num_averages))
    # The other counters stay 0, so only AVG separates the ADCs.
    for counter in ("SLC", "SEG", "REP", "SET", "ECO", "PHS", "LIN", "PAR", "ACQ"):
        assert not np.any(labels.get(counter, 0)), counter


def test_echo_is_refocused_on_the_column_axes_at_adc_start(adc_moments, params):
    for m in adc_moments:
        echo = m.pathways["echo"]
        assert len(echo.inversions_s) == 1
        y, z = echo.at_adc_start[1:] * params.column_width_m  # cycles across the width
        assert abs(y) < 0.01 and abs(z) < 0.01, (y, z)


def test_crushers_dephase_the_other_pathways_at_adc_start(adc_moments, params, seq_from_file):
    # Cycles across the column width on y. The 180° select gradient has at least the
    # time-bandwidth product in cycles: its amplitude is TBW / (duration × width).
    refocusing = next(b for b in _rf_blocks(seq_from_file) if b.rf.use == "refocusing")
    select = refocusing.gy.area * params.column_width_m
    assert select >= params.time_bw_product
    crusher = params.crusher_cycles
    for m in adc_moments:
        cycles = {name: p.at_adc_start * params.column_width_m for name, p in m.pathways.items()}
        assert set(cycles) == {"echo", "not refocused", "refocusing FID 1"}
        # Not refocused: both crushers and the whole select gradient.
        assert cycles["not refocused"][1] == pytest.approx(2 * crusher + select, abs=0.01)
        # FID of the 180°: the select gradient after the pulse center, and one crusher.
        assert cycles["refocusing FID 1"][1] == pytest.approx(crusher + select / 2, abs=0.01)
        assert abs(cycles["not refocused"][2]) < 0.01
        assert cycles["refocusing FID 1"][2] == pytest.approx(0, abs=0.01)


def test_name_definition(seq, params):
    assert seq.definitions["Name"] == f"vb_spin_echo_{se.variant_name(params)}"


def test_fov_definition(seq, params):
    fov = seq.definitions["FOV"]
    assert fov == pytest.approx([0.128, params.column_width_m, params.column_width_m])


def test_ui_positioning_is_enabled_from_the_first_block(seq):
    first = next(seq_utils.iter_blocks(seq)).block
    assert {lab.label: lab.value for lab in first.label.values()} == {
        flag: 0 for flag in se.UI_POSITIONING_FLAGS
    }
    labels = seq.evaluate_labels(evolution="blocks")
    for flag in se.UI_POSITIONING_FLAGS:
        assert len(labels[flag]) == len(seq.block_events)
        assert not np.any(labels[flag])


def test_rf_and_adc_have_no_frequency_offset(seq):
    # The interpreter derives the RF and ADC frequencies from the gradients and
    # the UI position.
    for event in [b.rf for b in _rf_blocks(seq)] + [_readout_block(seq).adc]:
        assert event.freq_offset == 0
        assert getattr(event, "freq_ppm", 0) == 0


def test_short_te_is_rejected():
    with pytest.raises(ValueError, match="too short"):
        se.build_sequence(se.SpinEchoParams(te_s=5e-3))


def test_narrow_bandwidth_does_not_fit_te_20ms():
    with pytest.raises(ValueError, match="too short"):
        se.build_sequence(se.SpinEchoParams(bandwidth_per_pixel_hz=50))


def test_main_writes_every_variant(tmp_path):
    se.main([str(tmp_path / "out")])
    for name in se.VARIANTS:
        text = (tmp_path / "out" / f"vb_spin_echo_{name}.seq").read_text()
        assert "[BLOCKS]" in text
        assert f"Name vb_spin_echo_{name}" in text
        assert "extension LABELSET" in text
        assert " 9 AVG\n" in text
        for flag in se.UI_POSITIONING_FLAGS:
            assert f" 0 {flag}\n" in text
