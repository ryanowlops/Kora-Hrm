"""Mở rộng 5 hành động 2 bước an toàn cho Kora AI (tuyệt đối KHÔNG xoá dữ liệu).

Mọi hành động:
1. detect_extra_action(user, question, folded): chỉ đọc + dựng thẻ xác nhận (hoặc hỏi bổ sung).
2. execute_extra_action(user, action_type, payload): kiểm tra lại toàn bộ RBAC & nghiệp vụ
   qua service chính của từng module (attendance / documents / shifts / briefing).
"""
from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.errors import ApiError
from app.models import Attendance
from app.models.documents import CertificateRequest

_TZ = ZoneInfo("Asia/Ho_Chi_Minh")

_ACTION_EXCLUDES = (
    "quy trinh", "lam sao", "nhu the nao", "chinh sach",
    "quy dinh", "quy che", "thong ke", "bao cao cham cong",
    "ai chua", "bao nhieu", "danh sach",
)

_CHECKIN_TRIGGERS = (
    "cham cong vao", "check in", "check-in", "checkin", "diem danh vao",
)
_CHECKOUT_TRIGGERS = (
    "cham cong ra", "check out", "check-out", "checkout", "diem danh ra",
)
_CERT_TRIGGERS = (
    "xin giay xac nhan", "cap giay xac nhan", "lam giay xac nhan",
    "tao yeu cau giay xac nhan", "giay xac nhan cong tac", "giay xac nhan luong",
)
_CORRECTION_TRIGGERS = (
    "giai trinh cham cong", "don giai trinh", "bo sung cham cong",
    "quen cham cong", "sua gio cham cong",
)
_BRIEFING_TRIGGERS = (
    "tao bao cao dieu hanh", "lap bao cao dieu hanh",
    "tao briefing", "sinh bao cao dieu hanh",
)

_PURPOSE_RE = re.compile(
    r"(?:mục\s*đích|muc\s*dich|để|de|lý\s*do|ly\s*do|vì|vi)\b\s*[:\-]?\s*(.+)$",
    re.IGNORECASE,
)
_TIME_IN_RE = re.compile(r"(?:vao|in|den)\s*(\d{1,2})[:h](\d{2})", re.IGNORECASE)
_TIME_OUT_RE = re.compile(r"(?:ra|out|ve)\s*(\d{1,2})[:h](\d{2})", re.IGNORECASE)


def _now_ict() -> datetime:
    return datetime.now(_TZ).replace(tzinfo=None)


def _parse_hhmm(raw: str | None) -> time | None:
    if not raw:
        return None
    text = str(raw).strip()
    m = re.match(r"^(\d{1,2})[:h](\d{2})$", text)
    if not m:
        return None
    h, mn = int(m.group(1)), int(m.group(2))
    if not (0 <= h <= 23 and 0 <= mn <= 59):
        return None
    return time(h, mn)


def _detect_check_in(user, _question: str, _folded: str) -> dict:
    from app.blueprints.chat import actions as act
    from app.blueprints.chat import tools as base

    employee = base._employee_of(user)
    if employee is None:
        return {"answer": act._NO_PROFILE_TEXT, "action": None}

    now = _now_ict()
    today = now.date()
    rec = Attendance.query.filter_by(employee_id=employee.id, work_date=today).first()
    if rec is not None and rec.check_in_at is not None:
        return {
            "answer": (
                f"Hôm nay ({base._fmt_date(today)}) bạn đã check-in lúc "
                f"**{rec.check_in_at.strftime('%H:%M')}** rồi nhé."
            ),
            "action": None,
        }
    if rec is not None and rec.status == "on_leave":
        return {
            "answer": "Hôm nay bạn đang trong ngày nghỉ phép đã duyệt nên không cần check-in.",
            "action": None,
        }

    return {
        "answer": (
            "Mình đã chuẩn bị thao tác **Chấm công vào (Check-in)** cho bạn. "
            "Bấm “Xác nhận thực hiện” bên dưới để ghi nhận giờ vào theo đồng hồ máy chủ nhé."
        ),
        "action": {
            "type": "check_in",
            "title": "Chấm công vào (Check-in)",
            "summary": f"Ghi nhận check-in hôm nay ({base._fmt_date(today)}) cho {employee.full_name}.",
            "details": [
                {"label": "Nhân viên", "value": f"{employee.full_name} ({employee.code})"},
                {"label": "Ngày công", "value": act._fmt_date_full(today)},
                {"label": "Giờ dự kiến", "value": f"{now.strftime('%H:%M')} (GMT+7)"},
            ],
            "payload": {"work_date": today.isoformat()},
        },
    }


def _detect_check_out(user, _question: str, _folded: str) -> dict:
    from app.blueprints.chat import actions as act
    from app.blueprints.chat import tools as base

    employee = base._employee_of(user)
    if employee is None:
        return {"answer": act._NO_PROFILE_TEXT, "action": None}

    now = _now_ict()
    today = now.date()
    rec = Attendance.query.filter_by(employee_id=employee.id, work_date=today).first()
    if rec is None or rec.check_in_at is None:
        return {
            "answer": (
                "Hôm nay bạn chưa chấm công vào nên chưa thể check-out. "
                "Bạn có thể nhắn **“Chấm công vào giúp tôi”** trước nhé."
            ),
            "action": None,
        }
    if rec.check_out_at is not None:
        return {
            "answer": (
                f"Hôm nay bạn đã check-out lúc **{rec.check_out_at.strftime('%H:%M')}** rồi nhé."
            ),
            "action": None,
        }

    return {
        "answer": (
            "Mình đã chuẩn bị thao tác **Chấm công ra (Check-out)** cho bạn. "
            "Bấm “Xác nhận thực hiện” bên dưới để chốt giờ tan làm nhé."
        ),
        "action": {
            "type": "check_out",
            "title": "Chấm công ra (Check-out)",
            "summary": f"Chốt giờ ra hôm nay ({base._fmt_date(today)}) cho {employee.full_name}.",
            "details": [
                {"label": "Nhân viên", "value": f"{employee.full_name} ({employee.code})"},
                {"label": "Giờ vào hôm nay", "value": rec.check_in_at.strftime("%H:%M")},
                {"label": "Giờ ra dự kiến", "value": f"{now.strftime('%H:%M')} (GMT+7)"},
            ],
            "payload": {"work_date": today.isoformat()},
        },
    }


def _detect_create_certificate(user, question: str, folded: str) -> dict:
    from app.blueprints.chat import actions as act
    from app.blueprints.chat import tools as base

    employee = base._employee_of(user)
    if employee is None:
        return {"answer": act._NO_PROFILE_TEXT, "action": None}

    is_salary = "luong" in folded or "thu nhap" in folded
    cert_type = CertificateRequest.TYPE_SALARY if is_salary else CertificateRequest.TYPE_EMPLOYMENT
    cert_label = "Giấy xác nhận thu nhập / lương" if is_salary else "Giấy xác nhận công tác"

    m = _PURPOSE_RE.search(question or "")
    purpose = m.group(1).strip().rstrip("。.!").strip()[:240] if m else ""
    if not purpose:
        return {
            "answer": (
                f"Mình sẵn sàng gửi yêu cầu **{cert_label}** cho HR. "
                "Bạn cho mình biết mục đích sử dụng nhé (ví dụ: *“xin giấy xác nhận công tác để làm visa du lịch”* "
                "hoặc *“xin giấy xác nhận lương để mở thẻ tín dụng”*)."
            ),
            "action": None,
        }

    return {
        "answer": (
            f"Mình đã soạn yêu cầu **{cert_label}**. Bạn kiểm tra lại thẻ bên dưới rồi bấm "
            "“Xác nhận thực hiện” để gửi phòng HR duyệt nhé."
        ),
        "action": {
            "type": "create_certificate",
            "title": f"Yêu cầu {cert_label}",
            "summary": f"{cert_label} cho {employee.full_name} — mục đích: {purpose}",
            "details": [
                {"label": "Người yêu cầu", "value": f"{employee.full_name} ({employee.code})"},
                {"label": "Loại giấy", "value": cert_label},
                {"label": "Mục đích", "value": purpose},
            ],
            "payload": {
                "cert_type": cert_type,
                "purpose": purpose,
            },
        },
    }


def _detect_create_correction(user, question: str, folded: str) -> dict:
    from app.blueprints.chat import actions as act
    from app.blueprints.chat import tools as base

    employee = base._employee_of(user)
    if employee is None:
        return {"answer": act._NO_PROFILE_TEXT, "action": None}

    dates = act._extract_dates(folded)
    if not dates and "hom qua" in folded:
        dates = [base._today() - timedelta(days=1)]
    if not dates:
        return {
            "answer": (
                "Mình sẵn sàng soạn **đơn giải trình chấm công** cho bạn. "
                "Bạn cho mình biết ngày cần giải trình, giờ vào/ra và lý do nhé — ví dụ: "
                "*“giải trình chấm công ngày 28/12 vào 08:30 ra 17:30 vì quên bấm máy”*."
            ),
            "action": None,
        }
    work_date = dates[0]
    m_in = _TIME_IN_RE.search(folded)
    m_out = _TIME_OUT_RE.search(folded)
    req_in = f"{int(m_in.group(1)):02d}:{m_in.group(2)}" if m_in else None
    req_out = f"{int(m_out.group(1)):02d}:{m_out.group(2)}" if m_out else None
    reason = act._extract_reason(question)

    if not reason:
        return {
            "answer": (
                f"Mình đã ghi nhận ngày giải trình **{act._fmt_date_full(work_date)}**"
                + (f" (vào {req_in}" + (f", ra {req_out})" if req_out else ")") if req_in else "")
                + ". Bạn nhắn thêm lý do giải trình giúp mình nhé (ví dụ: *“vì đi gặp khách hàng ngoài văn phòng”*)."
            ),
            "action": None,
        }

    details = [
        {"label": "Nhân viên", "value": f"{employee.full_name} ({employee.code})"},
        {"label": "Ngày giải trình", "value": act._fmt_date_full(work_date)},
    ]
    if req_in:
        details.append({"label": "Giờ vào đề xuất", "value": req_in})
    if req_out:
        details.append({"label": "Giờ ra đề xuất", "value": req_out})
    details.append({"label": "Lý do", "value": reason})

    return {
        "answer": (
            "Mình đã soạn sẵn **đơn giải trình chấm công**. Bạn kiểm tra thông tin bên dưới "
            "rồi bấm “Xác nhận thực hiện” để gửi quản lý duyệt nhé."
        ),
        "action": {
            "type": "create_correction",
            "title": "Gửi giải trình chấm công",
            "summary": f"Giải trình ngày {base._fmt_date(work_date)} — lý do: {reason}",
            "details": details,
            "payload": {
                "work_date": work_date.isoformat(),
                "requested_check_in": req_in,
                "requested_check_out": req_out,
                "reason": reason,
            },
        },
    }


def _detect_generate_briefing(user, _question: str, folded: str) -> dict:
    from app.blueprints.chat import actions as act
    from app.blueprints.chat import tools as base

    role = getattr(user, "role", "employee")
    if role not in ("admin", "hr"):
        return {
            "answer": "Chỉ phòng HR và Quản trị viên mới có quyền tạo Báo cáo điều hành toàn công ty.",
            "action": None,
        }
    period = "week" if "tuan" in folded else "month"
    dates = act._extract_dates(folded)
    ref_date = dates[0] if dates else base._today()
    period_label = "Theo tuần" if period == "week" else "Theo tháng"

    return {
        "answer": (
            f"Mình sẵn sàng tổng hợp số liệu toàn công ty và tạo **Báo cáo điều hành ({period_label})**. "
            "Bấm “Xác nhận thực hiện” bên dưới để khởi tạo và lưu vào trang Báo cáo điều hành nhé."
        ),
        "action": {
            "type": "generate_briefing",
            "title": "Tạo báo cáo điều hành AI",
            "summary": f"Tổng hợp số liệu & soạn báo cáo {period_label.lower()} (ngày neo {base._fmt_date(ref_date)}).",
            "details": [
                {"label": "Kỳ báo cáo", "value": period_label},
                {"label": "Ngày neo kỳ", "value": act._fmt_date_full(ref_date)},
                {"label": "Phạm vi", "value": "Toàn công ty (lưu vào /briefing)"},
            ],
            "payload": {
                "period": period,
                "ref_date": ref_date.isoformat(),
            },
        },
    }


def detect_extra_action(user, question: str, folded: str) -> dict | None:
    if any(ex in folded for ex in _ACTION_EXCLUDES):
        return None
    if any(t in folded for t in _BRIEFING_TRIGGERS):
        return _detect_generate_briefing(user, question, folded)
    if any(t in folded for t in _CORRECTION_TRIGGERS):
        return _detect_create_correction(user, question, folded)
    if any(t in folded for t in _CERT_TRIGGERS):
        return _detect_create_certificate(user, question, folded)
    if any(t in folded for t in _CHECKIN_TRIGGERS):
        return _detect_check_in(user, question, folded)
    if any(t in folded for t in _CHECKOUT_TRIGGERS):
        return _detect_check_out(user, question, folded)
    return None


# ---------------------------------------------------------------------------
# Execute 5 hành động mới
# ---------------------------------------------------------------------------

def execute_extra_action(user, action_type: str, payload: dict) -> dict | None:
    from app.blueprints.chat import actions as act
    from app.blueprints.chat import tools as base

    if action_type == "check_in":
        from app.blueprints.attendance import services as att_services

        rec = act._call_service(att_services.check_in)
        status_vi = "Đi muộn" if rec.status == "late" else "Đúng giờ"
        in_str = rec.check_in_at.strftime("%H:%M") if rec.check_in_at else "—"
        return {
            "result_text": (
                f"Đã chấm công vào thành công lúc **{in_str}** ngày {base._fmt_date(rec.work_date)} "
                f"(trạng thái: **{status_vi}**). Chúc bạn một ngày làm việc hiệu quả!"
            ),
            "attendance_id": rec.id,
        }

    if action_type == "check_out":
        from app.blueprints.attendance import services as att_services

        rec = act._call_service(att_services.check_out)
        out_str = rec.check_out_at.strftime("%H:%M") if rec.check_out_at else "—"
        return {
            "result_text": (
                f"Đã chấm công ra thành công lúc **{out_str}** ngày {base._fmt_date(rec.work_date)}. "
                "Hẹn gặp lại bạn vào ngày làm việc tiếp theo!"
            ),
            "attendance_id": rec.id,
        }

    if action_type == "create_certificate":
        from app.blueprints.documents import services as doc_services

        cert_type = (payload.get("cert_type") or "employment").strip()
        if cert_type not in CertificateRequest.CERT_TYPES:
            raise ApiError(
                400, "VALIDATION_ERROR", "Loại giấy xác nhận không hợp lệ.",
                [{"field": "cert_type", "message": "Chỉ hỗ trợ employment hoặc salary."}],
            )
        purpose = (payload.get("purpose") or "").strip()
        if not purpose or len(purpose) > 500:
            raise ApiError(
                400, "VALIDATION_ERROR", "Mục đích xin giấy xác nhận là bắt buộc.",
                [{"field": "purpose", "message": "Mục đích không hợp lệ."}],
            )
        req = act._call_service(doc_services.create_certificate, user, {
            "cert_type": cert_type,
            "purpose": purpose,
        })
        label = "thu nhập / lương" if cert_type == "salary" else "công tác"
        return {
            "result_text": (
                f"Đã gửi yêu cầu **Giấy xác nhận {label}** (mã #{req.id}) tới phòng HR. "
                "Bạn có thể theo dõi trạng thái và tải bản cấp tại trang Hồ sơ & Giấy tờ."
            ),
            "certificate_request_id": req.id,
        }

    if action_type == "create_correction":
        from app.blueprints.shifts import services as shifts_services

        work_date = act._parse_iso_date(payload.get("work_date"), "work_date")
        reason = (payload.get("reason") or "").strip()
        if not reason:
            raise ApiError(
                400, "VALIDATION_ERROR", "Lý do giải trình chấm công là bắt buộc.",
                [{"field": "reason", "message": "Lý do không được để trống."}],
            )
        t_in = _parse_hhmm(payload.get("requested_check_in"))
        t_out = _parse_hhmm(payload.get("requested_check_out"))
        cleaned = {
            "work_date": work_date,
            "requested_check_in": datetime.combine(work_date, t_in) if t_in else None,
            "requested_check_out": datetime.combine(work_date, t_out) if t_out else None,
            "reason": reason,
        }
        created = act._call_service(shifts_services.create_correction, user, cleaned)
        return {
            "result_text": (
                f"Đã gửi đơn giải trình chấm công ngày {base._fmt_date(created.work_date)} "
                "(trạng thái chờ quản lý duyệt). Bạn theo dõi thêm tại trang Ca làm việc nhé."
            ),
            "correction_id": created.id,
        }

    if action_type == "generate_briefing":
        role = getattr(user, "role", "employee")
        if role not in ("admin", "hr"):
            raise ApiError(403, "FORBIDDEN", "Chỉ HR và Admin mới có quyền tạo báo cáo điều hành.")
        from app.blueprints.briefing import services as briefing_services

        period = (payload.get("period") or "month").strip()
        if period not in ("week", "month"):
            period = "month"
        ref_date = (
            act._parse_iso_date(payload.get("ref_date"), "ref_date")
            if payload.get("ref_date")
            else base._today()
        )
        briefing = act._call_service(briefing_services.generate_briefing, user, period, ref_date)
        p_start, p_end = briefing_services.period_window(briefing.period, briefing.ref_date)
        preview = (briefing.prose or "").strip()
        if len(preview) > 360:
            preview = preview[:357] + "..."
        period_vi = "tuần" if period == "week" else "tháng"
        return {
            "result_text": (
                f"Đã tạo và lưu **Báo cáo điều hành {period_vi}** "
                f"({base._fmt_date(p_start)} – {base._fmt_date(p_end)}).\n\n"
                f"{preview}\n\n"
                "Xem bản đầy đủ và bảng số liệu gốc tại trang Báo cáo điều hành (/briefing)."
            ),
            "briefing_id": briefing.id,
        }

    return None
