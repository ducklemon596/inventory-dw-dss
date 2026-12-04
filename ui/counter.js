/* Counter staff: refill the shelf from the storeroom, most urgent first. */
const { api, esc, fmtNum, fmtMoney, showToast } = window.DSS;

const cs = { ctx: null, data: null, qty: {} };

/* One short line under the product: the reason this row is here. */
function shortReason(r) {
  if (r.shelf <= 0) return `<span class="sub text-danger">Quầy trống, mất khoảng ${fmtMoney(r.revenuePerDay)} mỗi ngày</span>`;
  return `<span class="sub text-warn">Quầy đủ bán ${fmtNum(r.shelfDos, 1)} ngày</span>`;
}

/* The full story, for the side panel. */
function fullReason(r, shelfDays) {
  const parts = [];
  if (r.shelf <= 0) parts.push(`Quầy đã trống trong khi kho sau còn ${fmtNum(r.storeroom)} ${esc(r.unit)}.`);
  else parts.push(`Quầy còn ${fmtNum(r.shelf)} ${esc(r.unit)}, đủ bán khoảng ${fmtNum(r.shelfDos, 1)} ngày, ít hơn ${fmtNum(shelfDays)} ngày bạn chọn.`);
  if (r.stockoutDays90 > 0) parts.push(`Quầy đã trống ${r.stockoutDays90} ngày trong 90 ngày qua.`);
  if (r.daysSinceTransfer !== null && r.daysSinceTransfer >= 14) parts.push(`Lần chuyển ra quầy gần nhất cách đây ${fmtNum(r.daysSinceTransfer)} ngày.`);
  if (r.negativeShelf) parts.push(`Sổ quầy đang âm, nên đếm lại hàng trên kệ.`);
  return parts.join(" ");
}

function renderFigures(s) {
  document.getElementById("counterKpis").innerHTML = `
    <div class="figure ${s.transfer ? "alert" : ""}"><b>${fmtNum(s.transfer)}</b><span>mã cần chuyển ra quầy</span></div>
    <div class="figure"><b>${fmtNum(s.doneToday)}</b><span>đã chuyển trong ngày</span></div>
    <div class="figure"><b>${fmtNum(s.noBackup)}</b><span>mã hết cả quầy và kho</span></div>`;
}

function renderTransfer() {
  const rows = cs.data.transfer;
  const body = document.getElementById("transferBody");
  if (!rows.length) {
    body.innerHTML = `<tr><td colspan="6" class="empty-note">Quầy đủ hàng cho ${fmtNum(cs.data.shelfDays)} ngày tới. Không cần chuyển thêm.</td></tr>`;
    return;
  }
  body.innerHTML = rows.map(r => {
    const done = r.done.length > 0;
    const doneQty = r.done.reduce((s, t) => s + t.quantity, 0);
    const qty = cs.qty[r.sku] ?? r.suggested;
    const rowCls = done ? "done" : r.shelf <= 0 ? "now-empty" : "now-low";
    return `
      <tr class="${rowCls}">
        <td><strong>${esc(r.name)}</strong>${done ? `<span class="sub">Đã chuyển ${fmtNum(doneQty)} ${esc(r.unit)} (${esc(r.done[0].created_by)})</span>` : shortReason(r)}</td>
        <td class="num" data-label="Quầy">${fmtNum(Math.max(0, r.shelf))}</td>
        <td class="num" data-label="Kho sau">${fmtNum(r.storeroom)}</td>
        <td class="num" data-label="Bán/ngày">${fmtNum(r.ma90, 1)}</td>
        <td style="white-space:nowrap" class="cell-qty">
          ${done ? "" : `<input type="number" class="input qty-input" min="1" max="${r.storeroom}" value="${qty}" data-qty="${esc(r.sku)}" aria-label="Số lượng chuyển ${esc(r.name)}" /> ${esc(r.unit)}`}
        </td>
        <td style="white-space:nowrap" class="cell-actions">
          ${done ? "" : `<button class="btn btn-secondary btn-sm" data-done="${esc(r.sku)}" type="button">Đã chuyển</button>`}
          <button class="evidence-btn" data-why="${esc(r.sku)}" type="button">Lý do</button>
        </td>
      </tr>`;
  }).join("");
}

function renderNoBackup() {
  const rows = cs.data.noBackup;
  const body = document.getElementById("noBackupBody");
  if (!rows.length) {
    body.innerHTML = `<tr><td colspan="5" class="empty-note">Không có mã nào hết cả quầy lẫn kho sau.</td></tr>`;
    return;
  }
  body.innerHTML = rows.map(r => `
      <tr>
        <td><strong>${esc(r.name)}</strong><span class="sub">${esc(r.sku)}</span></td>
        <td class="num">${fmtNum(r.ma90, 1)} ${esc(r.unit)}</td>
        <td class="num">${fmtMoney(r.revenuePerDay)}</td>
        <td class="num">${fmtNum(r.stockoutDays90)}</td>
        <td><button class="evidence-btn" data-why="${esc(r.sku)}" type="button">Lý do</button></td>
      </tr>`).join("");
}

async function openPanel(sku) {
  const r = cs.data.transfer.find(t => t.sku === sku) || cs.data.noBackup.find(t => t.sku === sku);
  if (!r) return;
  const isTransfer = cs.data.transfer.includes(r);
  const target = r.ma90 * cs.data.shelfDays;
  const panel = document.getElementById("panel");
  panel.innerHTML = `
    <div class="panel-head">
      <div>
        <h2 id="panelTitle">${esc(r.name)}</h2>
        <span class="sub">${esc(r.sku)} · nhóm ${esc(r.abc)}</span>
      </div>
      <button class="btn btn-ghost btn-sm" id="closePanel" type="button">Đóng</button>
    </div>
    <div>
      <p class="action"><strong>${isTransfer ? `Chuyển ${fmtNum(r.suggested)} ${esc(r.unit)} từ kho sau ra quầy.` : "Báo người đặt hàng: cần mua mới."}</strong></p>
      <p class="mt-10">${fullReason(r, cs.data.shelfDays)}</p>
    </div>
    ${isTransfer ? `
    <section>
      <h3>Số gợi ý được tính thế nào <span class="model-badge">MB1</span></h3>
      <p>Bán ${fmtNum(r.ma90, 2)} ${esc(r.unit)} mỗi ngày × ${fmtNum(cs.data.shelfDays)} ngày = cần khoảng ${fmtNum(target, 1)} trên quầy.
      Quầy có ${fmtNum(Math.max(0, r.shelf))}, kho sau có ${fmtNum(r.storeroom)}, nên chuyển ${fmtNum(r.suggested)}.</p>
    </section>` : ""}
    <section>
      <h3>60 ngày qua</h3>
      <div class="role-chart" id="panelChart"><p class="muted">Đang tải...</p></div>
    </section>
    <section>
      <h3>Vì sao bị cảnh báo <span class="model-badge">MB2</span></h3>
      <div id="panelExplain"><p class="muted">Đang chạy lại mô hình...</p></div>
    </section>`;
  document.getElementById("panelBackdrop").classList.remove("hidden");
  const close = document.getElementById("closePanel");
  close.addEventListener("click", closePanel);
  close.focus();
  const date = cs.data.date;
  api(`/api/sku/${encodeURIComponent(sku)}/history?date=${date}&days=60`)
    .then(h => { document.getElementById("panelChart").innerHTML = window.DSSCharts.history(h.points); })
    .catch(e => { document.getElementById("panelChart").innerHTML = `<p class="muted">Không tải được lịch sử: ${esc(e.message)}</p>`; });
  api(`/api/sku/${encodeURIComponent(sku)}/explain?date=${date}`)
    .then(ex => window.DSS.renderExplanation(document.getElementById("panelExplain"), ex))
    .catch(e => { document.getElementById("panelExplain").innerHTML = `<p class="muted">Không giải thích được: ${esc(e.message)}</p>`; });
}

function closePanel() {
  document.getElementById("panelBackdrop").classList.add("hidden");
}

async function confirmTransfer(sku, button) {
  const r = cs.data.transfer.find(t => t.sku === sku);
  const qty = Number(cs.qty[sku] ?? r.suggested);
  if (!(qty > 0)) {
    showToast("Nhập số lượng lớn hơn 0.");
    return;
  }
  if (qty > r.storeroom) {
    showToast(`Kho sau chỉ còn ${fmtNum(r.storeroom)} ${r.unit}.`);
    return;
  }
  button.disabled = true;
  try {
    await api("/api/transfers", {
      method: "POST",
      body: JSON.stringify({ date: cs.data.date, lines: [{ sku_id: sku, product_name: r.name, quantity: qty, suggested: r.suggested }] })
    });
    showToast(`Đã ghi: chuyển ${fmtNum(qty)} ${r.unit} ${r.name}.`);
    await load();
  } catch (e) {
    button.disabled = false;
    showToast(`Chưa ghi được: ${e.message}`);
  }
}

async function load() {
  const date = document.getElementById("counterDate").value;
  const shelfDays = document.getElementById("shelfDays").value || 7;
  try {
    cs.data = await api(`/api/counter?date=${date}&shelfDays=${shelfDays}`);
  } catch (e) {
    document.getElementById("transferBody").innerHTML =
      `<tr><td colspan="6" class="empty-note">Không tải được danh sách: ${esc(e.message)}. Bấm Cập nhật để thử lại.</td></tr>`;
    return;
  }
  renderFigures(cs.data.summary);
  renderTransfer();
  renderNoBackup();
}

function initEvents() {
  document.getElementById("reloadBtn").addEventListener("click", load);
  document.getElementById("counterDate").addEventListener("change", load);
  document.getElementById("transferBody").addEventListener("input", e => {
    if (e.target.dataset.qty) cs.qty[e.target.dataset.qty] = Number(e.target.value);
  });
  document.body.addEventListener("click", e => {
    const why = e.target.closest("[data-why]");
    if (why) openPanel(why.dataset.why);
    const done = e.target.closest("[data-done]");
    if (done) confirmTransfer(done.dataset.done, done);
  });
  document.getElementById("panelBackdrop").addEventListener("click", e => {
    if (e.target.id === "panelBackdrop") closePanel();
  });
  document.addEventListener("keydown", e => { if (e.key === "Escape") closePanel(); });
}

async function boot() {
  initEvents();
  await window.DSS.mountUser(document.getElementById("userSlot"));
  cs.ctx = await api("/api/context");
  window.DSS.renderContext(document.getElementById("ctxStrip"), cs.ctx);
  window.DSS.renderGuide(document.getElementById("guideSlot"), "counter", cs.ctx);
  const meta = await api("/api/meta");
  const dateInput = document.getElementById("counterDate");
  dateInput.min = meta.min_date;
  dateInput.max = meta.max_date;
  dateInput.value = meta.max_date;
  await load();
}

boot().catch(e => {
  document.getElementById("transferBody").innerHTML =
    `<tr><td colspan="6" class="empty-note">Không tải được dữ liệu: ${esc(e.message)}. Tải lại trang để thử lại.</td></tr>`;
});
