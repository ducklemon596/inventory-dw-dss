"""Tests for the Explainable DSS HTML/CSS/JS HTTP backend (web.py)."""
from datetime import date, timedelta
import json
import threading
from urllib.request import Request, urlopen

from fixtures import Reader, RiskModel, row
from inventory_dw_dss.mms.decisions import DecisionStore
from inventory_dw_dss.mms.service import MMSService
from inventory_dw_dss.mms.web import create_server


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


def _req(url, payload=None):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = Request(url, data=data, headers={"Content-Type": "application/json"} if data else {})
    with urlopen(req, timeout=5) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


def test_web_api_end_to_end(tmp_path):
    rows = tuple(row(f"S{i:02d}", i, std=1.5, abc="A" if i < 5 else "C") for i in range(15))
    service = MMSService(HistoryReader(rows), RiskModel())
    store = DecisionStore(tmp_path / "decisions.sqlite")
    server = create_server(service, store, host="127.0.0.1", port=0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    try:
        status, meta = _req(f"{base}/api/meta")
        assert status == 200 and meta["mode"] == "live" and meta["horizon_days"] == 14

        cfg = {
            "date": meta["max_date"], "policy": "service_level", "serviceLevel": 95,
            "abcService": False, "reviewDays": 7, "leadDays": 2,
            "profile": "RevenueAtRisk", "unitBudget": 40, "pstar": 0.3, "topK": 50,
        }
        status, plan = _req(f"{base}/api/plan", cfg)
        assert status == 200 and plan["active_skus"] == 15 and len(plan["items"]) > 0
        first = plan["items"][0]
        assert first["drivers"] and first["targetLevel"] is not None

        status, cmp_res = _req(f"{base}/api/compare", {
            "configA": cfg,
            "configB": {**cfg, "abcService": True, "unitBudget": 80},
        })
        assert status == 200 and len(cmp_res["planA"]["items"]) > 0 and len(cmp_res["planB"]["items"]) > 0

        status, hist = _req(f"{base}/api/sku/{first['sku']}/history?date={meta['max_date']}&days=90")
        assert status == 200 and hist["sku"] == first["sku"] and len(hist["points"]) == 6

        status, saved = _req(f"{base}/api/decisions", {
            "config": cfg,
            "decisions": {first["sku"]: {"status": "approved", "qty": first["allocated"], "note": "OK"}},
        })
        assert status == 201 and saved["approved"] == 1

        status, sessions = _req(f"{base}/api/sessions")
        assert status == 200 and len(sessions["sessions"]) == 1 and sessions["sessions"][0]["approved"] == 1

        # Static index.html is served at /
        with urlopen(f"{base}/", timeout=5) as resp:
            html = resp.read().decode("utf-8")
            assert resp.status == 200 and "Pharmacy DSS" in html
    finally:
        server.shutdown()
        server.server_close()
