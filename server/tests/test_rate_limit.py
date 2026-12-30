"""Rate limit: health/root exempt, quota theo user, login vẫn chặt.

Bug live 30/12/2026: dashboard admin báo "Không tải được số liệu tổng
quan" vì trần mặc định 600/giờ khoá theo IP bị cạn (chung NAT + tải
song song + polling). Nay mặc định 3000/giờ khoá theo JWT identity
(chưa đăng nhập theo IP), health + root exempt, limit riêng của login
giữ nguyên.
"""

import pytest
from flask_jwt_extended import create_access_token

from app import create_app
from app.config import TestingConfig
from app.extensions import db
from tests.conftest import auth_headers, make_user


@pytest.fixture()
def limited_app():
    """App test với rate limit BẬT và trần mặc định nhỏ để chạm nhanh."""
    old_enabled = TestingConfig.RATELIMIT_ENABLED
    old_default = getattr(TestingConfig, "RATELIMIT_DEFAULT", None)
    TestingConfig.RATELIMIT_ENABLED = True
    TestingConfig.RATELIMIT_DEFAULT = "3 per hour"
    application = create_app("testing")
    with application.app_context():
        db.create_all()
        yield application
        db.session.remove()
        db.drop_all()
    TestingConfig.RATELIMIT_ENABLED = old_enabled
    if old_default is None:
        del TestingConfig.RATELIMIT_DEFAULT
    else:
        TestingConfig.RATELIMIT_DEFAULT = old_default


def test_health_and_root_never_rate_limited(limited_app):
    client = limited_app.test_client()
    for _ in range(10):
        assert client.get("/api/v1/health").status_code == 200
        assert client.get("/").status_code == 200


def test_authenticated_quota_is_per_user_not_per_ip(limited_app):
    session = db.session
    user_a = make_user(session, "a@hrm.local", "Admin@123", "admin")
    user_b = make_user(session, "b@hrm.local", "Admin@123", "admin")
    token_a = create_access_token(identity=str(user_a.id))
    token_b = create_access_token(identity=str(user_b.id))
    client = limited_app.test_client()

    codes_a = [
        client.get("/api/v1/stats/overview", headers=auth_headers(token_a)).status_code
        for _ in range(4)
    ]
    assert codes_a[:3] == [200, 200, 200]
    assert codes_a[3] == 429

    # Cùng IP nhưng user khác: quota riêng, không bị vạ lây.
    resp_b = client.get("/api/v1/stats/overview", headers=auth_headers(token_b))
    assert resp_b.status_code == 200


def test_login_limit_stays_strict():
    old_enabled = TestingConfig.RATELIMIT_ENABLED
    old_default = getattr(TestingConfig, "RATELIMIT_DEFAULT", None)
    TestingConfig.RATELIMIT_ENABLED = True
    # Trần mặc định cao để chỉ limit riêng của login (10/phút) là cái chạm.
    TestingConfig.RATELIMIT_DEFAULT = "1000 per hour"
    application = create_app("testing")
    try:
        with application.app_context():
            db.create_all()
            client = application.test_client()
            codes = [
                client.post(
                    "/api/v1/auth/login",
                    json={"email": "khong-ton-tai@hrm.local", "password": "sai"},
                ).status_code
                for _ in range(11)
            ]
            assert codes[:10] == [401] * 10
            assert codes[10] == 429
            db.session.remove()
            db.drop_all()
    finally:
        TestingConfig.RATELIMIT_ENABLED = old_enabled
        if old_default is None:
            del TestingConfig.RATELIMIT_DEFAULT
        else:
            TestingConfig.RATELIMIT_DEFAULT = old_default
