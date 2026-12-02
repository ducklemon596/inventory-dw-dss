"""Lightweight HTTP backend for the Explainable DSS HTML/CSS/JS UI.

Uses Python's standard library ThreadingHTTPServer (no extra dependencies).
Run via:
    uv run --locked --extra mms inventory-mms serve --port 8502
"""
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from .decisions import Decision, DecisionStore
from .models.scenario import build_plan
from .schemas import MMSError, ScenarioConfig, as_date


def _fmt_vn(value, digits=1):
    return f"{value:,.{digits}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def explain_drivers(row, item, horizon_days):
    """Build quantitative Vietnamese root-cause evidence bullets from mart features."""
    f = row.features
    drivers = []
    horizon = horizon_days or 14
    storeroom = max(0.0, float(f.get("storeroom_on_hand_qty") or (item.available_stock - item.dispensary_stock)))
    dos = item.days_of_supply
    trend = f.get("demand_trend_7_90")
    so_days = f.get("dispensary_stockout_days_90d")
    rcpt_days = row.days_since_last_receipt
    cv = f.get("demand_cv_90d")

    if "transfer_from_storeroom" in item.flags:
        drivers.append({
            "text": (f"Quầy bán chỉ còn <strong>{_fmt_vn(item.dispensary_stock, 0)} {item.stock_unit}</strong>, "
                     f"nhưng kho sau vẫn còn <strong>{_fmt_vn(storeroom, 0)} {item.stock_unit}</strong>"),
            "level": "Gốc rễ nội bộ", "pct": 92, "color": "#2563eb",
        })

    if dos is not None and dos < horizon:
        pct = max(45, min(98, int(100 - (dos / max(horizon, 1)) * 55)))
        lvl, col = ("Rất mạnh", "#dc2626") if dos <= 3 else ("Mạnh", "#ea580c") if dos <= 7 else ("Trung bình", "#d97706")
        drivers.append({
            "text": f"Tồn đủ bán chỉ còn <strong>{_fmt_vn(dos, 1)} ngày</strong> (so với kỳ dự báo {horizon} ngày)",
            "level": lvl, "pct": pct, "color": col,
        })

    if trend is not None and trend >= 1.35:
        pct_inc = round((trend - 1.0) * 100)
        v7 = row.sales_7d / 7.0
        drivers.append({
            "text": (f"Tốc độ bán 7 ngày tăng <strong>+{pct_inc}%</strong> so với trung bình 90 ngày "
                     f"({_fmt_vn(v7, 1)} vs {_fmt_vn(item.daily_demand, 1)} {item.stock_unit}/ng)"),
            "level": "Mạnh" if trend >= 2.0 else "Trung bình",
            "pct": min(92, max(55, int(trend * 35))),
            "color": "#ea580c" if trend >= 2.0 else "#d97706",
        })

    if so_days is not None and so_days > 0:
        drivers.append({
            "text": f"Đã hết hàng ở quầy <strong>{int(so_days)} ngày</strong> trong 90 ngày gần nhất",
            "level": "Mạnh" if so_days >= 10 else "Trung bình",
            "pct": min(88, max(45, int(so_days * 5))),
            "color": "#ea580c" if so_days >= 10 else "#d97706",
        })

    if rcpt_days is not None and rcpt_days >= 14:
        drivers.append({
            "text": f"<strong>{int(rcpt_days)} ngày</strong> chưa có phiếu nhập hàng mới từ NCC",
            "level": "Trung bình" if rcpt_days >= 25 else "Theo dõi",
            "pct": min(80, max(40, int(rcpt_days * 1.8))),
            "color": "#d97706" if rcpt_days >= 25 else "#64748b",
        })

    if cv is not None and cv >= 0.5 and len(drivers) < 4:
        drivers.append({
            "text": f"Độ biến động nhu cầu cao (<strong>CV = {_fmt_vn(cv, 2)}</strong>) làm tăng nguy cơ thiếu đột ngột",
            "level": "Trung bình", "pct": min(82, int(cv * 95)), "color": "#d97706",
        })

    if not drivers:
        drivers.append({
            "text": f"Điểm rủi ro mô hình MB2 = <strong>{_fmt_vn(item.risk_score, 2)}</strong> trên tổ hợp 35 đặc trưng tồn kho & bán hàng",
            "level": "Theo dõi", "pct": max(30, int(item.risk_score * 100)), "color": "#64748b",
        })
    return drivers[:4]


def _parse_config(payload):
    """Build a ScenarioConfig from a JSON dict sent by the UI."""
    policy = payload.get("policy", "service_level")
    sl = float(payload.get("serviceLevel", 95))
    if sl > 1.0:
        sl = sl / 100.0
    budget = int(payload.get("unitBudget") or 0) or None
    coverage = float(payload.get("coverageDays", 14)) if policy == "coverage" else float(payload.get("reviewDays", 7))
    return ScenarioConfig(
        analysis_date=payload["date"],
        profile=payload.get("profile", "RevenueAtRisk"),
        pstar=float(payload.get("pstar", 0.30)),
        top_k=int(payload.get("topK", 50)),
        unit_budget=budget,
        policy=policy,
        coverage_days=coverage,
        service_level=min(0.99, max(0.5, sl)),
        lead_time_days=float(payload.get("leadDays", 2)),
        abc_service=bool(payload.get("abcService", False)),
    )


def serialize_plan(plan, snapshot, horizon_days):
    """Convert ScenarioResult + InventorySnapshot rows into the JSON shape expected by ui/app.js."""
    by_sku = {r.sku_id: r for r in snapshot.rows}
    c = plan.config
    horizon = c.coverage_days if c.policy == "coverage" else (c.coverage_days + c.lead_time_days)
    items = []
    for item in plan.items:
        row = by_sku[item.sku_id]
        f = row.features
        storeroom = max(0.0, float(f.get("storeroom_on_hand_qty") or (item.available_stock - item.dispensary_stock)))
        std90 = float(row.sales_std_90d) if row.sales_std_90d is not None else (item.daily_demand ** 0.5)
        cv = float(f.get("demand_cv_90d")) if f.get("demand_cv_90d") is not None else (
            std90 / item.daily_demand if item.daily_demand > 0 else 0.0
        )
        mean_demand = item.daily_demand * horizon
        target = item.target_level if item.target_level is not None else mean_demand
        safety = item.safety_stock if item.safety_stock is not None else 0.0
        items.append({
            "rank": item.rank,
            "sku": item.sku_id,
            "name": item.product_name or item.sku_id,
            "unit": item.stock_unit,
            "abc": item.abc_class or "C",
            "unitPrice": float(item.unit_value or 0.0),
            "risk": round(item.risk_score, 4),
            "dispensary": round(item.dispensary_stock, 2),
            "storeroom": round(storeroom, 2),
            "available": round(item.available_stock, 2),
            "ma90": round(item.daily_demand, 3),
            "std90": round(std90, 3),
            "cv": round(cv, 3),
            "dos": round(item.days_of_supply, 2) if item.days_of_supply is not None else 999.0,
            "sales7d": round(row.sales_7d, 2),
            "stockoutDays90": int(f.get("dispensary_stockout_days_90d") or 0),
            "daysSinceReceipt": int(row.days_since_last_receipt) if row.days_since_last_receipt is not None else None,
            "flags": list(item.flags),
            "meanDemand": round(mean_demand),
            "safetyStock": round(safety),
            "targetLevel": round(target),
            "slUsed": round(item.service_level * 100) if item.service_level is not None else None,
            "suggested": item.suggested_qty,
            "allocated": item.allocated_qty,
            "cut": item.allocated_qty < item.suggested_qty,
            "drivers": explain_drivers(row, item, horizon_days),
        })
    return {
        "active_skus": len(snapshot.rows),
        "candidates": plan.summary["candidates"],
        "summary": plan.summary,
        "metadata": plan.metadata,
        "items": items,
    }


def _default_ui_dir():
    return Path(__file__).resolve().parents[3] / "ui"


class DSSWebApp:
    """Holds shared service, decision store, snapshot cache and static UI path."""

    def __init__(self, service, store, ui_dir=None, evaluation_path=None):
        self.service = service
        self.store = store
        self.ui_dir = Path(ui_dir) if ui_dir else _default_ui_dir()
        self.evaluation_path = Path(evaluation_path) if evaluation_path else None
        self._cache = {}  # date -> (snapshot, scores)

    def _scored_snapshot(self, analysis_date):
        key = str(as_date(analysis_date))
        if key not in self._cache:
            snapshot = self.service.reader.snapshot(key)
            scores = self.service.scores(snapshot)
            self._cache[key] = (snapshot, scores)
        return self._cache[key]

    def meta(self):
        version, end = self.service.reader.data_version()
        m = self.service.risk_model.manifest
        evaluation = None
        if self.evaluation_path and self.evaluation_path.exists():
            try:
                evaluation = json.loads(self.evaluation_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                evaluation = None
        return {
            "mode": "live",
            "data_version": version,
            "min_date": m["supervised_data_cutoff"],
            "max_date": str(end),
            "model_version": self.service.risk_model.version,
            "risk_target": self.service.risk_model.target,
            "horizon_days": self.service.risk_model.horizon_days or 14,
            "evaluation": evaluation,
        }

    def run_plan(self, payload):
        cfg = _parse_config(payload)
        snapshot, scores = self._scored_snapshot(cfg.analysis_date)
        plan = build_plan(snapshot, cfg, scores, self.service._metadata(snapshot))
        return serialize_plan(plan, snapshot, self.service.risk_model.horizon_days)

    def run_compare(self, payload):
        cfg_a = _parse_config(payload["configA"])
        cfg_b = _parse_config(payload["configB"])
        snapshot, scores = self._scored_snapshot(cfg_a.analysis_date)
        meta = self.service._metadata(snapshot)
        plan_a = build_plan(snapshot, cfg_a, scores, meta)
        plan_b = build_plan(snapshot, cfg_b, scores, meta)
        h = self.service.risk_model.horizon_days
        return {
            "planA": serialize_plan(plan_a, snapshot, h),
            "planB": serialize_plan(plan_b, snapshot, h),
        }

    def sku_history(self, sku_id, analysis_date, days=90):
        return {
            "sku": sku_id,
            "date": str(as_date(analysis_date)),
            "points": self.service.reader.sku_history(sku_id, analysis_date, days=days),
        }

    def list_sessions(self):
        out = []
        for s in self.store.sessions()[:10]:
            plan_json, decisions = self.store.load(s["session_id"])
            price_by_sku = {i["sku_id"]: float(i.get("unit_value") or 0) for i in plan_json.get("items", [])}
            units = sum((d.quantity or 0) for d in decisions.values() if d.status == "approved")
            value = sum((d.quantity or 0) * price_by_sku.get(sku, 0.0)
                        for sku, d in decisions.items() if d.status == "approved")
            y, m, d_day = s["analysis_date"].split("-")
            out.append({
                "session_id": s["session_id"],
                "date": f"{d_day}/{m}/{y}",
                "time": s["created_at"][11:16] + " UTC",
                "approved": s["approved"],
                "units": units,
                "value": value,
            })
        return {"sessions": out}

    def load_session(self, session_id):
        plan_json, decisions = self.store.load(session_id)
        rows = []
        for item in plan_json.get("items", []):
            d = decisions.get(item["sku_id"])
            rows.append({
                "rank": item["rank"],
                "sku": item["sku_id"],
                "name": item.get("product_name") or item["sku_id"],
                "unit": item.get("stock_unit") or "",
                "suggested": item["suggested_qty"],
                "allocated": item["allocated_qty"],
                "status": d.status if d else "pending",
                "qty": d.quantity if d else None,
                "note": d.note if d else "",
            })
        return {"session_id": session_id, "config": plan_json.get("config", {}), "rows": rows}

    def save_decisions(self, payload):
        cfg = _parse_config(payload["config"])
        snapshot, scores = self._scored_snapshot(cfg.analysis_date)
        plan = build_plan(snapshot, cfg, scores, self.service._metadata(snapshot))
        raw_dec = payload.get("decisions", {})
        decisions = []
        for item in plan.items:
            d = raw_dec.get(item.sku_id, {})
            status = d.get("status", "pending")
            qty = int(d.get("qty", item.allocated_qty)) if status == "approved" else None
            decisions.append(Decision(item.sku_id, status, qty, str(d.get("note", ""))))
        session_id = self.store.save(plan, decisions)
        return {"session_id": session_id, "approved": sum(d.status == "approved" for d in decisions)}


def create_server(service, store, ui_dir=None, host="127.0.0.1", port=8502, evaluation_path=None):
    app = DSSWebApp(service, store, ui_dir=ui_dir, evaluation_path=evaluation_path)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            return  # Keep server stdout clean

        def _send_json(self, data, status=HTTPStatus.OK):
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self):
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length > 0 else b"{}"
            return json.loads(raw.decode("utf-8"))

        def _serve_static(self, rel_path):
            target = (app.ui_dir / (rel_path or "index.html")).resolve()
            root = app.ui_dir.resolve()
            if root not in target.parents and target != root:
                self.send_error(HTTPStatus.FORBIDDEN)
                return
            if not target.is_file():
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            mime, _ = mimetypes.guess_type(str(target))
            data = target.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", f"{mime or 'application/octet-stream'}; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            parsed = urlparse(self.path)
            path = parsed.path
            try:
                if path == "/api/meta":
                    self._send_json(app.meta())
                elif path == "/api/sessions":
                    self._send_json(app.list_sessions())
                elif path.startswith("/api/sessions/"):
                    session_id = unquote(path[len("/api/sessions/"):])
                    self._send_json(app.load_session(session_id))
                elif path.startswith("/api/sku/") and path.endswith("/history"):
                    sku_id = unquote(path[len("/api/sku/"):-len("/history")])
                    qs = parse_qs(parsed.query)
                    date_str = qs.get("date", [None])[0]
                    days = int(qs.get("days", ["90"])[0])
                    if not date_str:
                        raise MMSError("Missing required query parameter: date")
                    self._send_json(app.sku_history(sku_id, date_str, days=days))
                elif path.startswith("/api/"):
                    self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
                else:
                    self._serve_static(path.lstrip("/"))
            except (MMSError, ValueError, KeyError) as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

        def do_POST(self):
            path = urlparse(self.path).path
            try:
                payload = self._read_json()
                if path == "/api/plan":
                    self._send_json(app.run_plan(payload))
                elif path == "/api/compare":
                    self._send_json(app.run_compare(payload))
                elif path == "/api/decisions":
                    self._send_json(app.save_decisions(payload), HTTPStatus.CREATED)
                else:
                    self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
            except (MMSError, ValueError, KeyError, json.JSONDecodeError) as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

    return ThreadingHTTPServer((host, int(port)), Handler)


def serve(host="127.0.0.1", port=8502, ui_dir=None):
    """Start the Explainable DSS web server using MMS environment variables."""
    from .service import MMSService

    service = MMSService.from_env()
    db_path = Path(os.getenv("MMS_DECISIONS_PATH", "reports/mms-decisions.sqlite"))
    db_path.parent.mkdir(parents=True, exist_ok=True)
    eval_path = os.getenv("MMS_EVALUATION_PATH")
    server = create_server(service, DecisionStore(db_path), ui_dir=ui_dir, host=host, port=port,
                           evaluation_path=eval_path)
    print(f"Pharmacy DSS UI đang chạy tại http://{host}:{port} (Ctrl+C để dừng)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
