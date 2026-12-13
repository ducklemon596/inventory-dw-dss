/* Owner: today's risk picture, policy trade-off on past data, trying a policy on this week's
   plan, model reliability and what the team did. Applying a policy hands it to the purchaser. */
const {
  api,
  esc,
  fmtNum,
  fmtMoney,
  fmtDate,
  fmtPct,
  riskLevel,
  showToast,
  policyText,
} = window.DSS;

const os_ = { ctx: null, data: null, chosenSim: null, trialVersion: 0, tested: null, loadVersion: 0, comparisonVersion: 0, trials: new Map() };

const DEFAULT_SETTINGS = {
  policy: "service_level",
  serviceLevel: 95,
  abcService: false,
  reviewDays: 7,
  leadDays: 2,
  coverageDays: 14,
  profile: "RevenueAtRisk",
  unitBudget: 0,
  pstar: 0.3,
  topK: 50,
};

function simLabel(code) {
  if (code === "service:abc") return "Theo nhóm hàng";
  const [kind, v] = code.split(":");
  return kind === "coverage"
    ? `Đủ bán ${v} ngày`
    : `Mức phục vụ ${Math.round(Number(v) * 100)}%`;
}

function simToSettings(code) {
  if (code === "service:abc")
    return { policy: "service_level", abcService: true, serviceLevel: 95 };
  const [kind, v] = code.split(":");
  return kind === "coverage"
    ? { policy: "coverage", coverageDays: Number(v) }
    : {
        policy: "service_level",
        serviceLevel: Math.round(Number(v) * 100),
        abcService: false,
      };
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
    profile: document.getElementById("bProfile").value,
  };
}

function renderFigures(d) {
  const k = d.kpis;
  document.getElementById("ownerKpis").innerHTML = [
    window.DSS.metricCard(
      "Doanh thu có thể mất",
      fmtMoney(k.revenueAtRisk),
      `Ước tính trong ${d.horizonDays} ngày`,
      "chart",
      true,
    ),
    window.DSS.metricCard(
      "Nguy cơ thiếu cao",
      fmtNum(k.highRisk),
      `mã trên ${fmtNum(k.active)} mã đang bán`,
      "clipboard",
    ),
    window.DSS.metricCard(
      "Quầy đang trống",
      fmtNum(k.shelfEmpty),
      "mã cần được chú ý",
      "box",
    ),
    window.DSS.metricCard(
      "Giá trị hàng tồn",
      fmtMoney(k.stockValue),
      "Tham khảo theo giá bán",
      "check",
    ),
  ].join("");
}

function renderAbc(d) {
  const rows = ["A", "B", "C"].map((c) => ({ c, ...d.byAbc[c] }));
  document.getElementById("abcTable").innerHTML = `
    <thead><tr><th>Nhóm</th><th class="num">Số mã</th><th class="num">Nguy cơ cao</th><th class="num">Tồn</th><th class="num">Có thể mất</th></tr></thead>
    <tbody>${rows
      .map(
        (r) => `
      <tr>
        <td>Nhóm ${r.c}</td>
        <td class="num">${fmtNum(r.skus)}</td>
        <td class="num">${fmtNum(r.highRisk)}</td>
        <td class="num">${fmtMoney(r.stockValue)}</td>
        <td class="num"><strong>${fmtMoney(r.revenueAtRisk)}</strong></td>
      </tr>`,
      )
      .join("")}</tbody>`;
  document.getElementById("topTable").innerHTML = `
    <thead><tr><th>Thuốc</th><th class="num">Nguy cơ</th><th class="num">Đủ bán</th><th class="num">Có thể mất</th></tr></thead>
    <tbody>${d.topRevenueAtRisk
      .map((r) => {
        const lvl = riskLevel(r.risk);
        return `<tr>
        <td><button class="evidence-btn" data-owner-sku="${esc(r.sku)}">${esc(r.name)}</button><span class="sub">nhóm ${esc(r.abc)}</span><div data-owner-meter="${esc(r.sku)}"><span class="sub">Đang tải tồn…</span></div></td>
        <td class="num ${lvl.cls}">${fmtNum(r.risk * 100)}</td>
        <td class="num">${r.dos === null ? "–" : `${fmtNum(r.dos, 1)} ngày`}</td>
        <td class="num">${fmtMoney(r.revenueAtRisk)}</td>
      </tr>`;
      })
      .join("")}</tbody>`;
  // Existing plan API contains the snapshot's exact shelf/store/unit/demand values.
  // Avoid deriving current stock from the historical chart or the risk score.
  api("/api/plan", {
    method: "POST",
    body: JSON.stringify({
      ...currentSettings(),
      date: d.date,
      pstar: 0,
      topK: d.kpis.active,
      unitBudget: 0,
    }),
  })
    .then((plan) => {
      if (os_.data !== d) return;
      os_.stockItems = new Map(plan.items.map((item) => [item.sku, item]));
      document.querySelectorAll("[data-owner-meter]").forEach((el) => {
        const item = os_.stockItems.get(el.dataset.ownerMeter);
        el.innerHTML = item
          ? window.DSS.stockMeter(
              item.dispensary,
              item.storeroom,
              item.ma90,
              d.horizonDays,
              item.unit,
            )
          : '<span class="sub">Chưa có dữ liệu tồn chi tiết.</span>';
      });
    })
    .catch(() => {
      if (os_.data === d)
        document
          .querySelectorAll("[data-owner-meter]")
          .forEach((el) => (el.textContent = "Không tải được tồn chi tiết."));
    });
}

function renderSimulation(sim) {
  const list = document.getElementById("policyList");
  const detail = document.getElementById("policyDetail");
  if (!sim?.policies?.length) {
    document.getElementById("simLead").textContent = "";
    list.innerHTML = `<p class="muted">Chưa có báo cáo mô phỏng để đối chiếu. Bạn vẫn có thể thử chính sách trên kế hoạch ngày đã chọn.</p>`;
    detail.textContent = "";
    return;
  }
  document.getElementById("simLead").textContent =
    `Mỗi chính sách được chạy lại trên lượng bán thật của ${fmtNum(sim.products)} mã trong nửa năm qua, đặt hàng mỗi ${sim.review_days} ngày, hàng về sau ${sim.lead_time_days} ngày. Bấm một dòng để thử trên ngày đã chọn, ưu tiên theo ${window.DSS.priorityLabel(currentSettings().profile)}.`;
  const policies = sim.policies.map((p) => ({
    ...p,
    label: simLabel(p.policy),
  }));
  if (!policies.some((p) => p.policy === os_.chosenSim)) {
    const cur = currentSettings();
    const match = policies.find((p) => {
      const s = simToSettings(p.policy);
      return (
        s.policy === cur.policy &&
        (s.policy === "coverage"
          ? s.coverageDays === cur.coverageDays
          : s.abcService
            ? cur.abcService
            : !cur.abcService && s.serviceLevel === cur.serviceLevel)
      );
    });
    os_.chosenSim = (match || policies[0]).policy;
  }
  list.innerHTML = `
    <div class="policy-row head" role="presentation"><span>Chính sách</span><span class="num">Khách mua được</span><span class="num">Ngày quầy trống</span><span class="num">Tồn bình quân</span></div>
    ${policies
      .map(
        (p) => `
      <button class="policy-row" type="button" data-sim="${esc(p.policy)}" aria-pressed="${p.policy === os_.chosenSim}">
        <span>${esc(p.label)}</span>
        <span class="num">${fmtPct(p.fill_rate, 1)}</span>
        <span class="num">${fmtPct(p.stockout_day_share, 1)}</span>
        <span class="num">${fmtMoney(p.avg_inventory_value)}</span>
      </button>`,
      )
      .join("")}
    ${sim.recorded ? `<div class="policy-row head" role="presentation" style="font-weight:400"><span>Cách đã làm thực tế</span><span class="num">–</span><span class="num">${fmtPct(sim.recorded.stockout_day_share, 1)}</span><span class="num">${fmtMoney(sim.recorded.avg_inventory_value)}</span></div>` : ""}`;
  const p = policies.find((x) => x.policy === os_.chosenSim);
  const rec = sim.recorded;
  detail.innerHTML = rec
    ? `<strong>${esc(p.label)}</strong> so với cách đã làm: tồn kho ${p.avg_inventory_value < rec.avg_inventory_value ? "giảm" : "tăng"} ${fmtMoney(Math.abs(rec.avg_inventory_value - p.avg_inventory_value))}, ngày quầy trống ${p.stockout_day_share < rec.stockout_day_share ? "giảm" : "tăng"} ${fmtNum(Math.abs(rec.stockout_day_share - p.stockout_day_share) * 100, 1)} điểm phần trăm.
       <span class="sub">Mô phỏng dùng lượng bán đã ghi nhận, nên không tính được khách bỏ về khi quầy trống.</span>`
    : "";
}

function fillB(s) {
  document.getElementById("bPolicy").value = s.policy;
  if (s.serviceLevel)
    document.getElementById("bService").value = s.serviceLevel;
  if (s.abcService !== undefined)
    document.getElementById("bAbc").value = String(!!s.abcService);
  if (s.coverageDays)
    document.getElementById("bCoverage").value = s.coverageDays;
  if (s.unitBudget !== undefined)
    document.getElementById("bBudget").value = s.unitBudget;
  if (s.profile) document.getElementById("bProfile").value = s.profile;
  toggleBFields();
}

function toggleBFields() {
  const policy = document.getElementById("bPolicy").value;
  document
    .querySelectorAll("[data-for]")
    .forEach((el) => {
      const inactive = el.dataset.for !== policy;
      el.classList.toggle("hidden", inactive);
      el.querySelector("input, select").disabled = inactive;
    });
}

function renderCurrent() {
  document.getElementById("overviewPolicy").textContent =
    `Đang áp dụng: ${policyText({ settings: currentSettings() })}.`;
  document.getElementById("currentPolicy").textContent =
    `Đang áp dụng: ${policyText(os_.ctx.policy)}.`;
  document.getElementById("trialBaseline").textContent =
    `Chính sách hiện hành: ${policyText({settings: currentSettings()})}.`;
  const p = os_.ctx.policy;
  document.getElementById("policyAttribution").textContent = p
    ? `Áp dụng bởi ${p.created_by} ngày ${fmtDate(p.created_at)}.${p.note ? " " + p.note : ""}`
    : "Chưa áp dụng chính sách riêng. Đang dùng mặc định.";
}

function summarize(plan) {
  const high = plan.items.filter((i) => i.risk >= 0.6);
  return {
    lines: plan.summary.order_lines,
    units: plan.summary.units_allocated,
    value: plan.summary.allocated_value,
    cut: plan.items.filter((i) => i.cut).length,
    highFull: high.filter((i) => !i.cut).length,
    high: high.length,
  };
}

function clearTrial(message = "") {
  os_.trialVersion++;
  os_.tested = null;
  os_.trialResult = null;
  if (os_.panelSource === "trial") closeOwnerPanel();
  document.getElementById("compareResult").replaceChildren();
  document.getElementById("applyBox").hidden = true;
  document.getElementById("trialStatus").textContent = message;
  const btn = document.getElementById("compareBtn");
  btn.disabled = !os_.data;
  btn.textContent = "Chạy thử chính sách";
}

function policyChoices() {
  const choices = new Map([["current", { label: `Đang áp dụng · ${policyText({ settings: currentSettings() })}`, settings: currentSettings() }]]);
  const codes = new Set(["service:0.95", "service:0.98", "service:abc", "coverage:7", "coverage:14", "coverage:21"]);
  os_.data?.simulation?.policies?.forEach((p) => codes.add(p.policy));
  codes.forEach((code) => {
    const settings = { ...currentSettings(), ...simToSettings(code) };
    choices.set(code, { label: policyText({ settings }), settings });
  });
  os_.trials.forEach((trial, key) => choices.set(key, trial));
  return choices;
}

function refreshPolicyChoices() {
  const choices = policyChoices();
  ["policyCompareA", "policyCompareB"].forEach((id) => {
    const select = document.getElementById(id);
    const previous = select.value;
    select.replaceChildren(...[...choices].map(([key, choice]) => new Option(choice.label, key)));
    select.value = choices.has(previous) ? previous : id === "policyCompareA" ? "current" : "coverage:14";
  });
}

function clearComparison(message = "") {
  os_.comparisonVersion++;
  document.getElementById("policyComparisonResult").replaceChildren();
  document.getElementById("policyCompareStatus").textContent = message;
  const button = document.getElementById("policyCompareBtn");
  button.disabled = !os_.data;
  button.textContent = "So sánh hai chính sách";
}

async function runTrial() {
  if (!os_.data || !document.getElementById("trialForm").reportValidity()) return;
  clearTrial("Đang chạy chính sách mới…");
  const version = os_.trialVersion;
  const proposed = settingsB();
  const date = os_.data.date;
  const button = document.getElementById("compareBtn");
  button.disabled = true;
  button.textContent = "Đang tính…";
  try {
    const plan = await api("/api/plan", {
      method: "POST", body: JSON.stringify({ ...proposed, date }),
    });
    if (version !== os_.trialVersion) return;
    const summary = summarize(plan);
    const rows = plan.items.map((item) => `<tr>
      <td>${fmtNum(item.rank)}</td>
      <td><button class="evidence-btn" type="button" data-trial-sku="${esc(item.sku)}" aria-haspopup="dialog">${esc(item.name)}</button><span class="sub">${esc(item.sku)} · nhóm ${esc(item.abc)} · ${esc(item.unit)}</span></td>
      <td>${fmtNum(item.risk * 100, 1)}/100</td>
      <td>${window.DSS.stockMeter(item.dispensary, item.storeroom, item.ma90, proposed.policy === "coverage" ? proposed.coverageDays : proposed.reviewDays + proposed.leadDays, item.unit)}</td>
      <td class="num">${fmtNum(item.ma90, 2)}</td>
      <td class="num">${item.dos >= 999 ? "Chưa đủ dữ liệu" : fmtNum(item.dos, 1)}</td>
      <td class="num">${fmtNum(item.targetLevel)}</td>
      <td class="num">${fmtNum(item.suggested)}</td>
      <td class="num"><strong>${fmtNum(item.allocated)}</strong>${item.cut ? '<span class="sub text-warn">Bị giới hạn</span>' : ""}</td>
      <td class="num">${fmtMoney(item.allocated * item.unitPrice)}</td>
    </tr>`).join("");
    document.getElementById("compareResult").innerHTML = `
      <h3>Kết quả chính sách mới · ${fmtDate(date)}</h3>
      <p>${esc(policyText({ settings: proposed }))} · ${plan.items.length} mã trong danh sách, từ ${fmtNum(plan.candidates)} mã ứng viên.</p>
      <div class="comparison-metrics">
        ${window.DSS.metricCard("Dòng đặt hàng", fmtNum(summary.lines), "dòng được phân bổ hàng", "clipboard")}
        ${window.DSS.metricCard("Tổng lượng đặt", fmtNum(summary.units), "đơn vị tồn kho", "box")}
        ${window.DSS.metricCard("Giá trị theo giá bán", fmtMoney(summary.value), "giá trị phân bổ", "chart")}
        ${window.DSS.metricCard("Mã bị giới hạn", fmtNum(summary.cut), "phân bổ thấp hơn đề xuất", "info")}
      </div>
      <h3 class="mt-16">Toàn bộ danh sách đề xuất (${plan.items.length} mã)</h3>
      <div class="table-scroll"><table class="simple-table" id="trialTable">
        <thead><tr><th>Hạng</th><th>Thuốc</th><th>Nguy cơ</th><th>Tồn quầy / kho sau</th><th>Bán/ngày</th><th>Đủ bán (ngày)</th><th>Tồn mục tiêu</th><th>Nên đặt</th><th>Phân bổ</th><th>Giá trị</th></tr></thead>
        <tbody>${rows || '<tr><td colspan="10">Không có mã nào trong danh sách với thông số này.</td></tr>'}</tbody></table></div>`;
    os_.tested = proposed;
    os_.trialResult = { items: plan.items, date, settings: proposed };
    const key = `trial-${os_.trials.size + 1}`;
    os_.trials.set(key, { label: `Lần thử ${os_.trials.size + 1} · ${policyText({ settings: proposed })}`, settings: proposed });
    refreshPolicyChoices();
    document.getElementById("policyCompareB").value = key;
    clearComparison();
    document.getElementById("applyBox").hidden = false;
    document.getElementById("trialStatus").textContent = "Đã chạy xong. Chọn lần thử này trong tab So sánh hai chính sách để đối chiếu.";
  } catch (error) {
    if (version === os_.trialVersion)
      document.getElementById("trialStatus").textContent = `Không chạy được chính sách: ${error.message}`;
  } finally {
    if (version === os_.trialVersion) {
      button.disabled = false;
      button.textContent = "Chạy thử chính sách";
    }
  }
}

async function comparePolicies() {
  if (!os_.data) return;
  clearComparison("Đang so sánh hai chính sách…");
  const version = os_.comparisonVersion;
  const catalog = policyChoices();
  const choiceA = catalog.get(document.getElementById("policyCompareA").value);
  const choiceB = catalog.get(document.getElementById("policyCompareB").value);
  if (!choiceA || !choiceB) return;
  const btn = document.getElementById("policyCompareBtn");
  btn.disabled = true;
  btn.textContent = "Đang tính...";
  try {
    const date = os_.data.date;
    const res = await api("/api/compare", {
      method: "POST",
      body: JSON.stringify({
        configA: { ...choiceA.settings, date },
        configB: { ...choiceB.settings, date },
      }),
    });
    if (version !== os_.comparisonVersion) return;
    const a = summarize(res.planA),
      b = summarize(res.planB);
    const row = (label, va, vb, fmt, lowerIsBetter) => {
      const d = vb - va;
      const cls =
        d === 0 ? "" : d < 0 === lowerIsBetter ? "delta-down" : "delta-up";
      return `<tr><td>${label}</td><td class="num">${fmt(va)}</td><td class="num">${fmt(vb)}</td>
        <td class="num ${cls}">${d === 0 ? "như cũ" : `${d > 0 ? "+" : "−"}${fmt(Math.abs(d))}`}</td></tr>`;
    };
    document.getElementById("policyComparisonResult").innerHTML = `
      <div class="table-scroll"><table class="simple-table" style="max-width:720px">
        <thead><tr><th>Kế hoạch ngày ${fmtDate(date)}</th><th class="num">A · ${esc(choiceA.label)}</th><th class="num">B · ${esc(choiceB.label)}</th><th class="num">Chênh lệch</th></tr></thead>
        <tbody>
          ${row("Dòng đặt hàng", a.lines, b.lines, (v) => fmtNum(v), true)}
          ${row("Đơn vị đặt", a.units, b.units, (v) => fmtNum(v), true)}
          ${row("Giá trị theo giá bán", a.value, b.value, fmtMoney, true)}
          ${row("Mã bị cắt do giới hạn", a.cut, b.cut, (v) => fmtNum(v), true)}
          ${row("Mã nguy cơ cao được đặt đủ", a.highFull, b.highFull, (v) => fmtNum(v), false)}
        </tbody>
      </table></div>`;
    const mapA = new Map(res.planA.items.map((i) => [i.sku, i])),
      mapB = new Map(res.planB.items.map((i) => [i.sku, i]));
    const changes = [
      [
        "Được thêm",
        res.planB.items.filter(
          (i) => i.allocated > 0 && !(mapA.get(i.sku)?.allocated > 0),
        ),
      ],
      [
        "Bị loại",
        res.planA.items.filter(
          (i) => i.allocated > 0 && !(mapB.get(i.sku)?.allocated > 0),
        ),
      ],
    ];
    document.getElementById("policyComparisonResult").innerHTML +=
      `<div class="split mt-16">${changes.map(([title, rows]) => `<div><h3>${title} (${rows.length})</h3>${rows.length ? rows.map((r) => `<p>${esc(r.name)} · ${r.allocated} ${esc(r.unit)}</p>`).join("") : '<p class="muted">Không có mã.</p>'}</div>`).join("")}</div>`;
    const byA = mapA;
    const byB = mapB;
    const skus = [...new Set([...byA.keys(), ...byB.keys()])];
    document.getElementById("policyComparisonResult").innerHTML += `
      <h3 class="mt-16">Toàn bộ sản phẩm (${skus.length} mã)</h3>
      <div class="table-scroll"><table class="simple-table"><thead><tr><th>Thuốc</th><th>Đơn vị</th><th class="num">Phân bổ A</th><th class="num">Phân bổ B</th><th class="num">B − A</th></tr></thead><tbody>${skus.map((sku) => {
        const item = byA.get(sku) || byB.get(sku);
        const qa = byA.get(sku)?.allocated || 0;
        const qb = byB.get(sku)?.allocated || 0;
        return `<tr><td>${esc(item.name)}<span class="sub">${esc(sku)}</span></td><td>${esc(item.unit)}</td><td class="num">${fmtNum(qa)}</td><td class="num">${fmtNum(qb)}</td><td class="num">${qb > qa ? "+" : ""}${fmtNum(qb - qa)}</td></tr>`;
      }).join("")}</tbody></table></div>`;

    document.getElementById("policyCompareStatus").textContent = `Kết quả chạy thử ngày ${fmtDate(date)}. Chính sách hiện hành vẫn đang được sử dụng.`;
  } catch (e) {
    if (version !== os_.comparisonVersion) return;
    document.getElementById("policyCompareStatus").textContent = "So sánh chưa thành công.";
    document.getElementById("policyComparisonResult").innerHTML =
      `<p class="text-danger">Không so sánh được: ${esc(e.message)}</p>`;
  } finally {
    if (version === os_.comparisonVersion) {
      btn.disabled = false;
      btn.textContent = "So sánh hai chính sách";
    }
  }
}

async function applyB() {
  const proposed = os_.tested;
  if (!proposed) return;
  if (
    !(await window.DSS.confirmAction(
      "Áp dụng chính sách?",
      `Chính sách này sẽ thành mặc định trên trang người đặt hàng: ${policyText({ settings: proposed })}.`,
      "Áp dụng",
    ))
  )
    return;
  if (proposed !== os_.tested) return;
  const btn = document.getElementById("applyBtn");
  btn.disabled = true;
  const previous = os_.ctx.policy;
  try {
    const res = await api("/api/policy", {
      method: "POST",
      body: JSON.stringify({
        ...proposed,
        note: document.getElementById("policyNote").value,
      }),
    });
    os_.ctx.policy = res.policy;
    window.DSS.renderContext(document.getElementById("ctxStrip"), os_.ctx);
    renderCurrent();
    refreshPolicyChoices();
    clearComparison();
    clearTrial();
    showUndo(previous);
  } catch (e) {
    showToast(`Chưa áp dụng được: ${e.message}`);
  } finally {
    btn.disabled = false;
  }
}

function showUndo(previous) {
  const box = document.getElementById("policyFeedback");
  box.querySelector(".undo-line")?.remove();
  const line = document.createElement("p");
  line.className = "undo-line";
  line.style.margin = "0";
  line.innerHTML = `Đã áp dụng: ${esc(policyText(os_.ctx.policy))}. <button class="evidence-btn" type="button">Hoàn tác</button>`;
  line.querySelector("button").addEventListener("click", async () => {
    const settings = previous ? previous.settings : DEFAULT_SETTINGS;
    const res = await api("/api/policy", {
      method: "POST",
      body: JSON.stringify({ ...settings, note: "Hoàn tác" }),
    });
    os_.ctx.policy = res.policy;
    window.DSS.renderContext(document.getElementById("ctxStrip"), os_.ctx);
    renderCurrent();
    fillB(currentSettings());
    refreshPolicyChoices();
    clearComparison();
    clearTrial();
    line.textContent = "Đã trả lại chính sách trước.";
  });
  box.appendChild(line);
}

function renderReliability(ev) {
  const el = document.getElementById("reliability");
  document.getElementById("reliabilitySummary").textContent = ev
    ? `Trung bình ${fmtNum(ev.aggregate.precision_at_k * 50, 1)} trong 50 mã được cảnh báo nặng nhất thực sự thiếu hàng.`
    : "Chưa có báo cáo kiểm định cho mô hình hiện tại.";
  if (!ev) {
    el.innerHTML = `<p class="muted">Chưa có báo cáo kiểm định. Chưa thể kết luận độ tin cậy của cảnh báo.</p>`;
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
        <li>Trong 50 mã đứng đầu mỗi tuần, trung bình ${fmtNum(a.precision_at_k * 50, 1)} mã thiếu thật trong ${os_.data.horizonDays} ngày sau; gấp ${fmtNum(a.lift, 1)} lần chọn ngẫu nhiên.</li>
        <li>50 mã đầu chỉ chứa ${fmtPct(a.recall_at_k)} số ca thiếu. Người đặt hàng vẫn nên xem các mã nguy cơ trung bình, và nhân viên quầy vẫn báo khi thấy kệ trống.</li>
        <li>Nếu tỷ lệ đúng giảm nhiều tuần liền, cần huấn luyện lại mô hình.</li>
      </ul>
    </div><details class="technical section"><summary>Chi tiết kỹ thuật</summary><p>Precision@K: ${fmtPct(a.precision_at_k)} · Lift: ${fmtNum(a.lift, 2)} · ROC-AUC: ${a.roc_auc == null ? "chưa có" : fmtNum(a.roc_auc, 3)}</p></details>`;
}

function renderActivity(source) {
  const filter = document.getElementById("activityDate").value;
  const d = {
    ...source,
    sessions: source.sessions.filter(
      (s) => !filter || s.analysis_date === filter,
    ),
    transfers: source.transfers.filter(
      (t) => !filter || t.analysis_date === filter,
    ),
  };
  document.getElementById("sessionsTable").innerHTML = d.sessions.length
    ? `<thead><tr><th>Ngày</th><th>Người lập</th><th class="num">Dòng duyệt</th></tr></thead>
       <tbody>${d.sessions
         .map(
           (
             s,
           ) => `<tr><td>${fmtDate(s.analysis_date)}</td><td>${esc(s.created_by || "không rõ")}</td>
         <td class="num">${fmtNum(s.approved)}</td></tr>`,
         )
         .join("")}</tbody>`
    : `<tbody><tr><td class="empty-note">Chưa có kế hoạch nào được lưu.</td></tr></tbody>`;
  document.getElementById("transfersTable").innerHTML = d.transfers.length
    ? `<thead><tr><th>Thuốc</th><th class="num">Đã chuyển</th><th class="num">Gợi ý</th><th>Người chuyển</th></tr></thead>
       <tbody>${d.transfers
         .map(
           (
             t,
           ) => `<tr><td>${esc(t.product_name || t.sku_id)}<span class="sub">ngày ${fmtDate(t.analysis_date)}</span></td>
         <td class="num">${fmtNum(t.quantity)}</td><td class="num">${t.suggested == null ? "–" : fmtNum(t.suggested)}</td><td>${esc(t.created_by)}</td></tr>`,
         )
         .join("")}</tbody>`
    : `<tbody><tr><td class="empty-note">Chưa có lượt chuyển nào.</td></tr></tbody>`;
}

async function load() {
  const date = document.getElementById("ownerDate").value;
  const version = ++os_.loadVersion;
  os_.data = null;
  clearTrial("Đang tải dữ liệu ngày đã chọn…");
  clearComparison("Đang tải dữ liệu ngày đã chọn…");
  try {
    const data = await api(`/api/owner/overview?date=${date}`);
    if (version !== os_.loadVersion) return;
    os_.data = data;
  } catch (e) {
    if (version !== os_.loadVersion) return;
    clearTrial("Không tải được dữ liệu để chạy thử. Hãy chọn lại ngày hoặc tải lại trang.");
    document.getElementById("ownerKpis").innerHTML =
      `<p class="text-danger">Không tải được số liệu: ${esc(e.message)}. Đổi ngày hoặc tải lại trang để thử lại.</p>`;
    return;
  }
  renderFigures(os_.data);
  renderAbc(os_.data);
  renderSimulation(os_.data.simulation);
  renderCurrent();
  renderReliability(os_.data.evaluation);
  renderActivity(os_.data);
  clearTrial();
  refreshPolicyChoices();
  clearComparison();
}

function initEvents() {
  document.getElementById("compareResult").addEventListener("click", (event) => {
    const button = event.target.closest("[data-trial-sku]");
    if (button) openOwnerPanel(button.dataset.trialSku, "trial");
  });
  document.getElementById("ownerDate").addEventListener("change", load);
  document.getElementById("bPolicy").addEventListener("change", toggleBFields);
  document.getElementById("policyCompareForm").addEventListener("submit", (event) => {
    event.preventDefault();
    comparePolicies();
  });
  document.getElementById("policyCompareForm").addEventListener("change", () => clearComparison());
  const form = document.getElementById("trialForm");
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    runTrial();
  });
  form.addEventListener("input", () => {
    clearTrial("Bấm Chạy thử chính sách để xem kết quả với thông số mới.");
  });
  document.getElementById("applyBtn").addEventListener("click", applyB);
  document.getElementById("policyList").addEventListener("click", (e) => {
    const row = e.target.closest("[data-sim]");
    if (!row || !os_.data) return;
    os_.chosenSim = row.dataset.sim;
    renderSimulation(os_.data.simulation);
    fillB({ ...currentSettings(), ...simToSettings(os_.chosenSim) });
    location.hash = "policy-test";
    runTrial();
  });
}

async function boot() {
  document.querySelectorAll('[data-view="policy"], [data-parent-tab="policy"]').forEach((view) => {
    const nav = document.createElement("nav");
    nav.className = "policy-tabs";
    nav.setAttribute("aria-label", "Chính sách đặt hàng");
    nav.innerHTML = [["policy", "Đang áp dụng"], ["policy-test", "Thử chính sách mới"], ["policy-compare", "So sánh hai chính sách"]].map(([key, label]) => `<a class="btn btn-secondary" href="#${key}" ${view.dataset.view === key ? 'aria-current="page"' : ""}>${label}</a>`).join("");
    view.prepend(nav);
  });
  initEvents();
  window.DSS.bindTabs(
    "[data-owner-tab]",
    "[data-owner-view]",
    "data-owner-tab",
    "overview",
  );
  document.getElementById("ownerKpis").innerHTML =
    '<span class="skeleton" aria-label="Đang tải số liệu"></span>';
  document.getElementById("activityDate").onchange = () => {
    if (os_.data) renderActivity(os_.data);
  };
  document.getElementById("topTable").addEventListener("click", (e) => {
    const b = e.target.closest("[data-owner-sku]");
    if (b) openOwnerPanel(b.dataset.ownerSku);
  });
  document
    .getElementById("ownerPanelBackdrop")
    .addEventListener("click", (e) => {
      if (e.target.id === "ownerPanelBackdrop") closeOwnerPanel();
    });
  await window.DSS.mountUser(document.getElementById("userSlot"));
  os_.ctx = await api("/api/context");
  window.DSS.renderContext(document.getElementById("ctxStrip"), os_.ctx);
  const meta = await api("/api/meta");
  const dateInput = document.getElementById("ownerDate");
  dateInput.min = meta.min_date;
  dateInput.max = meta.max_date;
  dateInput.value = meta.max_date;
  fillB(currentSettings());
  await load();
}

boot().catch((e) => {
  clearTrial(`Không thể chuẩn bị dữ liệu chạy thử: ${e.message}`);
  document.getElementById("ownerKpis").innerHTML =
    `<p class="text-danger">Không tải được dữ liệu: ${esc(e.message)}. Tải lại trang để thử lại.</p>`;
});

function closeOwnerPanel() {
  document.getElementById("ownerPanelBackdrop").classList.add("hidden");
  os_.panelSku = null;
  os_.panelSource = null;
  os_.panelRequest = null;
  os_.releasePanel?.();
  os_.releasePanel = null;
}

function modelAnalysis(item, settings, items) {
  const unit = esc(item.unit);
  const coverage = settings.policy === "coverage";
  const days = coverage ? settings.coverageDays : settings.reviewDays + settings.leadDays;
  const priority = window.DSS.priorityLabel(settings.profile);
  const earlier = items.slice(0, items.findIndex((row) => row.sku === item.sku));
  const used = earlier.reduce((sum, row) => sum + row.allocated, 0);
  const limited = settings.unitBudget > 0;
  const remaining = Math.max(0, settings.unitBudget - used);
  const fact = (label, value) => `<div><dt>${label}</dt><dd>${value}</dd></div>`;
  return `<section class="model-analysis" aria-labelledby="modelAnalysisHeading">
    <h3 id="modelAnalysisHeading">Từ dữ liệu đến lượng đặt</h3>
    <p class="model-policy">${esc(policyText({ settings }))}</p>
    <ol class="model-analysis-steps">
      <li>
        <span class="model-step-label">MB1 · Nhu cầu bán</span>
        <h4>Cần bao nhiêu hàng trong kỳ?</h4>
        <p>Lấy lượng bán trung bình mỗi ngày trong 90 ngày gần nhất để ước tính nhu cầu.</p>
        <dl class="model-facts">
          ${fact("Bán trung bình", `${fmtNum(item.ma90, 2)} ${unit}/ngày`)}
          ${fact("Kỳ tính nhu cầu", coverage ? `${fmtNum(days)} ngày đủ bán` : `${fmtNum(settings.reviewDays)} ngày đặt mỗi đợt + ${fmtNum(settings.leadDays)} ngày hàng về`)}
          ${fact("Nhu cầu trung bình trong kỳ", `${fmtNum(item.meanDemand)} ${unit}`)}
        </dl>
        <p class="model-handoff">Chuyển nhu cầu sang MB3 để tính tồn mục tiêu.</p>
      </li>
      <li>
        <span class="model-step-label">MB2 · Nguy cơ thiếu hàng</span>
        <h4>Mã này có cần được xem xét?</h4>
        <p>Mô hình học máy đọc các chỉ số tồn, bán, lịch sử thiếu và nhập hàng để chấm điểm nguy cơ thiếu trong ${fmtNum(os_.ctx.model.horizon_days)} ngày tới.</p>
        <dl class="model-facts">
          ${fact("Điểm nguy cơ", `${fmtNum(item.risk * 100, 1)}/100`)}
          ${fact("Ngưỡng đưa vào danh sách", `${fmtNum(settings.pstar * 100, 1)}/100`)}
          ${fact("Kết quả chọn mã", "Đạt ngưỡng · có trong danh sách")}
        </dl>
        <p class="model-handoff">MB4 nhận điểm nguy cơ để lọc và xếp ưu tiên.</p>
      </li>
      <li>
        <span class="model-step-label">MB3 · Lượng nên đặt</span>
        <h4>Cần mua thêm bao nhiêu?</h4>
        <p>${coverage
          ? `Chính sách đủ bán ${fmtNum(days)} ngày lấy nhu cầu MA90 làm tồn mục tiêu.`
          : `Mức phục vụ ${fmtNum(item.slUsed)}% xác định tồn mục tiêu theo nhu cầu và độ biến động bán hàng. Tồn an toàn bổ sung ${fmtNum(item.safetyStock)} ${unit} cho phần biến động.`}</p>
        <dl class="model-facts">
          ${fact("Tồn mục tiêu", `${fmtNum(item.targetLevel)} ${unit}`)}
          ${fact("Tồn khả dụng", `${fmtNum(item.available)} ${unit}`)}
          ${fact("Lượng nên đặt", `${fmtNum(item.suggested)} ${unit}`)}
        </dl>
        <p class="model-handoff">Với mã đủ điều kiện đặt và có nhu cầu bán, lấy phần thiếu giữa tồn mục tiêu và tồn khả dụng, làm tròn lên. MB4 nhận lượng đề xuất này để phân bổ.</p>
      </li>
      <li>
        <span class="model-step-label">MB4 · Ưu tiên và phân bổ</span>
        <h4>Cuối cùng được đặt bao nhiêu?</h4>
        <p>Ưu tiên theo ${esc(priority)}. Giữ tối đa ${fmtNum(settings.topK)} mã và cấp hàng lần lượt từ hạng cao nhất.</p>
        <dl class="model-facts">
          ${fact("Thứ hạng của mã", `${fmtNum(item.rank)} / ${fmtNum(items.length)}`)}
          ${fact("Giới hạn toàn đợt", limited ? `${fmtNum(settings.unitBudget)} đơn vị` : "Không giới hạn")}
          ${limited ? fact("Đã cấp cho các mã đứng trước", `${fmtNum(used)} đơn vị`) + fact("Còn trước lượt mã này", `${fmtNum(remaining)} đơn vị`) : ""}
          ${fact("Phân bổ cuối cùng", `${fmtNum(item.allocated)} ${unit}`)}
        </dl>
        <p class="model-handoff">${item.cut
          ? `Giảm ${fmtNum(item.suggested - item.allocated)} ${unit} so với đề xuất do giới hạn toàn đợt.`
          : `Cấp đủ ${fmtNum(item.suggested)} ${unit} theo đề xuất MB3.`}</p>
      </li>
    </ol>
    <p class="model-analysis-result">Kết quả cuối cùng · đề xuất ${fmtNum(item.suggested)} → phân bổ ${fmtNum(item.allocated)} ${unit}.</p>
  </section>`;
}

async function openOwnerPanel(sku, source = "overview") {
  const data = os_.data;
  const trial = source === "trial" ? os_.trialResult : null;
  const r = source === "trial"
    ? trial?.items.find((i) => i.sku === sku)
    : data?.topRevenueAtRisk.find((i) => i.sku === sku);
  if (!r) return;
  os_.panelSku = sku;
  os_.panelSource = source;
  const request = {};
  os_.panelRequest = request;
  const panel = document.getElementById("ownerPanel");
  panel.innerHTML = `<div class="panel-head"><h2 id="ownerPanelTitle">${esc(r.name)}</h2><button class="btn btn-ghost" id="ownerPanelClose">Đóng</button></div><p>Điểm nguy cơ ${fmtNum(r.risk * 100)}/100 · đủ bán ${r.dos == null ? "chưa rõ" : fmtNum(r.dos, 1) + " ngày"}.</p><div id="ownerStockMeter"></div><section><h3>Bán và tồn 90 ngày qua</h3><div class="role-chart" id="ownerHistory"><span class="skeleton"></span></div></section><details><summary>Vì sao bị cảnh báo</summary><div id="ownerExplanation">Đang tải…</div></details>`;
  document.getElementById("ownerPanelBackdrop").classList.remove("hidden");
  panel.querySelector("#ownerPanelClose").onclick = closeOwnerPanel;
  os_.releasePanel?.();
  os_.releasePanel = window.DSS.trapPanel(panel, closeOwnerPanel);
  const date = trial?.date || data.date;
  const item = trial ? r : os_.stockItems?.get(sku);
  if (trial)
    document.getElementById("ownerStockMeter").insertAdjacentHTML("afterend",
      modelAnalysis(item, trial.settings, trial.items));
  const days = trial
    ? trial.settings.policy === "coverage"
      ? trial.settings.coverageDays
      : trial.settings.reviewDays + trial.settings.leadDays
    : data.horizonDays;
  if (item)
    document.getElementById("ownerStockMeter").innerHTML =
      window.DSS.stockMeter(item.dispensary, item.storeroom, item.ma90, days, item.unit);
  try {
    const h = await api(
      `/api/sku/${encodeURIComponent(sku)}/history?date=${date}&days=90`,
    );
    if (os_.panelRequest !== request) return;
    document.getElementById("ownerHistory").innerHTML =
      window.DSSCharts.history(h.points);
    const ex = await api(
      `/api/sku/${encodeURIComponent(sku)}/explain?date=${date}`,
    );
    if (os_.panelRequest === request)
      window.DSS.renderExplanation(
        document.getElementById("ownerExplanation"),
        ex,
      );
  } catch (e) {
    if (os_.panelRequest === request)
      document.getElementById("ownerHistory").textContent =
        `Không tải được bằng chứng: ${e.message}`;
  }
}
