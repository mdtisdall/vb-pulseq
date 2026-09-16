// Pure functions of the report charts, loaded before report.js in the page and by
// `require` in tests/js.
const ChartMath = (() => {
  const fmt = v => {
    if (v === null || v === undefined) return "\u2014";
    if (typeof v === "string") return v;
    if (Math.abs(v) < 5e-4) return "0";
    return Number(v.toPrecision(3)).toString().replace("-", "\u2212");
  };

  function niceTicks(lo, hi, n) {
    const raw = (hi - lo) / n, p = Math.pow(10, Math.floor(Math.log10(raw)));
    const step = [1, 2, 5, 10].map(m => m * p).find(s => s >= raw);
    const out = [];
    for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-9; v += step) {
      out.push(Number(v.toFixed(9)));
    }
    return out;
  }

  function valueAt(lane, t) {
    if (lane.kind === "gate") {
      return lane.windows.some(([a, b]) => t >= a && t <= b) ? "on" : "off";
    }
    for (const seg of lane.segments) {
      if (seg.length && t >= seg[0][0] && t <= seg[seg.length - 1][0]) {
        let lo = 0, hi = seg.length - 1;
        while (hi - lo > 1) {
          const mid = (lo + hi) >> 1;
          if (seg[mid][0] <= t) lo = mid; else hi = mid;
        }
        const [t0, v0] = seg[lo], [t1, v1] = seg[hi];
        return t1 === t0 ? v1 : v0 + (v1 - v0) * (t - t0) / (t1 - t0);
      }
    }
    return lane.fill;
  }

  // Returns the points of one segment that must actually be drawn for the
  // view [lo, hi]: points outside the view are dropped (keeping one point
  // just past each edge so the edge-to-point line still draws), and when
  // there are far more points than pixels the rest are decimated into
  // `buckets` equal-width bins, keeping each bin's first, last, smallest and
  // largest value so peaks are never lost.
  function visiblePoints(points, lo, hi, buckets) {
    const n = points.length;
    if (n === 0) return [];
    if (points[n - 1][0] < lo || points[0][0] > hi) return [];

    // i0: largest index with x <= lo, or 0 if there is none.
    let i0 = 0;
    if (points[0][0] <= lo) {
      let a = 0, b = n - 1;
      while (a < b) {
        const mid = (a + b + 1) >> 1;
        if (points[mid][0] <= lo) a = mid; else b = mid - 1;
      }
      i0 = a;
    }

    // i1: smallest index with x >= hi, or the last index if there is none.
    let i1 = n - 1;
    if (points[n - 1][0] >= hi) {
      let a = 0, b = n - 1;
      while (a < b) {
        const mid = (a + b) >> 1;
        if (points[mid][0] >= hi) b = mid; else a = mid + 1;
      }
      i1 = a;
    }

    if (i1 - i0 + 1 <= 4 * buckets) return points.slice(i0, i1 + 1);

    // One pass over the interior points, tracking per-bin the first, last,
    // min-value and max-value indices without allocating an array per bin.
    const bins = new Array(buckets);
    const span = hi - lo;
    for (let i = i0 + 1; i < i1; i++) {
      const x = points[i][0], v = points[i][1];
      const bin = Math.min(buckets - 1, Math.max(0, Math.floor((x - lo) / span * buckets)));
      const b = bins[bin];
      if (!b) {
        bins[bin] = {firstIdx: i, lastIdx: i, minIdx: i, minVal: v, maxIdx: i, maxVal: v};
      } else {
        b.lastIdx = i;
        if (v < b.minVal) { b.minVal = v; b.minIdx = i; }
        if (v > b.maxVal) { b.maxVal = v; b.maxIdx = i; }
      }
    }

    const result = [points[i0]];
    for (let bin = 0; bin < buckets; bin++) {
      const b = bins[bin];
      if (!b) continue;
      const idxs = [b.firstIdx, b.minIdx, b.maxIdx, b.lastIdx].sort((x, y) => x - y);
      let prev = -1;
      for (const idx of idxs) {
        if (idx !== prev) result.push(points[idx]);
        prev = idx;
      }
    }
    result.push(points[i1]);
    return result;
  }

  return {fmt, niceTicks, valueAt, visiblePoints};
})();
if (typeof module !== "undefined") module.exports = ChartMath;
