"""Hệ thống phân quyền chi tiết theo từng quyền lẻ (Granular RBAC Permission Matrix).

- Lưu cấu hình bền vững trong bảng `settings` (key = "rbac.permissions") — không cần migration.
- Cache trong RAM theo (db_uri, app_id) để không tốn thêm câu SQL trên mỗi request.
- Admin luôn giữ quyền `system.admin` để tránh tự khoá chính mình khỏi trang quản trị.
"""
from __future__ import annotations

import threading
from copy import deepcopy

from flask import current_app

from app.extensions import db
from app.models.misc import AuditLog, Setting

SETTING_KEY = "rbac.permissions"

ROLES_META = [
    {"key": "admin", "label": "Quản trị viên", "locked": True},
    {"key": "hr", "label": "Nhân sự (HR)", "locked": False},
    {"key": "manager", "label": "Trưởng phòng", "locked": False},
    {"key": "employee", "label": "Nhân viên", "locked": False},
]

PERMISSION_CATALOG = [
    # 1. Nhân sự & Tổ chức
    {"key": "employees.view_all", "group": "Nhân sự & Tổ chức", "label": "Xem danh sách nhân sự theo phạm vi"},
    {"key": "employees.manage", "group": "Nhân sự & Tổ chức", "label": "Thêm / cập nhật hồ sơ nhân sự"},
    {"key": "org.manage", "group": "Nhân sự & Tổ chức", "label": "Quản lý phòng ban & sơ đồ tổ chức"},
    {"key": "contracts.view", "group": "Nhân sự & Tổ chức", "label": "Theo dõi hợp đồng & cảnh báo hết hạn"},
    # 2. Chấm công, Nghỉ phép & Lương
    {"key": "leave.approve", "group": "Chấm công, Nghỉ phép & Lương", "label": "Duyệt đơn nghỉ phép"},
    {"key": "leave.cancel_approved", "group": "Chấm công, Nghỉ phép & Lương", "label": "Hủy đơn đã duyệt & chốt phép năm"},
    {"key": "attendance.reports", "group": "Chấm công, Nghỉ phép & Lương", "label": "Xem báo cáo chấm công phạm vi"},
    {"key": "payroll.manage", "group": "Chấm công, Nghỉ phép & Lương", "label": "Quản lý & chốt bảng lương"},
    # 3. Tuyển dụng & Điều hành
    {"key": "recruitment.manage", "group": "Tuyển dụng & Điều hành", "label": "Quản lý tin tuyển dụng & ứng viên"},
    {"key": "attrition.view", "group": "Tuyển dụng & Điều hành", "label": "Phân tích rủi ro nghỉ việc (AI)"},
    {"key": "briefing.generate", "group": "Tuyển dụng & Điều hành", "label": "Tạo báo cáo điều hành tháng"},
    {"key": "announcements.publish", "group": "Tuyển dụng & Điều hành", "label": "Đăng thông báo toàn công ty"},
    # 4. Kora AI Agent & Dữ liệu
    {"key": "ai.chat", "group": "Kora AI Agent & Dữ liệu", "label": "Trò chuyện & tra cứu cùng Kora AI"},
    {"key": "ai.multi_step", "group": "Kora AI Agent & Dữ liệu", "label": "Chạy lập kế hoạch đa bước (Multi-Step Agent)"},
    {"key": "ai.export_files", "group": "Kora AI Agent & Dữ liệu", "label": "Xuất file báo cáo (Excel / CSV / Word / PDF)"},
    {"key": "ai.execute_actions", "group": "Kora AI Agent & Dữ liệu", "label": "Thực thi thao tác 2 bước qua Kora AI"},
    {"key": "kb.manage", "group": "Kora AI Agent & Dữ liệu", "label": "Quản lý tài liệu kho tri thức RAG"},
    {"key": "system.admin", "group": "Kora AI Agent & Dữ liệu", "label": "Quản trị tài khoản & ma trận phân quyền"},
]

ALL_PERMISSION_KEYS = {p["key"] for p in PERMISSION_CATALOG}

DEFAULT_MATRIX: dict[str, list[str]] = {
    "admin": [p["key"] for p in PERMISSION_CATALOG],
    "hr": [
        "employees.view_all", "employees.manage", "org.manage", "contracts.view",
        "leave.approve", "leave.cancel_approved", "attendance.reports", "payroll.manage",
        "recruitment.manage", "attrition.view", "briefing.generate", "announcements.publish",
        "ai.chat", "ai.multi_step", "ai.export_files", "ai.execute_actions", "kb.manage",
    ],
    "manager": [
        "employees.view_all", "contracts.view",
        "leave.approve", "attendance.reports",
        "recruitment.manage", "attrition.view",
        "ai.chat", "ai.multi_step", "ai.export_files", "ai.execute_actions",
    ],
    "employee": [
        "ai.chat", "ai.multi_step", "ai.export_files", "ai.execute_actions",
    ],
}

_LOCK = threading.Lock()
_CACHE: dict[tuple, dict[str, list[str]]] = {}


def _cache_key() -> tuple:
    app_obj = current_app._get_current_object()
    return (app_obj.config.get("SQLALCHEMY_DATABASE_URI", ""), id(app_obj))


def invalidate_permission_cache() -> None:
    with _LOCK:
        _CACHE.clear()


def _normalize_matrix(raw: dict | None) -> dict[str, list[str]]:
    base = deepcopy(DEFAULT_MATRIX)
    if not isinstance(raw, dict):
        return base
    for role in ("hr", "manager", "employee"):
        if role in raw and isinstance(raw[role], list):
            base[role] = sorted({str(k) for k in raw[role] if str(k) in ALL_PERMISSION_KEYS and str(k) != "system.admin"})
    # Admin luôn giữ toàn bộ quyền để đảm bảo an toàn vận hành
    base["admin"] = [p["key"] for p in PERMISSION_CATALOG]
    return base


def get_matrix() -> dict[str, list[str]]:
    ck = _cache_key()
    with _LOCK:
        cached = _CACHE.get(ck)
        if cached is not None:
            return deepcopy(cached)
    try:
        stored = Setting.get_value(SETTING_KEY)
    except Exception:
        stored = None
    matrix = _normalize_matrix(stored)
    with _LOCK:
        _CACHE[ck] = deepcopy(matrix)
    return matrix


def save_matrix(raw: dict, actor_user_id: int | None = None, ip: str | None = None) -> dict[str, list[str]]:
    matrix = _normalize_matrix(raw)
    Setting.set_value(SETTING_KEY, matrix)
    db.session.add(
        AuditLog(
            user_id=actor_user_id,
            action="rbac.permissions.update",
            entity_type="setting",
            detail={"roles": {r: len(v) for r, v in matrix.items()}},
            ip_address=ip,
        )
    )
    db.session.commit()
    invalidate_permission_cache()
    return matrix


def reset_matrix(actor_user_id: int | None = None, ip: str | None = None) -> dict[str, list[str]]:
    return save_matrix(deepcopy(DEFAULT_MATRIX), actor_user_id=actor_user_id, ip=ip)


def permissions_of_role(role: str | None) -> list[str]:
    r = (role or "employee").strip().lower()
    matrix = get_matrix()
    return list(matrix.get(r, []))


def has_permission(user, perm_key: str) -> bool:
    if user is None:
        return False
    role = getattr(user, "role", "employee")
    if role == "admin":
        return True
    return perm_key in permissions_of_role(role)
