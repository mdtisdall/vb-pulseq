
(() => {
  const DATA = JSON.parse(document.getElementById("seq-data").textContent);
  const NS = "http://www.w3.org/2000/svg";
  const W = 960, LEFT = 128, RIGHT = 20, TOP = 10, LANE_H = 64, LANE_GAP = 18, AXIS_H = 38;
  const PLOT_W = W - LEFT - RIGHT;

  const el = (name, attrs, parent) => {
    const node = document.createElementNS(NS, name);
    for (const k in attrs) node.setAttribute(k, attrs[k]);
    parent.appendChild(node);
    return node;
  };
  const text = (attrs, content, parent) => { el("text", attrs, parent).textContent = content; };
  const {fmt, niceTicks, valueAt, visiblePoints, zoomView, panView, dragView} = ChartMath;
  // A line segment draws at most 4 * BUCKETS + 2 of its points in the view (see visiblePoints).
  const BUCKETS = 2 * PLOT_W;
  // A drag shorter than this, in CSS px, is a click and does not zoom.
  const DRAG_PX = 4;

  // One lane chart: the grid, the x axis, the lanes, the crosshair and tooltip,
  // arrow-key/Escape navigation, and x-axis zoom and pan. `svg`, `chart` and `tip` are
  // existing DOM elements; `svg` needs a unique id (used to make its clip path id unique
  // on a page with several charts, and to find its `[data-zoom-for]` button group, if
  // any). `bands` is a list of [lo, hi] x ranges, shaded with `bandStyle`.
  // `xDomain` is the initial view, `extent` the widest view (default `xDomain`) and
  // `minSpan` the narrowest view width. `onViewChange(view, isInitial)` is called when a
  // zoom, pan or reset changes the view; `isInitial` is true for a reset to `xDomain`.
  // Zoom: drag in the plot, the zoom buttons, or the + = - keys; 0 resets. Pan: Shift+drag
  // or horizontal scroll.
  // Returns {setView, setLanes}: setView changes the view without calling onViewChange.
  function laneChart({svg, chart, tip, lanes, xDomain, extent = xDomain,
                      minSpan = (extent[1] - extent[0]) / 1e6, onViewChange = () => {},
                      xLabel, cursorText, bands = [],
                      bandStyle = "fill:var(--ink);fill-opacity:0.05"}) {
    const H = TOP + lanes.length * (LANE_H + LANE_GAP) - LANE_GAP + AXIS_H;
    const PLOT_BOTTOM = H - AXIS_H;
    const clipId = `${svg.id}-clip`;
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    svg.setAttribute("data-zoomable", "");

    let view = xDomain.slice();
    let cursor = null;
    let cross = null;
    // The x value of the zoom marker, set by a click in the plot or the arrow keys, or null.
    // The zoom buttons and keys centre on it.
    let anchor = null;
    // The dashed line that shows the zoom marker.
    let anchorLine = null;
    // The selection rectangle of a zoom drag.
    let select = null;
    // The active zoom drag {pointerId, startT, startClientX, moved}, or null.
    let drag = null;
    // The active pan {pointerId, startClientX, startView}, or null.
    let pan = null;
    // The id of a pending requestAnimationFrame render, or null.
    let frame = null;

    const x = t => LEFT + (t - view[0]) / (view[1] - view[0]) * PLOT_W;

    function render() {
      if (frame !== null) {
        cancelAnimationFrame(frame);
        frame = null;
      }
      svg.replaceChildren();
      const clip = el("clipPath", {id: clipId}, el("defs", {}, svg));
      el("rect", {x: LEFT, y: 0, width: PLOT_W, height: H}, clip);

      for (const t of niceTicks(view[0], view[1], 8)) {
        el("line", {x1: x(t), x2: x(t), y1: TOP, y2: PLOT_BOTTOM, class: "grid"}, svg);
        text({x: x(t), y: PLOT_BOTTOM + 16, class: "tick", "text-anchor": "middle"}, String(t), svg);
      }
      text({x: LEFT + PLOT_W / 2, y: H - 4, class: "lbl", "text-anchor": "middle"}, xLabel, svg);

      const bg = el("g", {"clip-path": `url(#${clipId})`}, svg);
      for (const [lo, hi] of bands) {
        const x0 = x(lo), x1 = x(hi);
        el("rect", {x: Math.min(x0, x1), y: TOP, width: Math.abs(x1 - x0),
          height: PLOT_BOTTOM - TOP, style: bandStyle}, bg);
      }

      lanes.forEach((lane, i) => {
        const top = TOP + i * (LANE_H + LANE_GAP);
        const [lo, hi] = lane.domain;
        const y = v => top + LANE_H - (v - lo) / (hi - lo) * LANE_H;
        text({x: 0, y: top + LANE_H / 2 - 2, class: "lbl"}, lane.title, svg);
        if (lane.unit) text({x: 0, y: top + LANE_H / 2 + 14, class: "tick"}, lane.unit, svg);
        lane.ticks.forEach((v, k) => {
          el("line", {x1: LEFT, x2: LEFT + PLOT_W, y1: y(v), y2: y(v),
            class: v === 0 ? "base" : "grid"}, svg);
          text({x: LEFT - 8, y: y(v) + 4, class: "tick", "text-anchor": "end"},
            lane.tick_labels[k], svg);
        });
        const g = el("g", {"clip-path": `url(#${clipId})`}, svg);
        const stroke = `stroke:var(--${lane.color})`;
        if (lane.kind === "gate") {
          for (const [a, b] of lane.windows) {
            el("rect", {x: x(a), y: y(1), width: Math.max(x(b) - x(a), 0), height: y(0) - y(1),
              style: `fill:var(--${lane.color});fill-opacity:0.1`}, g);
            el("path", {d: `M${x(a)},${y(0)}V${y(1)}H${x(b)}V${y(0)}`, class: "trace",
              style: stroke}, g);
          }
        } else {
          for (const segment of lane.segments) {
            const seg = visiblePoints(segment, view[0], view[1], BUCKETS);
            if (seg.length < 2) continue;
            const d = "M" + seg.map(([t, v]) => `${x(t).toFixed(2)},${y(v).toFixed(2)}`).join("L");
            el("path", {d, class: "trace", style: stroke}, g);
          }
        }
        if (lane.empty) {
          text({x: LEFT + PLOT_W / 2, y: top + LANE_H / 2 - 8, class: "tick",
            "text-anchor": "middle"}, "no events", svg);
        }
      });

      // A transparent hit area over the plot. The pointer listeners are on `svg`, which
      // render does not replace, so a pointer capture lasts through a render.
      el("rect", {x: LEFT, y: TOP, width: PLOT_W, height: PLOT_BOTTOM - TOP,
        fill: "transparent"}, svg);
      select = el("rect", {x: LEFT, y: TOP, width: 0, height: PLOT_BOTTOM - TOP, class: "select",
        visibility: "hidden"}, svg);
      anchorLine = el("line", {y1: TOP, y2: PLOT_BOTTOM, class: "anchor", visibility: "hidden"},
        svg);
      cross = el("line", {y1: TOP, y2: PLOT_BOTTOM, class: "cross", visibility: "hidden"}, svg);
      drawAnchor();
      setCursor(cursor);
    }

    // Shows the zoom marker when it is in the view.
    function drawAnchor() {
      if (anchor === null || anchor < view[0] || anchor > view[1]) {
        anchorLine.setAttribute("visibility", "hidden");
        return;
      }
      anchorLine.setAttribute("x1", x(anchor));
      anchorLine.setAttribute("x2", x(anchor));
      anchorLine.setAttribute("visibility", "visible");
    }

    function setAnchor(t) {
      anchor = t;
      drawAnchor();
    }

    function scheduleRender() {
      if (frame === null) {
        frame = requestAnimationFrame(() => {
          frame = null;
          render();
        });
      }
    }

    function setCursor(t) {
      cursor = t === null ? null : Math.min(view[1], Math.max(view[0], t));
      if (cursor === null) {
        cross.setAttribute("visibility", "hidden");
        tip.hidden = true;
        return;
      }
      const cx = x(cursor);
      cross.setAttribute("x1", cx);
      cross.setAttribute("x2", cx);
      cross.setAttribute("visibility", "visible");

      tip.replaceChildren();
      const head = document.createElement("div");
      head.className = "t";
      head.textContent = cursorText(cursor);
      tip.appendChild(head);
      for (const lane of lanes) {
        const row = document.createElement("div");
        row.className = "row";
        const name = document.createElement("span");
        const key = document.createElement("span");
        key.className = "key";
        key.style.background = `var(--${lane.color})`;
        name.append(key, lane.title);
        const value = document.createElement("span");
        const v = valueAt(lane, cursor);
        value.textContent = lane.unit && typeof v !== "string" && v !== null
          ? `${fmt(v)} ${lane.unit}` : fmt(v);
        row.append(name, value);
        tip.appendChild(row);
      }
      tip.hidden = false;
      const r = svg.getBoundingClientRect(), wrap = chart.getBoundingClientRect();
      const left = cx * r.width / W + (r.left - wrap.left);
      const width = tip.offsetWidth;
      tip.style.left = `${left + 12 + width > wrap.width ? left - 12 - width : left + 12}px`;
    }

    // The pointer position in viewBox units.
    function viewBoxPoint(ev) {
      const r = svg.getBoundingClientRect();
      return [(ev.clientX - r.left) * W / r.width, (ev.clientY - r.top) * H / r.height];
    }
    const inPlot = (px, py) => px >= LEFT && px <= LEFT + PLOT_W && py >= TOP && py <= PLOT_BOTTOM;
    const clampPx = px => Math.min(LEFT + PLOT_W, Math.max(LEFT, px));
    const valueAtPx = px => view[0] + (clampPx(px) - LEFT) / PLOT_W * (view[1] - view[0]);
    // The plot width in CSS px.
    const plotCssWidth = () => svg.getBoundingClientRect().width * PLOT_W / W;
    const sameView = (a, b) => a[0] === b[0] && a[1] === b[1];

    // Ends a zoom drag or a pan without changing the view.
    function stopGesture() {
      const gesture = drag || pan;
      if (!gesture) return;
      drag = pan = null;
      svg.classList.remove("panning");
      select.setAttribute("visibility", "hidden");
      if (svg.hasPointerCapture(gesture.pointerId)) svg.releasePointerCapture(gesture.pointerId);
    }

    // Ends a pan and keeps the view it reached.
    function finishPan() {
      const startView = pan.startView;
      stopGesture();
      if (frame !== null) render();
      if (!sameView(view, startView)) onViewChange(view, false);
    }

    function zoomBy(factor) {
      if (pan) stopGesture();
      view = zoomView(view, factor, anchor, extent, minSpan);
      render();
      onViewChange(view, false);
    }

    function resetView() {
      if (pan) stopGesture();
      view = xDomain.slice();
      anchor = null;
      render();
      onViewChange(view, true);
    }

    svg.addEventListener("pointerdown", ev => {
      if (ev.button !== 0 || drag || pan) return;
      const [px, py] = viewBoxPoint(ev);
      if (!inPlot(px, py)) return;
      if (ev.shiftKey) {
        pan = {pointerId: ev.pointerId, startClientX: ev.clientX, startView: view.slice()};
        setCursor(null);
        svg.classList.add("panning");
      } else {
        drag = {pointerId: ev.pointerId, startT: valueAtPx(px), startClientX: ev.clientX,
          moved: false};
      }
      svg.setPointerCapture(ev.pointerId);
    });

    svg.addEventListener("pointermove", ev => {
      if (pan) {
        if (ev.pointerId !== pan.pointerId) return;
        const [lo, hi] = pan.startView;
        const delta = -(ev.clientX - pan.startClientX) * (hi - lo) / plotCssWidth();
        view = panView(pan.startView, delta, extent);
        scheduleRender();
        return;
      }
      const [px, py] = viewBoxPoint(ev);
      if (drag && ev.pointerId === drag.pointerId) {
        if (Math.abs(ev.clientX - drag.startClientX) >= DRAG_PX) drag.moved = true;
        if (drag.moved) {
          const a = clampPx(x(drag.startT)), b = clampPx(px);
          select.setAttribute("x", Math.min(a, b));
          select.setAttribute("width", Math.abs(b - a));
          select.setAttribute("visibility", "visible");
        }
        setCursor(valueAtPx(px));
        return;
      }
      setCursor(inPlot(px, py) ? valueAtPx(px) : null);
    });

    svg.addEventListener("pointerup", ev => {
      if (pan && ev.pointerId === pan.pointerId) {
        finishPan();
      } else if (drag && ev.pointerId === drag.pointerId) {
        const {startT, startClientX, moved} = drag;
        stopGesture();
        // A click puts the zoom marker there.
        if (!moved) {
          setAnchor(valueAtPx(viewBoxPoint(ev)[0]));
          return;
        }
        // A drag that ends back within DRAG_PX of its start does not zoom.
        if (Math.abs(ev.clientX - startClientX) < DRAG_PX) return;
        const newView = dragView(startT, valueAtPx(viewBoxPoint(ev)[0]), extent, minSpan);
        if (newView === null) return;
        view = newView;
        anchor = null;
        render();
        onViewChange(view, false);
      }
    });

    // A cancelled pointer (for example a touch that becomes a page scroll) ends a pan
    // where it is and cancels a zoom drag.
    const cancelPointer = ev => {
      if (pan && ev.pointerId === pan.pointerId) finishPan();
      else if (drag && ev.pointerId === drag.pointerId) stopGesture();
    };
    svg.addEventListener("pointercancel", cancelPointer);
    svg.addEventListener("lostpointercapture", cancelPointer);

    svg.addEventListener("pointerleave", () => {
      if (!drag && !pan) setCursor(null);
    });

    // Horizontal scroll pans; vertical scroll is left to the page.
    svg.addEventListener("wheel", ev => {
      if (Math.abs(ev.deltaX) <= Math.abs(ev.deltaY)) return;
      ev.preventDefault();
      if (pan) return;
      const plotPx = plotCssWidth();
      const dx = ev.deltaX * (ev.deltaMode === 1 ? 16 : ev.deltaMode === 2 ? plotPx : 1);
      const newView = panView(view, dx * (view[1] - view[0]) / plotPx, extent);
      if (sameView(newView, view)) return;
      view = newView;
      scheduleRender();
      onViewChange(view, false);
    }, {passive: false});

    const zoomGroup = document.querySelector(`[data-zoom-for="${svg.id}"]`);
    if (zoomGroup) {
      for (const button of zoomGroup.querySelectorAll("[data-zoom]")) {
        button.addEventListener("click", () => {
          if (button.dataset.zoom === "reset") resetView();
          else zoomBy(Number(button.dataset.zoom));
        });
      }
    }

    svg.addEventListener("keydown", ev => {
      const step = (view[1] - view[0]) / 100;
      const modified = ev.ctrlKey || ev.metaKey || ev.altKey;
      if (ev.key === "ArrowRight" || ev.key === "ArrowLeft") {
        // The arrow keys move the zoom marker, and the crosshair with it.
        const start = anchor ?? cursor ?? (view[0] + view[1]) / 2;
        setCursor(start + (ev.key === "ArrowRight" ? step : -step));
        setAnchor(cursor);
        ev.preventDefault();
      } else if (!modified && (ev.key === "+" || ev.key === "=")) {
        zoomBy(2);
        ev.preventDefault();
      } else if (!modified && ev.key === "-") {
        zoomBy(0.5);
        ev.preventDefault();
      } else if (!modified && ev.key === "0") {
        resetView();
        ev.preventDefault();
      } else if (ev.key === "Escape") {
        if (pan) {
          // Cancel the pan: go back to the view it started from.
          const startView = pan.startView;
          stopGesture();
          view = startView;
          render();
        } else if (drag) {
          stopGesture();
        } else {
          setCursor(null);
          setAnchor(null);
        }
      }
    });
    svg.addEventListener("blur", () => setCursor(null));

    render();

    return {
      setView(newView) {
        stopGesture();
        view = newView;
        cursor = null;
        anchor = null;
        render();
      },
      // Replace the lanes with the same number of lanes, for example on another scale.
      setLanes(newLanes) {
        lanes = newLanes;
        render();
      },
    };
  }

  const seqChart = laneChart({
    svg: document.getElementById("diagram"),
    chart: document.getElementById("chart"),
    tip: document.getElementById("tip"),
    lanes: DATA.lanes,
    xDomain: [0, DATA.first_adc_window_ms],
    extent: [0, DATA.duration_ms],
    minSpan: 0.01,
    // A zoom or pan leaves no preset pressed; Reset returns to the first-ADC preset.
    onViewChange: (view, isInitial) => {
      for (const b of document.querySelectorAll("[data-view]")) {
        b.setAttribute("aria-pressed", String(isInitial && b.dataset.view === "first-adc"));
      }
    },
    xLabel: "Time (ms)",
    cursorText: v => `t = ${v.toFixed(3)} ms`,
  });

  const seqViews = {
    "first-adc": [0, DATA.first_adc_window_ms],
    full: [0, DATA.duration_ms],
    "peak-tr": DATA.pns.peak_tr_ms,
  };
  for (const button of document.querySelectorAll("[data-view]")) {
    button.addEventListener("click", () => {
      for (const b of document.querySelectorAll("[data-view]")) {
        b.setAttribute("aria-pressed", String(b === button));
      }
      seqChart.setView(seqViews[button.dataset.view]);
    });
  }

  DATA.pulses.forEach((pulse, i) => {
    if (!pulse.lanes.length) return;
    const xs = pulse.lanes[0].segments[0];
    const xDomain = [xs[0][0], xs[xs.length - 1][0]];
    laneChart({
      svg: document.getElementById(`pulse-diagram-${i}`),
      chart: document.getElementById(`pulse-chart-${i}`),
      tip: document.getElementById(`pulse-tip-${i}`),
      lanes: pulse.lanes,
      xDomain,
      minSpan: (xDomain[1] - xDomain[0]) / 80,
      xLabel: `Position along G${pulse.axis} (mm)`,
      cursorText: v => `x = ${v.toFixed(3)} mm`,
      bands: pulse.nominal_mm === null ? [] : [[-pulse.nominal_mm / 2, pulse.nominal_mm / 2]],
    });
  });

  if (DATA.spectrum.reason === null) {
    const bands = DATA.spectrum.resonances.map(
      r => [r.frequency_hz - r.bandwidth_hz / 2, r.frequency_hz + r.bandwidth_hz / 2]);
    // The dB scale: 20 log10 of each value relative to the largest RSS value, with a floor.
    const DB_FLOOR = DATA.spectrum.db_floor;
    const linearLanes = DATA.spectrum.lanes;
    const rssPoints = linearLanes[linearLanes.length - 1].segments[0];
    const peak = Math.max(...rssPoints.map(([, v]) => v));
    const toDb = v => (peak > 0 && v > 0
      ? Math.max(DB_FLOOR, 20 * Math.log10(v / peak)) : DB_FLOOR);
    const dbTicks = [DB_FLOOR, DB_FLOOR / 2, 0];
    const dbLanes = linearLanes.map(lane => ({
      ...lane,
      unit: "dB",
      segments: lane.segments.map(seg => seg.map(([f, v]) => [f, toDb(v)])),
      domain: [DB_FLOOR, 0.05 * -DB_FLOOR],
      ticks: dbTicks,
      tick_labels: dbTicks.map(fmt),
    }));

    const svg = document.getElementById("spectrum-diagram");
    const ariaLabel = svg.getAttribute("aria-label");
    const spectrumChart = laneChart({
      svg,
      chart: document.getElementById("spectrum-chart"),
      tip: document.getElementById("spectrum-tip"),
      lanes: linearLanes,
      xDomain: [0, DATA.spectrum.max_frequency_hz],
      minSpan: 50,
      xLabel: "Frequency (Hz)",
      cursorText: f => {
        const band = bands.find(([lo, hi]) => f >= lo && f <= hi);
        return `f = ${f.toFixed(0)} Hz` + (band ? ` \u00b7 forbidden ${band[0]}\u2013${band[1]} Hz` : "");
      },
      bands,
      bandStyle: "fill:var(--critical);fill-opacity:0.14",
    });

    for (const button of document.querySelectorAll("[data-scale]")) {
      button.addEventListener("click", () => {
        for (const b of document.querySelectorAll("[data-scale]")) {
          b.setAttribute("aria-pressed", String(b === button));
        }
        const db = button.dataset.scale === "db";
        spectrumChart.setLanes(db ? dbLanes : linearLanes);
        svg.setAttribute("aria-label", db ? `${ariaLabel}, in dB relative to the RSS peak` : ariaLabel);
      });
    }
  }

  if (DATA.pns.reason === null) {
    const pnsChart = laneChart({
      svg: document.getElementById("pns-diagram"),
      chart: document.getElementById("pns-chart"),
      tip: document.getElementById("pns-tip"),
      lanes: DATA.pns.lanes,
      xDomain: [0, DATA.pns.end_ms],
      extent: [0, DATA.pns.end_ms],
      minSpan: 0.1,
      // A zoom or pan leaves no preset pressed; Reset returns to the full preset.
      onViewChange: (view, isInitial) => {
        for (const b of document.querySelectorAll("[data-pns-view]")) {
          b.setAttribute("aria-pressed", String(isInitial && b.dataset.pnsView === "full"));
        }
      },
      xLabel: "Time (ms)",
      cursorText: v => `t = ${v.toFixed(3)} ms`,
    });

    for (const button of document.querySelectorAll("[data-pns-view]")) {
      button.addEventListener("click", () => {
        for (const b of document.querySelectorAll("[data-pns-view]")) {
          b.setAttribute("aria-pressed", String(b === button));
        }
        const peakTr = button.dataset.pnsView === "peak-tr";
        pnsChart.setView(peakTr ? DATA.pns.peak_tr_ms : [0, DATA.pns.end_ms]);
      });
    }
  }

  // The column cross-section map: a canvas raster (the product of the two profiles) with
  // an SVG overlay for axes, the nominal-square outline, the legend and the hover layer.
  function columnChart() {
    const col = DATA.column;
    const canvas = document.getElementById("column-canvas");
    if (!canvas || col.reason !== null) return;

    const svg = document.getElementById("column-axes");
    const chart = document.getElementById("column-chart");
    const tip = document.getElementById("column-tip");
    const exc = col.excitation, ref = col.refocusing;
    const n = exc.x_mm.length;

    const CW = 570, CH = 580, CLEFT = 70, CRIGHT = 20, CTOP = 16, CAXIS_H = 34;
    const CPLOT = CW - CLEFT - CRIGHT;
    svg.setAttribute("viewBox", `0 0 ${CW} ${CH}`);

    canvas.width = n;
    canvas.height = n;
    canvas.style.left = `${(CLEFT / CW * 100).toFixed(4)}%`;
    canvas.style.top = `${(CTOP / CH * 100).toFixed(4)}%`;
    canvas.style.width = `${(CPLOT / CW * 100).toFixed(4)}%`;
    canvas.style.height = `${(CPLOT / CH * 100).toFixed(4)}%`;

    const refLo = ref.x_mm[0], refHi = ref.x_mm[n - 1];
    const excLo = exc.x_mm[0], excHi = exc.x_mm[n - 1];
    const x = v => CLEFT + (v - refLo) / (refHi - refLo) * CPLOT;
    const y = v => CTOP + (excHi - v) / (excHi - excLo) * CPLOT;

    // The raw product matrix, theme-independent. Row 0 is the top of the image, which is
    // the highest excitation position (the vertical axis runs bottom-to-top in value).
    const raw = new Float64Array(n * n);
    for (let r = 0; r < n; r++) {
      const j = n - 1 - r;
      for (let i = 0; i < n; i++) raw[r * n + i] = ref.profile[i] * exc.profile[j];
    }

    function hexToRgb(hex) {
      const h = hex.trim().replace("#", "");
      return [0, 2, 4].map(k => parseInt(h.slice(k, k + 2), 16));
    }

    function buildLut() {
      const style = getComputedStyle(document.documentElement);
      const stops = [0, 1, 2, 3].map(i => hexToRgb(style.getPropertyValue(`--col-seq-${i}`)));
      const lut = new Array(256);
      for (let k = 0; k < 256; k++) {
        const t = k / 255 * (stops.length - 1);
        const lo = Math.floor(t), hi = Math.min(lo + 1, stops.length - 1), f = t - lo;
        lut[k] = [0, 1, 2].map(c => Math.round(stops[lo][c] + (stops[hi][c] - stops[lo][c]) * f));
      }
      return lut;
    }

    function themeKey() {
      const attr = document.documentElement.getAttribute("data-theme");
      if (attr === "light" || attr === "dark") return attr;
      return matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
    }

    const imageCache = {};
    function imageDataForTheme() {
      const key = themeKey();
      if (!imageCache[key]) {
        const lut = buildLut();
        const pixels = new Uint8ClampedArray(n * n * 4);
        for (let p = 0; p < n * n; p++) {
          const v = Math.max(0, Math.min(1, raw[p]));
          const [r, g, b] = lut[Math.round(v * 255)];
          pixels[p * 4] = r;
          pixels[p * 4 + 1] = g;
          pixels[p * 4 + 2] = b;
          pixels[p * 4 + 3] = 255;
        }
        imageCache[key] = new ImageData(pixels, n, n);
      }
      return imageCache[key];
    }

    function drawCanvas() {
      canvas.getContext("2d").putImageData(imageDataForTheme(), 0, 0);
    }

    let cross = null, cursorX = null, cursorY = null;

    function nearestIndex(arr, v) {
      const idx = Math.round((v - arr[0]) / (arr[arr.length - 1] - arr[0]) * (arr.length - 1));
      return Math.max(0, Math.min(arr.length - 1, idx));
    }

    function setCursor(xmm, ymm) {
      if (xmm === null) {
        cursorX = cursorY = null;
        cross.v.setAttribute("visibility", "hidden");
        cross.h.setAttribute("visibility", "hidden");
        tip.hidden = true;
        return;
      }
      cursorX = Math.min(refHi, Math.max(refLo, xmm));
      cursorY = Math.min(excHi, Math.max(excLo, ymm));
      const i = nearestIndex(ref.x_mm, cursorX), j = nearestIndex(exc.x_mm, cursorY);
      const signal = ref.profile[i] * exc.profile[j];

      cross.v.setAttribute("x1", x(cursorX));
      cross.v.setAttribute("x2", x(cursorX));
      cross.v.setAttribute("visibility", "visible");
      cross.h.setAttribute("y1", y(cursorY));
      cross.h.setAttribute("y2", y(cursorY));
      cross.h.setAttribute("visibility", "visible");

      tip.replaceChildren();
      for (const line of [
        `G${ref.axis} = ${cursorX.toFixed(3)} mm`,
        `G${exc.axis} = ${cursorY.toFixed(3)} mm`,
        `Signal = ${signal.toFixed(3)}`,
      ]) {
        const row = document.createElement("div");
        row.className = "row";
        row.textContent = line;
        tip.appendChild(row);
      }
      tip.hidden = false;
      const r = svg.getBoundingClientRect(), wrap = chart.getBoundingClientRect();
      const left = x(cursorX) * r.width / CW + (r.left - wrap.left);
      const width = tip.offsetWidth;
      tip.style.left = `${left + 12 + width > wrap.width ? left - 12 - width : left + 12}px`;
    }

    function renderAxes() {
      svg.replaceChildren();
      const refLabel = `G${ref.axis}`, excLabel = `G${exc.axis}`;

      for (const t of niceTicks(refLo, refHi, 6)) {
        el("line", {x1: x(t), x2: x(t), y1: CTOP, y2: CTOP + CPLOT, class: "grid"}, svg);
        text({x: x(t), y: CTOP + CPLOT + 16, class: "tick", "text-anchor": "middle"}, String(t), svg);
      }
      for (const t of niceTicks(excLo, excHi, 6)) {
        el("line", {x1: CLEFT, x2: CLEFT + CPLOT, y1: y(t), y2: y(t), class: "grid"}, svg);
        text({x: CLEFT - 8, y: y(t) + 4, class: "tick", "text-anchor": "end"}, String(t), svg);
      }
      el("rect", {x: CLEFT, y: CTOP, width: CPLOT, height: CPLOT, fill: "none", class: "base"}, svg);
      text({x: CLEFT + CPLOT / 2, y: CTOP + CPLOT + CAXIS_H - 2, class: "lbl",
        "text-anchor": "middle"}, `Position along ${refLabel} (mm)`, svg);
      const vLabel = el("text", {x: 14, y: CTOP + CPLOT / 2, class: "lbl", "text-anchor": "middle",
        transform: `rotate(-90 14 ${CTOP + CPLOT / 2})`}, svg);
      vLabel.textContent = `Position along ${excLabel} (mm)`;

      const half = col.nominal_mm / 2;
      const nx0 = x(-half), nx1 = x(half), ny0 = y(half), ny1 = y(-half);
      el("rect", {x: Math.min(nx0, nx1), y: Math.min(ny0, ny1), width: Math.abs(nx1 - nx0),
        height: Math.abs(ny1 - ny0), class: "nominal"}, svg);

      const lx = CLEFT, ly = CTOP + CPLOT + CAXIS_H + 8, lw = CPLOT, lh = 10;
      const grad = el("linearGradient",
        {id: "column-legend-grad", x1: "0%", x2: "100%", y1: "0%", y2: "0%"},
        el("defs", {}, svg));
      [0, 1, 2, 3].forEach((i, k) => {
        el("stop", {offset: `${k / 3 * 100}%`, style: `stop-color:var(--col-seq-${i})`}, grad);
      });
      el("rect", {x: lx, y: ly, width: lw, height: lh, fill: "url(#column-legend-grad)"}, svg);
      el("rect", {x: lx, y: ly, width: lw, height: lh, fill: "none", class: "base"}, svg);
      text({x: lx - 8, y: ly + lh / 2 + 4, class: "tick", "text-anchor": "end"}, "Signal", svg);
      [0, 0.5, 1].forEach(v => {
        const tx = lx + v * lw;
        el("line", {x1: tx, x2: tx, y1: ly + lh, y2: ly + lh + 4, class: "base"}, svg);
        text({x: tx, y: ly + lh + 15, class: "tick",
          "text-anchor": v === 0 ? "start" : v === 1 ? "end" : "middle"}, String(v), svg);
      });

      cross = {
        v: el("line", {y1: CTOP, y2: CTOP + CPLOT, class: "cross", visibility: "hidden"}, svg),
        h: el("line", {x1: CLEFT, x2: CLEFT + CPLOT, class: "cross", visibility: "hidden"}, svg),
      };
      const hit = el("rect", {x: CLEFT, y: CTOP, width: CPLOT, height: CPLOT, fill: "transparent"}, svg);
      hit.addEventListener("pointermove", ev => {
        const r = svg.getBoundingClientRect();
        const px = (ev.clientX - r.left) * CW / r.width;
        const py = (ev.clientY - r.top) * CH / r.height;
        setCursor(
          refLo + (px - CLEFT) / CPLOT * (refHi - refLo),
          excHi - (py - CTOP) / CPLOT * (excHi - excLo)
        );
      });
      hit.addEventListener("pointerleave", () => setCursor(null, null));
      setCursor(cursorX, cursorY);
    }

    svg.addEventListener("keydown", ev => {
      const stepX = (refHi - refLo) / 100, stepY = (excHi - excLo) / 100;
      const startX = cursorX === null ? (refLo + refHi) / 2 : cursorX;
      const startY = cursorY === null ? (excLo + excHi) / 2 : cursorY;
      if (ev.key === "ArrowRight") { setCursor(startX + stepX, startY); ev.preventDefault(); }
      else if (ev.key === "ArrowLeft") { setCursor(startX - stepX, startY); ev.preventDefault(); }
      else if (ev.key === "ArrowUp") { setCursor(startX, startY + stepY); ev.preventDefault(); }
      else if (ev.key === "ArrowDown") { setCursor(startX, startY - stepY); ev.preventDefault(); }
      else if (ev.key === "Escape") { setCursor(null, null); }
    });
    svg.addEventListener("blur", () => setCursor(null, null));

    renderAxes();
    drawCanvas();

    matchMedia("(prefers-color-scheme: dark)").addEventListener("change", drawCanvas);
    new MutationObserver(drawCanvas).observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["data-theme"],
    });
  }

  if (DATA.pathways.lanes.length) {
    laneChart({
      svg: document.getElementById("pathways-diagram"),
      chart: document.getElementById("pathways-chart"),
      tip: document.getElementById("pathways-tip"),
      lanes: DATA.pathways.lanes,
      xDomain: [0, DATA.pathways.num_samples - 1],
      minSpan: 4,
      xLabel: "ADC sample",
      cursorText: v => `sample ${v.toFixed(1)}`,
    });
  }

  columnChart();

  // A chart focused by a click or tap shows no focus outline (Safari draws one on a click).
  // A chart focused with the keyboard keeps the outline.
  for (const svg of document.querySelectorAll(".chart svg[tabindex]")) {
    svg.addEventListener("pointerdown", () => svg.setAttribute("data-pointer-focus", ""));
    svg.addEventListener("blur", () => svg.removeAttribute("data-pointer-focus"));
  }
})();
