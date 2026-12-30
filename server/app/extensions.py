"""Khởi tạo tập trung các Flask extensions (kiến trúc B3.1).

Các extension được tạo ở đây (chưa gắn app) và gọi `init_app` trong
`create_app()` — tránh import vòng giữa app factory và các module.
"""
from flask_jwt_extended import JWTManager
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()
migrate = Migrate()
jwt = JWTManager()


def user_or_ip_key() -> str:
    """Khoá rate-limit: ưu tiên danh tính JWT, chưa đăng nhập thì theo IP.

    Khoá theo IP khiến cả công ty (chung NAT) chia nhau một hạn mức —
    dashboard tải nhiều endpoint song song + polling là cạn quota giờ,
    người dùng thật bị 429 oan (bug live 30/12/2026). Khoá theo user id
    khi đã đăng nhập: mỗi tài khoản một hạn mức riêng, một tài khoản nội
    bộ cũng không đốt hết quota qua nhiều IP. Endpoint công khai (login,
    nộp CV) chưa có JWT nên vẫn khoá theo IP như cũ.
    """
    try:
        from flask_jwt_extended import get_jwt_identity, verify_jwt_in_request

        verify_jwt_in_request(optional=True)
        identity = get_jwt_identity()
        if identity:
            return f"user:{identity}"
    except Exception:
        pass
    return f"ip:{get_remote_address()}"


# Giới hạn mặc định lấy từ config RATELIMIT_DEFAULT khi init_app, khoá
# theo user_or_ip_key; các endpoint nhạy cảm (login, apply CV, gọi AI)
# gắn @limiter.limit riêng chặt hơn. Health + root exempt hoàn toàn.
limiter = Limiter(key_func=user_or_ip_key)
