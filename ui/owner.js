/* Owner: today's risk picture, policy trade-off on past data, trying a policy on this week's
   plan, model reliability and what the team did. Applying a policy hands it to the purchaser. */
const { api, esc, fmtNum, fmtMoney, fmtDate, fmtPct, riskLevel, showToast, policyText } = window.DSS;

const os_ = { ctx: null, data: null, chosenSim: null };

const DEFAULT_SETTINGS = { policy: "service_level", serviceLevel: 95, abcService: false, reviewDays: 7, leadDays: 2,
  coverageDays: 14, profile: "RevenueAtRisk", unitBudget: 0, pstar: 0.3, topK: 50 };

function simLabel(code) {
  if (code === "service:abc") return "Theo nhóm hàng";
  const [kind, v] = code.split(":");
  return kind === "coverage" ? `Đủ bán ${v} ngày` : `Mức phục vụ ${Math.round(Number(v) * 100)}%`;
}

function simToSettings(code) {
  if (code === "service:abc") return { policy: "service_level", abcService: true, serviceLevel: 95 };
  const [kind, v] = code.split(":");
  return kind === "coverage"
    ? { policy: "coverage", coverageDays: Number(v) }
    : { policy: "service_level", serviceLevel: Math.round(Number(v) * 100), abcService: false };
}

function currentSettings() {
  return { ...DEFAULT_SETTINGS, ...(os_.ctx.policy?.settings || {}) };
}

function settingsB() {
  return {
    ...currentSettings(),
    policy: document.getElementById("bPolicy").value,
    serviceLevel: Number(document.getElementById("bService").value),
    abcService: document.getElementById("bAbc").value === "true",
    coverageDays: Number(document.getElementById("bCoverage").value),
    unitBudget: Number(document.getElementById("bBudget").value) || 0,
    profile: document.getElementById("bProfile").value
  };
}

function renderFigures(d) {
  const k = d.kpis;
  document.getElementById("ownerKpis").innerHTML = `
    <div class="figure alert"><b>${fmtMoney(k.revenueAtRisk)}</b><span>doanh thu có thể mất trong ${d.horizonDays} ngày</span></div>
    <div class="figure"><b>${fmtNum(k.highRisk)}</b><span>mã nguy cơ thiếu cao, trên ${fmtNum(k.active)} mã</span></div>
    <div class="figure"><b>${fmtNum(k.shelfEmpty)}</b><span>mã quầy đang trống</span></div>
    <div class="figure"><b>${fmtMoney(k.stockValue)}</b><span>hàng trong nhà thuốc, theo giá bán</span></div>`;
}

function renderAbc(d) {
  const rows = ["A", "B", "C"].map(c => ({ c, ...d.byAbc[c] }));
  document.getElementById("abcTable").innerHTML = `
    <thead><tr><th>Nhóm</th><th class="num">Số mã</th><th class="num">Nguy cơ cao</th><th class="num">Tồn</th><th class="num">Có thể mất</th></tr></thead>
    <tbody>${rows.map(r => `
      <tr>
        <td>Nhóm ${r.c}</td>
        <td class="num">${fmtNum(r.skus)}</td>
        <td class="num">${fmtNum(r.highRisk)}</td>
        <td class="num">${fmtMoney(r.stockValue)}</td>
        <td class="num"><strong>${fmtMoney(r.revenueAtRisk)}</strong></td>
      </tr>`).join("")}</tbody>`;
  document.getElementById("topTable").innerHTML = `
    <thead><tr><th>Thuốc</th><th class="num">Nguy cơ</th><th class="num">Đủ bán</th><th class="num">Có thể mất</th></tr></thead>
    <tbody>${d.topRevenueAtRisk.map(r => {
      const lvl = riskLevel(r.risk);
      return `<tr>
        <td>${esc(r.name)}<span class="sub">nhóm ${esc(r.abc)}</span></td>
        <td class="num ${lvl.cls}">${fmtNum(r.risk * 100)}</td>
        <td class="num">${r.dos === null ? "–" : `${fmtNum(r.dos, 1)} ngày`}</td>
        <td class="num">${fmtMoney(r.revenueAtRisk)}</td>
      </tr>`;
    }).join("")}</tbody>`;
}

function renderSimulation(sim) {
  const list = document.getElementById("policyList");
  const detail = document.getElementById("policyDetail");
  if (!sim) {
    document.getElementById("simLead").textContent = "";
    list.innerHTML = `<p class="muted">Chưa có kết quả mô phỏng. Chạy inventory-mms simulate-policy và đặt MMS_SIMULATION_PATH.</p>`;
    detail.textContent = "";
    return;
  }
  document.getElementById("simLead").textContent =
    `Mỗi chính sách được chạy lại trên lượng bán thật của ${fmtNum(sim.products)} mã trong nửa năm qua, đặt hàng mỗi ${sim.review_days} ngày, hàng về sau ${sim.lead_time_days} ngày. Bấm một dòng để thử.`;
  const policies = sim.policies.map(p => ({ ...p, label: simLabel(p.policy) }));
  if (!os_.chosenSim) {
    const cur = currentSettings();
    const match = policies.find(p => {
      const s = simToSettings(p.policy);
      return s.policy === cur.policy && (s.policy === "coverage" ? s.coverageDays === cur.coverageDays
        : (s.abcService ? cur.abcService : !cur.abcService && s.serviceLevel === cur.serviceLevel));
    });
    os_.chosenSim = (match || policies[0]).policy;
  }
  list.innerHTML = `
    <div class="policy-row head" role="presentation"><span>Chính sách</span><span class="num">Khách mua được</span><span class="num">Ngày quầy trống</span><span class="num">Tồn bình quân</span></div>
    ${policies.map(p => `
      <button class="policy-row" type="button" data-sim="${esc(p.policy)}" aria-pressed="${p.policy === os_.chosenSim}">
        <span>${esc(p.label)}</span>
        <span class="num">${fmtPct(p.fill_rate, 1)}</span>
        <span class="num">${fmtPct(p.stockout_day_share, 1)}</span>
        <span class="num">${fmtMoney(p.avg_inventory_value)}</span>
      </button>`).join("")}
    ${sim.recorded ? `<div class="policy-row head" role="presentation" style="font-weight:400"><span>Cách đã làm thực tế</span><span class="num">–</span><span class="num">${fmtPct(sim.recorded.stockout_day_share, 1)}</span><span class="num">${fmtMoney(sim.recorded.avg_inventory_value)}</span></div>` : ""}`;
  const p = policies.find(x => x.policy === os_.chosenSim);
  const rec = sim.recorded;
  detail.innerHTML = rec
    ? `<strong>${esc(p.label)}</strong> so với cách đã làm: tồn kho ${p.avg_inventory_value < rec.avg_inventory_value ? "giảm" : "tăng"} ${fmtMoney(Math.abs(rec.avg_inventory_value - p.avg_inventory_value))}, ngày quầy trống ${p.stockout_day_share < rec.stockout_day_share ? "giảm" : "tăng"} ${fmtNum(Math.abs(rec.stockout_day_share - p.stockout_day_share) * 100, 1)} điểm phần trăm.
       <span class="sub">Mô phỏng dùng lượng bán đã ghi nhận, nên không tính được khách bỏ về khi quầy trống.</span>`
    : "";
}

function fillB(s) {
  document.getElementById("bPolicy").value = s.policy;
  if (s.serviceLevel) document.getElementById("bService").value = s.serviceLevel;
  if (s.abcService !== undefined) document.getElementById("bAbc").value = String(!!s.abcService);
  if (s.coverageDays) document.getElementById("bCoverage").value = s.coverageDays;
  if (s.unitBudget !== undefined) document.getElementById("bBudget").value = s.unitBudget;
  if (s.profile) document.getElementById("bProfile").value = s.profile;
  toggleBFields();
}

function toggleBFields() {
  const policy = document.getElementById("bPolicy").value;
  document.querySelectorAll("[data-for]").forEach(el => el.classList.toggle("hidden", el.dataset.for !== policy));
}

function renderCurrent() {
  document.getElementById("currentPolicy").textContent = `Đang áp dụng: ${policyText(os_.ctx.policy)}.`;
}

function summarize(plan) {
  const high = plan.items.filter(i => i.risk >= 0.6);
  return {
    lines: plan.summary.order_lines,
    units: plan.summary.units_allocated,
    value: plan.summary.allocated_value,
    cut: plan.items.filter(i => i.cut).length,
    highFull: high.filter(i => !i.cut).length,
    high: high.length
  };
}

async function runCompare() {
  const btn = document.getElementById("compareBtn");
  btn.disabled = true;
  btn.textContent = "Đang tính...";
  try {
    const date = os_.data.date;
    const res = await api("/api/compare", {
      method: "POST",
      body: JSON.stringify({ configA: { ...currentSettings(), date }, configB: { ...settingsB(), date } })
    });
    const a = summarize(res.planA), b = summarize(res.planB);
    const row = (label, va, vb, fmt, lowerIsBetter) => {
      const d = vb - va;
      const cls = d === 0 ? "" : ((d < 0) === lowerIsBetter ? "delta-down" : "delta-up");
      return `<tr><td>${label}</td><td class="num">${fmt(va)}</td><td class="num">${fmt(vb)}</td>
        <td class="num ${cls}">${d === 0 ? "như cũ" : `${d > 0 ? "+" : "−"}${fmt(Math.abs(d))}`}</td></tr>`;
    };
    document.getElementById("compareResult").innerHTML = `
      <div class="table-scroll"><table class="simple-table" style="max-width:720px">
        <thead><tr><th>Kế hoạch ngày ${fmtDate(date)}</th><th class="num">Đang áp dụng</th><th class="num">Thử</th><th class="num">Chênh lệch</th></tr></thead>
        <tbody>
          ${row("Dòng đặt hàng", a.lines, b.lines, v => fmtNum(v), true)}
          ${row("Đơn vị đặt", a.units, b.units, v => fmtNum(v), true)}
          ${row("Giá trị theo giá bán", a.value, b.value, fmtMoney, true)}
          ${row("Mã bị cắt do giới hạn", a.cut, b.cut, v => fmtNum(v), true)}
          ${row(`Mã nguy cơ cao được đặt đủ, trên ${a.high}`, a.highFull, b.highFull, v => fmtNum(v), false)}
        </tbody>
      </table></div>`;
  } catch (e) {
    document.getElementById("compareResult").innerHTML = `<p class="text-danger">Không so sánh được: ${esc(e.message)}</p>`;
  } finally {
    btn.disabled = false;
    btn.textContent = "So với đang áp dụng";
  }
}

async function applyB() {
  const btn = document.getElementById("applyBtn");
  btn.disabled = true;
  const previous = os_.ctx.policy;
  try {
    const res = await api("/api/policy", {
      method: "POST",
      body: JSON.stringify({ ...settingsB(), note: document.getElementById("policyNote").value })
    });
    os_.ctx.policy = res.policy;
    window.DSS.renderContext(document.getElementById("ctxStrip"), os_.ctx);
    renderCurrent();
    showUndo(previous);
  } catch (e) {
    showToast(`Chưa áp dụng được: ${e.message}`);
  } finally {
    btn.disabled = false;
  }
}

/* Applying is reversible: offer undo instead of a confirmation step. */
function showUndo(previous) {
  const box = document.getElementById("applyBox");
  box.querySelector(".undo-line")?.remove();
  const line = document.createElement("p");
  line.className = "undo-line";
  line.style.margin = "0";
  line.innerHTML = `Đã áp dụng: ${esc(policyText(os_.ctx.policy))}. <button class="evidence-btn" type="button">Hoàn tác</button>`;
  line.querySelector("button").addEventListener("click", async () => {
    const settings = previous ? previous.settings : DEFAULT_SETTINGS;
    const res = await api("/api/policy", { method: "POST", body: JSON.stringify({ ...settings, note: "Hoàn tác" }) });
    os_.ctx.policy = res.policy;
    window.DSS.renderContext(document.getElementById("ctxStrip"), os_.ctx);
    renderCurrent();
    fillB(currentSettings());
    line.textContent = "Đã trả lại chính sách trước.";
  });
  box.appendChild(line);
}

function renderReliability(ev) {
  const el = document.getElementById("reliability");
  if (!ev) {
    el.innerHTML = `<p class="muted">Chưa có kết quả kiểm định. Chạy inventory-mms backtest và đặt MMS_EVALUATION_PATH.</p>`;
    return;
  }
  const a = ev.aggregate;
  const baseline = a.precision_at_k / a.lift;
  el.innerHTML = `
    <div class="figures">
      <div class="figure"><b>${fmtPct(a.precision_at_k)}</b><span>mã trong 50 mã đầu thiếu thật</span></div>
      <div class="figure"><b>${fmtPct(baseline)}</b><span>nếu chọn ngẫu nhiên 50 mã</span></div>
      <div class="figure"><b>${fmtPct(a.recall_at_k)}</b><span>tổng số ca thiếu nằm trong 50 mã đầu</span></div>
    </div>
    <div class="split mt-16">
      <div class="role-chart">${window.DSSCharts.precision(ev.per_date, baseline)}</div>
      <ul style="margin:0;padding-left:18px;display:grid;gap:6px">
        <li>Cứ 4 mã đứng đầu danh sách thì khoảng 3 mã thiếu thật trong 14 ngày sau, nên danh sách đáng xem trước.</li>
        <li>50 mã đầu chỉ chứa ${fmtPct(a.recall_at_k)} số ca thiếu. Người đặt hàng vẫn nên xem các mã nguy cơ trung bình, và nhân viên quầy vẫn báo khi thấy kệ trống.</li>
        <li>Nếu tỷ lệ đúng giảm nhiều tuần liền, cần huấn luyện lại mô hình.</li>
      </ul>
    </div>`;
}

function renderActivity(d) {
  document.getElementById("sessionsTable").innerHTML = d.sessions.length
    ? `<thead><tr><th>Ngày</th><th>Người lập</th><th class="num">Dòng duyệt</th></tr></thead>
       <tbody>${d.sessions.map(s => `<tr><td>${fmtDate(s.analysis_date)}</td><td>${esc(s.created_by || "không rõ")}</td>
         <td class="num">${fmtNum(s.approved)}</td></tr>`).join("")}</tbody>`
    : `<tbody><tr><td class="empty-note">Chưa có kế hoạch nào được lưu.</td></tr></tbody>`;
  document.getElementById("transfersTable").innerHTML = d.transfers.length
    ? `<thead><tr><th>Thuốc</th><th class="num">Đã chuyển</th><th class="num">Gợi ý</th><th>Người chuyển</th></tr></thead>
       <tbody>${d.transfers.map(t => `<tr><td>${esc(t.product_name || t.sku_id)}<span class="sub">ngày ${fmtDate(t.analysis_date)}</span></td>
         <td class="num">${fmtNum(t.quantity)}</td><td class="num">${t.suggested == null ? "–" : fmtNum(t.suggested)}</td><td>${esc(t.created_by)}</td></tr>`).join("")}</tbody>`
    : `<tbody><tr><td class="empty-note">Chưa có lượt chuyển nào.</td></tr></tbody>`;
}

async function load() {
  const date = document.getElementById("ownerDate").value;
  try {
    os_.data = await api(`/api/owner/overview?date=${date}`);
  } catch (e) {
    document.getElementById("ownerKpis").innerHTML = `<p class="text-danger">Không tải được số liệu: ${esc(e.message)}. Đổi ngày hoặc tải lại trang để thử lại.</p>`;
    return;
  }
  renderFigures(os_.data);
  renderAbc(os_.data);
  renderSimulation(os_.data.simulation);
  renderCurrent();
  renderReliability(os_.data.evaluation);
  renderActivity(os_.data);
  document.getElementById("compareResult").innerHTML = "";
}

function initEvents() {
  document.getElementById("ownerDate").addEventListener("change", load);
  document.getElementById("bPolicy").addEventListener("change", toggleBFields);
  document.getElementById("compareBtn").addEventListener("click", runCompare);
  document.getElementById("applyBtn").addEventListener("click", applyB);
  document.getElementById("policyList").addEventListener("click", e => {
    const row = e.target.closest("[data-sim]");
    if (!row) return;
    os_.chosenSim = row.dataset.sim;
    renderSimulation(os_.data.simulation);
    fillB({ ...currentSettings(), ...simToSettings(os_.chosenSim) });
    runCompare();
  });
}

async function boot() {
  initEvents();
  await window.DSS.mountUser(document.getElementById("userSlot"));
  os_.ctx = await api("/api/context");
  window.DSS.renderContext(document.getElementById("ctxStrip"), os_.ctx);
  window.DSS.renderGuide(document.getElementById("guideSlot"), "owner", os_.ctx);
  const meta = await api("/api/meta");
  const dateInput = document.getElementById("ownerDate");
  dateInput.min = meta.min_date;
  dateInput.max = meta.max_date;
  dateInput.value = meta.max_date;
  fillB(currentSettings());
  await load();
}

boot().catch(e => {
  document.getElementById("ownerKpis").innerHTML = `<p class="text-danger">Không tải được dữ liệu: ${esc(e.message)}. Tải lại trang để thử lại.</p>`;
});
