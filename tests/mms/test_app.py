"""Headless Streamlit checks with the in-memory reader and model."""
from streamlit.testing.v1 import AppTest


def app_script(path):
    import sys
    sys.path.insert(0, "tests/mms")
    from fixtures import Reader, RiskModel, row
    from inventory_dw_dss.mms.app import render
    from inventory_dw_dss.mms.decisions import DecisionStore
    from inventory_dw_dss.mms.service import MMSService
    rows = tuple(row(f"S{i:02d}", i, std=1.5, abc="A" if i < 5 else "C") for i in range(20))
    render(MMSService(Reader(rows), RiskModel()), DecisionStore(path))


def start(tmp_path):
    return AppTest.from_function(app_script, args=(str(tmp_path / "d.sqlite"),), default_timeout=30).run()


def button(app, label):
    return next(b for b in app.button if b.label == label)


def approved_text(app):
    return next(m.value for m in app.markdown if "Đã duyệt" in m.value)


def test_opens_with_a_default_plan_and_saves_bulk_approval(tmp_path):
    app = start(tmp_path)
    assert not app.exception and app.subheader[0].value == "Kế hoạch đặt hàng"
    plan = app.session_state["plans"][0]   # planned on first load, no click needed
    assert plan.config.policy == "service_level" and plan.items[0].target_level is not None
    assert [m.label for m in app.metric] == ["Sản phẩm cần xem xét", "Mã có đặt hàng", "Tổng đơn vị phân bổ",
                                             "Giá trị ước tính"]
    assert "Không đặt giới hạn đơn vị" in next(m for m in app.metric if m.label == "Tổng đơn vị phân bổ").help and "Đã duyệt 0 trên" in approved_text(app)
    button(app, "Duyệt tất cả mã còn lại theo đề xuất").click().run()
    approved = sum(i.allocated_qty > 0 for i in plan.items)
    assert f"Đã duyệt {approved} trên {len(plan.items)} mã" in approved_text(app)
    button(app, "Lưu kế hoạch").click().run()
    assert any(f"{approved} mã được duyệt" in s.value for s in app.success)
    assert any(s.label == "Chọn kế hoạch đã lưu" for s in app.selectbox)


def test_filters_keep_decisions(tmp_path):
    app = start(tmp_path)
    button(app, "Duyệt tất cả mã còn lại theo đề xuất").click().run()
    app.session_state["row_filter"] = "orders"
    app.run()
    app.text_input(key="query").set_value("S01").run()
    assert not app.exception and len(app.dataframe) >= 1
    assert "Đã duyệt 0 " not in approved_text(app)   # approvals survive filtering


def test_budget_gauge_shows_usage_and_lines_cut(tmp_path):
    app = start(tmp_path)
    app.number_input(key="a_budget").set_value(20).run()
    button(app, "Lập kế hoạch").click().run()
    plan = app.session_state["plans"][0]
    cut = sum(i.allocated_qty < i.suggested_qty for i in plan.items)
    text = app.get("progress")[0].proto.text
    assert f"trên 20 đơn vị được phép, tức {plan.summary['units_allocated'] / 20:.0%}" in text and f"Có {cut} mã bị cắt" in text and cut > 0


def test_changed_settings_show_a_stale_warning(tmp_path):
    app = start(tmp_path)
    app.select_slider(key="a_level").set_value(.9).run()
    assert any("Thiết lập đã thay đổi" in w.value for w in app.warning)
    button(app, "Lập kế hoạch").click().run()
    assert not app.warning and app.session_state["plans"][0].config.service_level == .9


# ---------------------------------------------------------------- sign-in and role pages

def roles_script(path, users_path):
    import sys
    sys.path.insert(0, "tests/mms")
    from fixtures import Reader, RiskModel, row
    from inventory_dw_dss.mms.app import render_app
    from inventory_dw_dss.mms.auth import UserStore
    from inventory_dw_dss.mms.decisions import DecisionStore
    from inventory_dw_dss.mms.service import MMSService
    from inventory_dw_dss.mms.web import DSSWebApp

    class HistoryReader(Reader):
        def sku_history(self, sku_id, analysis_date, days=90):
            return []

    rows = tuple(row(f"S{i:02d}", i, dispensary=0 if i % 3 == 0 else i, std=1.5, abc="A" if i < 5 else "C",
                     features={"storeroom_on_hand_qty": float(i) if i % 3 == 0 else 0.0,
                               "dispensary_days_of_supply": 0.0 if i % 3 == 0 else float(i)})
                 for i in range(15))
    service = MMSService(HistoryReader(rows), RiskModel())
    store = DecisionStore(path)
    render_app(service, store, UserStore(users_path), DSSWebApp(service, store))


def start_roles(tmp_path):
    from inventory_dw_dss.mms.auth import add_user
    users = tmp_path / "users.json"
    add_user(users, "buyer", "buyer-pass", "purchaser", "Lan")
    add_user(users, "clerk", "clerk-pass", "counter", "Minh")
    add_user(users, "boss", "boss-pass", "owner", "Hà")
    return AppTest.from_function(roles_script, args=(str(tmp_path / "d.sqlite"), str(users)),
                                 default_timeout=30).run()


def sign_in(app, username, password):
    app.text_input[0].set_value(username)
    app.text_input[1].set_value(password)
    app.button[0].click().run()
    return app


def test_sign_in_is_required_and_wrong_password_is_refused(tmp_path):
    app = start_roles(tmp_path)
    assert not app.exception and app.title[0].value == "Nhà thuốc"
    sign_in(app, "buyer", "nope")
    assert any("không đúng" in e.value for e in app.error) and "user" not in app.session_state


def test_purchaser_gets_the_order_plan_with_the_owner_policy(tmp_path):
    from inventory_dw_dss.mms.decisions import DecisionStore
    DecisionStore(tmp_path / "d.sqlite").set_policy({"policy": "coverage", "coverageDays": 21}, "boss")
    app = sign_in(start_roles(tmp_path), "buyer", "buyer-pass")
    assert not app.exception and app.title[0].value == "Kế hoạch đặt hàng tuần"
    assert app.session_state["plans"][0].config.policy == "coverage"
    assert app.session_state["plans"][0].config.coverage_days == 21
    assert any(b.label == "Duyệt" for b in app.button)   # the detail panel is open on the first product
    assert any(e.label == "Vì sao hệ thống cảnh báo mã này" for e in app.expander)
    # The work stays on one page; secondary material sits in tabs below it.
    assert [tab.label for tab in app.tabs] == ["So sánh cách xếp hạng", "Kế hoạch đã lưu", "Ý nghĩa các con số"]


def test_counter_records_a_transfer(tmp_path):
    app = sign_in(start_roles(tmp_path), "clerk", "clerk-pass")
    assert not app.exception and app.title[0].value == "Bổ sung quầy"
    # S03, S06, S09, S12: empty shelf, stock in the storeroom.
    assert any(m.value.startswith("Hôm nay có 4 mã cần chuyển ra quầy") for m in app.markdown)
    from inventory_dw_dss.mms.decisions import DecisionStore
    DecisionStore(tmp_path / "d.sqlite").save_transfers("2025-12-31", "clerk", [{"sku_id": "S03", "quantity": 3}])
    app.run()
    # The heading and the count line agree: one fewer to do, one done.
    assert any(m.value.startswith("Hôm nay có 3 mã cần chuyển ra quầy") for m in app.markdown)
    assert any("đã chuyển 1 mã" in m.value for m in app.markdown)


def test_owner_sees_policy_trial_and_applies_it(tmp_path):
    app = sign_in(start_roles(tmp_path), "boss", "boss-pass")
    assert not app.exception and app.title[0].value == "Điều hành tồn kho"
    assert [h.value for h in app.subheader] == ["Rủi ro hôm nay", "Chính sách đặt hàng", "Cảnh báo có đáng tin không",
                                                "Hoạt động của nhân viên"]
    assert any("Chưa có kết quả mô phỏng" in i.value for i in app.info)
    app.radio(key="o_policy").set_value("Theo số ngày bao phủ").run()
    app.number_input(key="o_days").set_value(21).run()
    next(b for b in app.button if b.label == "Áp dụng cho người đặt hàng").click().run()
    assert not app.exception and any("Đã áp dụng" in s.value for s in app.success)
    from inventory_dw_dss.mms.decisions import DecisionStore
    policy = DecisionStore(tmp_path / "d.sqlite").policy()
    assert policy["created_by"] == "boss" and policy["settings"]["coverageDays"] == 21


def test_deciding_one_product_opens_the_next(tmp_path):
    app = start(tmp_path)
    plan = app.session_state["plans"][0]
    key = f"current_{app.session_state['run_id']}_0"
    first = app.session_state[key]
    assert first == plan.items[0].sku_id
    button(app, "Duyệt").click().run()
    assert not app.exception and app.session_state[key] == plan.items[1].sku_id
    assert "Đã duyệt 1 trên" in approved_text(app)
    second = plan.items[1].sku_id
    button(app, "Bỏ qua").click().run()            # an override without a reason is refused
    decisions = app.session_state["decisions"][f"{app.session_state['run_id']}_0"]
    assert decisions[second]["status"] == "pending" and any("Vui lòng ghi lý do" in e.value for e in app.error)
    app.text_input(key=f"note_{app.session_state['run_id']}_0_{second}").set_value("Hàng sắp đổi mẫu").run()
    button(app, "Bỏ qua").click().run()
    decisions = app.session_state["decisions"][f"{app.session_state['run_id']}_0"]
    assert decisions[second] == {"status": "rejected", "qty": decisions[second]["qty"], "note": "Hàng sắp đổi mẫu"}


def test_changing_the_quantity_needs_a_reason(tmp_path):
    app = start(tmp_path)
    plan = app.session_state["plans"][0]
    key = f"{app.session_state['run_id']}_0_{plan.items[0].sku_id}"
    app.number_input(key=f"qty_{key}").set_value(plan.items[0].allocated_qty + 5).run()
    button(app, "Duyệt").click().run()
    decisions = app.session_state["decisions"][f"{app.session_state['run_id']}_0"]
    assert decisions[plan.items[0].sku_id]["status"] == "pending"
    app.text_input(key=f"note_{key}").set_value("Khách đặt trước 5 hộp").run()
    button(app, "Duyệt").click().run()
    d = app.session_state["decisions"][f"{app.session_state['run_id']}_0"][plan.items[0].sku_id]
    assert d["status"] == "approved" and d["qty"] == plan.items[0].allocated_qty + 5


def compare_script(path):
    import sys
    sys.path.insert(0, "tests/mms")
    from fixtures import Reader, RiskModel, row
    from inventory_dw_dss.mms.app import render
    from inventory_dw_dss.mms.decisions import DecisionStore
    from inventory_dw_dss.mms.service import MMSService
    # Risk falls with stock, revenue rises with it: risk-first and revenue-at-risk disagree.
    rows = tuple(row(f"S{i:02d}", i / 10, revenue=100. * (i + 1) ** 3) for i in range(12))
    render(MMSService(Reader(rows), RiskModel()), DecisionStore(path))


def test_rankings_are_compared_on_the_same_context(tmp_path):
    app = AppTest.from_function(compare_script, args=(str(tmp_path / "d.sqlite"),), default_timeout=30).run()
    assert not app.exception
    plan, alts = app.session_state["plans"][0], app.session_state["alt_plans"]
    assert {p.config.profile for p in alts} == {"RevenueAtRisk", "DaysOfSupply"}
    assert all(p.config.analysis_date == plan.config.analysis_date and p.config.pstar == plan.config.pstar
               for p in alts)
    ranks = app.session_state["ranks"]
    revenue = next(p for p in alts if p.config.profile == "RevenueAtRisk")
    assert ranks["RevenueAtRisk"] == {i.sku_id: i.rank for i in revenue.items}
    assert ranks["RiskFirst"]["S00"] == 1 and ranks["RevenueAtRisk"]["S00"] > 1   # moves down by revenue
    # The comparison table lists only products whose rank differs, with the direction of the move.
    table = next(d.value for d in app.dataframe if "Thay đổi" in d.value.columns)
    moved = table.set_index("Mã")
    assert "S00" in moved.index and moved.loc["S00", "Thay đổi"].startswith("Xuống")
    assert all(r != "Giữ nguyên" for r in table["Thay đổi"])
    # Adopting the other ranking changes the setting and marks the current results stale.
    button(app, "Dùng cách xếp doanh thu có rủi ro").click().run()
    assert app.session_state["a_profile"] == "RevenueAtRisk" and app.session_state["stale"]
    assert any("Thiết lập đã thay đổi" in w.value for w in app.warning)


def test_stock_state_keeps_observed_estimated_and_unknown_apart():
    import sys
    sys.path.insert(0, "tests/mms")
    from fixtures import row
    from inventory_dw_dss.mms.app import stock_state
    from inventory_dw_dss.mms.schemas import ScenarioConfig
    from inventory_dw_dss.mms.models.scenario import build_plan
    from inventory_dw_dss.mms.schemas import InventorySnapshot
    rows = (row("OUT", 0), row("RISK", 3), row("NEG", -2), row("IDLE", 5, sales_90d=0.))
    snap = InventorySnapshot("2025-12-31", "v", rows)
    plan = build_plan(snap, ScenarioConfig("2025-12-31", pstar=0), (.9,) * 4)
    assert {i.sku_id: stock_state(i) for i in plan.items} == {
        "OUT": "out", "RISK": "risk", "NEG": "unknown", "IDLE": "unknown"}


def test_counter_one_click_transfer_and_undo(tmp_path):
    app = sign_in(start_roles(tmp_path), "clerk", "clerk-pass")
    first_done = next(b for b in app.button if b.label == "Đã chuyển")
    first_done.click().run()
    assert not app.exception and any("Đã ghi nhận việc chuyển" in s.value for s in app.success)
    from inventory_dw_dss.mms.decisions import DecisionStore
    store = DecisionStore(tmp_path / "d.sqlite")
    assert len(store.transfers()) == 1
    next(b for b in app.button if b.label == "Hoàn tác").click().run()
    assert not app.exception and store.transfers() == []


def test_unsaved_decisions_survive_a_reload_and_sign_out(tmp_path):
    from inventory_dw_dss.mms.decisions import DecisionStore
    store = DecisionStore(tmp_path / "d.sqlite")
    app = sign_in(start_roles(tmp_path), "buyer", "buyer-pass")
    plan = app.session_state["plans"][0]
    button(app, "Duyệt").click().run()            # approve the first product, do not save
    app.text_input(key=f"note_{app.session_state['run_id']}_0_{plan.items[1].sku_id}").set_value("Đổi mẫu").run()
    button(app, "Bỏ qua").click().run()           # skip the second, with its reason
    draft = store.load_draft("buyer")
    assert draft and {k: v["status"] for k, v in draft["decisions"].items()} == {
        plan.items[0].sku_id: "approved", plan.items[1].sku_id: "rejected"}

    # A reload starts a new session: sign in again and the work is back.
    app = sign_in(start_roles(tmp_path), "buyer", "buyer-pass")
    assert not app.exception and any("Đã khôi phục 2 quyết định" in i.value for i in app.info)
    decisions = app.session_state["decisions"][f"{app.session_state['run_id']}_0"]
    assert decisions[plan.items[0].sku_id]["status"] == "approved"
    assert decisions[plan.items[1].sku_id]["status"] == "rejected"

    button(app, "Lưu kế hoạch").click().run()      # saving the plan clears the draft
    assert not app.exception and store.load_draft("buyer") is None
    app = sign_in(start_roles(tmp_path), "buyer", "buyer-pass")
    assert not any("Đã khôi phục" in i.value for i in app.info)


def test_replanning_keeps_decisions_for_products_still_listed(tmp_path):
    app = start(tmp_path)
    plan = app.session_state["plans"][0]
    button(app, "Duyệt").click().run()
    app.select_slider(key="a_level").set_value(.9).run()
    button(app, "Lập kế hoạch").click().run()
    decisions = app.session_state["decisions"][f"{app.session_state['run_id']}_0"]
    assert decisions[plan.items[0].sku_id]["status"] == "approved"


def test_owner_sees_what_the_buyer_changed_and_why(tmp_path):
    from inventory_dw_dss.mms.app import overrides
    from inventory_dw_dss.mms.decisions import Decision, DecisionStore
    buyer = sign_in(start_roles(tmp_path), "buyer", "buyer-pass")
    plan = buyer.session_state["plans"][0]
    a, b, c = plan.items[:3]
    store = DecisionStore(tmp_path / "d.sqlite")
    session = store.save(plan, [Decision(a.sku_id, "approved", a.allocated_qty, ""),
                                Decision(b.sku_id, "approved", b.allocated_qty + 4, "Khách đặt trước"),
                                Decision(c.sku_id, "rejected", None, "Sắp đổi mẫu")], created_by="buyer")
    rows = overrides(store, session)
    assert [(r["Sản phẩm"], r["Lý do"]) for r in rows] == [
        (b.product_name, "Khách đặt trước"), (c.product_name, "Sắp đổi mẫu")]   # the plain approval is not listed

    owner = sign_in(start_roles(tmp_path), "boss", "boss-pass")
    assert not owner.exception and any(e.label == "Lý do sửa đề xuất: 2 dòng" for e in owner.expander)
    # Owner figures use the observed sales rate, never risk score x revenue as money lost.
    assert not any("Có thể mất" in m.label for m in owner.metric)
    assert any(m.label == "Doanh thu rủi ro cao" and "14 ngày tới" in m.help for m in owner.metric)


def test_header_shows_the_role_not_a_configured_name(tmp_path):
    app = sign_in(start_roles(tmp_path), "buyer", "buyer-pass")
    assert not app.exception
    assert any(m.value == "**Người đặt hàng**" for m in app.markdown)
    assert not any("Lan" in m.value for m in app.markdown)   # display_name "Lan" from the accounts file


def test_search_explains_why_a_product_is_not_listed(tmp_path):
    app = start(tmp_path)
    # Fixture scores are 1 / (1 + stock): S05 scores 0.17, below the 0.30 threshold.
    app.text_input(key="query").set_value("S05").run()
    text = " ".join(m.value for m in app.markdown)
    assert not app.exception and "Điểm rủi ro 0,17 thấp hơn ngưỡng 0,30" in text and "Product S05" in text
    # With only 2 lines allowed, S02 (third by risk) is listed as outside the top K.
    app.number_input(key="a_k").set_value(2).run()
    button(app, "Lập kế hoạch").click().run()
    app.text_input(key="query").set_value("S02").run()
    text = " ".join(m.value for m in app.markdown)
    assert "đứng thứ 3 khi xếp theo điểm rủi ro, nằm ngoài 2 mã" in text and "Tăng số dòng tối đa lên 3" in text


def _plan(rows, scores, **config):
    from inventory_dw_dss.mms.models.scenario import build_plan
    from inventory_dw_dss.mms.schemas import InventorySnapshot, ScenarioConfig
    return build_plan(InventorySnapshot("2025-12-31", "v", rows), ScenarioConfig("2025-12-31", **config), scores)


def test_budget_cut_names_what_was_used_and_the_budget_that_fills_the_line():
    import sys
    sys.path.insert(0, "tests/mms")
    from fixtures import row
    from inventory_dw_dss.mms.app import budget_cut_text
    # Each product needs 14 units (14 days x 1 a day, no stock); a budget of 20 fills the first, cuts the second.
    plan = _plan((row("A", 0), row("B", 0), row("C", 0)), (.9, .8, .7), pstar=0, unit_budget=20)
    a, b, c = plan.items
    assert (a.allocated_qty, b.allocated_qty, c.allocated_qty) == (14, 6, 0)
    text = budget_cut_text(plan, b)
    assert "Giới hạn mỗi đợt là 20 đơn vị" in text and "1 mã xếp trước đã dùng 14 đơn vị" in text
    assert "chỉ còn 6" in text and "ít nhất 28 đơn vị để đặt đủ 14 Tab" in text
    assert "đã dùng 20 đơn vị" in budget_cut_text(plan, c) and "ít nhất 42" in budget_cut_text(plan, c)


def test_variability_explains_the_safety_stock():
    import sys
    sys.path.insert(0, "tests/mms")
    from fixtures import row
    from inventory_dw_dss.mms.app import variability_text
    plan = _plan((row("STEADY", 0, std=1.), row("ERRATIC", 0, std=4.), row("NOSTD", 0)), (.9, .8, .7),
                 pstar=0, policy="service_level")
    by = {i.sku_id: i for i in plan.items}
    steady, erratic, nostd = by["STEADY"], by["ERRATIC"], by["NOSTD"]
    assert erratic.safety_stock > steady.safety_stock
    assert "dao động khoảng 1,0 Tab quanh mức bình quân 1,0 Tab" in variability_text(steady)
    assert "khá ổn định" in variability_text(steady)
    assert "biến động mạnh" in variability_text(erratic)
    assert "Poisson" in variability_text(nostd)


def test_owner_trial_lists_the_products_that_change_and_why():
    import sys
    sys.path.insert(0, "tests/mms")
    from fixtures import row
    from inventory_dw_dss.mms.app import trial_changes
    rows, scores = (row("A", 0), row("B", 0), row("C", 0)), (.9, .8, .7)
    current = _plan(rows, scores, pstar=0)
    trial = _plan(rows, scores, pstar=0, unit_budget=20)
    changed = {r["Sản phẩm"]: r for r in trial_changes(current, trial)}
    assert set(changed) == {"Product B", "Product C"}          # A keeps its 14 units
    assert changed["Product C"]["Chênh lệch"] == "-14" and changed["Product C"]["Vì sao"].startswith("Bị cắt")
    assert list(changed) == ["Product C", "Product B"]          # largest change first


def test_full_ranking_marks_products_below_the_threshold():
    import sys
    sys.path.insert(0, "tests/mms")
    from fixtures import row
    from inventory_dw_dss.mms.models.scenario import full_ranking
    from inventory_dw_dss.mms.schemas import InventorySnapshot, ScenarioConfig
    snap = InventorySnapshot("2025-12-31", "v", (row("A", 0), row("B", 1), row("C", 2)))
    ranks = {r.sku_id: rank for r, _, rank in full_ranking(snap, ScenarioConfig("2025-12-31", pstar=.5), (.4, .9, .6))}
    assert ranks == {"A": None, "B": 1, "C": 2}


def test_precision_is_read_on_the_k_it_was_measured_on():
    from inventory_dw_dss.mms.app import precision_text

    # 76% of the top 50 is about 38 products, not "8 of the top 10".
    assert "50 mã" in precision_text(.76, 50, 14) and "38 mã" in precision_text(.76, 50, 14)
    unknown = precision_text(.76, None, 14)
    assert "76%" in unknown and "50" not in unknown and "10 mã" not in unknown


def test_report_period_is_shown_only_when_recorded():
    from inventory_dw_dss.mms.app import period_text

    assert period_text({"start": "2025-07-01", "end": "2025-12-31"}) == "từ 01/07/2025 đến 31/12/2025"
    assert period_text({"products": 10}) == ""
