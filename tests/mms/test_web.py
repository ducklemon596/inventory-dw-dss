"""Tests for the Explainable DSS HTML/CSS/JS HTTP backend (web.py)."""
from datetime import date, timedelta
from http.cookiejar import CookieJar
import json
import threading
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, Request, build_opener

import pytest

from fixtures import Reader, RiskModel, row
from inventory_dw_dss.mms.auth import add_user
from inventory_dw_dss.mms.decisions import DecisionStore
from inventory_dw_dss.mms.service import MMSService
from inventory_dw_dss.mms.web import create_server
from inventory_dw_dss.mms.auth import UserStore


class HistoryReader(Reader):
    def sku_history(self, sku_id, analysis_date, days=90):
        return [{
            "date": str(date.fromisoformat(analysis_date) - timedelta(days=i)),
            "shelf": 5.0,
            "store": 12.0,
            "sales": 3.0,
            "received": 10.0 if i == 10 else 0.0,
            "stockout": i == 0,
            "receipt": i == 10,
        } for i in range(5, -1, -1)]


PASSWORDS = {"buyer": "buyer-pass", "clerk": "clerk-pass", "boss": "boss-pass"}


def _client():
    """An opener with its own cookie jar, like one browser."""
    opener = build_opener(HTTPCookieProcessor(CookieJar()))

    def req(url, payload=None, headers=None):
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        r = Request(url, data=data, headers={
            **({"Content-Type": "application/json"} if data is not None else {}), **(headers or {})})
        try:
            with opener.open(r, timeout=5) as resp:
                body = resp.read().decode("utf-8")
                return resp.status, (json.loads(body) if "json" in resp.headers.get("Content-Type", "") else body), resp.url
        except HTTPError as err:
            return err.code, json.loads(err.read().decode("utf-8") or "{}"), url
    return req


def _login(base, username):
    req = _client()
    status, me, _ = req(f"{base}/api/login", {"username": username, "password": PASSWORDS[username]})
    assert status == 200
    return req, me


@pytest.fixture
def server(tmp_path):
    rows = tuple(row(f"S{i:02d}", i, dispensary=0 if i % 3 == 0 else i, std=1.5, abc="A" if i < 5 else "C",
                     features={"storeroom_on_hand_qty": float(i) if i % 3 == 0 else 0.0,
                               "dispensary_days_of_supply": 0.0 if i % 3 == 0 else float(i)})
                 for i in range(15))
    service = MMSService(HistoryReader(rows), RiskModel())
    store = DecisionStore(tmp_path / "decisions.sqlite")
    users_file = tmp_path / "users.json"
    add_user(users_file, "buyer", PASSWORDS["buyer"], "purchaser", "Buyer")
    add_user(users_file, "clerk", PASSWORDS["clerk"], "counter", "Clerk")
    add_user(users_file, "boss", PASSWORDS["boss"], "owner", "Boss")
    srv = create_server(service, store, UserStore(users_file), host="127.0.0.1", port=0)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


def test_pages_and_api_require_sign_in(server):
    req = _client()
    status, body, url = req(f"{server}/")
    assert status == 200 and url.endswith("/login") and "Đăng nhập" in body
    status, _, _ = req(f"{server}/api/meta")
    assert status == 401
    status, err, _ = req(f"{server}/api/login", {"username": "buyer", "password": "wrong"})
    assert status == 401 and "không đúng" in err["error"]


def test_each_role_lands_on_its_own_page_and_api(server):
    buyer, me = _login(server, "buyer")
    assert me["role"] == "purchaser" and me["home"] == "/purchaser"
    status, html, url = buyer(f"{server}/")
    assert url.endswith("/purchaser") and "Kế hoạch đặt hàng" in html
    status, html, url = buyer(f"{server}/owner")
    assert url.endswith("/purchaser")
    assert buyer(f"{server}/api/counter")[0] == 403
    assert buyer(f"{server}/api/owner/overview")[0] == 403

    clerk, _ = _login(server, "clerk")
    status, html, url = clerk(f"{server}/")
    assert url.endswith("/counter") and "Bổ sung quầy" in html
    status, plan, _ = clerk(f"{server}/api/plan", {"date": "2025-12-31"})
    assert status == 403
    boss, _ = _login(server, "boss")
    status, html, url = boss(f"{server}/")
    assert url.endswith("/owner") and "Điều hành tồn kho" in html
    status, _, _ = boss(f"{server}/api/decisions", {"config": {"date": "2025-12-31"}, "decisions": {}})
    assert status == 403


def test_tab_sessions_select_and_logout_independently(server):
    client = _client()
    owner_id, buyer_id = "a" * 32, "b" * 32
    owner_headers, buyer_headers = {"X-MMS-Tab": owner_id}, {"X-MMS-Tab": buyer_id}
    for username, tab_id in (("boss", owner_id), ("buyer", buyer_id)):
        status, _, _ = client(f"{server}/api/login", {
            "username": username, "password": PASSWORDS[username], "tabId": tab_id})
        assert status == 200
    assert client(f"{server}/api/me", headers=owner_headers)[1]["role"] == "owner"
    assert client(f"{server}/api/me", headers=buyer_headers)[1]["role"] == "purchaser"
    assert client(f"{server}/api/owner/overview?date=2025-12-31", headers=buyer_headers)[0] == 403
    assert client(f"{server}/owner?tab={buyer_id}")[2].endswith(f"/purchaser?tab={buyer_id}")
    assert client(f"{server}/api/logout", {}, headers=buyer_headers)[0] == 200
    assert client(f"{server}/api/me", headers=buyer_headers)[0] == 401
    assert client(f"{server}/api/me", headers=owner_headers)[1]["role"] == "owner"
    assert client(f"{server}/api/login", {
        "username": "boss", "password": PASSWORDS["boss"], "tabId": "invalid"})[0] == 400
    # A legacy cookie must not authenticate a missing or invalid tab selector.
    client(f"{server}/api/login", {"username": "boss", "password": PASSWORDS["boss"]})
    assert client(f"{server}/api/me", headers={"X-MMS-Tab": "c" * 32})[0] == 401
    assert client(f"{server}/api/me", headers={"X-MMS-Tab": "invalid"})[0] == 401

def test_counter_transfers_and_owner_policy(server):
    clerk, _ = _login(server, "clerk")
    status, view, _ = clerk(f"{server}/api/counter?date=2025-12-31&shelfDays=7")
    assert status == 200
    # Products 3, 6, 9, 12 have an empty shelf and stock in the storeroom.
    assert {r["sku"] for r in view["transfer"]} == {"S03", "S06", "S09", "S12"}
    first = view["transfer"][0]
    assert 0 < first["suggested"] <= first["storeroom"]
    assert {r["sku"] for r in view["noBackup"]} == {"S00"}
    status, saved, _ = clerk(f"{server}/api/transfers", {"date": "2025-12-31", "lines": [
        {"sku_id": first["sku"], "product_name": first["name"], "quantity": first["suggested"],
         "suggested": first["suggested"]}]})
    assert status == 201 and saved["saved"] == 1
    status, view, _ = clerk(f"{server}/api/counter?date=2025-12-31")
    done = next(r for r in view["transfer"] if r["sku"] == first["sku"])
    assert done["done"][0]["created_by"] == "clerk" and view["summary"]["doneToday"] == 1
    status, err, _ = clerk(f"{server}/api/transfers", {"date": "2025-12-31", "lines": [
        {"sku_id": "S03", "quantity": 0}]})
    assert status == 400

    boss, _ = _login(server, "boss")
    status, overview, _ = boss(f"{server}/api/owner/overview?date=2025-12-31")
    assert status == 200 and overview["kpis"]["active"] == 15
    assert overview["transfers"][0]["created_by"] == "clerk"
    status, res, _ = boss(f"{server}/api/policy", {"policy": "coverage", "coverageDays": 21, "unitBudget": 100,
                                                   "note": "Mùa cúm"})
    assert status == 201 and res["policy"]["created_by"] == "boss"
    assert boss(f"{server}/api/policy", {"policy": "nonsense"})[0] == 400

    buyer, _ = _login(server, "buyer")
    status, ctx, _ = buyer(f"{server}/api/context")
    assert ctx["policy"]["settings"]["coverageDays"] == 21 and ctx["data"]["active_skus"] == 15
    assert buyer(f"{server}/api/policy", {"policy": "coverage"})[0] == 403


def test_web_api_end_to_end(server):
    req, _ = _login(server, "buyer")
    base = server
    if True:
        status, meta, _ = req(f"{base}/api/meta")
        assert status == 200 and meta["mode"] == "live" and meta["horizon_days"] == 14

        cfg = {
            "date": meta["max_date"], "policy": "service_level", "serviceLevel": 95,
            "abcService": False, "reviewDays": 7, "leadDays": 2,
            "profile": "RevenueAtRisk", "unitBudget": 40, "pstar": 0.3, "topK": 50,
        }
        status, plan, _ = req(f"{base}/api/plan", cfg)
        assert status == 200 and plan["active_skus"] == 15 and len(plan["items"]) > 0
        first = plan["items"][0]
        assert first["drivers"] and first["targetLevel"] is not None

        status, cmp_res, _ = req(f"{base}/api/compare", {
            "configA": cfg,
            "configB": {**cfg, "abcService": True, "unitBudget": 80},
        })
        assert status == 200 and len(cmp_res["planA"]["items"]) > 0 and len(cmp_res["planB"]["items"]) > 0

        status, hist, _ = req(f"{base}/api/sku/{first['sku']}/history?date={meta['max_date']}&days=90")
        assert status == 200 and hist["sku"] == first["sku"] and len(hist["points"]) == 6

        status, saved, _ = req(f"{base}/api/decisions", {
            "config": cfg,
            "decisions": {first["sku"]: {"status": "approved", "qty": first["allocated"], "note": "OK"}},
        })
        assert status == 201 and saved["approved"] == 1

        status, sessions, _ = req(f"{base}/api/sessions")
        assert status == 200 and len(sessions["sessions"]) == 1 and sessions["sessions"][0]["approved"] == 1
        assert sessions["sessions"][0]["createdBy"] == "buyer"

        # The fixture risk model has no explain(); the API says so instead of failing.
        status, ex, _ = req(f"{base}/api/sku/{first['sku']}/explain?date={meta['max_date']}")
        assert status == 200 and ex["available"] is False

        status, html, url = req(f"{base}/")
        assert status == 200 and url.endswith("/purchaser") and "Pharmacy DSS" in html


def test_owner_revenue_of_high_risk_products_is_observed_not_expected():
    import sys
    sys.path.insert(0, "tests/mms")
    from fixtures import Reader, RiskModel, row
    from inventory_dw_dss.mms.service import MMSService
    from inventory_dw_dss.mms.web import DSSWebApp

    class Store:
        def sessions(self):
            return []

        def transfers(self, **_):
            return []

        def policy(self):
            return None

    rows = (row("A", 0, revenue=900.), row("B", 1, revenue=1800.), row("C", 9, revenue=9000.))
    web = DSSWebApp(MMSService(Reader(rows), RiskModel()), Store())
    k = web.owner_overview("2025-12-31")["kpis"]
    # Scores 1, .5, .1: only A is high risk (>= .6); its 90-day revenue over 14 days, without the score.
    assert k["highRisk"] == 1 and k["revenueHighRisk"] == 900. / 90 * 14
