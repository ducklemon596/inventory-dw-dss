/* Shared by the three role pages: API calls, the signed-in user, the one-line environment,
   the role guide (what you decide, how the system helps, which model answers which question)
   and the model flow. Exposed as window.DSS. */
(function () {
  const ROLE_GUIDE = {
    purchaser: {
      decision: "Mỗi tuần: mua mã nào, mua bao nhiêu, mã nào trước nếu bị giới hạn.",
      help: "Từ {active} mã đang bán, hệ thống lọc ra những mã có thể thiếu trong {horizon} ngày tới, tính sẵn số lượng theo chính sách chủ nhà thuốc chọn, và cho xem bằng chứng của từng mã.",
      steps: [
        "Bấm Lập kế hoạch",
        "Lọc theo lý do: cần mua gấp, lấy từ kho sau, bán tăng đột biến",
        "Bấm Lý do khi chưa chắc",
        "Sửa số lượng nếu cần, rồi Lưu quyết định"
      ],
      models: { MB1: "biết tồn còn đủ bán mấy ngày", MB2: "biết mã nào cần xem tuần này", MB3: "biết nên đặt bao nhiêu", MB4: "biết mã nào làm trước khi bị giới hạn" }
    },
    counter: {
      decision: "Mỗi ngày: chuyển mã nào từ kho sau ra quầy và chuyển bao nhiêu.",
      help: "Hệ thống so tồn quầy với lượng bán mỗi ngày, chỉ ra mã kho sau còn hàng, gợi ý số lượng đủ bán cho số ngày bạn chọn và đưa mã gấp nhất lên đầu.",
      steps: [
        "Làm từ trên xuống: mã quầy trống đứng đầu",
        "Chuyển hàng, sửa số lượng nếu chuyển khác gợi ý",
        "Bấm Đã chuyển",
        "Mã hết cả quầy lẫn kho: báo người đặt hàng"
      ],
      models: { MB1: "biết quầy còn đủ bán mấy ngày và cần chuyển bao nhiêu", MB2: "biết vì sao một mã bị cảnh báo" }
    },
    owner: {
      decision: "Hằng tháng: chọn mức phục vụ, giới hạn đặt hàng, và xem cảnh báo có đáng tin không.",
      help: "Hệ thống chạy lại từng chính sách trên lượng bán thật của nửa năm qua, thử chính sách trên dữ liệu hôm nay, đo độ đúng của cảnh báo và cho thấy nhân viên đã làm gì.",
      steps: [
        "Xem mã nào đang có nguy cơ, ở nhóm hàng nào",
        "Chọn một chính sách trong bảng đánh đổi",
        "Xem kế hoạch tuần này đổi ra sao rồi bấm Áp dụng",
        "Kiểm tra độ đúng của cảnh báo"
      ],
      models: { MB2: "biết cảnh báo đúng đến đâu", MB3: "biết mỗi mức phục vụ tốn bao nhiêu tồn kho", MB4: "biết giới hạn đặt hàng làm thiếu mã nào" }
    }
  };

  const MODEL_INFO = {
    MB1: { name: "Dự báo lượng bán", how: "Trung bình 90 ngày gần nhất" },
    MB2: { name: "Cảnh báo thiếu hàng", how: "Học máy trên 35 chỉ số tồn và bán" },
    MB3: { name: "Tính số lượng đặt", how: "Mức cần có trừ tồn hiện có" },
    MB4: { name: "Xếp hạng và phân bổ", how: "Chia giới hạn theo thứ tự ưu tiên" }
  };

  async function api(url, options = {}) {
    const res = await fetch(url, {
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      ...options
    });
    if (res.status === 401) {
      window.location.href = "/login";
      throw new Error("Phiên đăng nhập đã hết");
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || `Máy chủ trả lỗi ${res.status}`);
    return data;
  }

  function esc(value) {
    return String(value ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  function fmtNum(n, digits = 0) {
    if (n === null || n === undefined || Number.isNaN(n)) return "–";
    return Number(n).toLocaleString("vi-VN", { minimumFractionDigits: digits, maximumFractionDigits: digits });
  }

  function fmtMoney(v) {
    if (v === null || v === undefined) return "–";
    const a = Math.abs(v);
    if (a >= 1e9) return `${fmtNum(v / 1e9, 2)} tỷ`;
    if (a >= 1e6) return `${fmtNum(v / 1e6, 1)} tr`;
    if (a >= 1e3) return `${fmtNum(v / 1e3, 0)} k`;
    return `${fmtNum(v, 0)} đ`;
  }

  function fmtDate(iso) {
    if (!iso) return "–";
    const [y, m, d] = String(iso).slice(0, 10).split("-");
    return `${d}/${m}/${y}`;
  }

  function fmtPct(x, digits = 0) {
    return x === null || x === undefined ? "–" : `${fmtNum(x * 100, digits)}%`;
  }

  function riskLevel(r) {
    if (r >= 0.6) return { label: "cao", cls: "text-danger" };
    if (r >= 0.3) return { label: "trung bình", cls: "text-warn" };
    return { label: "thấp", cls: "muted" };
  }

  function fill(text, ctx) {
    return text
      .replace("{active}", fmtNum(ctx?.data?.active_skus ?? 0))
      .replace("{horizon}", ctx?.model?.horizon_days ?? 14);
  }

  async function mountUser(slot) {
    const me = await api("/api/me");
    slot.innerHTML = `
      <div class="user-name"><strong>${esc(me.displayName)}</strong><span>${esc(me.roleLabel)}</span></div>
      <button class="btn btn-ghost btn-sm" id="logoutBtn" type="button">Đăng xuất</button>`;
    slot.querySelector("#logoutBtn").addEventListener("click", async () => {
      await fetch("/api/logout", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
      window.location.href = "/login";
    });
    return me;
  }

  function policyText(p) {
    if (!p) return "mặc định (chủ nhà thuốc chưa đặt)";
    const s = p.settings || {};
    const qty = s.policy === "coverage" ? `đủ bán ${s.coverageDays} ngày`
      : s.abcService ? "mức phục vụ theo nhóm A/B/C" : `mức phục vụ ${s.serviceLevel}%`;
    const budget = s.unitBudget ? `, tối đa ${fmtNum(s.unitBudget)} đơn vị mỗi đợt` : "";
    return `${qty}${budget}`;
  }

  /* One quiet line: where the data comes from, how fresh it is, which model, which policy. */
  function renderContext(el, ctx) {
    const m = ctx.model, d = ctx.data, ev = m.evaluation;
    el.innerHTML = `
      <span>Dữ liệu đến <b>${fmtDate(d.end_date)}</b> · ${fmtNum(d.active_skus)} mã đang bán</span>
      <span>Cảnh báo ${m.horizon_days} ngày: <b>${ev ? `đúng ${fmtPct(ev.precision_at_k)}` : "chưa kiểm định"}</b>${ev ? " ở 50 mã đầu" : ""}</span>
      <span>Chính sách: <b>${esc(policyText(ctx.policy))}</b></span>`;
  }

  function flowNode(id, uses) {
    const info = MODEL_INFO[id];
    const use = uses[id];
    return `
      <div class="flow-node ${use ? "is-used" : "is-dim"}">
        <strong>${esc(info.name)} <span class="model-badge" style="display:inline">${id}</span></strong>
        <span>${esc(info.how)}</span>
        <span class="flow-use">${use ? `Giúp bạn ${esc(use)}` : "Vai trò khác dùng"}</span>
      </div>`;
  }

  /* Closed by default: a returning user goes straight to the work. */
  function renderGuide(el, role, ctx) {
    const g = ROLE_GUIDE[role];
    const d = ctx.data, m = ctx.model, ev = m.evaluation;
    el.innerHTML = `
      <details class="guide">
        <summary>Hệ thống giúp bạn thế nào?</summary>
        <div class="guide-body">
          <div class="guide-cols">
            <div>
              <h4>Bạn quyết định</h4>
              <p>${esc(g.decision)}</p>
              <h4 class="mt-12">Hệ thống giúp</h4>
              <p>${esc(fill(g.help, ctx))}</p>
            </div>
            <div>
              <h4>Cách dùng</h4>
              <ol>${g.steps.map(s => `<li>${esc(s)}</li>`).join("")}</ol>
            </div>
            <div>
              <h4>Môi trường</h4>
              <dl>
                <div><dt>${esc(ctx.pharmacy.name)}</dt><dd>${ctx.pharmacy.locations.map(l => `${esc(l.name)}: ${esc(l.role.toLowerCase())}`).join(". ")}.</dd></div>
                <div><dt>Dữ liệu</dt><dd>${d.sources.map(esc).join(", ")}${d.start_date ? `, từ ${fmtDate(d.start_date)}` : ""} đến ${fmtDate(d.end_date)}.</dd></div>
                <div><dt>Mô hình ${esc(m.version)}</dt><dd>${ev
                  ? `Thử lại trên ${ev.evaluated_dates} tuần: ${fmtPct(ev.precision_at_k)} mã trong 50 mã đầu thật sự thiếu, chọn ngẫu nhiên chỉ ${fmtPct(ev.precision_at_k / ev.lift)}.`
                  : "Chưa có kết quả kiểm định."}</dd></div>
              </dl>
            </div>
          </div>
          <div>
            <h4>Các mô hình nối với nhau</h4>
            <div class="flow">
              <div class="flow-end">Kho dữ liệu: hoá đơn và sổ kho</div>
              <div class="flow-lanes">
                <div class="flow-lane"><span class="flow-arrow">→</span>${flowNode("MB1", g.models)}<span class="flow-arrow">→</span>${flowNode("MB3", g.models)}<span class="flow-arrow">↘</span></div>
                <div class="flow-lane"><span class="flow-arrow">→</span>${flowNode("MB2", g.models)}<span class="flow-arrow">→</span>${flowNode("MB4", g.models)}<span class="flow-arrow">→</span><div class="flow-end">Bạn xem lý do và quyết định</div></div>
              </div>
            </div>
            <p class="muted mt-10">MB2 chỉ chọn mã cần xem và thứ tự. Số lượng đến từ MB1 và MB3, MB4 chia theo giới hạn.</p>
          </div>
        </div>
      </details>`;
  }

  function formatFeature(value, kind) {
    if (value === null || value === undefined) return "không có";
    switch (kind) {
      case "money": return fmtMoney(value);
      case "days": return `${fmtNum(value, value < 10 ? 1 : 0)} ngày`;
      case "rate":
      case "ratio": return fmtNum(value, 2);
      case "flag": return value >= 0.5 ? "có" : "không";
      default: return fmtNum(value, value % 1 ? 1 : 0);
    }
  }

  /* MB2 explanation: each bar = how much the model's own score changes when this one input
     is reset to the pharmacy median. */
  function renderExplanation(el, ex) {
    if (!ex || !ex.available) {
      el.innerHTML = `<p class="muted">Mô hình hiện tại không giải thích được từng mã.</p>`;
      return;
    }
    const top = ex.effects[0];
    const max = Math.max(0.01, ...ex.effects.map(e => Math.abs(e.effect)));
    el.innerHTML = `
      ${top ? `<p class="explain-foot" style="margin:0 0 10px">Nếu <b>${esc(top.label.toLowerCase())}</b> ở mức bình thường như các mã khác, điểm nguy cơ sẽ là <b>${fmtNum((top.score_with_median ?? ex.score) * 100, 0)}</b> thay vì <b>${fmtNum(ex.score * 100, 0)}</b> trên 100.</p>` : ""}
      <div class="explain-list">
        ${ex.effects.map(e => {
          const up = e.effect > 0;
          return `
          <div class="explain-row">
            <div class="explain-label">
              <strong>${esc(e.label)}</strong>
              <span>Mã này ${formatFeature(e.value, e.kind)}, thường ${formatFeature(e.median, e.kind)}</span>
            </div>
            <div class="explain-bar-wrap"><div class="explain-bar ${up ? "up" : "down"}" style="width:${Math.round(Math.abs(e.effect) / max * 100)}%"></div></div>
            <div class="explain-effect ${up ? "up" : ""}">${up ? "+" : "−"}${fmtNum(Math.abs(e.effect) * 100, 0)} điểm</div>
          </div>`;
        }).join("")}
      </div>
      <p class="explain-lead mt-10">Cách tính: đổi từng chỉ số về mức trung vị của ${fmtNum(ex.reference_size)} mã đang bán rồi chạy lại chính mô hình. "Thường" là mức trung vị đó.</p>`;
  }

  function showToast(msg) {
    let el = document.getElementById("toast");
    if (!el) {
      el = document.createElement("div");
      el.id = "toast";
      el.className = "toast hidden";
      el.setAttribute("role", "status");
      document.body.appendChild(el);
    }
    el.textContent = msg;
    el.classList.remove("hidden");
    clearTimeout(el._t);
    el._t = setTimeout(() => el.classList.add("hidden"), 3200);
  }

  window.DSS = {
    api, esc, fmtNum, fmtMoney, fmtDate, fmtPct, riskLevel, mountUser, renderContext, renderGuide,
    renderExplanation, formatFeature, policyText, showToast, MODEL_INFO
  };
})();
