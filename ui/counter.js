/* Counter staff: refill the shelf from the storeroom, most urgent first. */
const { api, esc, fmtNum, fmtMoney, showToast } = window.DSS;

const cs = {
  ctx: null,
  data: null,
  qty: {},
  pending: new Map(),
  checked: new Set(),
  focusSku: null,
};

/* One short line under the product: the reason this row is here. */
function shortReason(r) {
  if (r.shelf <= 0)
    return `<span class="sub text-danger">Quầy trống, mất khoảng ${fmtMoney(r.revenuePerDay)} mỗi ngày</span>`;
  return `<span class="sub text-warn">Quầy đủ bán ${fmtNum(r.shelfDos, 1)} ngày</span>`;
}

/* The full story, for the side panel. */
function fullReason(r, shelfDays) {
  const parts = [];
  if (r.shelf <= 0)
    parts.push(
      `Quầy đã trống trong khi kho sau còn ${fmtNum(r.storeroom)} ${esc(r.unit)}.`,
    );
  else
    parts.push(
      `Quầy còn ${fmtNum(r.shelf)} ${esc(r.unit)}, đủ bán khoảng ${fmtNum(r.shelfDos, 1)} ngày, ít hơn ${fmtNum(shelfDays)} ngày bạn chọn.`,
    );
  if (r.stockoutDays90 > 0)
    parts.push(`Quầy đã trống ${r.stockoutDays90} ngày trong 90 ngày qua.`);
  if (r.daysSinceTransfer !== null && r.daysSinceTransfer >= 14)
    parts.push(
      `Lần chuyển ra quầy gần nhất cách đây ${fmtNum(r.daysSinceTransfer)} ngày.`,
    );
  if (r.negativeShelf) parts.push(`Sổ quầy đang âm, nên đếm lại hàng trên kệ.`);
  return parts.join(" ");
}

function renderFigures(s) {
  document.getElementById("counterKpis").innerHTML = [
    window.DSS.metricCard(
      "Cần chuyển ra quầy",
      fmtNum(s.transfer),
      "mã thuốc đang cần bổ sung",
      "transfer",
      s.transfer > 0,
    ),
    window.DSS.metricCard(
      "Đã ghi nhận",
      fmtNum(s.doneToday),
      "lượt chuyển trong ngày",
      "check",
    ),
    window.DSS.metricCard(
      "Hết cả quầy và kho",
      fmtNum(s.noBackup),
      "mã cần người mua hàng xem xét",
      "box",
    ),
  ].join("");
}

function renderTransfer() {
  const rows = cs.data.transfer.filter(
    (r) => !r.done.length && !cs.pending.has(r.sku),
  );
  const body = document.getElementById("transferBody");
  body.innerHTML = rows.length
    ? rows
        .map(
          (
            r,
          ) => `<tr data-sku="${esc(r.sku)}" tabindex="0" class="${r.shelf <= 0 ? "now-empty" : "now-low"}">
    <td><div class="transfer-product">
      <label class="transfer-select"><input type="checkbox" data-check="${esc(r.sku)}" ${cs.checked.has(r.sku) ? "checked" : ""} aria-label="Chọn ${esc(r.name)}" /></label>
      <button class="evidence-btn" data-why="${esc(r.sku)}" aria-haspopup="dialog">${esc(r.name)}</button>
    </div>${shortReason(r)}${window.DSS.stockMeter(r.shelf, r.storeroom, r.ma90, cs.data.shelfDays, r.unit)}</td>
    <td class="num" data-label="Quầy">${fmtNum(r.shelf)}</td><td class="num" data-label="Kho sau">${fmtNum(r.storeroom)}</td><td class="num" data-label="Bán/ngày">${fmtNum(r.ma90, 1)}</td>
    <td class="cell-qty"><div class="stepper"><button class="step-btn" data-step="-1" data-for-sku="${esc(r.sku)}" aria-label="Bớt một ${esc(r.name)}">−</button><input type="number" class="input qty-input" min="1" max="${r.storeroom}" value="${cs.qty[r.sku] ?? r.suggested}" data-qty="${esc(r.sku)}" aria-label="Số lượng chuyển ${esc(r.name)}" /><button class="step-btn" data-step="1" data-for-sku="${esc(r.sku)}" aria-label="Thêm một ${esc(r.name)}">+</button></div><span class="sub">${esc(r.unit)}</span></td>
    <td class="cell-actions"><button class="btn btn-secondary" data-done="${esc(r.sku)}">Đã chuyển</button></td></tr>`,
        )
        .join("")
    : '<tr><td colspan="6" class="empty-note">Không còn mã cần chuyển trong danh sách này.</td></tr>';
  const done = cs.data.transfer.filter((r) => r.done.length);
  document.getElementById("doneCount").textContent = `(${done.length})`;
  document.getElementById("doneTransfers").innerHTML = done.length
    ? done
        .map(
          (r) =>
            `<div class="done-line"><span><strong>${esc(r.name)}</strong><span class="sub">${esc(r.done[0].created_by)}</span></span><span>Đã ghi nhận ${fmtNum(r.done.reduce((sum, t) => sum + t.quantity, 0))} ${esc(r.unit)}</span></div>`,
        )
        .join("")
    : '<p class="muted">Chưa có lượt chuyển được ghi nhận.</p>';
  document.getElementById("bulkTransferBtn").disabled = !rows.some((r) =>
    cs.checked.has(r.sku),
  );
  renderPending();
}

function renderPending() {
  document.getElementById("pendingTransfers").innerHTML = [...cs.pending]
    .map(
      ([sku, p]) =>
        `<div class="pending-line"><span>${esc(p.row.name)} · ${fmtNum(p.qty)} ${esc(p.row.unit)}<span class="sub">${p.sending ? "Đang ghi nhận…" : p.error ? "Chưa ghi được: " + esc(p.error) : "Chờ ghi trong 5 giây — có thể hoàn tác"}</span></span>${p.sending ? "" : `<span>${p.error ? `<button class="evidence-btn" data-retry="${esc(sku)}">Thử lại</button>` : ""}<button class="evidence-btn" data-undo="${esc(sku)}">Hoàn tác</button></span>`}</div>`,
    )
    .join("");
}

function checkedQuantity(sku) {
  const r = cs.data.transfer.find((t) => t.sku === sku),
    qty = Number(cs.qty[sku] ?? r.suggested);
  if (!Number.isFinite(qty) || qty <= 0 || qty > r.storeroom) {
    showToast(
      `Nhập số lượng lớn hơn 0 và không vượt ${fmtNum(r.storeroom)} ${r.unit}.`,
    );
    return null;
  }
  return { row: r, qty };
}

async function sendPending(sku) {
  const p = cs.pending.get(sku);
  if (!p || p.sending) return;
  p.sending = true;
  p.error = null;
  renderPending();
  try {
    await api("/api/transfers", {
      method: "POST",
      body: JSON.stringify({
        date: p.date,
        lines: [
          {
            sku_id: sku,
            product_name: p.row.name,
            quantity: p.qty,
            suggested: p.row.suggested,
          },
        ],
      }),
    });
    cs.pending.delete(sku);
    cs.checked.delete(sku);
    showToast(
      `Đã ghi nhận chuyển ${fmtNum(p.qty)} ${p.row.unit} ${p.row.name}.`,
    );
    await load();
  } catch (e) {
    p.sending = false;
    p.error = e.message;
    renderPending();
  }
}

function renderNoBackup() {
  const rows = cs.data.noBackup;
  const body = document.getElementById("noBackupBody");
  if (!rows.length) {
    body.innerHTML = `<tr><td colspan="4" class="empty-note">Không có mã nào hết cả quầy lẫn kho sau.</td></tr>`;
    return;
  }
  body.innerHTML = rows
    .map(
      (r) => `
      <tr>
        <td><strong>${esc(r.name)}</strong><span class="sub">${esc(r.sku)}</span></td>
        <td class="num">${fmtNum(r.ma90, 1)} ${esc(r.unit)}</td>
        <td class="num">${fmtMoney(r.revenuePerDay)}</td>
        <td class="num">${fmtNum(r.stockoutDays90)}</td>
      </tr>`,
    )
    .join("");
}

async function openPanel(sku) {
  const r = cs.data.transfer.find((t) => t.sku === sku);
  if (!r) return;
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
      <p class="action"><strong>Chuyển ${fmtNum(r.suggested)} ${esc(r.unit)} từ kho sau ra quầy.</strong></p>
      <p class="mt-10">${fullReason(r, cs.data.shelfDays)}</p>
    </div>
    <section>
      <h3>Số gợi ý được tính thế nào <span class="model-badge">MB1</span></h3>
      <p>Bán ${fmtNum(r.ma90, 2)} ${esc(r.unit)} mỗi ngày × ${fmtNum(cs.data.shelfDays)} ngày = cần khoảng ${fmtNum(target, 1)} trên quầy.
      Quầy có ${fmtNum(Math.max(0, r.shelf))}, kho sau có ${fmtNum(r.storeroom)}, nên chuyển ${fmtNum(r.suggested)}.</p>
    </section>
    <section>
      <h3>Bán và tồn 90 ngày qua</h3>
      <div class="role-chart" id="panelChart"><p class="muted">Đang tải...</p></div>
    </section>
    <section>
      <h3>Vì sao bị cảnh báo <span class="model-badge">MB2</span></h3>
      <div id="panelExplain"><p class="muted">Đang chạy lại mô hình...</p></div>
    </section>`;
  document.getElementById("panelBackdrop").classList.remove("hidden");
  cs.releasePanel?.();
  cs.releasePanel = window.DSS.trapPanel(panel, closePanel);
  const close = document.getElementById("closePanel");
  close.addEventListener("click", closePanel);
  close.focus();
  const date = cs.data.date;
  const selectedSku = sku;
  cs.panelSku = sku;
  api(`/api/sku/${encodeURIComponent(sku)}/history?date=${date}&days=90`)
    .then((h) => {
      if (cs.panelSku !== selectedSku) return;
      document.getElementById("panelChart").innerHTML =
        window.DSSCharts.history(h.points);
    })
    .catch((e) => {
      document.getElementById("panelChart").innerHTML =
        `<p class="muted">Không tải được lịch sử: ${esc(e.message)}</p>`;
    });
  api(`/api/sku/${encodeURIComponent(sku)}/explain?date=${date}`)
    .then((ex) => {
      if (cs.panelSku === selectedSku)
        window.DSS.renderExplanation(
          document.getElementById("panelExplain"),
          ex,
        );
    })
    .catch((e) => {
      document.getElementById("panelExplain").innerHTML =
        `<p class="muted">Không giải thích được: ${esc(e.message)}</p>`;
    });
}

function closePanel() {
  document.getElementById("panelBackdrop").classList.add("hidden");
  cs.releasePanel?.();
  cs.releasePanel = null;
}

function confirmTransfer(sku) {
  if (cs.loading || cs.pending.has(sku)) return;
  const checked = checkedQuantity(sku);
  if (!checked) return;
  const entry = { ...checked, date: cs.data.date, sending: false, error: null };
  entry.timer = setTimeout(() => sendPending(sku), 5000);
  cs.pending.set(sku, entry);
  renderTransfer();
}

async function load() {
  const dateInput = document.getElementById("counterDate");
  if (cs.pending.size && cs.data && dateInput.value !== cs.data.date) {
    dateInput.value = cs.data.date;
    showToast("Chờ ghi nhận hoặc hoàn tác các lượt chuyển trước khi đổi ngày.");
    return;
  }
  const date = dateInput.value;
  const shelfDays = document.getElementById("shelfDays").value || 7;
  const version = (cs.loadVersion = (cs.loadVersion || 0) + 1);
  cs.loading = true;
  document.getElementById("transferBody").innerHTML = window.DSS.loadingRows();
  document.getElementById("bulkTransferBtn").disabled = true;
  document.getElementById("selectTransfers").disabled = true;
  try {
    const previousDate = cs.data?.date;
    const data = await api(`/api/counter?date=${date}&shelfDays=${shelfDays}`);
    if (version !== cs.loadVersion) return;
    cs.data = data;
    if (previousDate !== data.date) {
      cs.qty = {};
      cs.checked.clear();
      document.getElementById("selectTransfers").checked = false;
    }
  } catch (e) {
    if (version !== cs.loadVersion) return;
    document.getElementById("transferBody").innerHTML =
      `<tr><td colspan="6" class="empty-note">Không tải được danh sách: ${esc(e.message)}. Bấm Cập nhật để thử lại.</td></tr>`;
    return;
  } finally {
    if (version === cs.loadVersion) {
      cs.loading = false;
      document.getElementById("selectTransfers").disabled = false;
    }
  }
  renderFigures(cs.data.summary);
  renderTransfer();
  renderNoBackup();
}

function initEvents() {
  document.getElementById("reloadBtn").addEventListener("click", load);
  document.getElementById("counterDate").addEventListener("change", load);
  document.getElementById("transferBody").addEventListener("input", (e) => {
    if (e.target.dataset.qty)
      cs.qty[e.target.dataset.qty] = Number(e.target.value);
  });
  document.body.addEventListener("click", (e) => {
    const why = e.target.closest("[data-why]");
    if (why) openPanel(why.dataset.why);
    const done = e.target.closest("[data-done]");
    if (done) confirmTransfer(done.dataset.done, done);
  });
  document.getElementById("panelBackdrop").addEventListener("click", (e) => {
    if (e.target.id === "panelBackdrop") closePanel();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closePanel();
  });
}

async function boot() {
  initEvents();
  document.getElementById("transferBody").innerHTML = window.DSS.loadingRows();
  document.getElementById("selectTransfers").onchange = (e) => {
    cs.data.transfer
      .filter((r) => !r.done.length && !cs.pending.has(r.sku))
      .forEach((r) =>
        e.target.checked ? cs.checked.add(r.sku) : cs.checked.delete(r.sku),
      );
    renderTransfer();
  };
  document.getElementById("bulkTransferBtn").onclick = () => {
    const selected = cs.data.transfer.filter(
      (r) => cs.checked.has(r.sku) && !r.done.length && !cs.pending.has(r.sku),
    );
    if (!selected.every((r) => checkedQuantity(r.sku))) return;
    selected.forEach((r) => confirmTransfer(r.sku));
  };
  document.body.addEventListener("change", (e) => {
    if (e.target.dataset.check) {
      e.target.checked
        ? cs.checked.add(e.target.dataset.check)
        : cs.checked.delete(e.target.dataset.check);
      document.getElementById("bulkTransferBtn").disabled = !cs.checked.size;
    }
  });
  document.body.addEventListener("click", (e) => {
    const undo = e.target.closest("[data-undo]");
    if (undo) {
      const p = cs.pending.get(undo.dataset.undo);
      if (p && !p.sending) {
        clearTimeout(p.timer);
        cs.pending.delete(undo.dataset.undo);
        renderTransfer();
      }
    }
    const retry = e.target.closest("[data-retry]");
    if (retry) sendPending(retry.dataset.retry);
    const step = e.target.closest("[data-step]");
    if (step) {
      const sku = step.dataset.forSku,
        r = cs.data.transfer.find((t) => t.sku === sku);
      cs.qty[sku] = Math.max(
        1,
        Math.min(
          r.storeroom,
          Number(cs.qty[sku] ?? r.suggested) + Number(step.dataset.step),
        ),
      );
      renderTransfer();
    }
  });
  window.addEventListener("beforeunload", (e) => {
    if (cs.pending.size) {
      e.preventDefault();
      e.returnValue = "";
    }
  });
  window.DSS.hasUnsaved = () => cs.pending.size > 0;
  document.addEventListener("focusin", (e) => {
    const r = e.target.closest("#transferBody tr[data-sku]");
    if (r) cs.focusSku = r.dataset.sku;
  });
  document.addEventListener("keydown", (e) => {
    if (!window.DSS.canShortcut(e)) return;
    if (e.key === "?") {
      window.DSS.confirmAction(
        "Phím tắt quầy",
        "↑/↓ chọn mã; +/− chỉnh số; Enter ghi chuyển; Space chọn nhiều. Không hoạt động trong ô nhập.",
        "Đã hiểu",
      );
      return;
    }
    if (e.target.closest("summary, button, a")) return;
    const rows = [...document.querySelectorAll("#transferBody tr[data-sku]")];
    if (!rows.length) return;
    let index = Math.max(
      0,
      rows.findIndex((r) => r.dataset.sku === cs.focusSku),
    );
    if (["ArrowDown", "ArrowUp"].includes(e.key)) {
      e.preventDefault();
      rows[
        Math.max(
          0,
          Math.min(rows.length - 1, index + (e.key === "ArrowDown" ? 1 : -1)),
        )
      ].focus();
      return;
    }
    const sku = rows[index].dataset.sku,
      r = cs.data.transfer.find((t) => t.sku === sku);
    if (e.key === "Enter" && !e.target.closest("button")) {
      e.preventDefault();
      confirmTransfer(sku);
    }
    if (e.key === " " && !e.target.closest("button")) {
      e.preventDefault();
      cs.checked.has(sku) ? cs.checked.delete(sku) : cs.checked.add(sku);
      renderTransfer();
    }
    if (["+", "-"].includes(e.key)) {
      e.preventDefault();
      cs.qty[sku] = Math.max(
        1,
        Math.min(
          r.storeroom,
          Number(cs.qty[sku] ?? r.suggested) + (e.key === "+" ? 1 : -1),
        ),
      );
      renderTransfer();
    }
  });
  await window.DSS.mountUser(document.getElementById("userSlot"));
  cs.ctx = await api("/api/context");
  window.DSS.renderContext(document.getElementById("ctxStrip"), cs.ctx);
  const meta = await api("/api/meta");
  const dateInput = document.getElementById("counterDate");
  dateInput.min = meta.min_date;
  dateInput.max = meta.max_date;
  dateInput.value = meta.max_date;
  await load();
}

boot().catch((e) => {
  document.getElementById("transferBody").innerHTML =
    `<tr><td colspan="6" class="empty-note">Không tải được dữ liệu: ${esc(e.message)}. Tải lại trang để thử lại.</td></tr>`;
});
