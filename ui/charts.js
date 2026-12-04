/* Small hand-drawn SVG charts shared by the counter and owner pages. */
(function () {
  const C = { shelf: "#0f766e", store: "#2563eb", sales: "#cbd5e1", stockout: "#dc2626", grid: "#e2e8f0", text: "#64748b" };

  /* Daily shelf and storeroom stock (lines), sales (bars) and empty-shelf days (red ticks). */
  function history(points, { height = 190 } = {}) {
    if (!points || !points.length) return `<p class="muted">Không có lịch sử cho giai đoạn này.</p>`;
    const W = 600, H = height, L = 36, R = 8, T = 10, B = 24;
    const n = points.length;
    const maxY = Math.max(1, ...points.map(p => Math.max(p.shelf, p.store, p.sales)));
    const x = i => L + (n === 1 ? 0 : (i / (n - 1)) * (W - L - R));
    const y = v => T + (1 - v / maxY) * (H - T - B);
    const bw = Math.max(1.5, (W - L - R) / n * 0.6);
    const line = key => points.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p[key]).toFixed(1)}`).join("");
    const ticks = [0, 0.5, 1].map(f => Math.round(maxY * f));
    const labelIdx = [0, Math.floor((n - 1) / 2), n - 1];
    return `
      <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Lịch sử tồn quầy, tồn kho sau và lượng bán">
        ${ticks.map(t => `<line x1="${L}" x2="${W - R}" y1="${y(t)}" y2="${y(t)}" stroke="${C.grid}" />
          <text x="${L - 6}" y="${y(t) + 4}" font-size="10" text-anchor="end" fill="${C.text}">${t}</text>`).join("")}
        ${points.map((p, i) => p.sales > 0 ? `<rect x="${(x(i) - bw / 2).toFixed(1)}" y="${y(p.sales).toFixed(1)}" width="${bw.toFixed(1)}" height="${(y(0) - y(p.sales)).toFixed(1)}" fill="${C.sales}" />` : "").join("")}
        ${points.map((p, i) => p.stockout ? `<rect x="${(x(i) - bw / 2).toFixed(1)}" y="${H - B + 3}" width="${Math.max(2, bw).toFixed(1)}" height="5" fill="${C.stockout}" />` : "").join("")}
        <path d="${line("store")}" fill="none" stroke="${C.store}" stroke-width="1.8" />
        <path d="${line("shelf")}" fill="none" stroke="${C.shelf}" stroke-width="2.2" />
        ${labelIdx.map(i => `<text x="${x(i)}" y="${H - 2}" font-size="10" text-anchor="${i === 0 ? "start" : i === n - 1 ? "end" : "middle"}" fill="${C.text}">${window.DSS.fmtDate(points[i].date).slice(0, 5)}</text>`).join("")}
      </svg>
      <div class="legend">
        <span><i style="background:${C.shelf}"></i>Tồn quầy</span>
        <span><i style="background:${C.store}"></i>Tồn kho sau</span>
        <span><i style="background:${C.sales}"></i>Lượng bán mỗi ngày</span>
        <span><i style="background:${C.stockout}"></i>Ngày quầy hết hàng</span>
      </div>`;
  }

  /* Weekly precision of the top-50 warning list against the random baseline. */
  function precision(perDate, baseline) {
    const pts = perDate.filter(d => d.precision !== null && d.precision !== undefined);
    if (!pts.length) return `<p class="muted">Chưa có kết quả theo tuần.</p>`;
    const W = 600, H = 190, L = 36, R = 8, T = 10, B = 24;
    const n = pts.length;
    const bw = (W - L - R) / n * 0.7;
    const x = i => L + (i + 0.5) * (W - L - R) / n;
    const y = v => T + (1 - v) * (H - T - B);
    return `
      <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Tỷ lệ cảnh báo đúng theo tuần">
        ${[0, .5, 1].map(t => `<line x1="${L}" x2="${W - R}" y1="${y(t)}" y2="${y(t)}" stroke="${C.grid}" />
          <text x="${L - 6}" y="${y(t) + 4}" font-size="10" text-anchor="end" fill="${C.text}">${t * 100}%</text>`).join("")}
        ${pts.map((d, i) => `<rect x="${(x(i) - bw / 2).toFixed(1)}" y="${y(d.precision).toFixed(1)}" width="${bw.toFixed(1)}" height="${(y(0) - y(d.precision)).toFixed(1)}" fill="#0f766e" rx="2"><title>${window.DSS.fmtDate(d.date)}: ${window.DSS.fmtPct(d.precision)}</title></rect>`).join("")}
        ${baseline ? `<line x1="${L}" x2="${W - R}" y1="${y(baseline)}" y2="${y(baseline)}" stroke="${C.stockout}" stroke-dasharray="4 3" />` : ""}
        <text x="${L}" y="${H - 4}" font-size="10" fill="${C.text}">${window.DSS.fmtDate(pts[0].date)}</text>
        <text x="${W - R}" y="${H - 4}" font-size="10" text-anchor="end" fill="${C.text}">${window.DSS.fmtDate(pts[n - 1].date)}</text>
      </svg>
      <div class="legend">
        <span><i style="background:#0f766e"></i>Tỷ lệ đúng mỗi tuần</span>
        ${baseline ? `<span><i style="background:${C.stockout}"></i>Chọn ngẫu nhiên</span>` : ""}
      </div>`;
  }

  window.DSSCharts = { history, precision };
})();
