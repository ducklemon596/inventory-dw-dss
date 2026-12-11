"""Lightweight HTTP backend for the Explainable DSS HTML/CSS/JS UI.

Uses Python's standard library ThreadingHTTPServer (no extra dependencies). Users sign in and
each role gets its own page: the purchaser (weekly order plan), counter staff (shelf refills
from the storeroom) and the owner (order policy, model reliability, team activity).
Run via:
    uv run --locked --extra mms inventory-mms serve --port 8502
"""
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import mimetypes
import os
import re
from pathlib import Path
import threading
import time
from urllib.parse import parse_qs, unquote, urlparse

from .auth import COOKIE, HOME, ROLES, SESSION_SECONDS, SessionSigner, UserStore, allowed
from .decisions import Decision, DecisionStore
from .models.scenario import build_plan
from .schemas import MMSError, ScenarioConfig, as_date

# Plain-language names for the 35 MB2 inputs, with a kind the UI uses to format values.
FEATURE_INFO = {
    "available_stock": ("Tổng tồn quầy + kho sau", "qty"),
    "sales_7d": ("Lượng bán 7 ngày qua", "qty"),
    "sales_30d": ("Lượng bán 30 ngày qua", "qty"),
    "sales_90d": ("Lượng bán 90 ngày qua", "qty"),
    "vel90": ("Tốc độ bán trung bình 90 ngày (/ngày)", "rate"),
    "dos": ("Số ngày tổng tồn đủ bán", "days"),
    "revenue_90d": ("Doanh thu 90 ngày", "money"),
    "days_since_last_receipt": ("Số ngày từ lần nhập hàng gần nhất", "days"),
    "dispensary_on_hand_qty": ("Tồn ở quầy bán", "qty"),
    "storeroom_on_hand_qty": ("Tồn ở kho sau", "qty"),
    "sale_days_90d": ("Số ngày có bán trong 90 ngày", "count"),
    "unit_sales_value_90d": ("Giá bán bình quân một đơn vị", "money"),
    "dispensary_days_of_supply": ("Số ngày tồn quầy đủ bán", "days"),
    "days_since_last_sale": ("Số ngày từ lần bán gần nhất", "days"),
    "purchase_receipt_days_90d": ("Số lần nhập hàng trong 90 ngày", "count"),
    "transfer_to_dispensary_qty_30d": ("Lượng chuyển ra quầy 30 ngày qua", "qty"),
    "dispensary_stockout_days_90d": ("Số ngày quầy hết hàng trong 90 ngày", "count"),
    "history_days": ("Số ngày đã có lịch sử bán", "count"),
    "has_stocktake_90d": ("Có kiểm kê trong 90 ngày (1 = có)", "flag"),
    "has_full_history": ("Đủ 1 năm lịch sử (1 = có)", "flag"),
    "sold_qty_std_90d": ("Độ dao động lượng bán mỗi ngày", "rate"),
    "sold_qty_max_90d": ("Lượng bán cao nhất trong 1 ngày", "qty"),
    "demand_cv_90d": ("Hệ số biến động nhu cầu (CV)", "ratio"),
    "demand_trend_7_90": ("Tốc độ bán 7 ngày so với 90 ngày", "ratio"),
    "dispensary_peak_cover_days": ("Số ngày quầy đủ bán nếu bán như ngày cao điểm", "days"),
    "sold_qty_365d": ("Lượng bán 365 ngày", "qty"),
    "sale_days_365d": ("Số ngày có bán trong 365 ngày", "count"),
    "purchase_receipt_days_365d": ("Số lần nhập hàng trong 365 ngày", "count"),
    "avg_purchase_receipt_qty_365d": ("Lượng nhập bình quân mỗi lần", "qty"),
    "transfer_days_90d": ("Số lần chuyển ra quầy trong 90 ngày", "count"),
    "days_since_last_transfer": ("Số ngày từ lần chuyển ra quầy gần nhất", "days"),
    "dispensary_avg_on_hand_30d": ("Tồn quầy bình quân 30 ngày", "qty"),
    "dispensary_min_on_hand_30d": ("Tồn quầy thấp nhất 30 ngày", "qty"),
    "days_since_last_stockout": ("Số ngày từ lần quầy hết hàng gần nhất", "days"),
    "dispensary_stockout_days_365d": ("Số ngày quầy hết hàng trong 365 ngày", "count"),
}

POLICY_KEYS = ("policy", "serviceLevel", "abcService", "reviewDays", "leadDays", "coverageDays",
               "profile", "unitBudget", "pstar", "topK")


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


def _read_report(path):
    """`{"ok": true, "result": {...}}` written by the CLI, or None."""
    if not path:
        return None
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return raw.get("result") if isinstance(raw, dict) and "result" in raw else raw


def _clean(value):
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


class DSSWebApp:
    """Holds shared service, decision store, snapshot cache and static UI path."""

    def __init__(self, service, store, ui_dir=None, evaluation_path=None, simulation_path=None):
        self.service = service
        self.store = store
        self.ui_dir = Path(ui_dir) if ui_dir else _default_ui_dir()
        self.evaluation_path = Path(evaluation_path) if evaluation_path else None
        self.simulation_path = Path(simulation_path) if simulation_path else None
        self._cache = {}  # date -> (snapshot, scores)
        self._lock = threading.Lock()

    def _scored_snapshot(self, analysis_date):
        key = str(as_date(analysis_date))
        with self._lock:
            if key not in self._cache:
                snapshot = self.service.reader.snapshot(key)
                scores = self.service.scores(snapshot)
                self._cache[key] = (snapshot, scores)
            return self._cache[key]

    def evaluation(self):
        report = _read_report(self.evaluation_path)
        if not report or "aggregate" not in report:
            return None
        per_date = []
        for d in report.get("per_date", []):
            risk = d.get("risk") or {}
            per_date.append({"date": d.get("date"), "status": d.get("status"),
                             "precision": _clean(risk.get("precision_at_k")), "auc": _clean(risk.get("roc_auc")),
                             "events": risk.get("events"), "cohort": risk.get("cohort")})
        agg = {k: _clean(v) for k, v in report["aggregate"].items()}
        return {"horizon_days": report.get("horizon_days"), "target": report.get("risk_target"),
                "aggregate": agg, "per_date": per_date}

    def simulation(self):
        report = _read_report(self.simulation_path)
        if not report or "policies" not in report:
            return None
        return report

    def meta(self):
        version, end = self.service.reader.data_version()
        m = self.service.risk_model.manifest
        return {
            "mode": "live",
            "data_version": version,
            "min_date": m["supervised_data_cutoff"],
            "max_date": str(end),
            "model_version": self.service.risk_model.version,
            "risk_target": self.service.risk_model.target,
            "horizon_days": self.service.risk_model.horizon_days or 14,
            "evaluation": self.evaluation(),
        }

    def context(self, analysis_date=None):
        """The environment every page shows: pharmacy, data, models and current policy."""
        meta = self.meta()
        date = str(as_date(analysis_date or meta["max_date"]))
        snapshot, _ = self._scored_snapshot(date)
        m = self.service.risk_model.manifest
        start = None
        data_start = getattr(self.service.reader, "data_start", None)
        if data_start:
            try:
                start = str(data_start())
            except MMSError:
                start = None
        evaluation = meta["evaluation"]
        return {
            "analysis_date": date,
            "pharmacy": {
                "name": "Nhà thuốc bán lẻ có một điểm bán",
                "locations": [
                    {"name": "Quầy bán", "role": "Nơi khách mua thuốc, mọi giao dịch đều đi qua máy POS"},
                    {"name": "Kho sau", "role": "Nơi giữ hàng dự trữ, được chuyển ra quầy khi quầy sắp hết"},
                ],
                "supplier_lead_days": 2,
            },
            "data": {
                "sources": ["Hoá đơn bán hàng POS", "Sổ kho ghi nhận nhập hàng, chuyển kho, kiểm kê và trả hàng"],
                "start_date": start,
                "end_date": meta["max_date"],
                "data_version": meta["data_version"],
                "active_skus": len(snapshot.rows),
                "refresh": "Nạp lại khi có file xuất mới từ phần mềm nhà thuốc, rồi chạy dbt",
            },
            "model": {
                "version": meta["model_version"],
                "target": meta["risk_target"],
                "label": m.get("label_definition"),
                "horizon_days": meta["horizon_days"],
                "trained_until": m.get("supervised_data_cutoff"),
                "training_rows": m.get("training_rows"),
                "evaluation": evaluation["aggregate"] if evaluation else None,
                "evaluated_dates": (evaluation["aggregate"].get("evaluated_dates") if evaluation else None),
            },
            "policy": self.store.policy(),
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

    def explain_sku(self, sku_id, analysis_date):
        """What the risk model itself reacts to for one product (see RiskModel.explain)."""
        snapshot, scores = self._scored_snapshot(analysis_date)
        index = {r.sku_id: i for i, r in enumerate(snapshot.rows)}
        if sku_id not in index:
            raise MMSError(f"{sku_id} is not active on {analysis_date}")
        explain = getattr(self.service.risk_model, "explain", None)
        if explain is None:
            return {"available": False, "score": scores[index[sku_id]]}
        result = explain(snapshot.rows[index[sku_id]], snapshot.rows)
        for e in result["effects"]:
            label, kind = FEATURE_INFO.get(e["feature"], (e["feature"], "number"))
            e.update(label=label, kind=kind, median=_clean(e["median"]))
        return {"available": True, "sku": sku_id, "date": str(snapshot.analysis_date), **result}

    def counter_view(self, analysis_date, shelf_days=7):
        """Shelf refills from the storeroom, and empty shelves with nothing in the back."""
        shelf_days = max(1.0, min(30.0, float(shelf_days)))
        snapshot, scores = self._scored_snapshot(analysis_date)
        done = {}
        for t in self.store.transfers(limit=500, analysis_date=snapshot.analysis_date):
            done.setdefault(t["sku_id"], []).append(t)
        transfer, no_backup = [], []
        shelf_empty = negative_shelf = 0
        for row, risk in zip(snapshot.rows, scores):
            f = row.features
            shelf = row.dispensary_stock
            store = max(0.0, float(f.get("storeroom_on_hand_qty") or 0.0))
            demand = row.daily_demand
            shelf_dos = f.get("dispensary_days_of_supply")
            if shelf_dos is None and demand:
                shelf_dos = max(0.0, shelf) / demand
            if shelf <= 0:
                shelf_empty += 1
            if shelf < 0:
                negative_shelf += 1
            base = {
                "sku": row.sku_id, "name": row.product_name or row.sku_id, "unit": row.stock_unit,
                "abc": row.abc_class or "C", "risk": round(risk, 4),
                "shelf": round(shelf, 2), "storeroom": round(store, 2), "ma90": round(demand, 3),
                "shelfDos": round(shelf_dos, 2) if shelf_dos is not None else None,
                "stockoutDays90": int(f.get("dispensary_stockout_days_90d") or 0),
                "daysSinceTransfer": _clean(f.get("days_since_last_transfer")),
                "transferDays90": int(f.get("transfer_days_90d") or 0),
                "transferQty30": _clean(f.get("transfer_to_dispensary_qty_30d")),
                "negativeShelf": shelf < 0,
                "revenuePerDay": round((row.revenue_90d or 0.0) / 90, 2),
                "done": done.get(row.sku_id, []),
            }
            short = shelf <= 0 or (shelf_dos is not None and shelf_dos < shelf_days)
            if store > 0 and short and demand > 0:
                need = demand * shelf_days - max(shelf, 0.0)
                qty = min(store, max(1.0, math.ceil(need)))
                transfer.append({**base, "suggested": qty, "targetShelf": round(demand * shelf_days, 1)})
            elif store <= 0 and shelf <= 0 and demand > 0:
                no_backup.append(base)
        # Empty shelves first, the ones losing the most sales per day on top; then shelves that run
        # out soonest, ties broken by the model's shortfall risk.
        transfer.sort(key=lambda r: (0, -r["revenuePerDay"], -r["risk"]) if r["shelf"] <= 0
                      else (1, r["shelfDos"] if r["shelfDos"] is not None else 0, -r["risk"]))
        no_backup.sort(key=lambda r: (-r["revenuePerDay"], -r["risk"]))
        return {
            "date": str(snapshot.analysis_date),
            "shelfDays": shelf_days,
            "summary": {"active": len(snapshot.rows), "transfer": len(transfer), "noBackup": len(no_backup),
                        "shelfEmpty": shelf_empty, "negativeShelf": negative_shelf,
                        "doneToday": sum(len(v) for v in done.values())},
            "transfer": transfer,
            "noBackup": no_backup[:60],
        }

    def save_transfers(self, payload, user):
        date = str(as_date(payload["date"]))
        lines = payload.get("lines") or []
        count = self.store.save_transfers(date, user["u"], lines)
        return {"saved": count}

    def owner_overview(self, analysis_date):
        snapshot, scores = self._scored_snapshot(analysis_date)
        horizon = self.service.risk_model.horizon_days or 14
        by_abc = {k: {"skus": 0, "highRisk": 0, "stockValue": 0.0, "revenue90": 0.0, "revenueAtRisk": 0.0,
                     "revenueHighRisk": 0.0}
                  for k in ("A", "B", "C")}
        stock_value = revenue_at_risk = revenue_high_risk = 0.0
        high = mid = shelf_empty = transfer = 0
        top = []
        for row, risk in zip(snapshot.rows, scores):
            cls = by_abc[row.abc_class or "C"]
            value = max(0.0, row.available_stock) * (row.unit_value or 0.0)
            at_risk = risk * (row.revenue_90d or 0.0) / 90 * horizon
            cls["skus"] += 1
            cls["stockValue"] += value
            cls["revenue90"] += row.revenue_90d or 0.0
            cls["revenueAtRisk"] += at_risk
            stock_value += value
            revenue_at_risk += at_risk
            if risk >= 0.6:
                high += 1
                cls["highRisk"] += 1
                # Observed sales rate of high-risk products over the horizon: a fact, not an expected loss.
                normal = (row.revenue_90d or 0.0) / 90 * horizon
                cls["revenueHighRisk"] += normal
                revenue_high_risk += normal
            elif risk >= 0.3:
                mid += 1
            shelf_empty += row.dispensary_stock <= 0
            transfer += "transfer_from_storeroom" in row.flags
            top.append((at_risk, row, risk))
        top.sort(key=lambda t: -t[0])
        sessions = []
        for s in self.store.sessions()[:10]:
            sessions.append({"session_id": s["session_id"], "analysis_date": s["analysis_date"],
                             "created_at": s["created_at"], "approved": s["approved"],
                             "created_by": s.get("created_by")})
        return {
            "date": str(snapshot.analysis_date),
            "horizonDays": horizon,
            "kpis": {"active": len(snapshot.rows), "highRisk": high, "midRisk": mid, "stockValue": stock_value,
                     "revenueAtRisk": revenue_at_risk, "revenueHighRisk": revenue_high_risk, "shelfEmpty": shelf_empty, "transfer": transfer},
            "byAbc": by_abc,
            "topRevenueAtRisk": [{"sku": r.sku_id, "name": r.product_name or r.sku_id, "abc": r.abc_class or "C",
                                  "risk": round(risk, 3), "revenueAtRisk": v,
                                  "revenuePerDay": round((r.revenue_90d or 0.0) / 90, 2),
                                  "dos": round(r.days_of_supply, 1) if r.days_of_supply is not None else None}
                                 for v, r, risk in top[:8]],
            "evaluation": self.evaluation(),
            "simulation": self.simulation(),
            "sessions": sessions,
            "transfers": self.store.transfers(limit=15),
            "policy": self.store.policy(),
        }

    def set_policy(self, payload, user):
        settings = {k: payload[k] for k in POLICY_KEYS if k in payload}
        # Validate through the same parser the plan uses.
        _parse_config({**settings, "date": self.meta()["max_date"]})
        return self.store.set_policy(settings, user["u"], payload.get("note", ""))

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
                "createdBy": s.get("created_by"),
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

    def save_decisions(self, payload, user=None):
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
        session_id = self.store.save(plan, decisions, created_by=user["u"] if user else None)
        return {"session_id": session_id, "approved": sum(d.status == "approved" for d in decisions)}


PAGES = {"/purchaser": "index.html", "/counter": "counter.html", "/owner": "owner.html"}
PUBLIC_API = {"/api/login", "/api/logout"}

def _session_cookie(tab_id=None):
    """Optional opaque tab selector, separate from the signed HttpOnly credential."""
    if tab_id is None:
        return COOKIE
    if not isinstance(tab_id, str) or not re.fullmatch(r"[a-f0-9]{32}", tab_id):
        raise MMSError("Invalid tab session identifier")
    return f"{COOKIE}_{tab_id}"


class _LoginThrottle:
    """At most 5 failed sign-ins per client address in 5 minutes."""

    def __init__(self, limit=5, window=300):
        self.limit, self.window, self._fails, self._lock = limit, window, {}, threading.Lock()

    def blocked(self, key):
        now = time.time()
        with self._lock:
            fails = [t for t in self._fails.get(key, []) if now - t < self.window]
            self._fails[key] = fails
            return len(fails) >= self.limit

    def fail(self, key):
        with self._lock:
            self._fails.setdefault(key, []).append(time.time())

    def reset(self, key):
        with self._lock:
            self._fails.pop(key, None)


def create_server(service, store, users, ui_dir=None, host="127.0.0.1", port=8502, evaluation_path=None,
                  simulation_path=None, signer=None):
    app = DSSWebApp(service, store, ui_dir=ui_dir, evaluation_path=evaluation_path,
                    simulation_path=simulation_path)
    signer = signer or SessionSigner()
    throttle = _LoginThrottle()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            return  # Keep server stdout clean

        def _send_json(self, data, status=HTTPStatus.OK, headers=()):
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            for name, value in headers:
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        def _redirect(self, location):
            tab_id = self._tab_id()
            if tab_id is not None:
                try:
                    _session_cookie(tab_id)
                    location = f"{location}?tab={tab_id}"
                except MMSError:
                    pass
            self.send_response(HTTPStatus.FOUND)
            self.send_header("Location", location)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def _read_json(self):
            if "application/json" not in (self.headers.get("Content-Type") or ""):
                raise MMSError("Requests must send JSON")
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length > 0 else b"{}"
            return json.loads(raw.decode("utf-8"))

        def _tab_id(self):
            return self.headers.get("X-MMS-Tab", parse_qs(urlparse(self.path).query).get("tab", [None])[0])

        def _session(self):
            try:
                name = _session_cookie(self._tab_id())
            except MMSError:
                return None
            cookie = SimpleCookie(self.headers.get("Cookie") or "")
            morsel = cookie.get(name)
            payload = signer.verify(morsel.value) if morsel else None
            if payload and users.get(payload["u"]) is None:
                return None
            return payload

        def _serve_file(self, rel_path):
            target = (app.ui_dir / rel_path).resolve()
            root = app.ui_dir.resolve()
            if root not in target.parents:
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
            if target.suffix == ".html":
                self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def _require(self, session, permission):
            if session is None:
                self._send_json({"error": "Phiên đăng nhập đã hết, vui lòng đăng nhập lại"},
                                HTTPStatus.UNAUTHORIZED)
                return False
            if not allowed(session["r"], permission):
                self._send_json({"error": f"Vai trò {ROLES[session['r']]} không dùng được chức năng này"},
                                HTTPStatus.FORBIDDEN)
                return False
            return True

        def do_GET(self):
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"
            qs = parse_qs(parsed.query)
            session = self._session()
            try:
                if not path.startswith("/api/"):
                    if path in ("/login", "/login.html"):
                        self._serve_file("login.html")
                    elif path == "/" or path.endswith(".html"):
                        self._redirect(HOME[session["r"]] if session else "/login")
                    elif path in PAGES:
                        if session is None:
                            self._redirect("/login")
                        elif HOME[session["r"]] != path:
                            self._redirect(HOME[session["r"]])
                        else:
                            self._serve_file(PAGES[path])
                    else:
                        self._serve_file(path.lstrip("/"))
                    return

                date_str = qs.get("date", [None])[0]
                if path == "/api/me":
                    if self._require(session, "meta"):
                        self._send_json(users.get(session["u"]).public())
                elif path == "/api/meta":
                    if self._require(session, "meta"):
                        self._send_json(app.meta())
                elif path == "/api/context":
                    if self._require(session, "context"):
                        self._send_json(app.context(date_str))
                elif path == "/api/policy":
                    if self._require(session, "policy_read"):
                        self._send_json({"policy": app.store.policy()})
                elif path == "/api/sessions":
                    if self._require(session, "sessions"):
                        self._send_json(app.list_sessions())
                elif path.startswith("/api/sessions/"):
                    if self._require(session, "sessions"):
                        self._send_json(app.load_session(unquote(path[len("/api/sessions/"):])))
                elif path.startswith("/api/sku/") and path.endswith("/history"):
                    if self._require(session, "history"):
                        sku_id = unquote(path[len("/api/sku/"):-len("/history")])
                        days = int(qs.get("days", ["90"])[0])
                        if not date_str:
                            raise MMSError("Missing required query parameter: date")
                        self._send_json(app.sku_history(sku_id, date_str, days=days))
                elif path.startswith("/api/sku/") and path.endswith("/explain"):
                    if self._require(session, "explain"):
                        if not date_str:
                            raise MMSError("Missing required query parameter: date")
                        sku_id = unquote(path[len("/api/sku/"):-len("/explain")])
                        self._send_json(app.explain_sku(sku_id, date_str))
                elif path == "/api/counter":
                    if self._require(session, "counter"):
                        date = date_str or app.meta()["max_date"]
                        self._send_json(app.counter_view(date, float(qs.get("shelfDays", ["7"])[0])))
                elif path == "/api/owner/overview":
                    if self._require(session, "owner"):
                        self._send_json(app.owner_overview(date_str or app.meta()["max_date"]))
                else:
                    self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
            except (MMSError, ValueError, KeyError) as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

        def do_POST(self):
            path = urlparse(self.path).path
            session = self._session()
            try:
                payload = self._read_json()
                if path == "/api/login":
                    cookie_name = _session_cookie(payload.get("tabId"))
                    client = self.client_address[0]
                    if throttle.blocked(client):
                        self._send_json({"error": "Sai mật khẩu quá nhiều lần, thử lại sau 5 phút"},
                                        HTTPStatus.TOO_MANY_REQUESTS)
                        return
                    user = users.authenticate(payload.get("username"), payload.get("password"))
                    if user is None:
                        throttle.fail(client)
                        self._send_json({"error": "Tên đăng nhập hoặc mật khẩu không đúng"},
                                        HTTPStatus.UNAUTHORIZED)
                        return
                    throttle.reset(client)
                    cookie = (f"{cookie_name}={signer.issue(user)}; Path=/; HttpOnly; SameSite=Strict; "
                              f"Max-Age={SESSION_SECONDS}")
                    self._send_json(user.public(), headers=[("Set-Cookie", cookie)])
                elif path == "/api/logout":
                    cookie_name = _session_cookie(self._tab_id())
                    self._send_json({"ok": True}, headers=[
                        ("Set-Cookie", f"{cookie_name}=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0")])
                elif path == "/api/plan":
                    if self._require(session, "plan"):
                        self._send_json(app.run_plan(payload))
                elif path == "/api/compare":
                    if self._require(session, "compare"):
                        self._send_json(app.run_compare(payload))
                elif path == "/api/decisions":
                    if self._require(session, "decisions"):
                        self._send_json(app.save_decisions(payload, session), HTTPStatus.CREATED)
                elif path == "/api/transfers":
                    if self._require(session, "transfers"):
                        self._send_json(app.save_transfers(payload, session), HTTPStatus.CREATED)
                elif path == "/api/policy":
                    if self._require(session, "policy_write"):
                        self._send_json({"policy": app.set_policy(payload, session)}, HTTPStatus.CREATED)
                else:
                    self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
            except (MMSError, ValueError, KeyError, json.JSONDecodeError) as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

    return ThreadingHTTPServer((host, int(port)), Handler)


DEMO_USERS = Path(__file__).resolve().parents[3] / "config" / "mms-users.demo.json"


def serve(host="127.0.0.1", port=8502, ui_dir=None):
    """Start the Explainable DSS web server using MMS environment variables.

    MMS_USERS_PATH      users JSON (inventory-mms add-user); defaults to the demo accounts
    MMS_SECRET_KEY      signs session cookies; a random key logs everyone out on restart
    MMS_EVALUATION_PATH backtest JSON (inventory-mms backtest > file)
    MMS_SIMULATION_PATH policy replay JSON (inventory-mms simulate-policy > file)
    """
    from .service import MMSService

    service = MMSService.from_env()
    db_path = Path(os.getenv("MMS_DECISIONS_PATH", "reports/mms-decisions.sqlite"))
    db_path.parent.mkdir(parents=True, exist_ok=True)
    users_path = os.getenv("MMS_USERS_PATH")
    if not users_path:
        users_path = DEMO_USERS
        print(f"Chưa đặt MMS_USERS_PATH: đang dùng tài khoản demo trong {DEMO_USERS}", flush=True)
    server = create_server(service, DecisionStore(db_path), UserStore(users_path), ui_dir=ui_dir, host=host,
                           port=port, evaluation_path=os.getenv("MMS_EVALUATION_PATH"),
                           simulation_path=os.getenv("MMS_SIMULATION_PATH"),
                           signer=SessionSigner(os.getenv("MMS_SECRET_KEY")))
    print(f"Pharmacy DSS UI đang chạy tại http://{host}:{port} (Ctrl+C để dừng)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
