/* Pharmacy Inventory Explainable DSS — Interactive Prototype */

const SKUS = [
  {
    sku: "SKU-0142",
    name: "Paracetamol 500mg (Vỉ 10 viên)",
    unit: "Hộp",
    abc: "A",
    unitPrice: 42000,
    risk: 0.89,
    dispensary: 5,
    storeroom: 10,
    ma90: 7.5,
    std90: 4.6,
    cv: 0.62,
    sales7d: 129,
    stockoutDays90: 11,
    daysSinceReceipt: 34,
    flags: ["demand_spike"],
    drivers: [
      { text: "Tồn đủ bán chỉ còn <strong>2,0 ngày</strong> (so với kỳ dự báo 14 ngày)", level: "Rất mạnh", pct: 95, color: "#dc2626" },
      { text: "Tốc độ bán 7 ngày tăng <strong>+145%</strong> so với trung bình 90 ngày (18,4 vs 7,5 hộp/ng)", level: "Mạnh", pct: 84, color: "#ea580c" },
      { text: "Đã hết hàng ở quầy <strong>11 ngày</strong> trong 90 ngày gần nhất", level: "Trung bình", pct: 62, color: "#d97706" },
      { text: "<strong>34 ngày</strong> chưa có phiếu nhập hàng mới từ NCC", level: "Trung bình", pct: 55, color: "#d97706" }
    ]
  },
  {
    sku: "SKU-0208",
    name: "Amoxicillin 500mg",
    unit: "Hộp",
    abc: "A",
    unitPrice: 68000,
    risk: 0.82,
    dispensary: 0,
    storeroom: 48,
    ma90: 5.2,
    std90: 2.3,
    cv: 0.44,
    sales7d: 39,
    stockoutDays90: 6,
    daysSinceReceipt: 18,
    flags: ["dispensary_empty", "transfer_from_storeroom"],
    drivers: [
      { text: "Quầy bán hiện <strong>đã hết hàng (0 hộp)</strong>, nhưng kho sau vẫn còn <strong>48 hộp</strong>", level: "Gốc rễ nội bộ", pct: 92, color: "#2563eb" },
      { text: "Tổng tồn toàn nhà thuốc vẫn đủ bán <strong>9,2 ngày</strong>", level: "Theo dõi", pct: 48, color: "#2563eb" },
      { text: "Đã hết hàng ở quầy <strong>6 ngày</strong> trong 90 ngày qua do chậm chuyển kho", level: "Trung bình", pct: 58, color: "#d97706" }
    ]
  },
  {
    sku: "SKU-0091",
    name: "Omeprazole 20mg",
    unit: "Hộp",
    abc: "A",
    unitPrice: 54000,
    risk: 0.85,
    dispensary: 3,
    storeroom: 0,
    ma90: 4.8,
    std90: 2.9,
    cv: 0.60,
    sales7d: 38,
    stockoutDays90: 9,
    daysSinceReceipt: 29,
    flags: [],
    drivers: [
      { text: "Cả quầy và kho sau chỉ còn <strong>3 hộp</strong> (đủ bán 0,6 ngày)", level: "Rất mạnh", pct: 96, color: "#dc2626" },
      { text: "Độ biến động nhu cầu cao (<strong>CV = 0,60</strong>) làm tăng nguy cơ thiếu đột ngột", level: "Mạnh", pct: 74, color: "#ea580c" },
      { text: "<strong>29 ngày</strong> chưa có lần nhập mới", level: "Trung bình", pct: 60, color: "#d97706" }
    ]
  },
  {
    sku: "SKU-0315",
    name: "Cetirizine 10mg",
    unit: "Hộp",
    abc: "B",
    unitPrice: 28000,
    risk: 0.78,
    dispensary: 8,
    storeroom: 4,
    ma90: 6.0,
    std90: 4.1,
    cv: 0.68,
    sales7d: 96,
    stockoutDays90: 7,
    daysSinceReceipt: 24,
    flags: ["demand_spike"],
    drivers: [
      { text: "Cầu 7 ngày gần nhất tăng <strong>+128%</strong> do mùa dị ứng", level: "Rất mạnh", pct: 90, color: "#dc2626" },
      { text: "Tồn hiện có <strong>12 hộp</strong> chỉ đủ bán 2,0 ngày theo tốc độ MA90", level: "Mạnh", pct: 80, color: "#ea580c" },
      { text: "Độ biến động cao (<strong>CV = 0,68</strong>) đòi hỏi tồn an toàn lớn", level: "Trung bình", pct: 65, color: "#d97706" }
    ]
  },
  {
    sku: "SKU-0412",
    name: "Metformin 500mg (Đái tháo đường)",
    unit: "Hộp",
    abc: "A",
    unitPrice: 76000,
    risk: 0.74,
    dispensary: 14,
    storeroom: 6,
    ma90: 5.5,
    std90: 1.9,
    cv: 0.35,
    sales7d: 40,
    stockoutDays90: 3,
    daysSinceReceipt: 21,
    flags: [],
    drivers: [
      { text: "Tồn đủ bán còn <strong>3,6 ngày</strong> — thuốc mãn tính bán đều hằng ngày", level: "Mạnh", pct: 82, color: "#dc2626" },
      { text: "Nhóm <strong>ABC hạng A</strong>, doanh thu 90 ngày cao", level: "Mạnh", pct: 72, color: "#ea580c" },
      { text: "Chu kỳ nhập trung bình 20 ngày, đã qua <strong>21 ngày</strong>", level: "Trung bình", pct: 55, color: "#d97706" }
    ]
  },
  {
    sku: "SKU-0519",
    name: "Azithromycin 250mg",
    unit: "Hộp",
    abc: "A",
    unitPrice: 95000,
    risk: 0.71,
    dispensary: 6,
    storeroom: 4,
    ma90: 3.1,
    std90: 2.0,
    cv: 0.65,
    sales7d: 26,
    stockoutDays90: 5,
    daysSinceReceipt: 31,
    flags: [],
    drivers: [
      { text: "Tồn đủ bán còn <strong>3,2 ngày</strong>, kho sau gần cạn (4 hộp)", level: "Mạnh", pct: 80, color: "#dc2626" },
      { text: "Đơn giá cao (nhóm A) và <strong>31 ngày</strong> chưa nhập hàng", level: "Trung bình", pct: 66, color: "#d97706" }
    ]
  },
  {
    sku: "SKU-0623",
    name: "Vitamin C 500mg (Sủi)",
    unit: "Tuýp",
    abc: "B",
    unitPrice: 35000,
    risk: 0.66,
    dispensary: 2,
    storeroom: 36,
    ma90: 4.5,
    std90: 2.1,
    cv: 0.47,
    sales7d: 34,
    stockoutDays90: 4,
    daysSinceReceipt: 15,
    flags: ["transfer_from_storeroom"],
    drivers: [
      { text: "Tồn quầy chỉ còn <strong>2 tuýp</strong> (< 1 ngày bán) nhưng kho sau còn <strong>36 tuýp</strong>", level: "Gốc rễ nội bộ", pct: 88, color: "#2563eb" },
      { text: "Chuyển 20 tuýp từ kho sau ra quầy đủ bán thêm 4–5 ngày", level: "Gợi ý", pct: 52, color: "#2563eb" }
    ]
  },
  {
    sku: "SKU-0704",
    name: "Oresol Bù nước điện giải",
    unit: "Hộp",
    abc: "B",
    unitPrice: 24000,
    risk: 0.62,
    dispensary: 10,
    storeroom: 5,
    ma90: 4.2,
    std90: 3.1,
    cv: 0.74,
    sales7d: 68,
    stockoutDays90: 8,
    daysSinceReceipt: 27,
    flags: ["demand_spike"],
    drivers: [
      { text: "Lượng bán 7 ngày tăng <strong>+131%</strong> so với MA90", level: "Mạnh", pct: 84, color: "#ea580c" },
      { text: "Tồn toàn kho 15 hộp chỉ đủ bán <strong>3,6 ngày</strong>", level: "Mạnh", pct: 74, color: "#dc2626" }
    ]
  },
  {
    sku: "SKU-0811",
    name: "Nước muối sinh lý NaCl 0,9% 500ml",
    unit: "Chai",
    abc: "C",
    unitPrice: 9000,
    risk: 0.54,
    dispensary: 18,
    storeroom: 12,
    ma90: 8.2,
    std90: 3.0,
    cv: 0.37,
    sales7d: 61,
    stockoutDays90: 2,
    daysSinceReceipt: 19,
    flags: [],
    drivers: [
      { text: "Tốc độ tiêu thụ cao (8,2 chai/ngày), tồn hiện có đủ bán <strong>3,7 ngày</strong>", level: "Trung bình", pct: 68, color: "#d97706" },
      { text: "Thuộc <strong>nhóm C</strong> (giá trị đơn vị thấp) nên ưu tiên sau nhóm A/B khi giới hạn ngân sách", level: "Lưu ý MB4", pct: 45, color: "#64748b" }
    ]
  },
  {
    sku: "SKU-0945",
    name: "Băng cá nhân Urgo (Hộp 100 miếng)",
    unit: "Hộp",
    abc: "C",
    unitPrice: 32000,
    risk: 0.43,
    dispensary: 7,
    storeroom: 8,
    ma90: 2.6,
    std90: 1.4,
    cv: 0.54,
    sales7d: 19,
    stockoutDays90: 1,
    daysSinceReceipt: 26,
    flags: [],
    drivers: [
      { text: "Tồn kho đủ bán <strong>5,8 ngày</strong>, rủi ro ở mức trung bình", level: "Trung bình", pct: 52, color: "#d97706" },
      { text: "26 ngày chưa nhập bổ sung", level: "Thấp", pct: 38, color: "#64748b" }
    ]
  }
];

// --- STATE ---
const state = {
  live: false,
  meta: null,
  activeSkus: 642,
  candidatesCount: 10,
  historyCache: {},
  activeTab: "workbench",
  triage: "all",
  search: "",
  selectedSku: null,
  stale: false,
  config: {
    date: "2025-12-28",
    policy: "service_level",
    serviceLevel: 95,
    abcService: false,
    reviewDays: 7,
    leadDays: 2,
    coverageDays: 14,
    profile: "RevenueAtRisk",
    unitBudget: 420,
    pstar: 0.30,
    topK: 50
  },
  planHistory: [],
  compareIdA: "",
  compareIdB: "",
  plan: [],
  decisions: {},
  savedSessions: [
    { date: "21/12/2025", time: "09:15", approved: 19, units: 680, value: 18400000 },
    { date: "14/12/2025", time: "08:42", approved: 15, units: 520, value: 14100000 }
  ]
};

async function apiFetch(url, options = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...options
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

// --- MATH HELPERS (MB3 & MB4) ---
const Z_TABLE = { 80: 0.84, 85: 1.04, 90: 1.28, 92: 1.41, 95: 1.645, 96: 1.75, 97: 1.88, 98: 2.05, 99: 2.33 };
const ABC_SL = { A: 98, B: 95, C: 90 };

function getZ(sl) {
  const keys = Object.keys(Z_TABLE).map(Number).sort((a, b) => a - b);
  let best = keys[0];
  for (const k of keys) {
    if (Math.abs(k - sl) < Math.abs(best - sl)) best = k;
  }
  return Z_TABLE[best];
}

function approxServiceLevel(targetTotal, meanH, stdH) {
  if (stdH <= 0.01) return targetTotal >= meanH ? 99 : 20;
  const z = (targetTotal - meanH) / stdH;
  // Logistic approximation to normal CDF
  const cdf = 1 / (1 + Math.exp(-1.702 * z));
  return Math.max(5, Math.min(99, Math.round(cdf * 100)));
}

function buildPlan(cfg) {
  const candidates = SKUS.filter(s => s.risk >= cfg.pstar);

  const ranked = [...candidates].sort((a, b) => {
    if (cfg.profile === "RiskFirst") return b.risk - a.risk;
    if (cfg.profile === "RevenueAtRisk") {
      return (b.risk * b.ma90 * 90 * b.unitPrice) - (a.risk * a.ma90 * 90 * a.unitPrice);
    }
    const dosA = (a.dispensary + a.storeroom) / a.ma90;
    const dosB = (b.dispensary + b.storeroom) / b.ma90;
    return dosA - dosB;
  }).slice(0, cfg.topK);

  let remaining = cfg.unitBudget > 0 ? cfg.unitBudget : null;

  return ranked.map((s, idx) => {
    const avail = s.dispensary + s.storeroom;
    const dos = avail / s.ma90;
    let target = 0, meanDemand = 0, safetyStock = 0, slUsed = null, suggested = 0;

    if (cfg.policy === "coverage") {
      meanDemand = cfg.coverageDays * s.ma90;
      target = meanDemand;
      suggested = Math.max(0, Math.ceil(target - avail));
    } else {
      const horizon = cfg.reviewDays + cfg.leadDays;
      slUsed = cfg.abcService ? ABC_SL[s.abc] : cfg.serviceLevel;
      meanDemand = s.ma90 * horizon;
      const stdH = Math.sqrt(horizon) * s.std90;
      safetyStock = Math.max(0, getZ(slUsed) * stdH);
      target = meanDemand + safetyStock;
      suggested = Math.max(0, Math.ceil(target - avail));
    }

    // If storeroom already covers shelf well, note it cleanly
    let allocated = suggested;
    if (remaining !== null) {
      allocated = Math.min(suggested, remaining);
      remaining -= allocated;
    }

    return {
      ...s,
      rank: idx + 1,
      available: avail,
      dos,
      meanDemand: Math.round(meanDemand),
      safetyStock: Math.round(safetyStock),
      targetLevel: Math.round(target),
      slUsed,
      suggested,
      allocated,
      cut: allocated < suggested
    };
  });
}

function fmtNum(n, digits = 0) {
  return n.toLocaleString("vi-VN", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

function fmtMoney(v) {
  const abs = Math.abs(v);
  if (abs >= 1e9) return `${fmtNum(v / 1e9, 1)} tỉ`;
  if (abs >= 1e6) return `${fmtNum(v / 1e6, 1)} tr`;
  if (abs >= 1e3) return `${fmtNum(v / 1e3, 0)} k`;
  return `${fmtNum(v)} đ`;
}

function fmtDateVN(iso) {
  const [y, m, d] = iso.split("-");
  return `${d}/${m}/${y}`;
}

function showToast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(el._t);
  el._t = setTimeout(() => el.classList.add("hidden"), 3000);
}

// --- INITIALIZE DECISIONS ---
function syncDecisionsFromPlan() {
  state.plan.forEach(item => {
    if (!state.decisions[item.sku]) {
      const demoAutoApprove = !state.live && item.rank <= 3 && item.allocated > 0;
      state.decisions[item.sku] = {
        status: demoAutoApprove ? "approved" : "pending",
        qty: item.allocated,
        note: ""
      };
    } else if (state.decisions[item.sku].status === "pending") {
      state.decisions[item.sku].qty = item.allocated;
    }
  });
}

// --- RENDER SCREEN 1 ---
function renderPipeline() {
  const reviewItems = state.plan.length;
  const orderLines = state.plan.filter(i => i.allocated > 0).length;
  const unitsAllocated = state.plan.reduce((s, i) => s + i.allocated, 0);
  const allocatedValue = state.plan.reduce((s, i) => s + i.allocated * i.unitPrice, 0);

  document.getElementById("kpiReviewItems").textContent = fmtNum(reviewItems);
  document.getElementById("kpiOrderLines").textContent = fmtNum(orderLines);
  document.getElementById("kpiUnitsAllocated").textContent = fmtNum(unitsAllocated);
  const valEl = document.getElementById("kpiAllocatedValue");
  valEl.textContent = fmtMoney(allocatedValue);
  valEl.title = `${fmtNum(allocatedValue)} đ`;
}

function getTriageCounts() {
  return {
    all: state.plan.length,
    urgent: state.plan.filter(i => i.risk >= 0.7 && !i.flags.includes("transfer_from_storeroom")).length,
    transfer: state.plan.filter(i => i.flags.includes("transfer_from_storeroom")).length,
    spike: state.plan.filter(i => i.flags.includes("demand_spike")).length,
    cut: state.plan.filter(i => i.cut).length
  };
}

function renderTriagePills() {
  const c = getTriageCounts();
  const defs = [
    { id: "all", label: "Tất cả", count: c.all },
    { id: "urgent", label: "🔴 Cần mua gấp", count: c.urgent },
    { id: "transfer", label: "🔵 Chuyển từ kho sau", count: c.transfer },
    { id: "spike", label: "🟠 Cầu đột biến", count: c.spike },
    { id: "cut", label: "✂️ Bị cắt ngân sách", count: c.cut }
  ];

  const container = document.getElementById("triagePills");
  container.innerHTML = defs.map(d => `
    <button class="pill-btn ${state.triage === d.id ? "active" : ""}" data-triage="${d.id}">
      <span>${d.label}</span>
      <span class="pill-count">${d.count}</span>
    </button>
  `).join("");

  container.querySelectorAll(".pill-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      state.triage = btn.dataset.triage;
      renderTriagePills();
      renderTable();
    });
  });
}

function filterPlanRows() {
  const q = state.search.trim().toLowerCase();
  return state.plan.filter(i => {
    if (q && !i.name.toLowerCase().includes(q) && !i.sku.toLowerCase().includes(q)) return false;
    if (state.triage === "urgent") return i.risk >= 0.7 && !i.flags.includes("transfer_from_storeroom");
    if (state.triage === "transfer") return i.flags.includes("transfer_from_storeroom");
    if (state.triage === "spike") return i.flags.includes("demand_spike");
    if (state.triage === "cut") return i.cut;
    return true;
  });
}

function renderTable() {
  const rows = filterPlanRows();
  const tbody = document.getElementById("proposalTableBody");

  if (!rows.length) {
    tbody.innerHTML = `<tr><td colspan="9" style="text-align:center;padding:32px;color:#64748b;">Không có sản phẩm nào khớp bộ lọc hiện tại.</td></tr>`;
    updateSummaryCounters();
    return;
  }

  tbody.innerHTML = rows.map(item => {
    const dec = state.decisions[item.sku] || { status: "pending", qty: item.allocated, note: "" };
    const riskCls = item.risk >= 0.6 ? "risk-high" : item.risk >= 0.3 ? "risk-med" : "risk-low";
    const riskColor = item.risk >= 0.6 ? "#dc2626" : item.risk >= 0.3 ? "#d97706" : "#94a3b8";
    const shelfPct = item.available > 0 ? Math.round((item.dispensary / item.available) * 100) : 0;
    const storePct = item.available > 0 ? 100 - shelfPct : 0;

    const flagBadges = [];
    if (item.flags.includes("dispensary_empty")) flagBadges.push(`<span class="badge badge-danger">Quầy đã hết</span>`);
    if (item.flags.includes("transfer_from_storeroom")) flagBadges.push(`<span class="badge badge-info">Chuyển kho được</span>`);
    if (item.flags.includes("demand_spike")) flagBadges.push(`<span class="badge badge-warn">Cầu đột biến</span>`);

    const qtyHtml = item.cut
      ? `<span style="color:#94a3b8;text-decoration:line-through;">${item.suggested}</span> → <span class="qty-cut">${item.allocated}</span>`
      : `<span class="qty-normal">${item.allocated}</span>`;

    return `
      <tr class="${state.selectedSku === item.sku ? "row-selected" : ""}" data-sku="${item.sku}">
        <td><strong>#${item.rank}</strong></td>
        <td>
          <div class="sku-name">${item.name}</div>
          <div class="sku-meta">
            <span>${item.sku}</span>
            <span class="badge badge-${item.abc.toLowerCase()}">Nhóm ${item.abc}</span>
            ${flagBadges.join("")}
          </div>
        </td>
        <td>
          <div class="risk-cell">
            <div class="risk-top ${riskCls}">
              <span>${fmtNum(item.risk, 2)}</span>
              <span style="font-size:10px;">${item.risk >= 0.6 ? "Cao" : "TB"}</span>
            </div>
            <div class="risk-bar">
              <div class="risk-fill" style="width:${Math.round(item.risk * 100)}%;background:${riskColor};"></div>
            </div>
          </div>
        </td>
        <td>
          <div class="stock-cell">
            <div class="stock-total">${item.available} ${item.unit}</div>
            <div class="stock-split-text">Quầy: ${item.dispensary} · Kho: ${item.storeroom}</div>
            <div class="split-bar">
              <div class="split-shelf" style="width:${shelfPct}%"></div>
              <div class="split-store" style="width:${storePct}%"></div>
            </div>
          </div>
        </td>
        <td>
          <div><strong>${fmtNum(item.ma90, 1)}</strong> /ngày</div>
          <div class="${item.dos <= 3 ? "dos-urgent" : "stock-split-text"}">DOS: ${fmtNum(item.dos, 1)} ngày</div>
        </td>
        <td>
          <div>${qtyHtml} <span style="color:#64748b;font-size:11px;">${item.unit}</span></div>
          ${item.cut ? `<div style="font-size:10.5px;color:#b45309;">Cắt ${item.suggested - item.allocated} đv</div>` : ""}
        </td>
        <td>
          <select class="inline-select st-${dec.status}" data-sku="${item.sku}">
            <option value="pending" ${dec.status === "pending" ? "selected" : ""}>Chờ</option>
            <option value="approved" ${dec.status === "approved" ? "selected" : ""}>Duyệt</option>
            <option value="rejected" ${dec.status === "rejected" ? "selected" : ""}>Bỏ qua</option>
          </select>
        </td>
        <td>
          <input type="number" class="inline-qty" min="0" value="${dec.qty}" data-sku="${item.sku}" />
        </td>
        <td>
          <button class="evidence-btn" data-open-sku="${item.sku}">Xem lý do →</button>
        </td>
      </tr>
    `;
  }).join("");

  // Bind table events
  tbody.querySelectorAll(".inline-select").forEach(sel => {
    sel.addEventListener("change", e => {
      e.stopPropagation();
      const sku = sel.dataset.sku;
      state.decisions[sku].status = sel.value;
      sel.className = `inline-select st-${sel.value}`;
      updateSummaryCounters();
    });
  });

  tbody.querySelectorAll(".inline-qty").forEach(inp => {
    inp.addEventListener("input", e => {
      e.stopPropagation();
      const sku = inp.dataset.sku;
      state.decisions[sku].qty = Math.max(0, parseInt(inp.value || "0", 10));
      updateSummaryCounters();
    });
  });

  tbody.querySelectorAll("[data-open-sku]").forEach(btn => {
    btn.addEventListener("click", e => {
      e.stopPropagation();
      openDrawer(btn.dataset.openSku);
    });
  });

  tbody.querySelectorAll("tr[data-sku]").forEach(tr => {
    tr.addEventListener("click", e => {
      if (e.target.closest("select, input, button")) return;
      openDrawer(tr.dataset.sku);
    });
  });

  updateSummaryCounters();
}

function updateSummaryCounters() {
  let approvedLines = 0, approvedUnits = 0, approvedValue = 0;
  state.plan.forEach(item => {
    const d = state.decisions[item.sku];
    if (d && d.status === "approved") {
      approvedLines++;
      approvedUnits += d.qty;
      approvedValue += d.qty * item.unitPrice;
    }
  });
  document.getElementById("approvedCounter").innerHTML = `Đã duyệt <strong>${approvedLines}/${state.plan.length}</strong>`;
  document.getElementById("footerSummary").innerHTML =
    `Đã duyệt: <strong>${approvedLines} dòng</strong> · <strong>${fmtNum(approvedUnits)} đơn vị</strong> · Giá trị ước tính: <strong>${fmtMoney(approvedValue)}</strong>`;
}

// --- SCREEN 2: SKU EVIDENCE DRAWER ---
function generateHistorySeries(item) {
  // Deterministic 30-point (representing 90-day 3-day buckets) realistic series
  const pts = [];
  const seed = item.sku.charCodeAt(item.sku.length - 1);
  const isTransferCase = item.flags.includes("transfer_from_storeroom");
  const isSpike = item.flags.includes("demand_spike");

  for (let i = 0; i < 30; i++) {
    const progress = i / 29;
    const wave = Math.sin(i * 0.7 + seed) * 0.35;
    let sales = Math.max(1, item.ma90 * (1 + wave * item.cv));
    if (isSpike && i >= 24) sales *= 2.1;

    let shelf, store;
    if (isTransferCase) {
      shelf = Math.max(0, Math.round(28 * (1 - progress) + Math.sin(i) * 4));
      if (i >= 27) shelf = item.dispensary;
      store = Math.max(item.storeroom, Math.round(item.storeroom + 15 * (1 - progress)));
    } else {
      const cycle = (i % 12) / 12;
      shelf = Math.max(0, Math.round((1 - cycle) * item.ma90 * 4 + item.dispensary * progress));
      store = Math.max(0, Math.round((1 - progress) * item.ma90 * 6 + item.storeroom));
      if (i === 29) {
        shelf = item.dispensary;
        store = item.storeroom;
      }
    }

    const receipt = !isTransferCase && (i === 6 || i === 18);
    const stockout = shelf <= 1 && i > 10;
    pts.push({ idx: i, shelf, store, sales, receipt, stockout });
  }
  return pts;
}

function renderHistorySvg(item, realPoints = null) {
  const pts = realPoints && realPoints.length >= 2 ? realPoints : generateHistorySeries(item);
  const W = 640, H = 172, padL = 34, padR = 12, padT = 14, padB = 22;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;

  const maxStock = Math.max(20, ...pts.map(p => p.shelf + p.store)) * 1.15;
  const maxSales = Math.max(item.ma90 * 2.5, ...pts.map(p => p.sales)) * 1.25;

  const x = i => padL + (i / (pts.length - 1)) * plotW;
  const yStock = v => padT + plotH - (v / maxStock) * plotH;
  const ySales = v => padT + plotH - (v / maxSales) * (plotH * 0.6);

  // Stacked area paths: shelf at bottom, store on top
  const shelfPts = pts.map((p, i) => `${x(i).toFixed(1)},${yStock(p.shelf).toFixed(1)}`).join(" ");
  const totalPts = pts.map((p, i) => `${x(i).toFixed(1)},${yStock(p.shelf + p.store).toFixed(1)}`).join(" ");
  const shelfRev = [...pts].reverse().map((p, idx) => `${x(pts.length - 1 - idx).toFixed(1)},${yStock(p.shelf).toFixed(1)}`).join(" ");

  const shelfArea = `M ${x(0)},${yStock(0)} L ${shelfPts} L ${x(pts.length - 1)},${yStock(0)} Z`;
  const storeArea = `M ${totalPts.split(" ")[0]} L ${totalPts} L ${shelfRev} Z`;

  const barW = Math.max(3, Math.min(8, Math.floor(plotW / pts.length) - 1));
  const bars = pts.map((p, i) => {
    const bh = padT + plotH - ySales(p.sales);
    return `<rect x="${(x(i) - barW / 2).toFixed(1)}" y="${ySales(p.sales).toFixed(1)}" width="${barW}" height="${Math.max(1, bh).toFixed(1)}" rx="1.5" fill="#cbd5e1" opacity="0.65"/>`;
  }).join("");

  const maY = ySales(item.ma90).toFixed(1);
  const dots = pts.map((p, i) => {
    let out = "";
    if (p.stockout) out += `<circle cx="${x(i).toFixed(1)}" cy="${(padT + plotH - 3).toFixed(1)}" r="3.2" fill="#dc2626"/>`;
    if (p.receipt) out += `<circle cx="${x(i).toFixed(1)}" cy="${yStock(p.shelf + p.store).toFixed(1)}" r="3.8" fill="#059669" stroke="#fff" stroke-width="1.3"/>`;
    return out;
  }).join("");

  const startLbl = realPoints && realPoints[0]?.date ? fmtDateVN(realPoints[0].date) : "-90 ngày";
  const midLbl = realPoints && realPoints[Math.floor(realPoints.length / 2)]?.date
    ? fmtDateVN(realPoints[Math.floor(realPoints.length / 2)].date) : "-45 ngày";
  const endLbl = realPoints && realPoints[realPoints.length - 1]?.date
    ? fmtDateVN(realPoints[realPoints.length - 1].date) : "Hôm nay";

  return `
    <svg viewBox="0 0 ${W} ${H}" width="100%" height="100%">
      <line x1="${padL}" y1="${padT}" x2="${W - padR}" y2="${padT}" stroke="#f1f5f9"/>
      <line x1="${padL}" y1="${padT + plotH / 2}" x2="${W - padR}" y2="${padT + plotH / 2}" stroke="#f1f5f9"/>
      <line x1="${padL}" y1="${padT + plotH}" x2="${W - padR}" y2="${padT + plotH}" stroke="#cbd5e1"/>

      ${bars}
      <path d="${storeArea}" fill="rgba(59,130,246,0.22)" stroke="#3b82f6" stroke-width="1.5"/>
      <path d="${shelfArea}" fill="rgba(15,118,110,0.32)" stroke="#0f766e" stroke-width="1.8"/>

      <line x1="${padL}" y1="${maY}" x2="${W - padR}" y2="${maY}" stroke="#475569" stroke-width="1.4" stroke-dasharray="5 4"/>
      <text x="${W - padR - 4}" y="${Number(maY) - 4}" text-anchor="end" font-size="10" fill="#475569" font-weight="600">Bán TB: ${fmtNum(item.ma90, 1)}/ng</text>

      ${dots}

      <text x="${padL - 5}" y="${padT + 4}" text-anchor="end" font-size="10" fill="#94a3b8">${Math.round(maxStock)}</text>
      <text x="${padL - 5}" y="${padT + plotH + 3}" text-anchor="end" font-size="10" fill="#94a3b8">0</text>
      <text x="${padL}" y="${H - 5}" font-size="10" fill="#94a3b8">${startLbl}</text>
      <text x="${padL + plotW / 2}" y="${H - 5}" text-anchor="middle" font-size="10" fill="#94a3b8">${midLbl}</text>
      <text x="${W - padR}" y="${H - 5}" text-anchor="end" font-size="10" fill="#0f172a" font-weight="600">${endLbl}</text>
    </svg>
  `;
}

async function openDrawer(sku) {
  const item = state.plan.find(i => i.sku === sku);
  if (!item) return;
  state.selectedSku = sku;
  renderTable();

  const dec = state.decisions[sku] || { status: "pending", qty: item.allocated, note: "" };
  const isTransfer = item.flags.includes("transfer_from_storeroom");

  document.getElementById("drawerTitle").textContent = `${item.name}`;
  const abcEl = document.getElementById("drawerAbc");
  abcEl.textContent = `Nhóm ${item.abc}`;
  abcEl.className = `badge badge-${item.abc.toLowerCase()}`;

  const actEl = document.getElementById("drawerActionBadge");
  if (isTransfer) {
    actEl.textContent = "🔵 Ưu tiên chuyển từ kho sau";
    actEl.className = "badge badge-info";
  } else if (item.risk >= 0.7) {
    actEl.textContent = "🔴 Cần đặt mua NCC";
    actEl.className = "badge badge-danger";
  } else {
    actEl.textContent = "🟠 Theo dõi / bổ sung";
    actEl.className = "badge badge-warn";
  }

  document.getElementById("drawerSubtitle").textContent =
    `Mã: ${item.sku} · Đơn vị: ${item.unit} · Hạng #${item.rank}/${state.plan.length} (${profileLabel(state.config.profile)})`;

  // 0. Plain-language Takeaway + MB1 -> MB2 -> MB3 -> MB4 Output Chain Summary
  const riskLvlText = item.risk >= 0.6 ? "Cao" : item.risk >= 0.3 ? "Trung bình" : "Thấp";
  const horizonDays = state.config.policy === "coverage" ? state.config.coverageDays : state.config.reviewDays + state.config.leadDays;
  let actionSentence = "";
  if (isTransfer) {
    actionSentence = `Quầy bán chỉ còn <strong>${fmtNum(item.dispensary, 0)} ${item.unit}</strong> nhưng kho sau (Storeroom) vẫn còn <strong>${fmtNum(item.storeroom, 0)} ${item.unit}</strong> → nên <strong>chuyển hàng nội bộ từ kho sau ra quầy</strong> trước khi mua mới.`;
  } else if (item.suggested === 0) {
    actionSentence = `Dù có rủi ro trong 14 ngày tới, tồn hiện có (<strong>${fmtNum(item.available, 0)} ${item.unit}</strong>) đã đủ cho chu kỳ đặt hàng <strong>${horizonDays} ngày</strong> (Target Level S = ${item.targetLevel}) → <strong>chưa cần đặt mua đợt này</strong>.`;
  } else if (item.cut) {
    actionSentence = `Hệ thống đề xuất nhập <strong>${item.suggested} ${item.unit}</strong> (đạt mức mục tiêu ${item.targetLevel}), nhưng do <strong>giới hạn tổng đơn vị</strong> nên tạm phân bổ <strong>${item.allocated} ${item.unit}</strong> (cắt ${item.suggested - item.allocated} ${item.unit}).`;
  } else {
    actionSentence = `Đề xuất đặt mua <strong>${item.allocated} ${item.unit}</strong> để nâng tồn lên <strong>Target Level S = ${item.targetLevel} ${item.unit}</strong>${item.slUsed ? ` (Service Level ${item.slUsed}%)` : ""}.`;
  }

  document.getElementById("drawerTakeaway").innerHTML = `
    <div class="takeaway-title">Tóm tắt nhanh cho người ra quyết định</div>
    <div>
      Sản phẩm đang bán trung bình <strong>${fmtNum(item.ma90, 1)} ${item.unit}/ngày</strong>, hiện còn <strong>${fmtNum(item.available, 0)} ${item.unit}</strong> (đủ bán ~<strong>${fmtNum(item.dos, 1)} ngày</strong>) và có nguy cơ thiếu hàng mức <strong>${riskLvlText} (${fmtNum(item.risk, 2)})</strong> trong 14 ngày tới.
      ${actionSentence}
    </div>
  `;

  document.getElementById("drawerMbChain").innerHTML = `
    <div class="mb-node">
      <span class="model-badge mb1" style="align-self:flex-start;">MB1 · Tốc độ bán</span>
      <div class="mb-node-val">${fmtNum(item.ma90, 1)} ${item.unit}/ng</div>
      <div class="mb-node-sub">DOS: ${fmtNum(item.dos, 1)} ng · CV: ${fmtNum(item.cv, 2)}</div>
    </div>
    <div class="mb-chain-arrow">→</div>
    <div class="mb-node">
      <span class="model-badge mb2" style="align-self:flex-start;">MB2 · Mức rủi ro</span>
      <div class="mb-node-val" style="color:${item.risk >= 0.6 ? "#dc2626" : "#d97706"}">${fmtNum(item.risk, 2)} (${riskLvlText})</div>
    </div>
    <div class="mb-chain-arrow">→</div>
    <div class="mb-node">
      <span class="model-badge mb3" style="align-self:flex-start;">MB3 · SL đề xuất</span>
      <div class="mb-node-val">${item.suggested} ${item.unit}</div>
    </div>
    <div class="mb-chain-arrow">→</div>
    <div class="mb-node">
      <span class="model-badge mb4" style="align-self:flex-start;">MB4 · SL phân bổ</span>
      <div class="mb-node-val" style="color:${item.cut ? "#b45309" : "#0f766e"}">${item.allocated} ${item.unit}</div>
      <div class="mb-node-sub">Hạng #${item.rank} · ${item.cut ? `Cắt ${item.suggested - item.allocated}` : "Đủ 100%"}</div>
    </div>
  `;

  document.getElementById("drawerMb1Out").textContent =
    `MA90: ${fmtNum(item.ma90, 2)}/ng · Std: ${fmtNum(item.std90, 2)} · DOS: ${fmtNum(item.dos, 1)} ng`;
  document.getElementById("drawerMb2Out").textContent =
    `Risk Score: ${fmtNum(item.risk, 2)} (${riskLvlText})`;
  document.getElementById("drawerMb3Out").textContent =
    `Đề xuất: ${item.suggested} ${item.unit}`;
  document.getElementById("drawerMb4Out").textContent =
    `Hạng #${item.rank} · Phân bổ: ${item.allocated} ${item.unit}`;

  // 1. History chart & mini KPIs
  const receiptText = item.daysSinceReceipt != null ? `${item.daysSinceReceipt} ngày trước` : "Chưa ghi nhận";
  document.getElementById("drawerMiniKpis").innerHTML = `
    <div class="mini-kpi"><div class="mini-kpi-label">Tồn ở quầy bán</div><div class="mini-kpi-val">${fmtNum(item.dispensary, 0)} ${item.unit}</div></div>
    <div class="mini-kpi"><div class="mini-kpi-label">Tồn ở kho sau</div><div class="mini-kpi-val">${fmtNum(item.storeroom, 0)} ${item.unit}</div></div>
    <div class="mini-kpi"><div class="mini-kpi-label">Dự kiến đủ bán</div><div class="mini-kpi-val ${item.dos <= 3 ? "dos-urgent" : ""}">${fmtNum(item.dos, 1)} ngày</div></div>
    <div class="mini-kpi"><div class="mini-kpi-label">Lần nhập gần nhất</div><div class="mini-kpi-val">${receiptText}</div></div>
  `;

  if (state.live) {
    const cacheKey = `${sku}_${state.config.date}`;
    if (state.historyCache[cacheKey]) {
      document.getElementById("historyChartBox").innerHTML = renderHistorySvg(item, state.historyCache[cacheKey]);
    } else {
      document.getElementById("historyChartBox").innerHTML = `<div style="display:flex;align-items:center;justify-content:center;height:100%;color:#64748b;font-size:12px;">Đang tải lịch sử 90 ngày từ ClickHouse...</div>`;
      apiFetch(`/api/sku/${encodeURIComponent(sku)}/history?date=${state.config.date}&days=90`)
        .then(res => {
          state.historyCache[cacheKey] = res.points || [];
          if (state.selectedSku === sku) {
            document.getElementById("historyChartBox").innerHTML = renderHistorySvg(item, state.historyCache[cacheKey]);
          }
        })
        .catch(() => {
          if (state.selectedSku === sku) {
            document.getElementById("historyChartBox").innerHTML = renderHistorySvg(item);
          }
        });
    }
  } else {
    document.getElementById("historyChartBox").innerHTML = renderHistorySvg(item);
  }

  // 2. Risk Drivers
  document.getElementById("drawerRiskHeading").textContent =
    `Tại sao MB2 đánh giá Risk Score = ${fmtNum(item.risk, 2)}?`;
  document.getElementById("drawerRiskDrivers").innerHTML = item.drivers.map(d => `
    <div class="driver-row">
      <div class="driver-text">${d.text}</div>
      <div class="driver-meter">
        <span class="driver-lvl" style="color:${d.color}">${d.level}</span>
        <div class="driver-track"><div class="driver-bar" style="width:${d.pct}%;background:${d.color}"></div></div>
      </div>
    </div>
  `).join("");

  // 3. MB3 Formula breakdown
  const meanPct = item.targetLevel > 0 ? Math.max(28, Math.round((item.meanDemand / item.targetLevel) * 100)) : 100;
  const safePct = 100 - meanPct;
  const horizon = state.config.policy === "coverage" ? state.config.coverageDays : state.config.reviewDays + state.config.leadDays;

  document.getElementById("drawerFormulaSub").textContent = state.config.policy === "coverage"
    ? `Tính lượng cần đặt để đủ bán trung bình trong ${horizon} ngày (Coverage Days).`
    : `Cần nhập bao nhiêu để đủ bán trong ${horizon} ngày (${state.config.reviewDays} ngày Review Period + ${state.config.leadDays} ngày Lead Time)?`;

  let formulaHtml = "";
  if (state.config.policy === "service_level") {
    formulaHtml += `
      <div class="formula-stack">
        <div class="formula-seg-mean" style="width:${meanPct}%">Dự kiến bán (${horizon} ngày): ${item.meanDemand}</div>
        <div class="formula-seg-safety" style="width:${safePct}%">Safety Stock (Service Level ${item.slUsed}%): +${item.safetyStock}</div>
      </div>
    `;
  }
  formulaHtml += `
    <div class="formula-equation">
      <span>Cần có tổng cộng: <strong>${item.targetLevel}</strong></span>
      <span>−</span>
      <span>Đang có (Quầy ${fmtNum(item.dispensary, 0)} + Kho ${fmtNum(item.storeroom, 0)}): <strong>${fmtNum(item.available, 0)}</strong></span>
      <span>=</span>
      <span class="eq-highlight">Đề xuất đặt thêm: ${item.suggested} ${item.unit}</span>
    </div>
  `;
  if (isTransfer) {
    formulaHtml += `<div class="callout-info"><strong>Lưu ý nguồn gốc vấn đề:</strong> Storeroom (kho sau) hiện còn <strong>${item.storeroom} ${item.unit}</strong>. Nên chuyển nội bộ ra quầy trước khi đặt mua mới.</div>`;
  }
  document.getElementById("drawerFormulaBox").innerHTML = formulaHtml;

  // 4. MB4 Ranking & Budget Allocation Output
  const estVal = item.allocated * item.unitPrice;
  const budgetNote = state.config.unitBudget > 0
    ? (item.cut
        ? `<div class="callout-warn"><strong>Bị cắt giảm do giới hạn tổng đơn vị (${fmtNum(state.config.unitBudget)} đv):</strong> chỉ phân bổ <strong>${item.allocated}/${item.suggested} ${item.unit}</strong> (cắt ${item.suggested - item.allocated} ${item.unit}) vì ưu tiên các sản phẩm xếp hạng cao hơn #${item.rank}.</div>`
        : `<div class="callout-info"><strong>Đủ giới hạn đơn vị:</strong> sản phẩm đứng hạng #${item.rank} theo tiêu chí <strong>${profileLabel(state.config.profile)}</strong> nên được cấp đủ 100% số lượng đề xuất (${item.allocated} ${item.unit}).</div>`)
    : `<div class="callout-info"><strong>Không giới hạn số lượng đợt đặt:</strong> giữ nguyên 100% số lượng đề xuất của MB3 (${item.allocated} ${item.unit}).</div>`;

  document.getElementById("drawerMb4Box").innerHTML = `
    <div class="mb4-grid">
      <div class="mini-kpi"><div class="mini-kpi-label">Tiêu chí xếp hạng</div><div class="mini-kpi-val" style="font-size:12px;">${profileLabel(state.config.profile)}</div></div>
      <div class="mini-kpi"><div class="mini-kpi-label">Thứ hạng ưu tiên</div><div class="mini-kpi-val">#${item.rank} / ${state.plan.length}</div></div>
      <div class="mini-kpi"><div class="mini-kpi-label">Số lượng phân bổ</div><div class="mini-kpi-val" style="color:${item.cut ? "#b45309" : "#0f766e"}">${item.allocated} ${item.unit}</div></div>
      <div class="mini-kpi"><div class="mini-kpi-label">Giá trị ước tính</div><div class="mini-kpi-val">${fmtMoney(estVal)}</div></div>
    </div>
    ${budgetNote}
  `;

  // 4. What-if controls
  document.getElementById("drawerUnit").textContent = item.unit;
  document.getElementById("drawerQtyInput").value = dec.qty;
  document.getElementById("drawerNoteInput").value = dec.note || "";
  setDrawerToggle(dec.status);
  updateWhatIfImpact(item, dec.qty);

  document.getElementById("drawerBackdrop").classList.remove("hidden");
}

function setDrawerToggle(status) {
  document.querySelectorAll("#drawerDecisionToggle .seg-btn").forEach(btn => {
    btn.classList.toggle("active", btn.dataset.status === status);
  });
}

function updateWhatIfImpact(item, qty) {
  const afterStock = item.available + qty;
  const newDos = afterStock / item.ma90;
  const horizon = state.config.policy === "coverage" ? state.config.coverageDays : state.config.reviewDays + state.config.leadDays;
  const meanH = item.ma90 * horizon;
  const stdH = Math.sqrt(horizon) * item.std90;
  const estSl = approxServiceLevel(afterStock, meanH, stdH);
  const targetSl = item.slUsed || 90;
  const slWarn = estSl < targetSl
    ? `<span style="color:#b45309;font-weight:700;">~${estSl}% (thấp hơn mục tiêu ${targetSl}%)</span>`
    : `<span style="color:#059669;font-weight:700;">~${estSl}% (đạt mục tiêu ${targetSl}%)</span>`;

  document.getElementById("whatifImpactBox").innerHTML = `
    <strong>Tác động dự kiến với ${qty} ${item.unit}:</strong>
    Tổng tồn sau nhập <strong>${afterStock} ${item.unit}</strong> · DOS dự kiến <strong>~${fmtNum(newDos, 1)} ngày</strong> · Service Level ước tính ${slWarn}.
  `;
}

function closeDrawer() {
  document.getElementById("drawerBackdrop").classList.add("hidden");
  state.selectedSku = null;
  renderTable();
}

// --- SCREEN 3: COMPARE ANY 2 SAVED RUNS ---
function profileLabel(p) {
  return p === "RiskFirst" ? "Risk First" : p === "RevenueAtRisk" ? "Revenue at Risk" : "Days of Supply (DOS)";
}

function planLabel(cfg) {
  if (cfg.policy === "coverage") return `Coverage ${cfg.coverageDays} ngày`;
  return cfg.abcService ? "ABC Service Level (98/95/90%)" : `Service Level ${cfg.serviceLevel}%`;
}

function summarizePlan(plan) {
  const lines = plan.filter(i => i.allocated > 0).length;
  const units = plan.reduce((s, i) => s + i.allocated, 0);
  const value = plan.reduce((s, i) => s + i.allocated * i.unitPrice, 0);
  const cuts = plan.filter(i => i.cut).length;
  const aItems = plan.filter(i => i.abc === "A" && i.suggested > 0);
  const aCovered = aItems.length ? Math.round((aItems.filter(i => !i.cut).length / aItems.length) * 100) : 100;
  return { lines, units, value, cuts, aCovered };
}

function recordPlanRun(cfg, items) {
  const sig = JSON.stringify(cfg);
  const sum = summarizePlan(items);
  const now = new Date();
  const time = `${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}:${String(now.getSeconds()).padStart(2, "0")}`;
  const budgetTxt = cfg.unitBudget > 0 ? `Giới hạn ${fmtNum(cfg.unitBudget)} đv` : "Không giới hạn";
  const existing = state.planHistory.find(r => r.sig === sig);
  if (existing) {
    existing.items = items;
    existing.time = time;
    existing.summary = sum;
    return;
  }
  const idx = state.planHistory.length + 1;
  state.planHistory.push({
    id: `run_${idx}`,
    sig,
    time,
    config: { ...cfg },
    items: [...items],
    summary: sum,
    label: `#${idx} · ${planLabel(cfg)} · ${profileLabel(cfg.profile)} · ${budgetTxt} (${fmtMoney(sum.value)})`
  });
}

function renderCompareSelectors() {
  const selA = document.getElementById("selectPlanA");
  const selB = document.getElementById("selectPlanB");
  const optsA = [`<option value="">-- Chọn phương án A --</option>`]
    .concat(state.planHistory.map(r => `<option value="${r.id}" ${state.compareIdA === r.id ? "selected" : ""}>${r.label}</option>`));
  const optsB = [`<option value="">-- Chọn phương án B --</option>`]
    .concat(state.planHistory.map(r => `<option value="${r.id}" ${state.compareIdB === r.id ? "selected" : ""}>${r.label}</option>`));
  selA.innerHTML = optsA.join("");
  selB.innerHTML = optsB.join("");
  document.getElementById("savedRunsCount").textContent = `Đã lưu ${state.planHistory.length} phương án đã chạy`;
}

async function renderCompareScreen() {
  renderCompareSelectors();
  const runA = state.planHistory.find(r => r.id === state.compareIdA);
  const runB = state.planHistory.find(r => r.id === state.compareIdB);
  const emptyEl = document.getElementById("compareEmptyState");
  const resEl = document.getElementById("compareResults");

  if (!runA || !runB) {
    emptyEl.classList.remove("hidden");
    resEl.classList.add("hidden");
    if (state.planHistory.length < 2) {
      document.getElementById("emptyCompareTitle").textContent = `Bạn mới chạy ${state.planHistory.length} phương án`;
      document.getElementById("emptyCompareDesc").innerHTML =
        `Hãy quay lại tab <strong>Kế hoạch đặt hàng</strong>, thay đổi tham số (VD: đổi Service Level, Coverage Days, Tiêu chí xếp hạng hoặc Giới hạn đơn vị) và bấm <strong>Lập kế hoạch</strong> để lưu thêm phương án thứ 2.`;
    } else {
      document.getElementById("emptyCompareTitle").textContent = "Chưa chọn đủ 2 phương án để so sánh";
      document.getElementById("emptyCompareDesc").innerHTML =
        `Bạn đã có <strong>${state.planHistory.length} phương án</strong> đã chạy. Hãy chọn <strong>Phương án A</strong> và <strong>Phương án B</strong> ở 2 ô phía trên để xem bảng so sánh.`;
    }
    return;
  }

  emptyEl.classList.add("hidden");
  resEl.classList.remove("hidden");

  const cfgA = runA.config;
  const cfgB = runB.config;
  const planA = runA.items;
  const planB = runB.items;
  const sumA = summarizePlan(planA);
  const sumB = summarizePlan(planB);

  document.getElementById("planATitle").textContent = planLabel(cfgA);
  document.getElementById("planAMeta").textContent = `Ngày ${fmtDateVN(cfgA.date)} · ${profileLabel(cfgA.profile)} · Giới hạn: ${cfgA.unitBudget ? `${fmtNum(cfgA.unitBudget)} đv` : "Không giới hạn"}`;
  document.getElementById("planAStats").innerHTML = `
    <div class="stat-mini"><span>Số sản phẩm đặt mua</span><strong>${sumA.lines} sản phẩm</strong></div>
    <div class="stat-mini"><span>Tổng số lượng đặt</span><strong>${fmtNum(sumA.units)} đv</strong></div>
    <div class="stat-mini"><span>Tổng tiền ước tính</span><strong>${fmtMoney(sumA.value)}</strong></div>
    <div class="stat-mini"><span>Nhóm A được cấp đủ</span><strong>${sumA.aCovered}%</strong></div>
  `;

  document.getElementById("planBTitle").textContent = planLabel(cfgB);
  document.getElementById("planBMeta").textContent = `Ngày ${fmtDateVN(cfgB.date)} · ${profileLabel(cfgB.profile)} · Giới hạn: ${cfgB.unitBudget ? `${fmtNum(cfgB.unitBudget)} đv` : "Không giới hạn"}`;
  document.getElementById("planBStats").innerHTML = `
    <div class="stat-mini"><span>Số sản phẩm đặt mua</span><strong>${sumB.lines} sản phẩm</strong></div>
    <div class="stat-mini"><span>Tổng số lượng đặt</span><strong>${fmtNum(sumB.units)} đv</strong></div>
    <div class="stat-mini"><span>Tổng tiền ước tính</span><strong>${fmtMoney(sumB.value)}</strong></div>
    <div class="stat-mini"><span>Nhóm A được cấp đủ</span><strong>${sumB.aCovered}%</strong></div>
  `;

  const dVal = sumB.value - sumA.value;
  const dValPct = sumA.value ? Math.round((dVal / sumA.value) * 100) : 0;
  const dCovA = sumB.aCovered - sumA.aCovered;
  const dCuts = sumB.cuts - sumA.cuts;

  document.getElementById("deltaList").innerHTML = `
    <div class="delta-item">
      <span>Chênh lệch tiền đặt</span>
      <span class="${dVal <= 0 ? "delta-pos" : "delta-neg"}">${dVal >= 0 ? "+" : ""}${fmtMoney(dVal)} (${dValPct >= 0 ? "+" : ""}${dValPct}%)</span>
    </div>
    <div class="delta-item">
      <span>Nhóm A được cấp đủ</span>
      <span class="${dCovA >= 0 ? "delta-pos" : "delta-neg"}">${dCovA >= 0 ? "+" : ""}${dCovA}%</span>
    </div>
    <div class="delta-item">
      <span>Số sản phẩm bị cắt bớt</span>
      <span class="${dCuts <= 0 ? "delta-pos" : "delta-neg"}">${dCuts >= 0 ? "+" : ""}${dCuts} sản phẩm</span>
    </div>
  `;

  // Overlap
  const setA = new Set(planA.filter(i => i.allocated > 0).map(i => i.sku));
  const setB = new Set(planB.filter(i => i.allocated > 0).map(i => i.sku));
  const shared = [...setA].filter(s => setB.has(s));
  const onlyA = [...setA].filter(s => !setB.has(s));
  const onlyB = [...setB].filter(s => !setA.has(s));
  const totalU = Math.max(1, shared.length + onlyA.length + onlyB.length);

  document.getElementById("overlapText").textContent =
    `${shared.length} SKU chung · ${onlyA.length} chỉ có ở A · ${onlyB.length} chỉ có ở B`;
  document.getElementById("overlapBar").innerHTML = `
    ${onlyA.length ? `<div class="ov-a" style="width:${(onlyA.length / totalU) * 100}%">${onlyA.length} chỉ ở A</div>` : ""}
    <div class="ov-shared" style="width:${(shared.length / totalU) * 100}%">${shared.length} SKU chung</div>
    ${onlyB.length ? `<div class="ov-b" style="width:${(onlyB.length / totalU) * 100}%">${onlyB.length} chỉ ở B</div>` : ""}
  `;

  // Diff table
  const mapA = Object.fromEntries(planA.map(i => [i.sku, i]));
  const mapB = Object.fromEntries(planB.map(i => [i.sku, i]));
  const allSkus = [...new Set([...Object.keys(mapA), ...Object.keys(mapB)])];

  const diffs = allSkus.map(sku => {
    const a = mapA[sku], b = mapB[sku];
    const ref = a || b;
    const qa = a ? a.allocated : 0;
    const qb = b ? b.allocated : 0;
    const d = qb - qa;
    let reason = "Không đổi";
    if (d > 0) {
      if (cfgB.abcService && ref.abc === "A") reason = "Nhóm A nâng mức phục vụ lên 98%";
      else if (cfgB.policy === "coverage") reason = `Bao phủ ${cfgB.coverageDays} ngày cao hơn mức hiện tại`;
      else reason = "Được tăng ưu tiên / nới ngân sách ở Phương án B";
    } else if (d < 0) {
      if (cfgB.abcService && ref.abc === "C") reason = "Nhóm C hạ mức phục vụ xuống 90%";
      else if (cfgB.policy === "coverage") reason = "Bao phủ bỏ qua tồn an toàn (CV cao)";
      else reason = "Giảm thứ tự ưu tiên theo chiến lược xếp hạng B";
    }
    return { sku, name: ref.name, abc: ref.abc, qa, qb, d, reason };
  }).sort((x, y) => Math.abs(y.d) - Math.abs(x.d));

  const maxAbs = Math.max(10, ...diffs.map(x => Math.abs(x.d)));
  document.getElementById("diffTableBody").innerHTML = diffs.map(row => {
    const w = Math.min(50, Math.round((Math.abs(row.d) / maxAbs) * 50));
    const bar = row.d > 0
      ? `<div class="diff-fill-pos" style="width:${w}%"></div>`
      : row.d < 0 ? `<div class="diff-fill-neg" style="width:${w}%"></div>` : "";
    return `
      <tr>
        <td><strong>${row.name}</strong> <span class="field-hint">(${row.sku})</span></td>
        <td><span class="badge badge-${row.abc.toLowerCase()}">Nhóm ${row.abc}</span></td>
        <td class="text-right">${row.qa}</td>
        <td class="text-right"><strong>${row.qb}</strong></td>
        <td>
          <div class="diff-bar-wrap">
            <span class="diff-val" style="color:${row.d > 0 ? "#059669" : row.d < 0 ? "#dc2626" : "#64748b"}">${row.d > 0 ? "+" : ""}${row.d}</span>
            <div class="diff-track">${bar}</div>
          </div>
        </td>
        <td style="color:#475569;">${row.reason}</td>
      </tr>
    `;
  }).join("");

  renderSavedSessions();
}

async function renderHistoryScreen() {
  if (state.live) {
    try {
      const ses = await apiFetch("/api/sessions");
      state.savedSessions = ses.sessions || [];
    } catch { /* keep cached */ }
  }

  const sel = document.getElementById("historySessionSelect");
  const emptyEl = document.getElementById("historyEmptyState");
  const tableCard = document.getElementById("historyTableCard");
  const bar = document.getElementById("historySelectorBar");
  document.getElementById("historyCountLabel").textContent = `${state.savedSessions.length} phiên đã lưu`;

  if (!state.savedSessions.length) {
    emptyEl.classList.remove("hidden");
    tableCard.classList.add("hidden");
    bar.classList.add("hidden");
    return;
  }

  emptyEl.classList.add("hidden");
  tableCard.classList.remove("hidden");
  bar.classList.remove("hidden");

  const prev = sel.value;
  sel.innerHTML = state.savedSessions.map((s, idx) => {
    const id = s.session_id || `local_${idx}`;
    return `<option value="${id}">Ngày ${s.date} · lưu lúc ${s.time} · ${s.approved} dòng duyệt (${fmtNum(s.units)} đv · ${fmtMoney(s.value)})</option>`;
  }).join("");
  if (prev && [...sel.options].some(o => o.value === prev)) sel.value = prev;

  await renderHistoryDetail(sel.value);
}

async function renderHistoryDetail(sessionId) {
  const tbody = document.getElementById("historyTableBody");
  let rows = [];
  if (state.live && sessionId && !sessionId.startsWith("local_")) {
    try {
      const res = await apiFetch(`/api/sessions/${encodeURIComponent(sessionId)}`);
      rows = res.rows || [];
    } catch (err) {
      tbody.innerHTML = `<tr><td colspan="7" style="text-align:center;padding:24px;color:#dc2626;">Không tải được phiên: ${err.message}</td></tr>`;
      return;
    }
  } else {
    const s = state.savedSessions.find((x, idx) => (x.session_id || `local_${idx}`) === sessionId);
    rows = s?.rows || [];
  }

  if (!rows.length) {
    tbody.innerHTML = `<tr><td colspan="7" style="text-align:center;padding:24px;color:#64748b;">Phiên mẫu chưa có chi tiết dòng. Hãy lưu 1 phiên mới từ tab Kế hoạch đặt hàng.</td></tr>`;
    return;
  }

  const stLabel = { approved: "Duyệt", rejected: "Bỏ qua", pending: "Chờ" };
  const stBadge = { approved: "badge-success", rejected: "badge-c", pending: "badge-warn" };
  tbody.innerHTML = rows.map(r => `
    <tr>
      <td><strong>#${r.rank}</strong></td>
      <td><div class="sku-name">${r.name}</div><div class="sku-meta"><span>${r.sku}</span></div></td>
      <td class="text-right">${r.suggested} ${r.unit}</td>
      <td class="text-right">${r.allocated} ${r.unit}</td>
      <td><span class="badge ${stBadge[r.status] || "badge-c"}">${stLabel[r.status] || r.status}</span></td>
      <td class="text-right"><strong>${r.qty != null ? `${r.qty} ${r.unit}` : "—"}</strong></td>
      <td style="color:#475569;">${r.note || "—"}</td>
    </tr>
  `).join("");
}

function renderSavedSessions() {
  if (state.activeTab === "history") renderHistoryScreen();
}

// --- WIRING CONTROLS ---
function readSidebarToConfig() {
  const policy = document.querySelector('input[name="policy"]:checked').value;
  return {
    date: document.getElementById("analysisDate").value,
    policy,
    serviceLevel: parseInt(document.getElementById("serviceLevel").value, 10),
    abcService: document.getElementById("abcService").checked,
    reviewDays: Math.max(1, parseInt(document.getElementById("reviewDays").value || "7", 10)),
    leadDays: Math.max(0, parseInt(document.getElementById("leadDays").value || "2", 10)),
    coverageDays: Math.max(1, parseInt(document.getElementById("coverageDays").value || "14", 10)),
    profile: document.getElementById("rankProfile").value,
    unitBudget: Math.max(0, parseInt(document.getElementById("unitBudget").value || "0", 10)),
    pstar: parseFloat(document.getElementById("pstar").value),
    topK: Math.max(1, parseInt(document.getElementById("topK").value || "50", 10))
  };
}

function markStale() {
  state.stale = true;
  document.getElementById("staleBanner").classList.remove("hidden");
}

async function runPlan() {
  state.config = readSidebarToConfig();
  state.stale = false;
  document.getElementById("staleBanner").classList.add("hidden");
  document.getElementById("topDateLabel").textContent = fmtDateVN(state.config.date);

  if (state.live) {
    try {
      const res = await apiFetch("/api/plan", {
        method: "POST",
        body: JSON.stringify(state.config)
      });
      state.plan = res.items;
      state.activeSkus = res.active_skus;
      state.candidatesCount = res.candidates;
    } catch (err) {
      showToast(`Lỗi lập kế hoạch: ${err.message}`);
      return;
    }
  } else {
    state.plan = buildPlan(state.config);
    state.activeSkus = 642;
    state.candidatesCount = state.plan.length;
  }

  recordPlanRun(state.config, state.plan);
  syncDecisionsFromPlan();
  renderPipeline();
  renderTriagePills();
  renderTable();
  if (state.activeTab === "compare") renderCompareScreen();
}

function initEvents() {
  // Tabs
  document.querySelectorAll(".tab-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      state.activeTab = btn.dataset.tab;
      document.querySelectorAll(".tab-btn").forEach(b => b.classList.toggle("active", b === btn));
      document.getElementById("screen-workbench").classList.toggle("hidden", state.activeTab !== "workbench");
      document.getElementById("screen-compare").classList.toggle("hidden", state.activeTab !== "compare");
      document.getElementById("screen-history").classList.toggle("hidden", state.activeTab !== "history");
      if (state.activeTab === "compare") renderCompareScreen();
      if (state.activeTab === "history") renderHistoryScreen();
    });
  });

  document.getElementById("historySessionSelect").addEventListener("change", e => {
    renderHistoryDetail(e.target.value);
  });

  document.getElementById("modelInfoBtn").addEventListener("click", () => {
    document.querySelector('[data-tab="compare"]').click();
  });

  // Sidebar live feedback
  document.querySelectorAll('input[name="policy"]').forEach(r => {
    r.addEventListener("change", () => {
      const isSL = r.value === "service_level";
      document.getElementById("serviceLevelControls").classList.toggle("hidden", !isSL);
      document.getElementById("coverageControls").classList.toggle("hidden", isSL);
      document.querySelectorAll(".radio-card").forEach(c => c.classList.toggle("active", c.contains(r)));
      markStale();
    });
  });

  document.getElementById("serviceLevel").addEventListener("input", e => {
    document.getElementById("serviceLevelVal").textContent = `${e.target.value}%`;
    markStale();
  });

  document.getElementById("pstar").addEventListener("input", e => {
    document.getElementById("pstarVal").textContent = fmtNum(parseFloat(e.target.value), 2);
    markStale();
  });

  ["analysisDate", "abcService", "reviewDays", "leadDays", "coverageDays", "rankProfile", "unitBudget", "topK"].forEach(id => {
    document.getElementById(id).addEventListener("change", markStale);
  });

  document.getElementById("runPlanBtn").addEventListener("click", () => {
    runPlan();
    showToast("Đã cập nhật kế hoạch đặt hàng theo thiết lập mới.");
  });

  // Search & Bulk actions
  document.getElementById("searchInput").addEventListener("input", e => {
    state.search = e.target.value;
    renderTable();
  });

  document.getElementById("approveAllBtn").addEventListener("click", () => {
    state.plan.forEach(i => {
      if (i.allocated > 0) state.decisions[i.sku] = { ...state.decisions[i.sku], status: "approved", qty: i.allocated };
    });
    renderTable();
    showToast("Đã duyệt nhanh tất cả các dòng có phân bổ.");
  });

  document.getElementById("resetDecisionsBtn").addEventListener("click", () => {
    state.plan.forEach(i => {
      state.decisions[i.sku] = { status: "pending", qty: i.allocated, note: "" };
    });
    renderTable();
    showToast("Đã đặt lại trạng thái quyết định.");
  });

  // Save & CSV
  document.getElementById("saveSessionBtn").addEventListener("click", async () => {
    let approved = 0, units = 0, value = 0;
    state.plan.forEach(i => {
      const d = state.decisions[i.sku];
      if (d && d.status === "approved") {
        approved++;
        units += d.qty;
        value += d.qty * i.unitPrice;
      }
    });
    if (state.live) {
      try {
        await apiFetch("/api/decisions", {
          method: "POST",
          body: JSON.stringify({ config: state.config, decisions: state.decisions })
        });
        const ses = await apiFetch("/api/sessions");
        state.savedSessions = ses.sessions || [];
        renderSavedSessions();
        showToast(`Đã lưu vào SQLite (${approved} dòng duyệt · ${fmtNum(units)} đv).`);
      } catch (err) {
        showToast(`Lỗi lưu quyết định: ${err.message}`);
      }
      return;
    }
    const now = new Date();
    const time = `${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}`;
    const savedRows = state.plan.map(i => {
      const d = state.decisions[i.sku] || { status: "pending", qty: null, note: "" };
      return { rank: i.rank, sku: i.sku, name: i.name, unit: i.unit, suggested: i.suggested, allocated: i.allocated, status: d.status, qty: d.status === "approved" ? d.qty : null, note: d.note };
    });
    state.savedSessions.unshift({ session_id: `local_${Date.now()}`, date: fmtDateVN(state.config.date), time, approved, units, value, rows: savedRows });
    showToast(`Đã lưu phiên quyết định (${approved} dòng duyệt · ${fmtNum(units)} đv).`);
  });

  document.getElementById("exportCsvBtn").addEventListener("click", () => {
    const header = ["Hang", "Ma_SKU", "San_pham", "ABC", "Rui_ro", "Ton_quay", "Ton_kho", "MA90", "De_xuat", "Phan_bo", "Quyet_dinh", "SL_duyet"];
    const lines = state.plan.map(i => {
      const d = state.decisions[i.sku] || { status: "pending", qty: 0 };
      return [i.rank, i.sku, `"${i.name}"`, i.abc, i.risk, i.dispensary, i.storeroom, i.ma90, i.suggested, i.allocated, d.status, d.qty].join(",");
    });
    const blob = new Blob(["\uFEFF" + [header.join(","), ...lines].join("\n")], { type: "text/csv;charset=utf-8;" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `de-xuat-dat-hang-${state.config.date}.csv`;
    a.click();
    showToast("Đã tải file CSV kế hoạch đặt hàng.");
  });

  // Drawer interactions
  document.getElementById("closeDrawerBtn").addEventListener("click", closeDrawer);
  document.getElementById("drawerBackdrop").addEventListener("click", e => {
    if (e.target.id === "drawerBackdrop") closeDrawer();
  });

  document.querySelectorAll("#drawerDecisionToggle .seg-btn").forEach(btn => {
    btn.addEventListener("click", () => setDrawerToggle(btn.dataset.status));
  });

  const qtyInp = document.getElementById("drawerQtyInput");
  const refreshWhatIf = () => {
    const item = state.plan.find(i => i.sku === state.selectedSku);
    if (item) updateWhatIfImpact(item, Math.max(0, parseInt(qtyInp.value || "0", 10)));
  };
  document.getElementById("qtyMinus").addEventListener("click", () => {
    qtyInp.value = Math.max(0, parseInt(qtyInp.value || "0", 10) - 5);
    refreshWhatIf();
  });
  document.getElementById("qtyPlus").addEventListener("click", () => {
    qtyInp.value = parseInt(qtyInp.value || "0", 10) + 5;
    refreshWhatIf();
  });
  qtyInp.addEventListener("input", refreshWhatIf);

  document.getElementById("confirmDrawerBtn").addEventListener("click", () => {
    const sku = state.selectedSku;
    if (!sku) return;
    const activeSeg = document.querySelector("#drawerDecisionToggle .seg-btn.active");
    state.decisions[sku] = {
      status: activeSeg ? activeSeg.dataset.status : "approved",
      qty: Math.max(0, parseInt(qtyInp.value || "0", 10)),
      note: document.getElementById("drawerNoteInput").value.trim()
    };
    closeDrawer();
    showToast(`Đã cập nhật quyết định cho ${sku}.`);
  });

  // Compare screen controls
  document.getElementById("selectPlanA").addEventListener("change", e => {
    state.compareIdA = e.target.value;
    renderCompareScreen();
  });

  document.getElementById("selectPlanB").addEventListener("change", e => {
    state.compareIdB = e.target.value;
    renderCompareScreen();
  });

  document.getElementById("clearCompareBtn").addEventListener("click", () => {
    state.compareIdA = "";
    state.compareIdB = "";
    renderCompareScreen();
  });

  document.getElementById("goToWorkbenchBtn").addEventListener("click", () => {
    document.querySelector('[data-tab="workbench"]').click();
  });
}

// Boot: auto-connect to Python backend if served over HTTP, fallback to offline demo otherwise
async function boot() {
  initEvents();
  if (window.location.protocol !== "file:") {
    try {
      const meta = await apiFetch("/api/meta");
      state.live = true;
      state.meta = meta;
      const dateInp = document.getElementById("analysisDate");
      dateInp.min = meta.min_date;
      dateInp.max = meta.max_date;
      dateInp.value = meta.max_date;
      document.getElementById("unitBudget").value = "0";
      document.getElementById("modelInfoBtn").innerHTML =
        `<span class="status-dot"></span><span>${meta.model_version} · ${meta.horizon_days} ngày · <strong id="topDateLabel">${fmtDateVN(meta.max_date)}</strong> · Live DW</span>`;
      const ses = await apiFetch("/api/sessions");
      state.savedSessions = ses.sessions || [];
    } catch {
      state.live = false;
    }
  }
  await runPlan();
}

boot();
