"""Giảm đốt Neon compute: health không chạm DB, cache stats, seed gate."""
from sqlalchemy import event

from app.extensions import db


def _count_queries(app, fn):
    n = [0]
    def inc(*a):
        n[0] += 1
    with app.app_context():
        event.listen(db.engine, "before_cursor_execute", inc)
        try:
            result = fn()
        finally:
            event.remove(db.engine, "before_cursor_execute", inc)
    return result, n[0]


def test_health_khong_cham_db(app, client):
    resp, n = _count_queries(app, lambda: client.get("/api/v1/health"))
    assert resp.status_code == 200
    assert n == 0, f"health phải 0 query, thực tế {n}"


def test_health_db_1_cache_ket_qua(app, client):
    r1, n1 = _count_queries(app, lambda: client.get("/api/v1/health?db=1"))
    r2, n2 = _count_queries(app, lambda: client.get("/api/v1/health?db=1"))
    assert r1.get_json()["db"] == "ok" and r2.get_json()["db"] == "ok"
    assert n1 <= 1 and n2 == 0


def test_pool_nho_cho_neon_autosuspend():
    from app.config import Config
    opts = Config.SQLALCHEMY_ENGINE_OPTIONS
    assert opts["pool_size"] <= 2 and opts["max_overflow"] <= 3
    assert opts["pool_pre_ping"] is True


def test_http_cache_ttl_va_stats_today():
    from app import http_cache
    assert http_cache._TTL_SECONDS >= 60
    assert http_cache._cacheable_path("/api/v1/stats/today")
    assert http_cache._cacheable_path("/api/v1/stats/overview")
