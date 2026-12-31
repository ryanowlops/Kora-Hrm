"""Health check nhẹ — KHÔNG chạm DB mặc định.

Neon free tính compute theo thời gian compute thức; SELECT 1 mỗi lần
Render ping giữ DB không bao giờ autosuspend và đốt CU-hours. Health
mặc định chỉ chứng minh process sống. Kiểm tra DB thật: GET
/api/v1/health?db=1 (kết quả cache 10 phút trong bộ nhớ).
"""
import threading
import time

from flask import Blueprint, jsonify, request
from sqlalchemy import text

from .extensions import db, limiter

bp = Blueprint("health", __name__, url_prefix="/api/v1")
_lock = threading.Lock()
_cached = {"at": 0.0, "status": "unknown"}
_TTL = 600


@bp.get("/health")
@limiter.exempt
def health():
    if request.args.get("db") != "1":
        return jsonify({"status": "ok", "service": "hrm-ai-api",
                        "db": _cached["status"]})
    now = time.monotonic()
    with _lock:
        if now - _cached["at"] < _TTL and _cached["status"] != "unknown":
            return jsonify({"status": "ok", "service": "hrm-ai-api",
                            "db": _cached["status"]})
    try:
        db.session.execute(text("SELECT 1"))
        status = "ok"
    except Exception:
        db.session.rollback()
        status = "down"
    with _lock:
        _cached.update(at=now, status=status)
    return jsonify({"status": "ok", "service": "hrm-ai-api", "db": status})
