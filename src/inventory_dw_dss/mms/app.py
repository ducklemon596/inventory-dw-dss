"""Replenishment planning app, one page per role after sign-in.

    uv run --locked --extra ui streamlit run src/inventory_dw_dss/mms/app.py

Needs the marts in ClickHouse and a trained risk model (see the MMS README for variables).
Accounts come from MMS_USERS_PATH (inventory-mms add-user); without it the demo accounts in
config/mms-users.demo.json are used. MMS_EVALUATION_PATH and MMS_SIMULATION_PATH point the owner
page at the backtest and policy replay reports.

- Người đặt hàng: weekly order plan (MB1 to MB4) with the reasons for each product.
- Nhân viên quầy: shelf refills from the storeroom (MB1, MB2).
- Chủ nhà thuốc: order policy, model reliability and what the team did (MB2 to MB4).
"""
import html
import os
import re
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from inventory_dw_dss.mms.auth import UserStore
from inventory_dw_dss.mms.decisions import Decision, DecisionStore
from inventory_dw_dss.mms.schemas import MMSError, ScenarioConfig, as_date, to_dict

PROFILES = {"RiskFirst": "Rủi ro cao nhất", "RevenueAtRisk": "Doanh thu có rủi ro", "DaysOfSupply": "Ít ngày đủ bán nhất"}
STATUS = {"pending": "Chờ", "approved": "Duyệt", "rejected": "Bỏ qua"}
STATUS_KEY = {v: k for k, v in STATUS.items()}
# Colours carry meaning and always come with a text label: red = act now, orange = watch, blue = info.
# Stocktake flags matter for evaluation, not for the order decision, so they are not shown.
FLAGS = {"dispensary_empty": "Quầy đã hết", "demand_spike": "Bán tăng đột biến",
         "transfer_from_storeroom": "Chuyển từ kho được"}
FLAG_COLORS = ["red", "orange", "blue"]
RISK_LEVELS = ["Cao", "Trung bình", "Thấp"]
RISK_COLORS = ["red", "orange", "gray"]
SERVICE_LEVELS = [.80, .85, .90, .95, .98, .99]


def risk_level(score):
    return "Cao" if score >= .6 else "Trung bình" if score >= .3 else "Thấp"


TARGETS = {"pharmacy_shortfall": "khả năng nhà thuốc hết hàng nếu không nhập thêm",
           "dispensary_stockout": "khả năng quầy bán bị trống"}
EDITABLE = ("Quyết định", "SL duyệt", "Ghi chú")

HELP = """
**Rủi ro** là mức của điểm mà mô hình chấm cho {target} trong kỳ dự báo. Điểm từ 0,6 trở lên được coi là cao,
từ 0,3 là trung bình. Điểm này dùng để sắp thứ tự giữa các mã, không phải xác suất.

**Đủ bán** là số ngày lượng tồn hiện có đủ dùng, nếu mức bán giữ như bình quân 90 ngày qua và không có hàng về thêm.

**Gợi ý đặt** là số lượng hệ thống đề xuất cho mã đó, sau khi đã trừ phần bị cắt do giới hạn đơn vị nếu có.

**Mức phục vụ** là tỷ lệ những ngày bán mà nhà thuốc muốn không bị thiếu hàng. Mức càng cao thì lượng tồn an toàn
càng lớn.

**Tồn an toàn** là phần dự phòng cho những ngày bán nhiều hơn bình quân. Mã bán càng biến động thì phần này càng lớn.

**Giá trị ước tính** bằng số lượng đặt nhân với giá bán bình quân trong 90 ngày qua.

"""

# Intelligence: keep apart what is observed (already out), what the model estimates (at risk)
# and what the data cannot tell (unknown).
STATES = {"out": "Đã hết hàng", "risk": "Còn hàng, có rủi ro", "unknown": "Chưa rõ dữ liệu"}
SHORT_STATES = {"out": "Đã hết", "risk": "Còn hàng", "unknown": "Chưa rõ"}


def stock_state(item):
    if item.available_stock < 0 or item.daily_demand <= 0:
        return "unknown"
    return "out" if item.available_stock <= 0 else "risk"


def state_reason(item):
    if item.available_stock < 0:
        return (f"Sổ kho đang ghi số âm, {number(item.available_stock)} {item.stock_unit}, nên cần đếm lại hàng "
                "trước khi dùng số liệu này.")
    if item.daily_demand <= 0:
        return ("Mã này không có lượt bán nào trong 90 ngày qua nên chưa tính được số ngày đủ bán. Mô hình vẫn chấm "
                "điểm dựa trên các chỉ số khác.")
    return ""

# What each role decides, how the system helps, and which model answers which question.
GUIDE = {
    "purchaser": {
        "decision": "Mỗi tuần, bạn chọn những mã cần xem lại để bổ sung hàng và nắm được lý do của từng mã. Số lượng "
                    "đặt là thông tin hỗ trợ cho quyết định đó.",
        "help": "Hệ thống tách riêng các mã đã hết hàng, các mã còn hàng nhưng có thể thiếu trong {h} ngày tới và các "
                "mã chưa đủ dữ liệu. Danh sách được xếp hạng theo cách bạn chọn, có thể so với cách xếp khác, và mỗi "
                "mã đều kèm bằng chứng để bạn kiểm tra trước khi quyết định.",
        "steps": ["Thiết lập đã được điền sẵn theo chính sách của chủ nhà thuốc.",
                  "Nếu đổi ngày hoặc thiết lập, bấm Lập kế hoạch để cập nhật danh sách.",
                  "Dùng các nút lọc để xem riêng mã đã hết hàng, mã còn hàng có rủi ro hoặc mã chưa rõ dữ liệu.",
                  "Bấm vào một mã để xem đề xuất, tình hình tồn kho và bằng chứng ở khung bên phải.",
                  "Duyệt mã đó, hoặc đổi số lượng hay bỏ qua kèm lý do. Mã tiếp theo sẽ tự mở.",
                  "Mở tab So sánh cách xếp hạng để xem mã nào lên hoặc xuống khi đổi tiêu chí.",
                  "Bấm Lưu kế hoạch. Danh sách bạn quyết định được lưu riêng với đề xuất của hệ thống."],
        "models": {"MB1": "Ước tính tồn còn đủ bán bao lâu", "MB2": "Chỉ ra mã cần xem trong tuần",
                   "MB3": "Tính số lượng nên đặt", "MB4": "Sắp thứ tự khi có giới hạn"},
    },
    "counter": {
        "decision": "Mỗi ngày, bạn chọn mã nào cần chuyển từ kho sau ra quầy và chuyển bao nhiêu.",
        "help": "Hệ thống so sánh tồn trên quầy với lượng bán mỗi ngày, chỉ ra những mã kho sau còn hàng và đề xuất "
                "số lượng đủ bán cho số ngày bạn chọn. Mã quầy đã hết và có doanh thu cao được xếp lên đầu.",
        "steps": ["Làm lần lượt từ trên xuống, vì mã gấp nhất nằm ở đầu danh sách.",
                  "Sau khi chuyển hàng, sửa số lượng nếu khác đề xuất rồi bấm Đã chuyển.",
                  "Nếu bấm nhầm, bấm Hoàn tác ở ngay phía trên danh sách.",
                  "Các mã hết cả quầy lẫn kho sau nằm ở cuối trang. Hãy báo cho người đặt hàng."],
        "models": {"MB1": "Tính số ngày quầy đủ bán và số cần chuyển",
                   "MB2": "Giải thích vì sao mã bị cảnh báo"},
    },
    "owner": {
        "decision": "Hằng tháng, bạn chọn mức phục vụ và giới hạn đặt hàng, đồng thời đánh giá cảnh báo của hệ thống có "
                    "đáng tin hay không.",
        "help": "Hệ thống chạy lại từng chính sách trên lượng bán thật trong quá khứ, thử chính sách đó trên kế hoạch "
                "tuần này, đo độ chính xác của cảnh báo và cho thấy nhân viên đã xử lý đề xuất như thế nào.",
        "steps": ["Xem rủi ro hôm nay theo từng nhóm hàng.",
                  "Ở bước 1, chọn một chính sách từ bảng kết quả chạy lại.",
                  "Ở bước 2, chỉnh thêm nếu cần và xem kế hoạch tuần này thay đổi ra sao.",
                  "Ở bước 3, bấm Áp dụng. Người đặt hàng sẽ nhận thiết lập mới ngay.",
                  "Cuối trang là độ tin cậy của cảnh báo và hoạt động của nhân viên."],
        "models": {"MB2": "Đo mức độ đúng của cảnh báo", "MB3": "Cho thấy lượng tồn của từng mức phục vụ",
                   "MB4": "Cho thấy giới hạn làm thiếu mã nào"},
    },
}
MODEL_NAMES = {"MB1": "Dự báo lượng bán", "MB2": "Cảnh báo thiếu hàng", "MB3": "Tính số lượng đặt",
               "MB4": "Xếp hạng và phân bổ"}


def number(value, digits=0):
    """Vietnamese thousands separator: 12.408.186 / 1,5."""
    text = f"{value:,.{digits}f}"
    return text.replace(",", "_").replace(".", ",").replace("_", ".")


def compact_value(value):
    """13.678.030 -> '13,7 tr'; the full figure is in the metric tooltip."""
    for size, unit in ((1e9, "tỉ"), (1e6, "tr"), (1e3, "k")):
        if abs(value) >= size:
            return f"{number(value / size, 1)} {unit}"
    return number(value)


def policy_text(policy):
    if not policy:
        return "mặc định, chủ nhà thuốc chưa thiết lập"
    s = policy.get("settings") or {}
    qty = (f"bao phủ {s.get('coverageDays')} ngày" if s.get("policy") == "coverage"
           else "mức phục vụ theo nhóm ABC" if s.get("abcService") else f"mức phục vụ {s.get('serviceLevel')}%")
    budget = f", tối đa {number(s['unitBudget'])} đơn vị" if s.get("unitBudget") else ""
    return f"{qty}{budget}"


# ---------------------------------------------------------------- shared page parts

STYLE = """
<style>
.block-container { padding-top: 1.6rem; padding-bottom: 3rem; max-width: 1320px; }
h1 { font-size: 1.7rem !important; padding-bottom: 0 !important; }
h3 { font-size: 1.15rem !important; }
[data-testid="stMetricValue"] { font-size: 1.75rem; }
[data-testid="stButtonGroup"] > div { flex-wrap: wrap; }
@media (max-width: 640px) {
  /* On a phone the decision panel comes first; the list follows. */
  [data-testid="stHorizontalBlock"]:has(.review-detail) { flex-direction: column-reverse; }
}
.status-line { color: #4B5563; font-size: .9rem; margin: .15rem 0 .8rem 0; display: flex; flex-wrap: wrap; gap: .2rem 1.4rem; }
.status-line b { color: #1F2937; font-weight: 600; }
/* Product detail head: tags, the action card, three figures and the risk line. */
.dp-title { font-size: 1.35rem; font-weight: 700; color: #111827; line-height: 1.3; }
.dp-tags { display: flex; flex-wrap: wrap; gap: .35rem; margin: .45rem 0 .9rem 0; }
.dp-tag { font-size: .76rem; color: #4B5563; background: #F3F4F6; border-radius: 999px; padding: .12rem .6rem; }
.dp-action { display: flex; flex-direction: column; background: #F0F7F2; border: 1px solid #CFE3D5;
             border-radius: .6rem; padding: .75rem .95rem; }
.dp-action-label { font-size: .8rem; color: #166534; }
.dp-qty { font-size: 1.9rem; font-weight: 600; color: #15803D; line-height: 1.2; }
.dp-sub { font-size: .88rem; color: #374151; margin-top: .15rem; }
.dp-note { font-size: .88rem; color: #B45309; margin: .6rem 0 0 0; }
.dp-stats { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: .5rem; margin: .8rem 0 .7rem 0; }
.dp-stat { display: flex; flex-direction: column; }
.dp-stat span { font-size: .76rem; color: #6B7280; }
.dp-stat strong { font-size: 1.05rem; font-weight: 600; color: #111827; }
.dp-risk { font-size: .86rem; color: #374151; margin: 0; }
.risk-high { color: #B91C1C; font-weight: 600; }
.risk-mid { color: #B45309; font-weight: 600; }
.risk-low { color: #374151; font-weight: 600; }
.list-count { font-size: .85rem; color: #6B7280; margin: 0 0 .3rem 0; }
/* Explanations: a small heading over each short paragraph. */
.sec-title { font-size: .8rem; font-weight: 600; color: #4B5563; margin: .5rem 0 .1rem 0; }
.sec-body { margin: 0; color: #111827; line-height: 1.55; }
/* Tabs: the selected one is green like the primary action, the rest darken on hover. */
[role="tablist"] { gap: .25rem; border-bottom: 1px solid #E5E7EB; }
[data-testid="stTab"] { padding: .45rem .9rem; border-radius: .4rem .4rem 0 0; color: #374151; }
[data-testid="stTab"]:hover { background: #F2F7F3; color: #14532D; }
[data-testid="stTab"][aria-selected="true"] { background: #E7F3EA; color: #15803D; }
[data-testid="stTab"][aria-selected="true"] p { font-weight: 600; }
.facts { margin: 0; font-size: .9rem; color: #4B5563; }
.facts b { color: #111827; font-weight: 600; }
.facts .bad { color: #B91C1C; }
.facts .warn { color: #B45309; }
/* Filter pills: tinted so they read as clickable; the selected one is filled. */
[data-testid="stButtonGroup"] button[data-variant="segmented_control"] { background: #F2F7F3; border-color: #CFE3D5; color: #1E4D2B; }
[data-testid="stButtonGroup"] button[data-variant="segmented_control"]:hover { background: #E2F0E6; border-color: #8FC5A0; color: #14532D; }
[data-testid="stButtonGroup"] button[data-variant="segmented_control"][aria-checked="true"] { background: #15803D; border-color: #15803D; color: #FFFFFF; }
[data-testid="stButtonGroup"] button[data-variant="segmented_control"][aria-checked="true"]:hover { background: #166534; border-color: #166534; color: #FFFFFF; }
[data-testid="stButtonGroup"] button[data-variant="segmented_control"][aria-checked="true"] p { color: #FFFFFF; }
[class*="st-key-done_"] button { border-color: #15803D; color: #15803D; background: #fff; }
[class*="st-key-done_"] button:hover { background: #F2F7F3; border-color: #15803D; color: #15803D; }
</style>
"""


def logout():
    for key in list(st.session_state):
        del st.session_state[key]


def page_header(user, title, ctx, role):
    """Title, one status line, the guide and the signed-in user. Nothing about other roles."""
    st.markdown(STYLE, unsafe_allow_html=True)
    left, right = st.columns([1, 1], vertical_alignment="bottom")
    with left:
        st.title(title)
    with right:
        with st.container(horizontal=True, horizontal_alignment="right", vertical_alignment="center"):
            guide(role, ctx)
            st.markdown(f"**{user.role_label}**", width="content")
            st.button("Đăng xuất", key="logout", on_click=logout)
    d = ctx["data"]
    st.markdown(f"<div class='status-line'><span>Dữ liệu đến {as_date(d['end_date']):%d/%m/%Y}</span>"
                f"<span>{number(d['active_skus'])} mã đang bán</span>"
                f"<span>Chính sách đặt hàng: {policy_text(ctx['policy'])}</span></div>",
                unsafe_allow_html=True)


def guide(role, ctx):
    """'How the system helps you', in a popover so the page stays on the work."""
    g = GUIDE[role]
    h = ctx["model"]["horizon_days"]
    with st.popover("Hướng dẫn", width="content"):
        d, ev = ctx["data"], ctx["model"]["evaluation"]
        places = " ".join(f"{p['name']} là {lower_first(p['role'])}." for p in ctx["pharmacy"]["locations"])
        start = f" từ ngày {as_date(d['start_date']):%d/%m/%Y}" if d.get("start_date") else ""
        k = ctx["model"].get("evaluation_top_k")
        top = f"Trong {k} mã được cảnh báo đầu tiên" if k else "Trong nhóm mã được cảnh báo đầu tiên"
        trust = (f"Hệ thống đã được kiểm tra lại trên {ev['evaluated_dates']} tuần. {top}, "
                 f"{ev['precision_at_k']:.0%} thực sự thiếu hàng, so với {ev['precision_at_k'] / ev['lift']:.0%} nếu "
                 f"chọn ngẫu nhiên. Dự báo lượng bán lệch khoảng {ev['wape']:.0%} so với thực tế."
                 if ev else "Hệ thống chưa có kết quả kiểm định.")
        sections([
            ("Quyết định của bạn", g["decision"]),
            ("Hệ thống hỗ trợ như thế nào", g["help"].format(h=h)),
        ])
        st.markdown("<div class='sec-title'>Cách dùng</div>\n\n"
                    + "\n".join(f"{n}. {step}" for n, step in enumerate(g["steps"], 1)), unsafe_allow_html=True)
        sections([
            ("Môi trường", f"{ctx['pharmacy']['name']}. {places}"),
            ("Dữ liệu", f"Dữ liệu gồm {' và '.join(lower_first(x) for x in d['sources'])}{start} đến ngày "
                        f"{as_date(d['end_date']):%d/%m/%Y}."),
            ("Độ tin cậy", trust),
        ])
        st.markdown("<div class='sec-title'>Các mô hình dùng ở trang này</div>", unsafe_allow_html=True)
        st.graphviz_chart(model_flow(g["models"]), width="content")


def lower_first(text):
    return text[:1].lower() + text[1:]


def model_flow(uses):
    """Data -> the models this role uses -> the user's decision."""
    nodes = "".join(f'{c} [label="{c}: {MODEL_NAMES[c]}\\n{uses[c]}"];' for c in uses)
    links = [(a, b) for a, b in (("DW", "MB1"), ("DW", "MB2"), ("MB1", "MB3"), ("MB3", "MB4"), ("MB2", "MB4"))
             if (a == "DW" or a in uses) and b in uses]
    starts = {b for a, b in links}
    links += [("DW", c) for c in uses if c not in starts]
    ends = [c for c in uses if not any(a == c for a, _ in links)]
    links += [(c, "U") for c in ends]
    edges = " ".join(f"{a} -> {b};" for a, b in links)
    return f"""digraph {{ rankdir=TB; nodesep=0.35; ranksep=0.3;
        node [shape=box, style="rounded,filled", fillcolor="#F0FDF4", color="#15803D", fontname="sans-serif", fontsize=12];
        DW [label="Hoá đơn POS và sổ kho", shape=cylinder, fillcolor="#F3F6F4", color="#9CA3AF"];
        U [label="Bạn quyết định", fillcolor="#15803D", fontcolor="white"];
        {nodes} {edges} }}"""


@st.cache_data(ttl=900, show_spinner=False)
def _explain(_web, web_id, sku, date):
    return _web.explain_sku(sku, date)


@st.cache_data(ttl=900, show_spinner=False)
def _history(_web, web_id, sku, date, days):
    return _web.sku_history(sku, date, days=days)["points"]


def explanation(web, sku, analysis_date):
    """MB2 explanation computed by the model itself (feature occlusion), as a table."""
    ex = _explain(web, id(web), sku, str(analysis_date))
    if not ex.get("available"):
        st.markdown("Phiên bản mô hình hiện tại chưa hỗ trợ giải thích cho từng mã.")
        return
    top = ex["effects"][0] if ex["effects"] else None
    method = (f"Hệ thống lần lượt đưa từng chỉ số về mức trung vị của {number(ex['reference_size'])} mã đang bán, rồi "
              "chạy lại mô hình để xem điểm rủi ro thay đổi bao nhiêu. Bảng này cho biết mô hình dựa vào đâu để chấm "
              "điểm, không phải nguyên nhân đã được kiểm chứng.")
    lead = (f"Yếu tố ảnh hưởng lớn nhất là {top['label'].lower()}. Nếu chỉ số này ở mức trung vị của các mã khác, "
            f"điểm rủi ro sẽ là {number(top['score_with_median'], 2)} thay vì {number(ex['score'], 2)}."
            if top else "Các chỉ số ảnh hưởng tới điểm rủi ro của mã này.")
    st.markdown(lead, help=method)
    st.dataframe(pd.DataFrame([{
        "Chỉ số": e["label"], "Mã này": e["value"], "Trung vị các mã": e["median"],
        "Ảnh hưởng": "Tăng rủi ro" if e["effect"] > 0 else "Giảm rủi ro", "Mức": abs(e["effect"]),
    } for e in ex["effects"]]), hide_index=True, width="stretch", column_config={
        "Mã này": st.column_config.NumberColumn(format="%.2f"),
        "Trung vị các mã": st.column_config.NumberColumn(format="%.2f"),
        "Mức": st.column_config.ProgressColumn("Thay đổi điểm", format="%.2f", min_value=0, max_value=1)})


def history_chart(web, sku, analysis_date, days=90):
    try:
        points = _history(web, id(web), sku, str(analysis_date), days)
    except Exception as exc:  # the chart is evidence, not the task: say why it is missing and go on
        st.markdown(f"Không tải được lịch sử bán và tồn của mã này. Chi tiết lỗi: {exc}")
        return
    if not points:
        st.markdown("Không có lịch sử cho giai đoạn này.")
        return
    frame = pd.DataFrame(points).rename(columns={"shelf": "Tồn quầy", "store": "Tồn kho sau", "sales": "Bán trong ngày"})
    frame["date"] = pd.to_datetime(frame["date"])
    series = ["Tồn quầy", "Tồn kho sau", "Bán trong ngày"]
    long = frame.melt(id_vars="date", value_vars=series, var_name="Chuỗi", value_name="Đơn vị")
    chart = alt.Chart(long).mark_line().encode(
        x=alt.X("date:T", title=None, axis=alt.Axis(format="%d/%m", labelAngle=0)),
        y=alt.Y("Đơn vị:Q", title="Đơn vị"),
        color=alt.Color("Chuỗi:N", title=None, sort=series,
                        scale=alt.Scale(domain=series, range=["#0f766e", "#2563eb", "#94a3b8"]),
                        legend=alt.Legend(orient="bottom")),
        tooltip=[alt.Tooltip("date:T", title="Ngày", format="%d/%m/%Y"), "Chuỗi:N", "Đơn vị:Q"],
    ).properties(height=240)
    st.altair_chart(chart, width="stretch")
    empty = sum(p["stockout"] for p in points)
    st.markdown(f"Trong {len(points)} ngày gần nhất, quầy ghi nhận trống {empty} ngày, "
                f"nhập hàng {sum(p['receipt'] for p in points)} lần.")


# ---------------------------------------------------------------- inputs

def _default(key, value):
    st.session_state.setdefault(key, value)
    return key


def apply_policy(prefix, policy):
    """Fill the scenario widgets from the owner's policy once per policy version."""
    stamp = (policy or {}).get("created_at")
    if not policy or st.session_state.get(f"{prefix}_policy_stamp") == stamp:
        return
    st.session_state[f"{prefix}_policy_stamp"] = stamp
    s = policy.get("settings") or {}
    ss = st.session_state
    ss[f"{prefix}_policy"] = "Theo số ngày bao phủ" if s.get("policy") == "coverage" else "Theo mức phục vụ"
    if s.get("serviceLevel"):
        ss[f"{prefix}_level"] = min(SERVICE_LEVELS, key=lambda v: abs(v - float(s["serviceLevel"]) / 100))
    if s.get("coverageDays"):
        ss[f"{prefix}_days"] = int(s["coverageDays"])
    ss[f"{prefix}_budget"] = int(s.get("unitBudget") or 0)
    ss[f"{prefix}_review"] = int(s.get("reviewDays") or 7)
    ss[f"{prefix}_lead"] = int(s.get("leadDays") or 2)
    ss[f"{prefix}_abc"] = bool(s.get("abcService"))
    if s.get("profile") in PROFILES:
        ss[f"{prefix}_profile"] = s["profile"]


def scenario_inputs(prefix, analysis_date):
    """Widgets for one plan. Common choices first; the rest under 'Tuỳ chọn nâng cao'."""
    policy = st.radio("Cách tính số lượng", ["Theo mức phục vụ", "Theo số ngày bao phủ"],
                      key=_default(f"{prefix}_policy", "Theo mức phục vụ"))
    service = policy == "Theo mức phục vụ"
    level, days, lead, abc = .95, 7, 2, False
    if service:
        level = st.select_slider("Mức phục vụ", SERVICE_LEVELS, key=_default(f"{prefix}_level", .95),
                                 format_func=lambda v: f"{v:.0%}")
    else:
        days = st.number_input("Số ngày bao phủ", 1, 90, key=_default(f"{prefix}_days", 14))
    budget = st.number_input("Giới hạn tổng đơn vị", 0, step=100, key=_default(f"{prefix}_budget", 0),
                             help="Để 0 nếu không muốn giới hạn. Số lượng của mọi mã được cộng chung, không phân biệt đơn vị.")
    with st.expander("Tuỳ chọn nâng cao"):
        if service:
            days = st.number_input("Số ngày giữa hai đợt đặt hàng", 1, 60, key=_default(f"{prefix}_review", 7))
            lead = st.number_input("Số ngày chờ hàng về", 0, 30, key=_default(f"{prefix}_lead", 2))
            abc = st.checkbox("Mức phục vụ theo nhóm ABC", key=_default(f"{prefix}_abc", False),
                              help="Nhóm A dùng 98%, nhóm B 95% và nhóm C 90%, phân nhóm theo doanh thu 90 ngày. Khi bật, lựa chọn này "
                                   "thay cho mức phục vụ ở trên.")
        profile = st.selectbox("Xếp hạng theo", list(PROFILES), format_func=PROFILES.get,
                               key=_default(f"{prefix}_profile", "RiskFirst"))
        pstar = st.slider("Ngưỡng rủi ro tối thiểu", 0., 1., step=.05, key=_default(f"{prefix}_pstar", .3))
        top_k = st.number_input("Số dòng tối đa", 1, 500, key=_default(f"{prefix}_k", 50))
    return ScenarioConfig(analysis_date, profile=profile, pstar=pstar, top_k=int(top_k),
                          unit_budget=int(budget) or None, policy="service_level" if service else "coverage",
                          coverage_days=float(days), service_level=level, lead_time_days=float(lead), abc_service=abc)


def plan_label(plan):
    c = plan.config
    if c.policy == "coverage":
        return f"Bao phủ {c.coverage_days:g} ngày"
    return "Mức phục vụ theo ABC" if c.abc_service else f"Mức phục vụ {c.service_level:.0%}"


def date_bounds(service):
    """First date the model may score and the last date in the mart."""
    if "date_bounds" not in st.session_state:
        _, end = service.reader.data_version()
        start = as_date(service.risk_model.manifest["supervised_data_cutoff"])
        st.session_state["date_bounds"] = (start, end)
    return st.session_state["date_bounds"]


# ---------------------------------------------------------------- decisions held while editing

def decision_state(plan_key, plan):
    """Per-plan decisions {sku: {status, qty, note}}, kept across reruns until the plan changes."""
    store = st.session_state.setdefault("decisions", {})
    if plan_key not in store:
        store[plan_key] = {i.sku_id: {"status": "pending", "qty": i.allocated_qty, "note": ""} for i in plan.items}
        carry = st.session_state.pop("carry", None) or {}
        for sku, d in carry.items():
            if sku in store[plan_key] and d.get("status") in ("approved", "rejected"):
                store[plan_key][sku] = {"status": d["status"], "qty": int(d.get("qty") or 0), "note": d.get("note") or ""}
    return store[plan_key]


def restore_draft(store, user, first, last):
    """Once per sign-in: bring back the settings and decisions the buyer had not saved yet."""
    if user is None or st.session_state.get("draft_checked"):
        return
    st.session_state["draft_checked"] = True
    draft = store.load_draft(user.username)
    if not draft:
        return
    c, ss = draft["config"], st.session_state
    ss["analysis_date"] = min(max(as_date(c["analysis_date"]), first), last)
    service = c["policy"] == "service_level"
    ss["a_policy"] = "Theo mức phục vụ" if service else "Theo số ngày bao phủ"
    if service:
        ss["a_level"] = min(SERVICE_LEVELS, key=lambda v: abs(v - float(c["service_level"])))
        ss["a_review"] = int(c["coverage_days"])
        ss["a_lead"] = int(c["lead_time_days"])
        ss["a_abc"] = bool(c["abc_service"])
    else:
        ss["a_days"] = int(c["coverage_days"])
    ss["a_budget"] = int(c.get("unit_budget") or 0)
    ss["a_profile"] = c["profile"]
    ss["a_pstar"] = float(c["pstar"])
    ss["a_k"] = int(c["top_k"])
    ss["carry"] = draft["decisions"]
    ss["restored"] = (len(draft["decisions"]), draft["updated_at"])


def sync_draft(store, user, plan, decisions, unsaved):
    """Keep the buyer's unsaved decisions in the store so a reload or sign-out loses nothing."""
    if user is None:
        return
    decided = {k: v for k, v in decisions.items() if v["status"] != "pending"}
    signature = tuple(sorted((k, v["status"], v["qty"], v["note"]) for k, v in decided.items()))
    if st.session_state.get("draft_sig") == (unsaved, signature):
        return
    if unsaved and decided:
        store.save_draft(user.username, plan.config, decided)
    else:
        store.clear_draft(user.username)
    st.session_state["draft_sig"] = (unsaved, signature)


# Button callbacks run before the page is drawn, so the counters above the table are current.
def _refresh_editor():
    st.session_state["editor_version"] = st.session_state.get("editor_version", 0) + 1


def approve_allocated(plan_key, plan):
    decisions = decision_state(plan_key, plan)
    for i in plan.items:
        if decisions[i.sku_id]["status"] == "pending" and i.allocated_qty > 0:
            decisions[i.sku_id].update(status="approved", qty=i.allocated_qty)
    _refresh_editor()


def reset_decisions(plan_key):
    st.session_state["decisions"].pop(plan_key, None)
    _refresh_editor()


def plan_frame(plan, decisions):
    return pd.DataFrame([{
        "Hạng": i.rank, "Sản phẩm": i.product_name or i.sku_id, "Mã": i.sku_id, "Rủi ro": i.risk_score,
        "Mức": [risk_level(i.risk_score)],
        "Tồn": i.available_stock, "Tồn quầy": i.dispensary_stock, "Đơn vị": i.stock_unit,
        "Bán/ngày": i.daily_demand, "Đủ bán": i.days_of_supply,
        "Mức mục tiêu S": i.target_level, "Tồn an toàn": i.safety_stock,
        "Đề xuất": i.suggested_qty, "Phân bổ": i.allocated_qty,
        "Quyết định": STATUS[decisions[i.sku_id]["status"]], "SL duyệt": decisions[i.sku_id]["qty"],
        "Ghi chú": decisions[i.sku_id]["note"], "Lưu ý": [FLAGS[f] for f in FLAGS if f in i.flags],
    } for i in plan.items])


COLUMNS = {
    "Rủi ro": st.column_config.NumberColumn(format="%.2f", width="small"),
    "Mức": st.column_config.MultiselectColumn(options=RISK_LEVELS, color=RISK_COLORS, width="small"),
    "Lưu ý": st.column_config.MultiselectColumn(options=list(FLAGS.values()), color=FLAG_COLORS, width="medium"),
    "Tồn": st.column_config.NumberColumn(format="%.0f", width="small"),
    "Tồn quầy": st.column_config.NumberColumn(format="%.0f", width="small"),
    "Bán/ngày": st.column_config.NumberColumn(format="%.2f", width="small"),
    "Đủ bán": st.column_config.NumberColumn(format="%.0f ngày", width="small"),
    "Mức mục tiêu S": st.column_config.NumberColumn(format="%.0f", width="small"),
    "Tồn an toàn": st.column_config.NumberColumn(format="%.0f", width="small"),
    "Đề xuất": st.column_config.NumberColumn(format="%d", width="small"),
    "Phân bổ": st.column_config.NumberColumn(format="%d", width="small"),
    "Quyết định": st.column_config.SelectboxColumn(options=list(STATUS.values()), required=True, width=100),
    "SL duyệt": st.column_config.NumberColumn(min_value=0, step=1, format="%d", width=90),
    "Ghi chú": st.column_config.TextColumn(width="medium"),
    "Sản phẩm": st.column_config.TextColumn(width="large"),
    "Hạng": st.column_config.NumberColumn(width="small"),
}


# ---------------------------------------------------------------- purchaser tabs

def summary(plan):
    s, budget = plan.summary, plan.config.unit_budget
    a, b, c, d = st.columns(4)
    a.metric("Sản phẩm cần xem xét", s["review_items"], border=True)
    b.metric("Mã có đặt hàng", s["order_lines"], border=True)
    c.metric("Tổng đơn vị phân bổ", number(s["units_allocated"]), border=True,
             help=None if budget else f"Không đặt giới hạn đơn vị nên mọi mã được phân bổ đủ, tổng cộng "
                                       f"{number(s['units_suggested'])} đơn vị.")
    d.metric("Giá trị ước tính", compact_value(s["allocated_value"]), border=True)
    if budget:
        used = s["units_allocated"] / budget
        cut = sum(i.allocated_qty < i.suggested_qty for i in plan.items)
        st.progress(min(used, 1.), text=f"Đã dùng {number(s['units_allocated'])} trên {number(budget)} đơn vị được "
                                        f"phép, tức {used:.0%}. Có {cut} mã bị cắt bớt số lượng.")


# Quick filters double as the "needs attention" counts.
FILTERS = {
    "all": ("Tất cả", lambda i: True),
    "out": ("Đã hết hàng", lambda i: stock_state(i) == "out"),
    "risk": ("Còn hàng, có rủi ro", lambda i: stock_state(i) == "risk"),
    "unknown": ("Chưa rõ dữ liệu", lambda i: stock_state(i) == "unknown"),
    "orders": ("Có đặt hàng", lambda i: i.allocated_qty > 0),
    "empty": ("Quầy đã hết", lambda i: "dispensary_empty" in i.flags),
    "spike": ("Bán tăng đột biến", lambda i: "demand_spike" in i.flags),
}

# What each ranking sorts by, so a buyer can see why a product moves between rankings.
PROFILE_BASIS = {"RiskFirst": "điểm rủi ro", "RevenueAtRisk": "điểm rủi ro nhân doanh thu 90 ngày",
                 "DaysOfSupply": "số ngày đủ bán"}


def profile_value(profile, item):
    if profile == "RiskFirst":
        return number(item.risk_score, 2)
    if profile == "RevenueAtRisk":
        revenue = (item.unit_value or 0) * item.daily_demand * 90
        return f"{number(item.risk_score, 2)} × {compact_value(revenue)} = {compact_value(item.risk_score * revenue)}"
    return f"{number(item.days_of_supply, 1)} ngày" if item.days_of_supply is not None else "không tính được"


def alt_configs(config):
    """The same context ranked the other two ways; compared on one snapshot and one set of scores."""
    return [ScenarioConfig(**{**{f: getattr(config, f) for f in config.__dataclass_fields__}, "profile": p})
            for p in PROFILES if p != config.profile]


def rank_table(plans):
    """{profile: {sku: rank}} for every plan computed on the same snapshot."""
    return {p.config.profile: {i.sku_id: i.rank for i in p.items} for p in plans}


def is_override(item, status, qty):
    return status == "rejected" or (status == "approved" and int(qty or 0) != item.allocated_qty)


NOTES = (("dispensary_empty", "Quầy đã hết"), ("transfer_from_storeroom", "Lấy từ kho sau được"),
         ("demand_spike", "Bán tăng đột biến"))


def item_note(item):
    """The one thing about this line a buyer should notice first; nothing the stock state already says."""
    out = stock_state(item) == "out"
    return next((label for flag, label in NOTES if flag in item.flags and not (out and flag == "dispensary_empty")), "")


def decision_text(d):
    return {"approved": f"Duyệt {d['qty']}", "rejected": "Bỏ qua"}.get(d["status"], "Chưa quyết")


def next_pending(order, decisions, after=None):
    """The next undecided product after `after` in the visible order, wrapping around."""
    if after in order:
        start = order.index(after) + 1
        order = order[start:] + order[:start]
    return next((sku for sku in order if decisions[sku]["status"] == "pending"), None)


def decide(plan_key, plan, sku, status, order):
    """Button callback: record the decision for the open product and open the next undecided one."""
    decisions = decision_state(plan_key, plan)
    qty = st.session_state.get(f"qty_{plan_key}_{sku}", decisions[sku]["qty"])
    note = (st.session_state.get(f"note_{plan_key}_{sku}", decisions[sku]["note"]) or "").strip()
    item = next(i for i in plan.items if i.sku_id == sku)
    if is_override(item, status, qty) and not note:
        # Implementation: every departure from the suggestion carries its reason.
        st.session_state["decide_error"] = (sku, "Vui lòng ghi lý do khi bỏ qua mã này hoặc đặt số lượng khác với "
                                                 f"đề xuất {item.allocated_qty} {item.stock_unit}.")
        return
    st.session_state.pop("decide_error", None)
    decisions[sku].update(status=status, qty=int(qty or 0), note=note)
    st.session_state[f"current_{plan_key}"] = next_pending(order, decisions, after=sku) or sku
    _refresh_editor()


def action_text(i):
    unit = i.stock_unit
    if "transfer_from_storeroom" in i.flags:
        return (f"Kho sau còn {number(i.available_stock - i.dispensary_stock)} {unit}, nhân viên quầy sẽ chuyển ra quầy. "
                f"Phần cần mua thêm là {i.allocated_qty} {unit}.")
    if i.suggested_qty == 0:
        return "Lượng tồn hiện có đủ dùng đến đợt đặt sau, chưa cần mua thêm."
    if i.allocated_qty < i.suggested_qty:
        return (f"Đề xuất đặt {i.suggested_qty} {unit}, nhưng do giới hạn đơn vị nên đợt này chỉ đặt được "
                f"{i.allocated_qty} {unit}.")
    return f"Đề xuất đặt {i.allocated_qty} {unit} trong đợt này."


def sections(items, title=None, border=False):
    """Explanations as short headed paragraphs. Items are (heading, text) or (heading, text, tooltip);
    items without text are skipped."""
    with st.container(border=border):
        if title:
            st.markdown(f"**{title}**")
        for heading, text, *tip in items:
            if text:
                st.markdown(f"<div class='sec-title'>{html.escape(heading)}</div>"
                            f"<p class='sec-body'>{html.escape(text)}</p>", unsafe_allow_html=True,
                            help=tip[0] if tip and tip[0] else None)


def forecast_error(web):
    """MB1 WAPE from the backtest, or None when no report is configured."""
    ev = web.evaluation() if web is not None else None
    return (ev or {}).get("aggregate", {}).get("wape")


def variability_text(i):
    if i.demand_std is None:
        return "Chưa có số liệu về độ dao động, nên hệ thống giả định lượng bán theo phân phối Poisson."
    steady = "khá ổn định" if i.demand_std <= i.daily_demand * 1.2 else "biến động mạnh"
    return (f"Lượng bán mỗi ngày dao động khoảng {number(i.demand_std, 1)} {i.stock_unit} quanh mức bình quân "
            f"{number(i.daily_demand, 1)} {i.stock_unit}, tức là {steady}.")


def budget_cut_text(plan, i):
    """Why a line got less than suggested: what the higher-ranked lines took, and the budget that would fill it."""
    before = [x for x in plan.items if x.rank < i.rank]
    used = sum(x.allocated_qty for x in before)
    need = sum(x.suggested_qty for x in before) + i.suggested_qty
    budget = plan.config.unit_budget or 0
    return (f"Giới hạn mỗi đợt là {number(budget)} đơn vị. {len(before)} mã xếp trước đã dùng {number(used)} đơn vị, "
            f"nên mã này chỉ còn {number(max(budget - used, 0))}. Cần nâng giới hạn lên ít nhất {number(need)} đơn vị "
            f"để đặt đủ {i.suggested_qty} {i.stock_unit}.")


STATE_SENTENCES = {"out": "Mã này đã hết hàng ở cả quầy và kho sau.",
                   "risk": "Mã này còn hàng nhưng có nguy cơ thiếu trong {h} ngày tới.",
                   "unknown": "Chưa đủ dữ liệu để đánh giá mã này."}
NOTE_SENTENCES = {"dispensary_empty": "Quầy bán đã hết, cần chuyển hàng từ kho sau ra.",
                  "transfer_from_storeroom": "Kho sau còn hàng, có thể chuyển ra quầy.",
                  "demand_spike": "Lượng bán gần đây tăng đột biến so với bình thường."}


def status_text(i, horizon):
    state = stock_state(i)
    parts = [STATE_SENTENCES[state].format(h=horizon)]
    if state == "unknown":
        parts.append(state_reason(i))
    note = next((flag for flag, _ in NOTES if flag in i.flags
                 and not (state == "out" and flag == "dispensary_empty")), None)
    if note:
        parts.append(NOTE_SENTENCES[note])
    return " ".join(parts)


def stock_text(available, shelf, daily, dos, unit):
    """Observed stock and sales, in sentences."""
    if available <= 0:
        stock = "Nhà thuốc hiện đã hết mã này."
    elif shelf >= available:
        stock = f"Nhà thuốc còn {number(available)} {unit}, toàn bộ đang bày ở quầy."
    elif shelf <= 0:
        stock = f"Nhà thuốc còn {number(available)} {unit}, nhưng quầy đã hết và toàn bộ đang nằm ở kho sau."
    else:
        stock = f"Nhà thuốc còn {number(available)} {unit}, trong đó {number(shelf)} {unit} đang bày ở quầy."
    if daily <= 0:
        return stock + " Mã này không có lượt bán nào trong 90 ngày qua nên chưa tính được số ngày đủ bán."
    return (stock + f" Với mức bán bình quân {number(daily, 1)} {unit} mỗi ngày trong 90 ngày qua, "
            f"lượng tồn này đủ bán khoảng {number(dos or 0, 1)} ngày.")


def risk_text(score, horizon):
    return (f"Mô hình đánh giá mã này có rủi ro thiếu hàng {risk_level(score).lower()} trong {horizon} ngày tới, "
            f"với điểm {number(score, 2)}.")


RISK_TIP = "Đây là ước tính của mô hình. Điểm dùng để sắp thứ tự giữa các mã, không phải xác suất hết hàng."
DOS_TIP = "Số ngày đủ bán giả định mức bán giữ như bình quân 90 ngày và không có hàng về thêm."


def action_parts(i, c):
    """(label, quantity, one plain sentence) for the action card."""
    unit = i.stock_unit
    if "transfer_from_storeroom" in i.flags:
        return ("Cần mua thêm", f"{i.allocated_qty} {unit}",
                f"Kho sau còn {number(i.available_stock - i.dispensary_stock)} {unit}, nhân viên quầy sẽ chuyển ra quầy.")
    if i.suggested_qty == 0:
        return "Chưa cần đặt", f"0 {unit}", "Lượng tồn hiện có đủ dùng đến đợt đặt sau."
    if i.allocated_qty < i.suggested_qty:
        return ("Đề xuất đặt", f"{i.allocated_qty} {unit}",
                f"Cần {i.suggested_qty} {unit}, nhưng giới hạn đơn vị chỉ còn đủ cho {i.allocated_qty}.")
    if c.policy == "service_level" and i.service_level:
        return ("Đề xuất đặt", f"{i.allocated_qty} {unit}",
                f"Đủ bán {c.coverage_days + c.lead_time_days:g} ngày tới ở mức phục vụ {i.service_level:.0%}.")
    return "Đề xuất đặt", f"{i.allocated_qty} {unit}", f"Đủ bán {c.coverage_days:g} ngày tới."


def detail_head_html(i, c, total, horizon):
    """Product tags, the action card, three stock figures and the model's risk, as one block."""
    esc = html.escape
    unit = i.stock_unit
    label, qty, sentence = action_parts(i, c)
    tags = "".join(f"<span class='dp-tag'>{esc(t)}</span>"
                   for t in (i.sku_id, f"Nhóm {i.abc_class or 'C'}", f"Hạng {i.rank} trên {total}"))
    note = status_text(i, horizon) if stock_state(i) != "risk" or item_note(i) else ""
    dos = f"{number(i.days_of_supply, 1)} ngày" if i.days_of_supply is not None else "Chưa tính được"
    stats = "".join(f"<div class='dp-stat'><span>{esc(k)}</span><strong>{esc(v)}</strong></div>" for k, v in (
        ("Tồn hiện có", f"{number(i.available_stock)} {unit}"),
        ("Bán mỗi ngày", f"{number(i.daily_demand, 1)} {unit}"),
        ("Đủ bán", dos)))
    return (f"<div class='dp-title'>{esc(i.product_name or i.sku_id)}</div><div class='dp-tags'>{tags}</div>"
            f"<div class='dp-action'><span class='dp-action-label'>{esc(label)}</span>"
            f"<span class='dp-qty'>{esc(qty)}</span><span class='dp-sub'>{esc(sentence)}</span></div>"
            + (f"<p class='dp-note'>{esc(note)}</p>" if note else "")
            + f"<div class='dp-stats'>{stats}</div>"
            )


def detail_risk_html(i, horizon):
    """One sentence with the model's risk level; only the level word is coloured."""
    level = risk_level(i.risk_score)
    tone = {"Cao": "high", "Trung bình": "mid"}.get(level, "low")
    return (f"<p class='dp-risk'>Mô hình đánh giá mã này có rủi ro thiếu hàng "
            f"<span class='risk-{tone}'>{html.escape(level.lower())}</span> trong {horizon} ngày tới, "
            f"điểm {number(i.risk_score, 2)}.</p>")


def item_detail(plan, plan_key, decisions, sku, order, web, ranks=None):
    """Right-hand panel: what to do, the decision, then the evidence on demand."""
    i = next(x for x in plan.items if x.sku_id == sku)
    c = plan.config
    d = decisions[sku]
    unit = i.stock_unit
    horizon = plan.metadata.get("risk_horizon_days") or 14
    st.markdown(detail_head_html(i, c, len(plan.items), horizon), unsafe_allow_html=True)
    st.markdown(detail_risk_html(i, horizon), unsafe_allow_html=True, help=RISK_TIP, width="content")

    qty_key, note_key = f"qty_{plan_key}_{sku}", f"note_{plan_key}_{sku}"
    st.session_state.setdefault(qty_key, d["qty"])
    st.session_state.setdefault(note_key, d["note"])
    q, n = st.columns([2, 3])
    q.number_input("Số lượng đặt", min_value=0, step=1, key=qty_key)
    n.text_input("Lý do", key=note_key, placeholder="Bắt buộc khi bỏ qua hoặc đổi số lượng")
    error = st.session_state.get("decide_error")
    if error and error[0] == sku:
        st.error(error[1])
    with st.container(horizontal=True):
        st.button("Duyệt", type="primary", key=f"ok_{plan_key}_{sku}", on_click=decide,
                  args=(plan_key, plan, sku, "approved", order), disabled=st.session_state["stale"])
        st.button("Bỏ qua", key=f"no_{plan_key}_{sku}", on_click=decide, args=(plan_key, plan, sku, "rejected", order))
        st.button("Để sau", key=f"later_{plan_key}_{sku}", on_click=decide, args=(plan_key, plan, sku, "pending", order))
    if d["status"] != "pending":
        done_text = (f"Bạn đã duyệt {d['qty']} {i.stock_unit}." if d["status"] == "approved"
                     else "Bạn đã bỏ qua mã này.")
        st.caption(done_text + (f" Lý do: {d['note']}" if d["note"] else ""))

    with st.expander("Số lượng được tính thế nào"):
        wape = forecast_error(web)
        caveat = ("Lượng bán ở đây là lượng đã bán được. Những ngày quầy trống không ghi nhận được nhu cầu, nên con "
                  "số có thể thấp hơn nhu cầu thật."
                  + (f" Kiểm định cho thấy dự báo lượng bán lệch khoảng {wape:.0%} so với thực tế." if wape else ""))
        proposal = (f"Hiện có {number(i.available_stock)} {unit}, nên đề xuất đặt thêm {i.suggested_qty} {unit}."
                    if i.suggested_qty else "Lượng tồn hiện có đã đủ, chưa cần đặt thêm.")
        if c.policy == "service_level" and i.target_level is not None:
            span = c.coverage_days + c.lead_time_days
            st.markdown(f"Đơn đặt hôm nay cần đủ bán {span:g} ngày, gồm {c.coverage_days:g} ngày đến đợt đặt kế tiếp và "
                        f"{c.lead_time_days:g} ngày chờ hàng về. Để đạt mức phục vụ {i.service_level:.0%}, nhà thuốc nên "
                        f"có {number(i.target_level)} {unit}, trong đó {number(max(i.safety_stock or 0, 0))} {unit} là "
                        f"tồn an toàn cho những ngày bán nhiều hơn bình quân. {proposal}", help=caveat)
            st.markdown(variability_text(i) + " Bán càng biến động thì tồn an toàn càng lớn.")
        else:
            st.markdown(f"Mức bán bình quân là {number(i.daily_demand, 1)} {unit} mỗi ngày. Để đủ bán "
                        f"{c.coverage_days:g} ngày, nhà thuốc cần khoảng {number(i.daily_demand * c.coverage_days)} "
                        f"{unit}. {proposal}", help=caveat)
        if i.allocated_qty < i.suggested_qty:
            st.markdown(budget_cut_text(plan, i))
    if ranks:
        with st.expander("Thứ hạng theo từng cách xếp"):
            st.markdown("Thứ hạng của mã này khi xếp theo từng tiêu chí, trên cùng dữ liệu và cùng điểm rủi ro.")
            st.dataframe(pd.DataFrame([{
                "Cách xếp": PROFILES[p] + (", đang dùng" if p == c.profile else ""),
                "Thứ hạng": f"{ranks[p][sku]}" if sku in ranks[p] else f"Ngoài {c.top_k} mã đầu",
                "Xếp theo": PROFILE_BASIS[p].capitalize(), "Giá trị của mã này": profile_value(p, i)}
                for p in PROFILES]), hide_index=True, width="stretch")
    if web is not None:
        with st.expander("Bán và tồn 90 ngày qua"):
            history_chart(web, sku, c.analysis_date)
        with st.expander("Vì sao hệ thống cảnh báo mã này"):
            explanation(web, sku, c.analysis_date)


def review_frame(plan, decisions, current, order):
    keep = set(order)
    table = pd.DataFrame([{
        "#": i.rank, "Sản phẩm": i.product_name or i.sku_id,
        "Tình trạng": ", ".join(x for x in (SHORT_STATES[stock_state(i)], item_note(i).lower()) if x),
        "Rủi ro": risk_level(i.risk_score), "Đủ bán": i.days_of_supply,
        "Gợi ý đặt": f"{i.allocated_qty} {i.stock_unit}", "Quyết định": decision_text(decisions[i.sku_id]), "Mã": i.sku_id,
    } for i in plan.items if i.sku_id in keep])

    def shade(row):
        if row["Mã"] == current:
            return ["background-color: #DCFCE7; font-weight: 600"] * len(row)
        return [""] * len(row)

    def status_color(value):
        return "color: #15803D" if value.startswith("Duyệt") else "color: #6B7280" if value == "Bỏ qua" else ""

    def note_color(value):
        return ("color: #B91C1C" if value.startswith("Đã hết") else "color: #6B7280" if value.startswith("Chưa rõ")
                else "color: #B45309" if "," in value else "")

    styled = (table.style.apply(shade, axis=1).map(status_color, subset=["Quyết định"])
              .map(note_color, subset=["Tình trạng"])
              .map(lambda v: "color: #B91C1C" if v == "Cao" else "", subset=["Rủi ro"]))
    return table, styled


def rank_change(a, b):
    if a is None:
        return "Vào danh sách"
    if b is None:
        return "Ra khỏi danh sách"
    return f"Lên {a - b} bậc" if b < a else f"Xuống {b - a} bậc" if b > a else "Giữ nguyên"


def compare_rankings(plan, alt_plans, current_key):
    """Choice: the same context ranked another way, and why products move."""
    if not alt_plans:
        st.markdown("Chưa có cách xếp nào khác để so sánh.")
        return
    c = plan.config
    with st.container():
        by_profile = {p.config.profile: p for p in alt_plans}
        other = st.segmented_control(
            "Xếp theo cách khác", list(by_profile), format_func=PROFILES.get, default=next(iter(by_profile)),
            key="compare_profile",
            help=f"Hai cách xếp dùng cùng ngày {c.analysis_date:%d/%m/%Y}, cùng điểm rủi ro, cùng ngưỡng "
                 f"{number(c.pstar, 2)} và cùng giới hạn {c.top_k} mã. Chúng chỉ khác nhau ở tiêu chí sắp thứ tự.",
        ) or next(iter(by_profile))
        alt = by_profile[other]
        mine = {i.sku_id: i for i in plan.items}
        theirs = {i.sku_id: i for i in alt.items}
        both = len(mine.keys() & theirs.keys())
        st.markdown(f"Danh sách hiện dùng cách xếp {PROFILES[c.profile].lower()}, tức là sắp theo "
                    f"{PROFILE_BASIS[c.profile]}. Nếu chuyển sang cách xếp {PROFILES[other].lower()}, chỉ {both} trên "
                    f"{max(len(mine), len(theirs))} mã còn nằm trong danh sách. Bảng dưới liệt kê các mã thay đổi vị trí.")
        rows = []
        for sku in mine.keys() | theirs.keys():
            a, b = mine.get(sku), theirs.get(sku)
            item = a or b
            ra, rb = a.rank if a else None, b.rank if b else None
            if ra == rb:
                continue
            rows.append({"Sản phẩm": item.product_name or sku, "Đang dùng": ra, PROFILES[other]: rb,
                         "Thay đổi": rank_change(ra, rb), PROFILE_BASIS[c.profile].capitalize(): profile_value(c.profile, item),
                         PROFILE_BASIS[other].capitalize(): profile_value(other, item), "Mã": sku,
                         "_a": int(ra is not None and rb is not None), "_b": -abs((ra or 0) - (rb or 0))})
        if not rows:
            st.markdown("Hai cách xếp cho ra cùng một thứ tự.")
        else:
            table = pd.DataFrame(rows).sort_values(["_a", "_b"]).drop(columns=["_a", "_b"])
            for col in ("Đang dùng", PROFILES[other]):
                table[col] = table[col].map(lambda r: "–" if pd.isna(r) else str(int(r)))
            event = st.dataframe(table, hide_index=True, width="stretch", height=min(38 + 35 * len(table), 420),
                                 on_select="rerun", selection_mode="single-row", key=f"compare_{other}",
                                 column_order=[k for k in table.columns if k != "Mã"],
                                 column_config={"Thay đổi": st.column_config.TextColumn(
                                     help="Dấu – nghĩa là mã không có trong danh sách theo cách đó. Bấm một mã có "
                                          "trong danh sách đang dùng để mở chi tiết.")})
            rows_sel = event.selection.rows if event and event.selection else []
            if rows_sel and table.iloc[rows_sel[0]]["Mã"] in mine:
                st.session_state[current_key] = table.iloc[rows_sel[0]]["Mã"]
        st.button(f"Dùng cách xếp {PROFILES[other].lower()}", on_click=lambda: st.session_state.update(a_profile=other),
                  help="Thiết lập sẽ chuyển sang cách xếp này. Bấm Lập kế hoạch để cập nhật danh sách, các quyết định đã ghi "
                       "vẫn được giữ.")


def scored_snapshot(service, web, analysis_date):
    """Snapshot and risk scores for a date; the web helper caches them across pages."""
    if web is not None:
        return web._scored_snapshot(str(analysis_date))
    cache = st.session_state.get("scored") or {}
    key = str(analysis_date)
    if key not in cache:
        snapshot = service.reader.snapshot(analysis_date)
        cache = {key: (snapshot, service.scores(snapshot))}
        st.session_state["scored"] = cache
    return cache[key]


def outside_matches(service, web, plan, query, limit=5):
    """Products matching the search that the plan left out, with the reason and the stock facts."""
    from inventory_dw_dss.mms.models.scenario import full_ranking
    snapshot, scores = scored_snapshot(service, web, plan.config.analysis_date)
    listed = {i.sku_id for i in plan.items}
    found = [(r, s, rank) for r, s, rank in full_ranking(snapshot, plan.config, scores)
             if r.sku_id not in listed and (query in (r.product_name or "").casefold() or query in r.sku_id.casefold())]
    return sorted(found, key=lambda t: (t[2] is None, t[2] or 0, -t[1]))[:limit], len(found)


def outside_sections(config, row, score, rank, horizon=14):
    """Card sections for a product left off the list: why, how to bring it in, and its facts."""
    if rank is None:
        why = f"Điểm rủi ro {number(score, 2)} thấp hơn ngưỡng {number(config.pstar, 2)} nên mã này không được đưa vào."
        fix = f"Hạ ngưỡng rủi ro tối thiểu xuống {number(score, 2)} trong Thiết lập."
    else:
        why = (f"Mã này đứng thứ {rank} khi xếp theo {PROFILE_BASIS[config.profile]}, nằm ngoài {config.top_k} mã "
               "đầu danh sách.")
        fix = f"Tăng số dòng tối đa lên {rank} trong Thiết lập, hoặc chọn cách xếp khác."
    now = stock_text(row.available_stock, row.dispensary_stock, row.daily_demand, row.days_of_supply, row.stock_unit)
    return [("Vì sao chưa có trong danh sách", why), ("Cách đưa vào danh sách", fix),
            ("Tình hình hiện tại", now), ("Đánh giá của mô hình", risk_text(score, horizon), RISK_TIP),
            ("Lưu ý", None if row.eligible else "Mã này không đặt được vì không bán gần đây hoặc là hàng ký gửi.")]


def show_outside(service, web, plan, query):
    if not query or service is None:
        return
    rows, total = outside_matches(service, web, plan, query)
    if not rows:
        return
    st.markdown(f"**{total} mã ngoài danh sách khớp tìm kiếm**",
                help="Các mã này không có trong danh sách xem xét. Lý do được tính trên cùng điểm rủi ro và cách xếp đang "
                     "dùng.")
    cols = st.columns(2)
    for n, (row, score, rank) in enumerate(rows):
        with cols[n % 2]:
            sections(outside_sections(plan.config, row, score, rank, plan.metadata.get("risk_horizon_days") or 14),
                     title=row.product_name or row.sku_id,
                     border=True)
    if total > len(rows):
        st.markdown(f"Còn {total - len(rows)} mã khác khớp từ khoá. Hãy gõ tên cụ thể hơn để thu hẹp kết quả.")


def proposal_tab(plans, store, user=None, web=None, service=None):
    plan = plans[0]
    plan_key = f"{st.session_state['run_id']}_0"
    decisions = decision_state(plan_key, plan)
    summary(plan)
    if not plan.items:
        st.info("Không có mã nào vượt ngưỡng rủi ro. Bạn có thể hạ ngưỡng trong Thiết lập hoặc chọn ngày khác.")
        return

    # Progress and the two page-level actions sit above the list, where the work starts.
    approved = sum(d["status"] == "approved" for d in decisions.values())
    rejected = sum(d["status"] == "rejected" for d in decisions.values())
    done = approved + rejected
    signature = tuple(sorted((k, v["status"], v["qty"], v["note"]) for k, v in decisions.items()))
    unsaved = bool(done) and st.session_state.get(f"saved_{plan_key}") != signature
    with st.container(horizontal=True, vertical_alignment="center"):
        st.markdown(f"Đã duyệt {approved} trên {len(plan.items)} mã" + (f", bỏ qua {rejected} mã" if rejected else ""),
                    width="content")
        st.progress(done / len(plan.items), width=220)
        if unsaved:
            if user:
                st.caption("Có thay đổi chưa lưu, hệ thống đã giữ bản nháp",
                           help="Bản nháp vẫn còn khi bạn tải lại trang hoặc đăng xuất, và sẽ được khôi phục ở lần "
                                "đăng nhập sau.")
            else:
                st.caption("Có thay đổi chưa lưu")
        st.space("stretch")
        st.button("Duyệt tất cả mã còn lại theo đề xuất", disabled=st.session_state["stale"] or done == len(plan.items),
                  on_click=approve_allocated, args=(plan_key, plan))
        save = st.button("Lưu kế hoạch", type="primary", disabled=st.session_state["stale"] or not done)
    if save:
        saved = [Decision(sku, d["status"], d["qty"] if d["status"] == "approved" else None, d["note"])
                 for sku, d in decisions.items()]
        store.save(plan, saved, created_by=user.username if user else None)
        st.session_state[f"saved_{plan_key}"] = signature
        unsaved = False
        st.success(f"Đã lưu kế hoạch với {sum(d.status == 'approved' for d in saved)} mã được duyệt và "
                   f"{sum(d.status == 'rejected' for d in saved)} mã bỏ qua. Bạn có thể xem lại trong tab Kế hoạch "
                   "đã lưu.")

    sync_draft(store, user, plan, decisions, unsaved)

    counts = {k: sum(map(test, plan.items)) for k, (_, test) in FILTERS.items()}
    with st.container(horizontal=True, vertical_alignment="center"):
        shown = st.segmented_control("Lọc", [k for k in FILTERS if counts[k] or k == "all"], default="all",
                                     key="row_filter", label_visibility="collapsed",
                                     format_func=lambda k: FILTERS[k][0]) or "all"
        query = st.text_input("Tìm sản phẩm", placeholder="Tìm tên hoặc mã", key="query",
                              label_visibility="collapsed", width=260).strip().casefold()

    visible = [i for i in plan.items if FILTERS[shown][1](i)
               and (not query or query in (i.product_name or "").casefold() or query in i.sku_id.casefold())]
    order = [i.sku_id for i in visible]
    current_key = f"current_{plan_key}"
    if st.session_state.get(current_key) not in order:
        st.session_state[current_key] = next_pending(order, decisions) or (order[0] if order else None)

    left, right = st.columns([3, 2], gap="large")
    with left:
        if not visible:
            st.markdown("Không có mã nào trong danh sách khớp bộ lọc.")
        else:
            if len(visible) < len(plan.items):
                st.markdown(f"<p class='list-count'>Đang hiển thị {len(visible)} trên {len(plan.items)} mã.</p>",
                            unsafe_allow_html=True)
            table, styled = review_frame(plan, decisions, st.session_state[current_key], order)
            event = st.dataframe(
                styled, key=f"review_{plan_key}_{st.session_state.get('editor_version', 0)}_{shown}_{query}",
                hide_index=True, width="stretch", height=min(38 + 35 * len(table), 560),
                on_select="rerun", selection_mode="single-row",
                column_order=["#", "Sản phẩm", "Tình trạng", "Rủi ro", "Đủ bán", "Gợi ý đặt", "Quyết định"],
                column_config={"#": st.column_config.NumberColumn(width=36),
                               "Sản phẩm": st.column_config.TextColumn(width="medium"),
                               "Tình trạng": st.column_config.TextColumn(width="small"),
                               "Rủi ro": st.column_config.TextColumn(width=80, help="Mức rủi ro theo điểm của mô hình, dùng để sắp thứ tự."),
                               "Đủ bán": st.column_config.NumberColumn(format="%.0f ngày", width=70),
                               "Gợi ý đặt": st.column_config.TextColumn(width=80),
                               "Quyết định": st.column_config.TextColumn(width=90)})
            rows = event.selection.rows if event and event.selection else []
            if rows:
                st.session_state[current_key] = table.iloc[rows[0]]["Mã"]
        with st.container(horizontal=True):
            export = plan_frame(plan, decisions)
            export[["Mức", "Lưu ý"]] = export[["Mức", "Lưu ý"]].map(", ".join)
            st.download_button("Tải danh sách CSV", export.to_csv(index=False).encode("utf-8-sig"),
                               file_name=f"de-xuat-{plan.config.analysis_date}.csv", mime="text/csv",
                               type="tertiary", icon=":material/download:")
            st.button("Đặt lại các quyết định", on_click=reset_decisions, args=(plan_key,), type="tertiary",
                      icon=":material/restart_alt:")
        show_outside(service, web, plan, query)
    with right:
        st.markdown("<span class='review-detail'></span>", unsafe_allow_html=True)
        if st.session_state[current_key]:
            with st.container(border=True):
                item_detail(plan, plan_key, decisions, st.session_state[current_key], order, web,
                            st.session_state.get("ranks"))

    st.write("")
    compare_tab, saved_tab, glossary_tab = st.tabs(["So sánh cách xếp hạng", "Kế hoạch đã lưu", "Ý nghĩa các con số"])
    with compare_tab:
        compare_rankings(plan, st.session_state.get("alt_plans") or [], current_key)
    with saved_tab:
        history_tab(store)
    with glossary_tab:
        st.markdown(HELP.replace("{target}", TARGETS.get(plan.metadata.get("risk_target"), TARGETS["pharmacy_shortfall"])))


def history_tab(store):
    sessions = store.sessions()
    if not sessions:
        st.info("Chưa có kế hoạch nào được lưu.")
        return
    labels = {s["session_id"]: f"Kế hoạch ngày {s['analysis_date']}, lưu lúc {s['created_at'][:16].replace('T', ' ')} UTC"
                               + (f" bởi {s['created_by']}" if s.get("created_by") else "")
                               + f", {s['approved']} mã được duyệt"
              for s in sessions}
    session_id = st.selectbox("Chọn kế hoạch đã lưu", list(labels), format_func=labels.get)
    plan, decisions = store.load(session_id)
    rows = []
    for item in plan["items"]:
        d = decisions.get(item["sku_id"])
        rows.append({"Thứ hạng": item["rank"], "Sản phẩm": item["product_name"] or item["sku_id"], "Mã": item["sku_id"],
                     "Đề xuất": item["suggested_qty"], "Phân bổ": item["allocated_qty"],
                     "Quyết định": STATUS[d.status] if d else STATUS["pending"],
                     "Số lượng duyệt": d.quantity if d else None, "Lý do": d.note if d else ""})
    table = pd.DataFrame(rows)
    table["Số lượng duyệt"] = table["Số lượng duyệt"].astype("Int64")  # blank, not "None", for undecided lines
    st.dataframe(table, hide_index=True, width="stretch")


# ---------------------------------------------------------------- pages

def render(service, store, user=None, web=None):
    """Người đặt hàng: one page with this week's plan, the reasons and the decision."""
    model = service.risk_model
    first, last = date_bounds(service)
    policy = store.policy()
    apply_policy("a", policy)
    restore_draft(store, user, first, last)
    if user is not None and web is not None:
        page_header(user, "Kế hoạch đặt hàng tuần", web.context(str(last)), "purchaser")
    else:
        st.subheader("Kế hoạch đặt hàng", anchor=False)

    with st.container(horizontal=True, vertical_alignment="bottom"):
        analysis_date = st.date_input("Ngày phân tích", min_value=first, max_value=last,
                                      key=_default("analysis_date", last), format="DD/MM/YYYY", width=170,
                                      help=f"Chọn từ ngày {first:%d/%m/%Y}, tức sau giai đoạn dữ liệu dùng để huấn luyện mô hình, đến ngày "
                                           f"{last:%d/%m/%Y}.")
        with st.popover("Thiết lập", width="content"):
            if policy:
                st.markdown(f"Các giá trị đã được điền theo chính sách của chủ nhà thuốc, {policy_text(policy)}."
                            + (f" Ghi chú của chủ nhà thuốc: {policy['note']}" if policy.get("note") else ""))
            configs = [scenario_inputs("a", analysis_date)]
        run = st.button("Lập kế hoạch", type="primary")
    if web is None:
        st.caption(f"Kế hoạch cho ngày {analysis_date:%d/%m/%Y}. Rủi ro được tính cho {model.horizon_days or '?'} ngày tới "
                   f"bằng mô hình {model.version}.")

    # The first visit plans with the defaults, so the page opens with results.
    if run or "plans" not in st.session_state:
        if run and st.session_state.get("plans"):
            st.session_state["carry"] = dict(decision_state(f"{st.session_state['run_id']}_0",
                                                            st.session_state["plans"][0]))
        try:
            with st.spinner("Đang đọc dữ liệu và chấm điểm"):
                # One snapshot and one set of scores for the plan and the two alternative rankings.
                results = service.compare(configs + alt_configs(configs[0]))
            st.session_state["plans"] = results[:1]
            st.session_state["alt_plans"] = results[1:]
            st.session_state["ranks"] = rank_table(results)
            st.session_state["run_id"] = st.session_state.get("run_id", 0) + 1
        except MMSError as exc:
            st.session_state["plans"] = None
            st.session_state["alt_plans"] = st.session_state["ranks"] = None
            st.error(str(exc))
    plans = st.session_state.get("plans")
    # Compare by value: a code reload gives the config class a new identity.
    st.session_state["stale"] = bool(plans) and [to_dict(p.config) for p in plans] != [to_dict(c) for c in configs]
    if st.session_state["stale"]:
        st.warning("Thiết lập đã thay đổi. Bấm Lập kế hoạch để cập nhật. Kết quả bên dưới là của lần chạy trước.")
    if "restored" in st.session_state:
        count, when = st.session_state.pop("restored")
        st.info(f"Đã khôi phục {count} quyết định chưa lưu từ lần làm việc lúc {when[11:16]} UTC ngày "
                f"{as_date(when[:10]):%d/%m/%Y}. Hãy kiểm tra lại rồi bấm Lưu kế hoạch.")
    if plans:
        proposal_tab(plans, store, user, web, service)
    else:
        with st.expander("Kế hoạch đã lưu"):
            history_tab(store)


def render_counter(service, store, user, web):
    """Nhân viên quầy: one page, refill the shelf from the storeroom, most urgent first."""
    first, last = date_bounds(service)
    page_header(user, "Bổ sung quầy", web.context(str(last)), "counter")
    with st.container(horizontal=True, vertical_alignment="bottom"):
        analysis_date = st.date_input("Ngày", last, min_value=first, max_value=last, key="counter_date",
                                      format="DD/MM/YYYY", width=170)
        shelf_days = st.number_input("Số ngày quầy cần đủ bán", 1, 30, 7, key="shelf_days", width=200,
                                     help="Số đề xuất bằng lượng bán dự kiến trong số ngày này trừ tồn trên quầy.")
    try:
        view = web.counter_view(str(analysis_date), shelf_days)
    except MMSError as exc:
        st.error(f"Không tải được danh sách cần chuyển. Chi tiết lỗi: {exc}")
        return
    s = view["summary"]

    transfer_list(view, analysis_date, store, user, web)

    with st.expander(f"{number(s['noBackup'])} mã hết cả quầy và kho sau, cần mua mới"):
        rows = view["noBackup"]
        if not rows:
            st.markdown("Không có mã nào hết cả quầy lẫn kho sau.")
        else:
            st.dataframe(pd.DataFrame([{
                "Sản phẩm": r["name"], "Bán mỗi ngày": f"{number(r['ma90'], 1)} {r['unit']}",
                "Doanh thu mỗi ngày": compact_value(r["revenuePerDay"]), "Ngày quầy trống trong 90 ngày": r["stockoutDays90"],
                "Rủi ro": risk_level(r["risk"]), "Mã": r["sku"]} for r in rows]), hide_index=True, width="stretch")


def record_transfer(store, analysis_date, user, r, qty_key):
    """Button callback: one click records the refill; the undo line appears at the top."""
    qty = float(st.session_state.get(qty_key) or 0)
    if not 0 < qty <= r["storeroom"]:
        st.session_state["transfer_error"] = (f"Số lượng chuyển của {r['name']} phải lớn hơn 0 và không vượt quá "
                                              f"{number(r['storeroom'])} {r['unit']} đang có trong kho sau.")
        return
    store.save_transfers(analysis_date, user.username, [{"sku_id": r["sku"], "product_name": r["name"],
                                                         "quantity": qty, "suggested": float(r["suggested"])}])
    st.session_state["last_transfer"] = (r["sku"], r["name"], qty, r["unit"])
    st.session_state.pop("why_sku", None)


def undo_transfer(store, analysis_date, user):
    sku, name, qty, unit = st.session_state.pop("last_transfer")
    store.undo_transfer(analysis_date, user.username, sku)


def toggle_why(sku):
    st.session_state["why_sku"] = None if st.session_state.get("why_sku") == sku else sku


def transfer_reason(r):
    """One sentence under the product name: the shelf (coloured), then storeroom and sales."""
    unit = r["unit"]
    shelf = ("<span class='bad'>Quầy đã hết hàng</span>" if r["shelf"] <= 0 else
             f"<span class='warn'>Quầy còn {number(r['shelf'])} {unit}, đủ bán khoảng "
             f"{number(r['shelfDos'] or 0, 1)} ngày</span>")
    return (f"<p class='facts'>{shelf}, kho sau còn {number(r['storeroom'])} {unit}. Mỗi ngày bán khoảng "
            f"{number(r['ma90'], 1)} {unit}, doanh thu khoảng {compact_value(r['revenuePerDay'])}.</p>")


def transfer_list(view, analysis_date, store, user, web):
    """Counter staff's to-do list: one card per product, one click when done, undo right away."""
    rows = view["transfer"]
    pending = [r for r in rows if not r["done"]]
    done = [r for r in rows if r["done"]]
    st.subheader("Việc cần làm", anchor=False)
    st.markdown(f"Hôm nay có {len(pending)} mã cần chuyển ra quầy, đã chuyển {len(done)} mã. "
                f"{number(view['summary']['noBackup'])} mã hết cả quầy và kho sau được liệt kê ở cuối trang.")
    if "last_transfer" in st.session_state:
        sku, name, qty, unit = st.session_state["last_transfer"]
        with st.container(horizontal=True, vertical_alignment="center"):
            st.success(f"Đã ghi nhận việc chuyển {number(qty)} {unit} {name} ra quầy.", width="stretch")
            st.button("Hoàn tác", on_click=undo_transfer, args=(store, analysis_date, user))
    if "transfer_error" in st.session_state:
        st.error(st.session_state.pop("transfer_error"))
    if not pending:
        st.info(f"Quầy đã đủ hàng cho {view['shelfDays']:g} ngày tới, hiện không cần chuyển thêm.")
    limit = st.session_state.setdefault("transfer_limit", 10)
    for r in pending[:limit]:
        qty_key = f"tq_{analysis_date}_{r['sku']}"
        with st.container(border=True):
            name, controls = st.columns([6, 5], vertical_alignment="center")
            # Bottom-align so the buttons sit on the same line as the input box, not its label.
            qty, act, why = controls.columns([2, 2, 1], vertical_alignment="bottom")
            with name:
                st.markdown(f"**{r['name']}**")
                st.markdown(transfer_reason(r), unsafe_allow_html=True)
            qty.number_input("Số lượng chuyển", min_value=0, step=1, value=int(r["suggested"]), key=qty_key,
                             help=f"Tính theo {r['unit']}. Hệ thống đề xuất chuyển {number(r['suggested'])}.")
            act.button("Đã chuyển", key=f"done_{qty_key}", type="secondary", width="stretch",
                       on_click=record_transfer, args=(store, analysis_date, user, r, qty_key))
            why.button("Chi tiết", key=f"why_{qty_key}", on_click=toggle_why, args=(r["sku"],), type="tertiary")
            if st.session_state.get("why_sku") == r["sku"]:
                counter_detail(r, view, analysis_date, web)
    if len(pending) > limit:
        st.button(f"Xem thêm {min(10, len(pending) - limit)} mã, còn {len(pending) - limit} mã",
                  on_click=lambda: st.session_state.update(transfer_limit=limit + 10))
    if done:
        with st.expander(f"Đã chuyển trong ngày: {len(done)} mã"):
            st.dataframe(pd.DataFrame([{
                "Sản phẩm": r["name"], "Đã chuyển": sum(t["quantity"] for t in r["done"]), "Đơn vị": r["unit"],
                "Người chuyển": r["done"][0]["created_by"]} for r in done]), hide_index=True, width="stretch")


def counter_detail(r, view, analysis_date, web):
    target = r["ma90"] * view["shelfDays"]
    days = r["daysSinceTransfer"]
    unit = r["unit"]
    past = []
    if r["stockoutDays90"]:
        past.append(f"Trong 90 ngày qua, quầy đã trống {r['stockoutDays90']} ngày.")
    if days is not None and days >= 14:
        past.append(f"Lần chuyển hàng ra quầy gần nhất cách đây {number(days)} ngày.")
    sections([
        ("Số lượng cần chuyển", f"Mức bán bình quân là {number(r['ma90'], 1)} {unit} mỗi ngày, nên để quầy đủ bán "
                                f"{view['shelfDays']:g} ngày cần khoảng {number(target, 1)} {unit}. Quầy đang có "
                                f"{number(max(0, r['shelf']))} {unit} và kho sau có {number(r['storeroom'])} {unit}, "
                                f"vì vậy đề xuất chuyển {number(r['suggested'])} {unit}."),
        ("Lịch sử quầy", " ".join(past)),
        ("Cần kiểm tra", "Sổ quầy đang ghi số âm, nên đếm lại hàng trên kệ." if r["negativeShelf"] else None),
        ("Đánh giá của mô hình", risk_text(r["risk"], web.service.risk_model.horizon_days or 14), RISK_TIP),
    ])
    history_chart(web, r["sku"], analysis_date, days=60)
    st.markdown("**Lý do cảnh báo**")
    explanation(web, r["sku"], analysis_date)


SIM_LABELS = {"service:abc": "Mức phục vụ theo nhóm ABC"}


def sim_label(code):
    if code in SIM_LABELS:
        return SIM_LABELS[code]
    kind, value = code.split(":")
    return f"Bao phủ {value} ngày" if kind == "coverage" else f"Mức phục vụ {float(value):.0%}"


def sim_settings(code):
    if code == "service:abc":
        return {"policy": "service_level", "abcService": True, "serviceLevel": 95}
    kind, value = code.split(":")
    return ({"policy": "coverage", "coverageDays": int(value)} if kind == "coverage"
            else {"policy": "service_level", "serviceLevel": round(float(value) * 100), "abcService": False})


DEFAULT_SETTINGS = {"policy": "service_level", "serviceLevel": 95, "abcService": False, "reviewDays": 7,
                    "leadDays": 2, "coverageDays": 14, "profile": "RevenueAtRisk", "unitBudget": 0,
                    "pstar": .3, "topK": 50}


def settings_config(settings, analysis_date):
    s = {**DEFAULT_SETTINGS, **settings}
    service = s["policy"] == "service_level"
    return ScenarioConfig(analysis_date, profile=s["profile"], pstar=float(s["pstar"]), top_k=int(s["topK"]),
                          unit_budget=int(s["unitBudget"]) or None, policy=s["policy"],
                          coverage_days=float(s["reviewDays"] if service else s["coverageDays"]),
                          service_level=min(.99, max(.5, float(s["serviceLevel"]) / 100)),
                          lead_time_days=float(s["leadDays"]), abc_service=bool(s["abcService"]) and service)


def render_owner(service, store, user, web):
    """Chủ nhà thuốc: one page, today's risk, order policy, model reliability and team activity."""
    first, last = date_bounds(service)
    page_header(user, "Điều hành tồn kho", web.context(str(last)), "owner")
    analysis_date = st.date_input("Ngày", last, min_value=first, max_value=last, key="owner_date",
                                  format="DD/MM/YYYY", width=170)
    try:
        data = web.owner_overview(str(analysis_date))
    except MMSError as exc:
        st.error(f"Không tải được số liệu tổng quan. Chi tiết lỗi: {exc}")
        return
    k = data["kpis"]
    a, b, c, d = st.columns(4)
    a.metric("Doanh thu rủi ro cao", compact_value(k["revenueHighRisk"]), border=True,
             help=f"Doanh thu {data['horizonDays']} ngày tới của các mã rủi ro cao nếu bán như 90 ngày qua. "
                  "Không phải số tiền chắc chắn mất, vì điểm rủi ro chỉ dùng để xếp thứ tự.")
    b.metric("Mã rủi ro cao", number(k["highRisk"]), border=True,
             help=f"Số mã có điểm rủi ro từ 0,6 trở lên, trên tổng số {number(k['active'])} mã đang bán.")
    c.metric("Quầy đang trống", number(k["shelfEmpty"]), border=True,
             help=f"Trong số này có {number(k['transfer'])} mã có thể bù ngay bằng hàng ở kho sau.")
    d.metric("Giá trị hàng tồn", compact_value(k["stockValue"]), border=True,
             help="Tính theo giá bán vì dữ liệu không có giá nhập.")

    st.subheader("Rủi ro hôm nay", anchor=False)
    left, right = st.columns([2, 3], gap="large")
    with left:
        st.markdown("**Theo nhóm hàng**", help="Nhóm A là các mã tạo nhiều doanh thu nhất trong 90 ngày.")
        st.dataframe(pd.DataFrame([{
            "Nhóm": g, "Số mã": v["skus"], "Rủi ro cao": v["highRisk"],
            "Giá trị tồn": compact_value(v["stockValue"]), "Doanh thu": compact_value(v["revenueHighRisk"])}
            for g, v in data["byAbc"].items()]), hide_index=True, width="stretch", column_config={
                "Doanh thu": st.column_config.TextColumn(
                    help=f"Doanh thu {data['horizonDays']} ngày tới của các mã rủi ro cao trong nhóm, nếu bán như "
                         "90 ngày qua.")})
    with right:
        st.markdown("**Mã rủi ro cao có doanh thu lớn**",
                    help="Danh sách được sắp theo điểm rủi ro nhân doanh thu 90 ngày, giống cách xếp Doanh thu có rủi ro "
                         "của người đặt hàng.")
        st.dataframe(pd.DataFrame([{
            "Sản phẩm": r["name"], "Nhóm": r["abc"], "Điểm": number(r["risk"], 2),
            "Đủ bán": f"{number(r['dos'], 1)} ngày" if r["dos"] is not None else "–",
            "Doanh thu/ngày": compact_value(r["revenuePerDay"])} for r in data["topRevenueAtRisk"]]),
            hide_index=True, width="stretch")

    st.subheader("Chính sách đặt hàng", anchor=False)
    owner_policy(service, store, user, data, analysis_date)

    st.subheader("Cảnh báo có đáng tin không", anchor=False)
    ev = data["evaluation"]
    if not ev:
        st.info("Chưa có kết quả kiểm định. Hãy chạy `inventory-mms backtest` rồi đặt biến MMS_EVALUATION_PATH.")
    else:
        agg = ev["aggregate"]
        baseline = agg["precision_at_k"] / agg["lift"]
        k = ev.get("top_k")
        hit_label = f"Đúng trong {k} mã cảnh báo đầu" if k else "Tỷ lệ cảnh báo đúng"
        left, right = st.columns([3, 2], gap="large")
        with left:
            # Weeks with almost no products to score say nothing about the model; leave them out.
            weeks = pd.DataFrame([p for p in ev["per_date"] if p["precision"] is not None and (p["cohort"] or 0) >= 100])
            if not weeks.empty:
                weeks["date"] = pd.to_datetime(weeks["date"])
                st.altair_chart(alt.Chart(weeks).mark_bar(color="#15803D").encode(
                    x=alt.X("date:T", title=None, axis=alt.Axis(format="%d/%m", labelAngle=0)),
                    y=alt.Y("precision:Q", title=hit_label, axis=alt.Axis(format="%")),
                    tooltip=[alt.Tooltip("date:T", title="Tuần", format="%d/%m/%Y"),
                             alt.Tooltip("precision:Q", title=hit_label, format=".0%")],
                ).properties(height=220), width="stretch")
        with right:
            horizon = ev.get("horizon_days") or data["horizonDays"]
            cutoff = service.risk_model.manifest.get("supervised_data_cutoff")
            st.metric(hit_label, f"{agg['precision_at_k']:.0%}",
                      delta=f"so với {baseline:.0%} nếu chọn ngẫu nhiên", delta_color="off",
                      help=f"Kiểm định trên {agg['evaluated_dates']} tuần"
                           + (f" {period_text(ev)}" if period_text(ev) else "")
                           + (f" sau mốc dữ liệu huấn luyện {as_date(cutoff):%d/%m/%Y}" if cutoff else "")
                           + ", mỗi tuần chỉ dùng dữ liệu có đến ngày đó. Kết quả cho thấy khả năng phát hiện trong "
                             "quá khứ, không chứng minh chính sách sẽ ngăn được hết hàng.")
            sections([
                ("Độ chính xác", precision_text(agg["precision_at_k"], k, horizon)),
                ("Độ bao phủ", f"{f'{k} mã' if k else 'Nhóm mã'} đầu danh sách chứa {agg['recall_at_k']:.0%} số "
                               "trường hợp thiếu hàng, vì vậy vẫn nên xem cả các mã rủi ro trung bình."),
                ("Dự báo lượng bán", f"Dự báo lượng bán lệch khoảng {agg['wape']:.0%} so với thực tế."),
                ("Khi nào cần huấn luyện lại", "Nếu tỷ lệ cảnh báo đúng giảm liên tục nhiều tuần, mô hình cần được "
                                               "huấn luyện lại."),
            ])

    st.subheader("Hoạt động của nhân viên", anchor=False)
    left, right = st.columns(2, gap="large")
    with left:
        st.markdown("**Kế hoạch đặt hàng đã lưu**")
        if data["sessions"]:
            changes = {s["session_id"]: overrides(store, s["session_id"]) for s in data["sessions"]}
            st.dataframe(pd.DataFrame([{
                "Ngày kế hoạch": s["analysis_date"], "Người lập": s["created_by"] or "không rõ",
                "Dòng duyệt": s["approved"], "Số mã sửa hoặc bỏ qua": len(changes[s["session_id"]]),
                "Thời điểm lưu, UTC": s["created_at"][:16].replace("T", " ")}
                for s in data["sessions"]]), hide_index=True, width="stretch")
            rows = [r for s in data["sessions"] for r in changes[s["session_id"]]]
            if rows:
                with st.expander(f"Lý do sửa đề xuất: {len(rows)} dòng"):
                    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
        else:
            st.markdown("Chưa có kế hoạch nào được lưu.")
    with right:
        st.markdown("**Chuyển hàng ra quầy gần đây**")
        if data["transfers"]:
            st.dataframe(pd.DataFrame([{
                "Sản phẩm": t["product_name"] or t["sku_id"], "Ngày": t["analysis_date"], "Đã chuyển": t["quantity"],
                "Gợi ý": t["suggested"], "Người chuyển": t["created_by"]} for t in data["transfers"]]),
                hide_index=True, width="stretch")
        else:
            st.markdown("Chưa có lượt chuyển nào.")


def overrides(store, session_id):
    """Lines where the buyer departed from the suggestion, with the reason they gave."""
    plan, decisions = store.load(session_id)
    rows = []
    for item in plan["items"]:
        d = decisions.get(item["sku_id"])
        if d is None or not (d.status == "rejected" or (d.status == "approved" and d.quantity != item["allocated_qty"])):
            continue
        rows.append({"Ngày kế hoạch": plan["config"]["analysis_date"], "Sản phẩm": item["product_name"] or item["sku_id"],
                     "Gợi ý": item["allocated_qty"],
                     "Quyết định": "Bỏ qua" if d.status == "rejected" else f"Duyệt {number(d.quantity or 0)}",
                     "Lý do": d.note or "Không ghi lý do"})
    return rows


def precision_text(precision, k, horizon):
    """Read precision@K as a count out of the same K it was measured on, never a rescaled smaller list."""
    if k:
        return (f"Mỗi tuần, trong {k} mã được cảnh báo cao nhất, bình quân khoảng {round(precision * k)} mã "
                f"thực sự thiếu hàng trong {horizon} ngày sau.")
    return f"Bình quân {precision:.0%} số mã được cảnh báo cao nhất thực sự thiếu hàng trong {horizon} ngày sau."


def period_text(report):
    """'từ 01/07/2025 đến 31/12/2025' from a report's start and end, or '' when the report does not say."""
    try:
        return f"từ {as_date(report['start']):%d/%m/%Y} đến {as_date(report['end']):%d/%m/%Y}"
    except (KeyError, TypeError, ValueError, MMSError):
        return ""


def simulation_table(sim, current):
    """Policy replay results (read-only) and step 1: pick one to try."""
    pct = lambda x: f"{number(x * 100, 1)}%"  # noqa: E731
    rows = [{"Chính sách": sim_label(p["policy"]), "Khách mua được": pct(p["fill_rate"]),
             "Ngày quầy trống": pct(p["stockout_day_share"]), "Tồn bình quân": compact_value(p["avg_inventory_value"]),
             "Dòng đặt mỗi tuần": number(p["order_lines_per_review"])} for p in sim["policies"]]
    if sim.get("recorded"):
        rows.append({"Chính sách": "Cách đã làm thực tế", "Khách mua được": "–",
                     "Ngày quầy trống": pct(sim["recorded"]["stockout_day_share"]),
                     "Tồn bình quân": compact_value(sim["recorded"]["avg_inventory_value"]),
                     "Dòng đặt mỗi tuần": "–"})
    period = period_text(sim)
    st.markdown(f"**Kết quả chạy lại {period}**" if period else "**Kết quả chạy lại trên dữ liệu quá khứ**",
                help=f"Mỗi chính sách được chạy lại trên lượng bán thật của {number(sim['products'])} mã"
                     + (f" {period}" if period else "") + f", với giả định đặt hàng mỗi {sim['review_days']} ngày và hàng về sau "
                     f"{sim['lead_time_days']} ngày. Mô phỏng không tính được lượng khách bỏ về khi quầy trống.")
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", column_config={
        "Dòng đặt mỗi tuần": st.column_config.TextColumn(help="Số dòng đặt hàng mỗi tuần của toàn nhà thuốc.")})
    codes = ["current"] + [p["policy"] for p in sim["policies"]]
    st.markdown("##### Bước 1. Chọn chính sách muốn thử")
    code = st.selectbox("Chọn chính sách muốn thử", codes, key="o_sim_pick", label_visibility="collapsed",
                        format_func=lambda c: f"Đang áp dụng: {policy_text(current)}" if c == "current" else sim_label(c))
    if st.session_state.get("o_sim") != code:
        st.session_state["o_sim"] = code
        st.session_state["o_policy_stamp"] = None
        settings = {**DEFAULT_SETTINGS, **(current or {}).get("settings", {})}
        if code != "current":
            settings.update(sim_settings(code))
        apply_policy("o", {"created_at": code, "settings": settings})


def trial_reason(a, b):
    """Why one product's allocation differs between the current policy (a) and the trial (b)."""
    if a is None:
        return "Chỉ có trong danh sách khi áp dụng chính sách thử"
    if b is None:
        return "Không còn trong danh sách khi áp dụng chính sách thử"
    if b.allocated_qty < b.suggested_qty and a.allocated_qty >= a.suggested_qty:
        return f"Bị cắt bớt do giới hạn đơn vị, đề xuất ban đầu là {b.suggested_qty}"
    if a.allocated_qty < a.suggested_qty and b.allocated_qty >= b.suggested_qty:
        return "Không còn bị cắt do giới hạn đơn vị"
    if a.target_level is not None and b.target_level is not None and a.target_level != b.target_level:
        return f"Mức tồn cần có đổi từ {number(a.target_level)} thành {number(b.target_level)}"
    return "Số đề xuất thay đổi theo cách tính số lượng mới"


def trial_changes(plan_a, plan_b, limit=15):
    """Products whose allocated quantity moves most when the trial policy replaces the current one."""
    a = {i.sku_id: i for i in plan_a.items}
    b = {i.sku_id: i for i in plan_b.items}
    rows = []
    for sku in a.keys() | b.keys():
        x, y = a.get(sku), b.get(sku)
        qa, qb = (x.allocated_qty if x else 0), (y.allocated_qty if y else 0)
        if qa == qb:
            continue
        item = x or y
        rows.append({"Sản phẩm": item.product_name or sku, "Đang áp dụng": qa, "Thử": qb,
                     "Chênh lệch": f"{qb - qa:+d}", "Vì sao": trial_reason(x, y), "_d": abs(qb - qa)})
    rows.sort(key=lambda row: -row.pop("_d"))
    return rows[:limit]


def owner_policy(service, store, user, data, analysis_date):
    current = store.policy()
    sim = data["simulation"]
    if sim:
        simulation_table(sim, current)
    else:
        st.info("Chưa có kết quả mô phỏng. Hãy chạy `inventory-mms simulate-policy` rồi đặt biến MMS_SIMULATION_PATH. "
                "Bạn vẫn có thể thử chính sách trên kế hoạch tuần này ở phần bên dưới.")
        apply_policy("o", current or {"created_at": "default", "settings": DEFAULT_SETTINGS})

    settings_col, result_col = st.columns([1, 2], gap="large")
    with settings_col:
        st.markdown("##### Bước 2. Chỉnh thêm nếu cần")
        trial = scenario_inputs("o", analysis_date)
    base = settings_config((current or {}).get("settings", {}), analysis_date)
    try:
        plan_a, plan_b = service.compare([base, trial])
    except MMSError as exc:
        st.error(str(exc))
        return

    def figures(p):
        high = [i for i in p.items if i.risk_score >= .6]
        return {"Dòng đặt hàng": p.summary["order_lines"], "Đơn vị đặt": p.summary["units_allocated"],
                "Giá trị ước tính": round(p.summary["allocated_value"]),
                "Dòng bị cắt do giới hạn": sum(i.allocated_qty < i.suggested_qty for i in p.items),
                "Mã rủi ro cao được đặt đủ": sum(i.allocated_qty >= i.suggested_qty for i in high)}
    fa, fb = figures(plan_a), figures(plan_b)
    fmt = lambda k, v: compact_value(v) if k == "Giá trị ước tính" else number(v)  # noqa: E731
    with result_col:
        st.markdown(f"##### Thay đổi trong kế hoạch tuần {analysis_date:%d/%m/%Y}")
        st.dataframe(pd.DataFrame([{"Chỉ tiêu": k, "Đang áp dụng": fmt(k, fa[k]), "Thử": fmt(k, fb[k]),
                                    "Chênh lệch": ("+" if fb[k] > fa[k] else "") + fmt(k, fb[k] - fa[k])}
                                   for k in fa]), hide_index=True, width="stretch")
        changed = trial_changes(plan_a, plan_b)
        if changed:
            with st.expander(f"Mã thay đổi nhiều nhất: {len(changed)} mã"):
                st.dataframe(pd.DataFrame(changed), hide_index=True, width="stretch")
    st.markdown("##### Bước 3. Áp dụng")
    same = to_dict(settings_config((current or {}).get("settings", {}), analysis_date)) == to_dict(trial)
    note = st.text_input("Ghi chú cho người đặt hàng", key="policy_note", placeholder="Ví dụ: đang vào mùa cúm, ưu tiên nhóm A")
    if st.button("Áp dụng cho người đặt hàng", type="primary", disabled=same,
                 help="Chính sách đang thử trùng với chính sách đang áp dụng, nên chưa có gì để áp dụng." if same else None):
        c = trial
        settings = {"policy": c.policy, "serviceLevel": round(c.service_level * 100), "abcService": c.abc_service,
                    "reviewDays": c.coverage_days if c.policy == "service_level" else 7,
                    "leadDays": c.lead_time_days, "coverageDays": c.coverage_days if c.policy == "coverage" else 14,
                    "profile": c.profile, "unitBudget": c.unit_budget or 0, "pstar": c.pstar, "topK": c.top_k}
        st.session_state["undo_policy"] = (current or {}).get("settings", DEFAULT_SETTINGS)
        store.set_policy(settings, user.username, note)
        st.session_state["policy_applied"] = True
        st.rerun()
    if st.session_state.pop("policy_applied", False):
        st.success(f"Đã áp dụng chính sách {policy_text(store.policy())}. Người đặt hàng sẽ thấy thiết lập mới ở "
                   "lần mở kế hoạch tiếp theo.")
    if "undo_policy" in st.session_state and st.button("Hoàn tác lần áp dụng vừa rồi"):
        store.set_policy(st.session_state.pop("undo_policy"), user.username, "Hoàn tác")
        st.rerun()


# ---------------------------------------------------------------- sign-in and app

DEMO_USERS = Path(__file__).resolve().parents[3] / "config" / "mms-users.demo.json"


def login(users):
    """Sign-in form; returns the user once the password matches."""
    st.markdown(STYLE, unsafe_allow_html=True)
    _, middle, _ = st.columns([1, 1.1, 1])
    with middle:
        st.write("")
        st.title("Nhà thuốc")
        with st.form("login", border=True):
            username = st.text_input("Tên đăng nhập", autocomplete="username",
                                     help="Đây là bản chạy thử. Tài khoản mẫu nằm trong tệp config/mms-users.demo.json."
                                     if users.path == DEMO_USERS else None)
            password = st.text_input("Mật khẩu", type="password", autocomplete="current-password")
            submitted = st.form_submit_button("Đăng nhập", type="primary", width="stretch")
        if submitted:
            # Counted per username for the whole server, so a reload does not reset it.
            throttle, key = _login_throttle(), (username or "").strip().casefold()
            if throttle.blocked(key):
                st.error("Sai mật khẩu quá nhiều lần. Thử lại sau 5 phút.")
                return None
            user = users.authenticate(username, password)
            if user is None:
                throttle.fail(key)
                st.error("Tên đăng nhập hoặc mật khẩu không đúng.")
                return None
            throttle.reset(key)
            return user
    return None


def render_app(service, store, users, web):
    user = st.session_state.get("user")
    if user is None:
        user = login(users)
        if user is None:
            return
        st.session_state["user"] = user
        st.rerun()
    if user.role == "counter":
        render_counter(service, store, user, web)
    elif user.role == "owner":
        render_owner(service, store, user, web)
    else:
        render(service, store, user, web)


@st.cache_resource
def _login_throttle():
    from inventory_dw_dss.mms.web import _LoginThrottle
    return _LoginThrottle()


@st.cache_resource
def _service():
    from inventory_dw_dss.mms.service import MMSService
    return MMSService.from_env()


@st.cache_resource
def _web(_service, path):
    """Shared helper for context, explanations, counter and owner views (caches scored snapshots)."""
    from inventory_dw_dss.mms.web import DSSWebApp
    return DSSWebApp(_service, DecisionStore(path), evaluation_path=os.getenv("MMS_EVALUATION_PATH"),
                     simulation_path=os.getenv("MMS_SIMULATION_PATH"))


def main():
    st.set_page_config(page_title="Nhà thuốc", page_icon=":material/medication:", layout="wide",
                       initial_sidebar_state="collapsed")
    path = Path(os.getenv("MMS_DECISIONS_PATH", "reports/mms-decisions.sqlite"))
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        service = _service()
        users = UserStore(os.getenv("MMS_USERS_PATH") or DEMO_USERS)
    except MMSError as exc:
        st.error(str(exc))
        return
    store = DecisionStore(path)
    try:
        render_app(service, store, users, _web(service, str(path)))
    except MMSError as exc:
        # The warehouse or the model is not usable right now: say what failed and how to retry.
        st.error(f"Không đọc được dữ liệu: {exc}. Hãy kiểm tra ClickHouse đang chạy rồi tải lại trang.")


if __name__ == "__main__":
    main()
