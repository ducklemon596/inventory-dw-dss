"""Browser workflows against the existing deterministic MMS server fixture.

Run: uv run --locked --extra ui --group dev --with playwright pytest tests/ui -q
Uses local Edge when available, otherwise Playwright's installed Chromium.
"""
import os
import re
import json
from pathlib import Path
import sys

import pytest
playwright = pytest.importorskip("playwright.sync_api")
expect, sync_playwright = playwright.expect, playwright.sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mms"))
from test_web import server  # noqa: E402,F401 — reuse server/data/auth fixture


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as pw:
        edge = Path(os.environ.get("PROGRAMFILES(X86)", "C:/Program Files (x86)")) / "Microsoft/Edge/Application/msedge.exe"
        instance = pw.chromium.launch(executable_path=str(edge) if edge.exists() else None, headless=True)
        yield instance
        instance.close()


@pytest.fixture
def page(browser):
    context = browser.new_context(viewport={"width": 1440, "height": 1000}, reduced_motion="reduce")
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    yield page
    assert errors == [], errors
    context.close()


def login(page, server, role):
    page.goto(server)
    page.locator("#username").fill(role)
    page.locator("#password").fill(f"{role}-pass")
    page.locator("#loginBtn").click()
    page.wait_for_url(f"**/{dict(buyer='purchaser', clerk='counter', boss='owner')[role]}*")


def test_purchaser_compact_settings_inline_notes_and_saved_copy(page, server):
    login(page, server, "buyer")
    expect(page.locator("#proposalTableBody tr[data-sku]").first).to_be_visible()
    settings = page.locator("#planSettings")
    expect(settings).not_to_have_attribute("open", "")
    expect(page.locator("#analysisDate")).to_be_visible()
    expect(page.locator("#serviceLevel")).not_to_be_visible()
    settings.locator("summary").first.click()
    expect(page.locator("#serviceLevel")).to_be_visible()
    settings.locator("summary").first.click()
    row = page.locator("#proposalTableBody tr[data-sku]").first
    row.locator(".inline-select").select_option("approved")
    row.locator(".inline-qty").fill("8")
    row.locator("[data-note]").fill("Điều chỉnh theo kiểm kê")
    page.locator("#saveSessionBtn").click()
    expect(page.locator("#toast")).to_contain_text("Đã lưu")
    page.locator('[data-tab="history"]').click()
    expect(page).to_have_url(re.compile(r"/purchaser\?tab=[a-f0-9]{32}#history$"))
    expect(page.locator("#historyTableBody")).to_contain_text("Điều chỉnh theo kiểm kê")
    page.locator("#reopenSessionBtn").click()
    expect(page).to_have_url(re.compile(r"/purchaser\?tab=[a-f0-9]{32}#workbench$"))
    expect(page.locator("#proposalTableBody [data-note]").first).to_have_value("Điều chỉnh theo kiểm kê")


def test_multiple_role_tabs_keep_their_sessions_on_reload_and_logout(page, server):
    owner = page
    buyer = page.context.new_page()
    clerk = page.context.new_page()
    login(owner, server, "boss")
    login(buyer, server, "buyer")
    login(clerk, server, "clerk")
    for tab, name, role in ((owner, "Boss", "owner"), (buyer, "Buyer", "purchaser"), (clerk, "Clerk", "counter")):
        for _ in range(2):
            tab.reload()
            expect(tab.locator("#userSlot .user-name strong")).to_have_text(name)
            expect(tab).to_have_url(re.compile(rf"/{role}\?tab=[a-f0-9]{{32}}$"))
    buyer.locator("#logoutBtn").click()
    buyer.wait_for_url("**/login")
    owner.reload()
    clerk.reload()
    expect(owner.locator("#userSlot .user-name strong")).to_have_text("Boss")
    expect(clerk.locator("#userSlot .user-name strong")).to_have_text("Clerk")


def test_comparison_clones_current_plan_without_replacing_decisions(page, server):
    pending = []
    page.route("**/api/plan", lambda route: pending.append(route))
    with page.expect_request("**/api/plan"):
        login(page, server, "buyer")
    page.locator('[data-tab="compare"]').click()
    expect(page.locator("#screen-compare")).to_be_visible()
    expect(page.locator("#runComparisonBtn")).to_be_disabled()
    pending[0].continue_()
    expect(page.locator("#compareServiceLevel")).not_to_be_visible()
    page.locator("#comparePolicy").select_option("service_level")
    expect(page.locator("#compareServiceLevel")).to_be_visible()
    expect(page.locator("#compareCoverageDays")).not_to_be_visible()
    page.locator("#comparePolicy").select_option("coverage")
    page.locator("#compareCoverageDays").fill("21")
    page.locator("#runComparisonBtn").click()
    expect(page.locator("#compareResults")).to_be_visible()
    expect(page.locator("#compareMetrics .metric-value")).to_have_count(3)
    expect(page.locator("#planBTitle")).to_contain_text("21")
    page.go_back()
    expect(page.locator("#screen-workbench")).to_be_visible()


def test_counter_pending_transfer_can_be_cancelled_then_saved(page, server):
    login(page, server, "clerk")
    row = page.locator("#transferBody tr[data-sku]").first
    expect(row).to_be_visible()
    row.locator("[data-done]").click()
    pending = page.locator("#pendingTransfers")
    expect(pending).to_contain_text("Chờ ghi")
    pending.locator("[data-undo]").click()
    expect(page.locator("#transferBody tr[data-sku]").first).to_be_visible()
    page.locator("#transferBody [data-done]").first.click()
    expect(page.locator("#doneTransfers")).to_contain_text("Đã ghi nhận", timeout=12000)


def test_counter_view_details_and_selection_are_independent(page, server):
    login(page, server, "clerk")
    row = page.locator("#transferBody tr[data-sku]").first
    checkbox = row.get_by_role("checkbox")
    with page.expect_request(re.compile(r"/history\?.*days=90(?:&|$)")):
        row.locator("[data-why]").click()
    expect(page.get_by_role("heading", name="Bán và tồn 90 ngày qua")).to_be_visible()
    page.keyboard.press("Escape")
    expect(checkbox).not_to_be_checked()
    checkbox.check()
    expect(page.locator("#bulkTransferBtn")).to_be_enabled()
    expect(page.locator("#panel")).not_to_be_visible()
    expect(page.locator("#noBackupBody tr").first).to_be_visible()
    expect(page.locator("#noBackupBody button")).to_have_count(0)
    page.locator("summary").filter(has_text="Đã chuyển trong ngày").press("Enter")
    expect(page.locator("#doneTransfers")).to_be_visible()
    expect(page.locator("#pendingTransfers [data-undo]")).to_have_count(0)


def test_owner_hash_tabs_confirmation_and_policy(page, server):
    login(page, server, "boss")
    expect(page.locator("#ownerKpis")).to_contain_text("mã")
    expect(page.get_by_role("tab")).to_have_text(["Tổng quan", "Chính sách", "Độ tin cậy", "Hoạt động"])
    page.locator('[data-owner-tab="policy"]').click()
    expect(page).to_have_url(re.compile(r"/owner\?tab=[a-f0-9]{32}#policy$"))
    expect(page.locator("#ownerKpis")).not_to_be_visible()
    page.get_by_role("link", name="Thử chính sách mới").click()
    expect(page).to_have_url(re.compile(r"/owner\?tab=[a-f0-9]{32}#policy-test$"))
    expect(page.get_by_role("tab", name="Chính sách")).to_have_attribute("aria-selected", "true")
    page.get_by_role("link", name="Về chính sách đang áp dụng").click()
    expect(page.locator("#currentPolicy")).to_be_visible()
    page.go_back()
    expect(page.locator("#trialHeading")).to_be_visible()
    expect(page.locator("#applyBtn")).not_to_be_visible()
    policy_writes = []
    page.on("request", lambda request: policy_writes.append(request)
            if request.url.endswith("/api/policy") and request.method == "POST" else None)
    page.locator("#bPolicy").select_option("coverage")
    page.locator("#bCoverage").fill("18")
    page.locator("#compareBtn").click()
    expect(page.locator("#compareResult")).to_contain_text("Dòng đặt hàng")
    expect(page.locator("#trialTable tbody tr")).to_have_count(3)
    page.locator("#bCoverage").fill("21")
    expect(page.locator("#applyBtn")).not_to_be_visible()
    page.locator("#compareBtn").click()
    expect(page.locator("#trialTable tbody tr")).to_have_count(3)
    page.get_by_role("link", name="So sánh hai chính sách", exact=True).click()
    page.locator("#policyCompareA").select_option("trial-1")
    page.locator("#policyCompareB").select_option("trial-2")
    with page.expect_request("**/api/compare") as request:
        page.locator("#policyCompareBtn").click()
    config = request.value.post_data_json
    assert config["configA"]["coverageDays"] == 18
    assert config["configB"]["coverageDays"] == 21
    assert config["configA"]["date"] == config["configB"]["date"]
    expect(page.locator("#policyComparisonResult")).to_contain_text("Toàn bộ sản phẩm")
    page.locator("#policyCompareA").select_option("coverage:7")
    expect(page.locator("#policyComparisonResult")).to_be_empty()
    page.get_by_role("link", name="Thử chính sách mới", exact=True).click()
    page.locator("#applyBtn").click()
    expect(page.locator("#confirmDialog")).to_be_visible()
    assert not policy_writes
    page.locator("#confirmAccept").click()
    expect(page.locator("#policyFeedback")).to_contain_text("21")
    page.reload()
    expect(page.locator("#bPolicy")).to_be_visible()
    expect(page.locator("#bCoverage")).to_have_value("21")
    page.locator('[data-owner-tab="policy"]').click()
    expect(page.locator("#currentPolicy")).to_contain_text("21")
    page.locator('[data-owner-tab="trust"]').click()
    expect(page.locator("#reliability")).to_be_visible()


def test_trial_product_opens_analysis_without_overview_entry(page, server):
    def omit_overview_products(route):
        response = route.fetch()
        data = response.json()
        data["topRevenueAtRisk"] = []
        route.fulfill(response=response, json=data)

    page.route("**/api/owner/overview?*", omit_overview_products)
    login(page, server, "boss")
    expect(page.locator("#ownerKpis")).to_contain_text("mã")
    page.locator('[data-owner-tab="policy"]').click()
    expect(page.locator("#policyHeading")).to_be_visible()
    page.get_by_role("link", name="Thử chính sách mới", exact=True).click()
    page.locator("#bPolicy").select_option("coverage")
    page.locator("#bCoverage").fill("21")
    page.locator("#bBudget").fill("1")
    page.locator("#bProfile").select_option("RiskFirst")
    with page.expect_response(lambda response: response.url.endswith("/api/plan")
                              and response.request.post_data_json.get("unitBudget") == 1) as response:
        page.locator("#compareBtn").click()
    plan = response.value.json()
    product = page.locator("#trialTable [data-trial-sku]").first
    expect(product).to_be_visible()
    expect(page.locator("#trialTable details")).to_have_count(0)
    name = product.inner_text()
    sku = product.get_attribute("data-trial-sku")
    date = page.locator("#ownerDate").input_value()
    with page.expect_request(re.compile(rf"/api/sku/{re.escape(sku)}/history\?date={date}&days=90")):
        product.click()
    expect(page.locator("#ownerPanelTitle")).to_have_text(name)
    expect(page.locator("#ownerStockMeter .stock-meter")).to_be_visible()
    expect(page.locator(".model-analysis-steps li")).to_have_count(4)
    expect(page.locator(".model-analysis")).to_contain_text("MB4")
    expect(page.locator(".model-policy")).to_contain_text("ưu tiên theo Nguy cơ cao nhất")
    expect(page.locator("#compareResult")).to_contain_text("ưu tiên theo Nguy cơ cao nhất")
    expect(page.locator(".model-facts")).to_have_count(4)
    expect(page.locator(".model-analysis")).to_contain_text("đủ bán 21 ngày")
    item = next(item for item in plan["items"] if item["sku"] == sku)
    expect(page.locator(".model-analysis-result")).to_have_text(
        f'Kết quả cuối cùng · đề xuất {item["suggested"]} → phân bổ {item["allocated"]} {item["unit"]}.')
    expect(page.get_by_role("heading", name="Bán và tồn 90 ngày qua")).to_be_visible()
    page.locator("#ownerPanelClose").click()
    expect(product).to_be_focused()
    product.press("Enter")
    expect(page.locator("#ownerPanel")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator("#ownerPanel")).not_to_be_visible()


def test_owner_sidebar_on_desktop_and_mobile(page, server):
    login(page, server, "boss")
    toggle = page.locator("#menuToggle")
    sidebar = page.locator("#workspaceSidebar")
    expect(sidebar).to_be_visible()
    page.locator("#menuClose").click()
    expect(sidebar).not_to_be_visible()
    toggle.click()
    page.get_by_role("tab", name="Tổng quan").press("ArrowDown")
    expect(page.locator("#policyHeading")).to_be_visible()
    page.set_viewport_size({"width": 375, "height": 812})
    expect(toggle).to_have_attribute("aria-expanded", "false")
    toggle.click()
    page.keyboard.press("Escape")
    expect(sidebar).not_to_be_visible()
    expect(toggle).to_be_focused()
    toggle.click()
    page.get_by_role("tab", name="Hoạt động").click()
    expect(page.locator('[data-view="activity"]')).to_be_visible()
    expect(sidebar).not_to_be_visible()
    page.go_back()
    expect(page.locator("#policyHeading")).to_be_visible()


def test_edits_made_during_save_remain_unsaved(page, server):
    login(page, server, "buyer")
    row = page.locator("#proposalTableBody tr[data-sku]").first
    expect(row).to_be_visible()
    row.locator('.inline-select').select_option('approved')
    held = []
    page.route('**/api/decisions', lambda route: held.append(route))
    page.locator('#saveSessionBtn').click()
    row.locator('.inline-qty').fill('8')
    row.locator('[data-note]').fill('Chỉnh sau khi bấm lưu')
    assert len(held) == 1
    held[0].continue_()
    expect(page.locator('#saveSessionBtn')).to_be_enabled()
    page.locator('#runPlanBtn').click()
    expect(page.locator('#confirmDialog')).to_be_visible()
    page.locator('#confirmCancel').click()
    expect(row.locator('.inline-qty')).to_have_value('8')


def test_counter_changing_date_cannot_stage_previous_rows(page, server):
    login(page, server, 'clerk')
    expect(page.locator('#transferBody [data-done]').first).to_be_visible()
    held = []
    page.route('**/api/counter?**', lambda route: held.append(route))
    page.locator('#counterDate').fill('2025-12-30')
    page.locator('#counterDate').press('Tab')
    expect(page.locator('#transferBody [data-done]')).to_have_count(0)


def test_decision_filters_update_after_inline_approval(page, server):
    login(page, server, 'buyer')
    expect(page.locator('#proposalTableBody tr[data-sku]')).to_have_count(3)
    page.locator('#triageFilter').select_option('pending')
    page.locator('#proposalTableBody .inline-select').first.select_option('approved')
    expect(page.locator('#triageFilter option[value="approved"]')).to_contain_text('1')
    expect(page.locator('#proposalTableBody tr[data-sku]')).to_have_count(2)


def test_stock_meter_available_in_takeaway_and_owner_overview(page, server):
    login(page, server, 'buyer')
    page.locator('#proposalTableBody [data-open-sku]').first.click()
    expect(page.locator('#drawerTakeaway .stock-meter')).to_be_visible()
    page.locator('#closeDrawerBtn').click()
    page.locator('#logoutBtn').click()
    page.wait_for_url('**/login')
    login(page, server, 'boss')
    expect(page.locator('#topTable .stock-meter').first).to_be_visible()


def test_saved_session_response_order_matches_selected_session(page, server):
    sessions = {"sessions": [{"session_id": key, "date": "31/12/2025", "time": "10:00", "approved": 1, "units": 8, "value": 80, "createdBy": "buyer"} for key in ['a', 'b']]}
    page.route('**/api/sessions', lambda route: route.fulfill(json=sessions))
    held = []
    config = {"analysis_date": "2025-12-31", "policy": "coverage", "coverage_days": 21, "profile": "RiskFirst", "pstar": 0.3, "top_k": 50, "service_level": 0.95, "lead_time_days": 2, "abc_service": False}
    def session_response(key):
        return {"session_id": key, "config": config, "rows": [{"rank": 1, "sku": "S00", "name": f"Session {key}", "unit": "Tab", "suggested": 17, "allocated": 17, "status": "approved", "qty": 8, "note": f"Note {key}"}]}
    page.route('**/api/sessions/a', lambda route: held.append(route))
    page.route('**/api/sessions/b', lambda route: route.fulfill(json=session_response('b')))
    login(page, server, 'buyer')
    expect(page.locator('#proposalTableBody tr[data-sku]').first).to_be_visible()
    page.locator('[data-tab="history"]').click()
    expect(page.locator('[data-session="b"]')).to_be_visible()
    page.locator('[data-session="b"]').click()
    expect(page.locator('#historyTableBody')).to_contain_text('Note b')
    assert len(held) == 1
    held[0].fulfill(json=session_response('a'))
    page.locator('#reopenSessionBtn').click()
    expect(page.locator('#proposalTableBody [data-note]').first).to_have_value('Note b')


def test_restore_settings_includes_advanced_values(page, server):
    login(page, server, 'buyer')
    expect(page.locator('#proposalTableBody tr[data-sku]').first).to_be_visible()
    page.locator('#planSettings > summary').click()
    page.locator('.advanced-box > summary').click()
    page.locator('#pstar').press('End')
    page.locator('#topK').fill('20')
    page.locator('#topK').press('Tab')
    page.locator('#restorePolicyBtn').click()
    expect(page.locator('#pstar')).to_have_value('0.3')
    expect(page.locator('#topK')).to_have_value('50')


def test_failed_plan_has_error_and_keyboard_drawer_can_close(page, server):
    login(page, server, 'buyer')
    page.locator('#proposalTableBody tr[data-sku]').first.press('Enter')
    expect(page.locator('#skuDrawer')).to_be_visible()
    expect(page.locator('#drawerTakeaway .sku-facts dt')).to_have_count(4)
    page.keyboard.press('Escape')
    expect(page.locator('#skuDrawer')).not_to_be_visible()
    page.route('**/api/plan', lambda route: route.fulfill(status=500, json={"error": "Không kết nối được kho dữ liệu"}))
    page.locator('#runPlanBtn').click()
    expect(page.locator('#proposalTableBody')).to_contain_text('Không lập được kế hoạch')
    expect(page.locator('#runPlanBtn')).to_be_enabled()


@pytest.mark.parametrize("role", ["buyer", "clerk", "boss"])
def test_responsive_no_page_overflow_and_screenshots(page, server, role):
    login(page, server, role)
    expect(page.locator("#ctxStrip")).to_contain_text("Dữ liệu")
    expect(page.get_by_text("Hệ thống giúp bạn thế nào?", exact=True)).to_have_count(0)
    out = Path("reports/ui-implementation/screenshots")
    out.mkdir(parents=True, exist_ok=True)
    for width in (320, 375, 768, 1024, 1366, 1440, 1920, 2560):
        page.set_viewport_size({"width": width, "height": 1000})
        page.evaluate('window.scrollTo(0,0)')
        assert page.evaluate("parseFloat(getComputedStyle(document.body).fontSize) >= 16"), (role, width, 'text too small')
        if 1440 <= width <= 1920:
            content = page.locator('.workspace-layout').bounding_box()
            assert content['width'] >= width * .9, (role, width, 'workspace too narrow')
        if role == 'buyer' and width <= 900:
            decision = page.locator('#proposalTableBody .inline-select').first
            expect(decision).to_be_visible()
            bounds = decision.bounding_box()
            assert 0 <= bounds['x'] and bounds['x'] + bounds['width'] <= width, 'decision control needs horizontal scrolling'
            metrics = page.locator('.metric-grid').bounding_box()
            footer = page.locator('.sticky-footer').bounding_box()
            assert footer['y'] >= metrics['y'] + metrics['height'], 'save bar obscures overview metrics'
            if width <= 360:
                date = page.locator('#analysisDate').bounding_box()
                run = page.locator('#runPlanBtn').bounding_box()
                assert date['width'] >= 200 and run['y'] >= date['y'] + date['height'], 'analysis date is squeezed on narrow screens'
        if role == 'clerk' and width <= 1024:
            quantity = page.locator('#transferBody [data-qty]').first
            expect(quantity).to_be_visible()
            bounds = quantity.bounding_box()
            assert bounds['width'] >= 64, 'transfer quantity squeezed too narrow'
            action = page.locator('#transferBody [data-done]').first.bounding_box()
            assert action['x'] + action['width'] <= width, 'transfer action needs horizontal scrolling'
        page.screenshot(path=str(out / f"{role}-{width}.png"), full_page=True)
        overflow = page.evaluate("""[...document.querySelectorAll('body *')].filter(el => {
          const r=el.getBoundingClientRect(); return r.width && r.right > innerWidth+1 && getComputedStyle(el).position !== 'absolute';
        }).slice(0,12).map(el=>({tag:el.tagName,id:el.id,cls:el.className,right:el.getBoundingClientRect().right}))""")
        if page.evaluate("document.documentElement.scrollWidth > innerWidth"):
            detail = page.evaluate("""({width:innerWidth,doc:document.documentElement.scrollWidth,items:[...document.querySelectorAll('body *')].filter(el=>el.getBoundingClientRect().right>innerWidth+1).map(el=>({tag:el.tagName,id:el.id,cls:el.className,overflow:getComputedStyle(el).overflowX,right:el.getBoundingClientRect().right,width:el.getBoundingClientRect().width})).filter(el=>!['TD','TH','TR','THEAD','TBODY'].includes(el.tag))})""")
            (out / f'{role}-overflow.json').write_text(json.dumps(detail,ensure_ascii=False,indent=2),encoding='utf-8')
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (role, width, overflow)
        # Every internal screen must reflow, not only the default dashboard.
        selector = '[data-owner-tab]' if role == 'boss' else '.sidebar-tabs [data-tab]' if role == 'buyer' else None
        if selector:
            for button in page.locator(selector).all():
                if not button.is_visible():
                    page.locator("#menuToggle").click()
                key = button.get_attribute('data-owner-tab') or button.get_attribute('data-tab')
                button.click()
                expect(page.locator(f'[data-owner-view][data-view="{key}"]' if role=='boss' else f'#screen-{key}')).to_be_visible()
                if page.evaluate('document.documentElement.scrollWidth > innerWidth'):
                    page.screenshot(path=str(out/f'{role}-{key}-{width}-overflow.png'),full_page=True)
                    detail=page.evaluate("""[...document.querySelectorAll('body *')].filter(el=>el.getBoundingClientRect().right>innerWidth+1).map(el=>({tag:el.tagName,id:el.id,cls:el.className,right:el.getBoundingClientRect().right,width:el.getBoundingClientRect().width}))""")
                    (out/f'{role}-{key}-{width}-overflow.json').write_text(json.dumps(detail,ensure_ascii=False,indent=2),encoding='utf-8')
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), (role, width, key)
                if width in (375, 1440):
                    page.screenshot(path=str(out / f'{role}-{key}-{width}.png'), full_page=True)
            if not page.locator("#workspaceSidebar").is_visible():
                page.locator("#menuToggle").click()
            page.locator('[data-owner-tab="overview"]' if role == 'boss' else '[data-tab="workbench"]').click()


def test_login_error_and_screenshot(page, server):
    page.goto(server)
    page.locator('#showPassword').click()
    expect(page.locator('#password')).to_have_attribute('type', 'text')
    page.locator('#showPassword').click()
    expect(page.locator('#password')).to_have_attribute('type', 'password')
    page.locator('#loginBtn').click()
    expect(page.locator('#loginError')).to_contain_text('Nhập tên đăng nhập')
    out = Path('reports/ui-implementation/screenshots')
    out.mkdir(parents=True, exist_ok=True)
    for width,height in ((320,568),(375,812),(768,1024),(844,390),(1024,768),(1366,768),(1440,900),(1920,1080),(2560,1440)):
        page.set_viewport_size({'width':width,'height':height})
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), ('login',width,height)
        for control in ('#username','#password','#loginBtn'):
            bounds=page.locator(control).bounding_box()
            assert 0<=bounds['x'] and bounds['x']+bounds['width']<=width, ('login',control,width)
            assert bounds['height']>=44, ('login',control,'too small')
        page.screenshot(path=str(out / f'login-{width}-{height}.png'),full_page=True)


def test_reopening_failure_keeps_history_and_reports_error(page, server):
    login(page, server, 'buyer')
    expect(page.locator('#proposalTableBody tr[data-sku]').first).to_be_visible()
    page.locator('#saveSessionBtn').click()
    expect(page.locator('#toast')).to_contain_text('Đã lưu')
    page.locator('[data-tab="history"]').click()
    expect(page.locator('#reopenSessionBtn')).to_be_enabled()
    page.route('**/api/plan', lambda route: route.fulfill(status=500,json={"error":"Kho dữ liệu chưa sẵn sàng"}))
    page.locator('#reopenSessionBtn').click()
    expect(page.locator('#toast')).to_contain_text('Không mở được phiên')
    expect(page.locator('#historyTableBody tr').first).to_be_visible()
