/* Shared helpers for the three role pages. */
(function () {
  const MODEL_INFO = {
    MB1: { name: "Dự báo lượng bán", how: "Trung bình 90 ngày gần nhất" },
    MB2: {
      name: "Cảnh báo thiếu hàng",
      how: "Học máy trên 35 chỉ số tồn và bán",
    },
    MB3: { name: "Tính số lượng đặt", how: "Mức cần có trừ tồn hiện có" },
    MB4: {
      name: "Xếp hạng và phân bổ",
      how: "Chia giới hạn theo thứ tự ưu tiên",
    },
  };

  async function api(url, options = {}) {
    const headers = new Headers(options.headers);
    headers.set("Content-Type", "application/json");
    const tabId = new URLSearchParams(location.search).get("tab");
    if (tabId) headers.set("X-MMS-Tab", tabId);
    const res = await fetch(url, {
      credentials: "same-origin",
      ...options,
      headers,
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
    return String(value ?? "").replace(
      /[&<>"']/g,
      (c) =>
        ({
          "&": "&amp;",
          "<": "&lt;",
          ">": "&gt;",
          '"': "&quot;",
          "'": "&#39;",
        })[c],
    );
  }

  function fmtNum(n, digits = 0) {
    if (n === null || n === undefined || Number.isNaN(n)) return "–";
    return Number(n).toLocaleString("vi-VN", {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    });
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

  async function mountUser(slot) {
    const me = await api("/api/me");
    document.body.dataset.role = me.role;
    slot.innerHTML = `
      <span class="user-avatar" aria-hidden="true">${esc(Array.from(me.displayName || me.username || "U")[0].toUpperCase())}</span>
      <div class="user-name"><strong>${esc(me.displayName)}</strong><span>${esc(me.roleLabel)}</span></div>
      <button class="btn btn-ghost btn-sm" id="logoutBtn" type="button">Đăng xuất</button>`;
    slot.querySelector("#logoutBtn").addEventListener("click", async () => {
      if (
        window.DSS.hasUnsaved?.() &&
        !(await confirmAction(
          "Đăng xuất?",
          "Bạn còn thay đổi chưa được ghi nhận. Quay lại để lưu trước khi đăng xuất.",
          "Đăng xuất",
        ))
      )
        return;
      await api("/api/logout", {
        method: "POST",
        body: "{}",
      });
      window.location.href = "/login";
    });
    return me;
  }

  function priorityLabel(profile = "RevenueAtRisk") {
    return {
      RevenueAtRisk: "Doanh thu có thể mất",
      RiskFirst: "Nguy cơ cao nhất",
      DaysOfSupply: "Ít ngày đủ bán nhất",
    }[profile] || "Doanh thu có thể mất";
  }

  function policyText(p) {
    if (!p) return `mặc định · ưu tiên theo ${priorityLabel()}`;
    const s = p.settings || {};
    const qty =
      s.policy === "coverage"
        ? `đủ bán ${s.coverageDays ?? 14} ngày`
        : s.abcService
          ? "mức phục vụ theo nhóm A/B/C"
          : `mức phục vụ ${s.serviceLevel ?? 95}%`;
    const budget = s.unitBudget
      ? `, tối đa ${fmtNum(s.unitBudget)} đơn vị mỗi đợt`
      : "";
    return `${qty}${budget} · ưu tiên theo ${priorityLabel(s.profile)}`;
  }

  /* One quiet line: where the data comes from, how fresh it is, which model, which policy. */
  function renderContext(el, ctx) {
    const m = ctx.model,
      d = ctx.data,
      ev = m.evaluation;
    el.innerHTML = `
      <span>Dữ liệu đến <b>${fmtDate(d.end_date)}</b> · ${fmtNum(d.active_skus)} mã đang bán</span>
      <span>Cảnh báo ${m.horizon_days} ngày: <b>${ev ? `đúng ${fmtPct(ev.precision_at_k)}` : "chưa kiểm định"}</b>${ev ? " ở 50 mã đầu" : ""}</span>
      <span>Chính sách: <b>${esc(policyText(ctx.policy))}</b></span>`;
    document.querySelectorAll(".workspace-bar, .plan-heading, .compare-section > .section-header-row").forEach((header) => {
      let stamp = header.querySelector(".data-date");
      if (!stamp) {
        stamp = document.createElement("span");
        stamp.className = "data-date";
        header.appendChild(stamp);
      }
      stamp.textContent = `Dữ liệu ${fmtDate(d.end_date)}`;
    });
  }

  function formatFeature(value, kind) {
    if (value === null || value === undefined) return "không có";
    switch (kind) {
      case "money":
        return fmtMoney(value);
      case "days":
        return `${fmtNum(value, value < 10 ? 1 : 0)} ngày`;
      case "rate":
      case "ratio":
        return fmtNum(value, 2);
      case "flag":
        return value >= 0.5 ? "có" : "không";
      default:
        return fmtNum(value, value % 1 ? 1 : 0);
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
    const max = Math.max(0.01, ...ex.effects.map((e) => Math.abs(e.effect)));
    el.innerHTML = `
      ${top ? `<p class="explain-foot" style="margin:0 0 10px">Nếu <b>${esc(top.label.toLowerCase())}</b> ở mức bình thường như các mã khác, điểm nguy cơ sẽ là <b>${fmtNum((top.score_with_median ?? ex.score) * 100, 0)}</b> thay vì <b>${fmtNum(ex.score * 100, 0)}</b> trên 100.</p>` : ""}
      <div class="explain-list">
        ${ex.effects
          .map((e) => {
            const up = e.effect > 0;
            return `
          <div class="explain-row">
            <div class="explain-label">
              <strong>${esc(e.label)}</strong>
              <span>Mã này ${formatFeature(e.value, e.kind)}, thường ${formatFeature(e.median, e.kind)}</span>
            </div>
            <div class="explain-bar-wrap"><div class="explain-bar ${up ? "up" : "down"}" style="width:${Math.round((Math.abs(e.effect) / max) * 100)}%"></div></div>
            <div class="explain-effect ${up ? "up" : ""}">${up ? "+" : "−"}${fmtNum(Math.abs(e.effect) * 100, 0)} điểm</div>
          </div>`;
          })
          .join("")}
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
    el.setAttribute("role", "status");
    el.classList.remove("hidden");
    clearTimeout(el._t);
    el._t = setTimeout(() => el.classList.add("hidden"), 3200);
  }

  function icon(name) {
    const paths = {
      menu: '<path d="M3 6h18M3 12h18M3 18h18"/>',
      collapse: '<rect x="3" y="4" width="18" height="16" rx="3"/><path d="M9 4v16m7-11-3 3 3 3"/>',
      history: '<path d="M3 11a9 9 0 1 1 2 7M3 5v6h6m3-4v5l3 2"/>',
      box: '<path d="m12 3 9 5-9 5-9-5 9-5ZM3 8v9l9 5 9-5V8M12 13v9M7.5 5.5l9 5"/>',
      check:
        '<rect x="4" y="4" width="16" height="16" rx="4"/><path d="m8 12 3 3 5-6"/>',
      chart: '<path d="M4 4v16h16M8 15v-4M12 15V7M16 15v-6"/>',
      transfer: '<path d="M3 7h16l-4-4M21 17H5l4 4M3 11V7M21 13v4"/>',
      clipboard:
        '<rect x="8" y="3" width="8" height="4" rx="1"/><path d="M8 5H5v16h14V5h-3M8 11h8M8 15h5"/>',
      compare: '<path d="M3 7h18l-4-4M21 17H3l4 4"/>',
      info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7h.01"/>',
    };
    return `<svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">${paths[name] || paths.info}</svg>`;
  }

  function metricCard(label, value, note, symbol, alert = false) {
    return `<div class="figure${alert ? " alert" : ""}"><div class="metric-top"><span>${esc(label)}</span><span class="metric-icon">${icon(symbol)}</span></div><b>${esc(value)}</b><span class="metric-caption">${esc(note)}</span></div>`;
  }

  function stockMeter(shelf, store, demand, days, unit = "") {
    const valid = [shelf, store, demand, days].every(
      (v) => v != null && Number.isFinite(Number(v)),
    );
    if (!valid) return '<p class="sub">Chưa đủ dữ liệu tồn / lượng bán.</p>';
    const a = Math.max(0, Number(shelf)),
      b = Math.max(0, Number(store));
    const target = Math.max(0, Number(demand) * Number(days));
    const scale = Math.max(1, a + b, target) * 1.12;
    return `<div class="stock-meter" aria-label="Quầy ${fmtNum(shelf)} ${esc(unit)}, kho sau ${fmtNum(store)} ${esc(unit)}, nhu cầu ${days} ngày ${fmtNum(target, 1)} ${esc(unit)}">
      <div class="stock-track" aria-hidden="true"><span class="stock-shelf" style="width:${(a / scale) * 100}%"></span><span class="stock-store" style="width:${(b / scale) * 100}%"></span>${target ? `<span class="stock-marker" style="left:${(target / scale) * 100}%"></span>` : ""}</div>
      <div class="stock-label"><span>Quầy ${fmtNum(shelf)} · Kho ${fmtNum(store)}</span><span>${target ? `Cần ${days} ngày` : "Chưa có lượng bán"}</span></div></div>`;
  }

  function confirmAction(title, message, acceptLabel = "Xác nhận") {
    let dialog = document.getElementById("confirmDialog");
    if (dialog?.open) return Promise.resolve(false);
    if (!dialog) {
      dialog = document.createElement("dialog");
      dialog.id = "confirmDialog";
      document.body.appendChild(dialog);
    }
    dialog.innerHTML = `<h2 id="confirmTitle">${esc(title)}</h2><p>${esc(message)}</p><div class="footer-actions"><button class="btn btn-secondary" id="confirmCancel">Quay lại</button><button class="btn btn-primary" id="confirmAccept">${esc(acceptLabel)}</button></div>`;
    dialog.setAttribute("aria-labelledby", "confirmTitle");
    return new Promise((resolve) => {
      dialog.addEventListener(
        "close",
        () => resolve(dialog.returnValue === "accept"),
        { once: true },
      );
      dialog.querySelector("#confirmCancel").onclick = () =>
        dialog.close("cancel");
      dialog.querySelector("#confirmAccept").onclick = () =>
        dialog.close("accept");
      dialog.returnValue = "";
      dialog.showModal();
      dialog.querySelector("#confirmCancel").focus();
    });
  }

  function bindTabs(
    buttonSelector,
    panelSelector,
    keyAttribute,
    fallback,
    onChange = () => {},
  ) {
    const buttons = [...document.querySelectorAll(buttonSelector)];
    const panels = [...document.querySelectorAll(panelSelector)];
    function select() {
      const hash = location.hash.slice(1);
      const panel = panels.find((p) => p.dataset.view === hash);
      const key = panel ? hash : fallback;
      const tabKey = panel?.dataset.parentTab || key;
      buttons.forEach((b) => {
        const selected = b.getAttribute(keyAttribute) === tabKey;
        b.classList.toggle("active", selected);
        b.setAttribute("aria-selected", String(selected));
        b.setAttribute("role", "tab");
        b.tabIndex = selected ? 0 : -1;
      });
      panels.forEach((p) => {
        p.classList.toggle("hidden", p.dataset.view !== key);
        p.setAttribute("role", "tabpanel");
      });
      onChange(key);
    }
    buttons.forEach((b, index) => {
      b.addEventListener("click", () => {
        const key = b.getAttribute(keyAttribute);
        if (location.hash === `#${key}`) select();
        else location.hash = key;
      });
      b.addEventListener("keydown", (e) => {
        const vertical = b.closest('[aria-orientation="vertical"]');
        const forward = vertical ? "ArrowDown" : "ArrowRight";
        const backward = vertical ? "ArrowUp" : "ArrowLeft";
        if (![forward, backward, "Home", "End"].includes(e.key)) return;
        e.preventDefault();
        const next =
          e.key === "Home"
            ? 0
            : e.key === "End"
              ? buttons.length - 1
              : (index + (e.key === forward ? 1 : -1) + buttons.length) %
                buttons.length;
        buttons[next].focus();
        buttons[next].click();
      });
    });
    window.addEventListener("hashchange", select);
    select();
    return select;
  }

  function canShortcut(event) {
    return (
      !event.altKey &&
      !event.ctrlKey &&
      !event.metaKey &&
      !event.isComposing &&
      !event.repeat &&
      !event.target.closest(
        "input,textarea,select,[contenteditable=true],dialog[open]",
      ) &&
      !document.querySelector(
        "dialog:modal,.drawer-backdrop:not(.hidden),.panel-backdrop:not(.hidden)",
      )
    );
  }

  function trapPanel(panel, close) {
    const previous = document.activeElement;
    function keydown(e) {
      if (e.key === "Escape") {
        e.preventDefault();
        close();
        return;
      }
      if (e.key !== "Tab") return;
      const focusable = [
        ...panel.querySelectorAll(
          'button,input,select,textarea,summary,a[href],[tabindex="0"]',
        ),
      ].filter((el) => !el.disabled && el.getClientRects().length);
      const first = focusable[0],
        last = focusable.at(-1);
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last?.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first?.focus();
      }
    }
    panel.addEventListener("keydown", keydown);
    panel.querySelector("button")?.focus();
    return () => {
      panel.removeEventListener("keydown", keydown);
      if (previous?.isConnected) previous.focus();
    };
  }

  function bindWorkspaceSidebar() {
    const menu = document.getElementById("workspaceSidebar");
    const toggle = document.getElementById("menuToggle");
    const brand = `<div class="rail-brand"><span class="brand-icon">${icon("box")}</span><span><strong>Pharmacy DSS</strong><small>Quản lý tồn kho</small></span></div>`;
    menu.insertAdjacentHTML("afterbegin", `<div class="rail-header">${brand}<button class="rail-close" id="menuClose" type="button" aria-label="Đóng menu điều hướng" title="Đóng menu điều hướng">${icon("collapse")}</button></div><p class="rail-label">Không gian làm việc</p>`);
    menu.insertAdjacentHTML("beforeend", '<div class="rail-account"><p class="rail-label">Vai trò hiện tại</p><div class="user-slot" id="userSlot"></div></div>');
    toggle.innerHTML = icon("menu");
    const compact = window.matchMedia("(max-width: 900px)");
    let desktopOpen = true;
    menu.querySelectorAll("[data-icon-name]").forEach((button) => {
      button.insertAdjacentHTML("afterbegin", icon(button.dataset.iconName));
    });
    function syncToggle() {
      toggle.setAttribute("aria-expanded", String(menu.open));
      toggle.title = menu.open ? "Đóng menu điều hướng" : "Mở menu điều hướng";
      toggle.setAttribute("aria-label", toggle.title);
    }
    function closeMenu() {
      if (!compact.matches) desktopOpen = false;
      menu.close();
      syncToggle();
      toggle.focus();
    }
    function setLayout() {
      if (menu.open) menu.close();
      if (compact.matches) {
        menu.removeAttribute("role");
      } else {
        menu.setAttribute("role", "region");
        menu.open = desktopOpen;
      }
      syncToggle();
    }
    toggle.addEventListener("click", () => {
      if (menu.open) return closeMenu();
      if (compact.matches) menu.showModal();
      else {
        desktopOpen = true;
        menu.open = true;
      }
      menu.querySelector(".active")?.focus();
      syncToggle();
    });
    document.getElementById("menuClose").addEventListener("click", closeMenu);
    menu.addEventListener("close", syncToggle);
    menu.addEventListener("click", (event) => {
      if (!compact.matches) return;
      if (event.target.closest(".sidebar-tabs button, .sidebar-tabs a") && event.isTrusted) closeMenu();
      else if (event.target === menu && event.clientX >= menu.getBoundingClientRect().right) closeMenu();
    });
    compact.addEventListener("change", setLayout);
    setLayout();
  }

  bindWorkspaceSidebar();

  function loadingRows(columns = 6) {
    return `<tr><td colspan="${columns}" aria-busy="true"><span class="sr-only">Đang tải dữ liệu</span><span class="skeleton"></span><span class="skeleton"></span><span class="skeleton"></span></td></tr>`;
  }

  window.DSS = {
    api,
    esc,
    fmtNum,
    fmtMoney,
    fmtDate,
    fmtPct,
    riskLevel,
    mountUser,
    renderContext,
    renderExplanation,
    formatFeature,
    policyText,
    priorityLabel,
    showToast,
    MODEL_INFO,
    icon,
    metricCard,
    stockMeter,
    confirmAction,
    bindTabs,
    canShortcut,
    trapPanel,
    loadingRows,
  };
})();
