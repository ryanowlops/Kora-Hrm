"""Action doanh nghiệp qua xác nhận 2 bước (enterprise HR agent).

Mở thêm hành động ghi an toàn theo mẫu Workday/SAP/BambooHR: duyệt/từ chối
đơn tăng ca, giải trình chấm công, đổi ca; tạo kế hoạch onboarding; đánh
dấu đã đọc thông báo. Nguyên tắc như actions.py: detect chỉ ĐỀ XUẤT thẻ
xác nhận (không ghi DB), execute kiểm tra lại toàn bộ quyền + trạng thái
qua service gốc. Audit + idempotency do actions.execute_action bọc ngoài.
"""
from __future__ import annotations

from sqlalchemy.orm import joinedload

from app.blueprints.chat.actions import (
    _employee_of,
    _extract_reason,
    _find_employee_by_mention,
    _fmt_date_full,
    _is_decide_intent,
    _request_matches_employee,
)
from app.blueprints.chat.tools import _fold
from app.errors import ApiError
from app.extensions import db
from app.models import (
    AttendanceCorrection,
    Employee,
    Notification,
    OnboardingPlan,
    OvertimeRequest,
    ShiftSwapRequest,
)


def _role(user) -> str:
    return getattr(user, "role", "employee") or "employee"


def _pending_two_level(user, model):
    """Đơn 2 cấp đang chờ đúng cấp của người hỏi (manager: pending trong
    phạm vi; hr/admin: manager_approved toàn công ty)."""
    role = _role(user)
    if role in ("hr", "admin"):
        return (model.query.options(joinedload(model.employee))
                .filter(model.status == model.STATUS_MANAGER_APPROVED)
                .order_by(model.id).all())
    if role == "manager":
        from app.blueprints.chat.tools import _scoped_employee_ids
        ids, _, _ = _scoped_employee_ids(user)
        if not ids:
            return []
        return (model.query.options(joinedload(model.employee))
                .filter(model.status == model.STATUS_PENDING,
                        model.employee_id.in_(ids))
                .order_by(model.id).all())
    return []


def _pick_one(user, question, folded, candidates, label, line_fn):
    """Chọn đúng 1 đơn theo tên nhắc tới; mơ hồ -> hỏi lại, không đoán."""
    named = [c for c in candidates
             if _request_matches_employee(c, question, folded)]
    if not named:
        mentioned, _amb = _find_employee_by_mention(question)
        if mentioned is not None and candidates:
            return None, {
                "answer": (f"Không có đơn {label} nào đang chờ bạn duyệt của "
                           f"{mentioned.full_name}. Bạn kiểm tra lại tên giúp mình nhé."),
                "action": None,
            }
    pool = named or candidates
    if not pool:
        return None, {"answer": f"Hiện không có đơn {label} nào đang chờ bạn duyệt.",
                      "action": None}
    if len(pool) > 1:
        lines = [f"Có {len(pool)} đơn {label} đang chờ bạn duyệt — bạn muốn xử lý đơn nào?"]
        lines.extend(line_fn(c) for c in pool[:10])
        lines.append("Bạn nhắn rõ tên người gửi đơn để mình soạn thẻ xác nhận đúng đơn nhé.")
        return None, {"answer": "\n".join(lines), "action": None}
    return pool[0], None


def _decision(folded, question, label, requester_name):
    is_reject = any(k in folded for k in ("tu choi", "khong duyet", "khong dong y"))
    note = _extract_reason(question) if is_reject else ""
    if is_reject and not note:
        return None, None, {
            "answer": (f"Bạn muốn từ chối đơn {label} của {requester_name} — từ chối "
                       "bắt buộc có lý do. Bạn nhắn thêm lý do giúp mình nhé "
                       "(ví dụ: 'từ chối vì chưa cần tăng ca tuần này')."),
            "action": None,
        }
    return ("reject" if is_reject else "approve"), note, None


def _confirm_answer(verb, label):
    return (f"Mình đã tìm thấy đơn {label} cần xử lý. Bạn kiểm tra thẻ bên dưới "
            f"rồi bấm “Xác nhận thực hiện” để {verb} đơn nhé.")


def _detect_decide_overtime(user, question, folded):
    candidates = _pending_two_level(user, OvertimeRequest)
    picked, reply = _pick_one(
        user, question, folded, candidates, "tăng ca",
        lambda r: f"- {r.employee.full_name}: {_fmt_date_full(r.work_date)}, "
                  f"{r.hours:g} giờ")
    if reply:
        return reply
    name = picked.employee.full_name if picked.employee else "—"
    decision, note, reply = _decision(folded, question, "tăng ca", name)
    if reply:
        return reply
    is_reject = decision == "reject"
    details = [
        {"label": "Người xin tăng ca", "value": name},
        {"label": "Ngày tăng ca", "value": _fmt_date_full(picked.work_date)},
        {"label": "Số giờ", "value": f"{picked.hours:g} giờ"},
        {"label": "Lý do", "value": picked.reason or "—"},
        {"label": "Quyết định", "value": "Từ chối" if is_reject else "Duyệt"},
    ]
    if note:
        details.append({"label": "Ghi chú", "value": note})
    return {
        "answer": _confirm_answer("từ chối" if is_reject else "duyệt", "tăng ca"),
        "action": {
            "type": "decide_overtime",
            "title": "Từ chối đơn tăng ca" if is_reject else "Duyệt đơn tăng ca",
            "summary": f"{'Từ chối' if is_reject else 'Duyệt'} đơn tăng ca "
                       f"{picked.hours:g} giờ ngày {_fmt_date_full(picked.work_date)} của {name}.",
            "details": details,
            "payload": {"request_id": picked.id, "decision": decision,
                        "note": note or None},
        },
    }


def _detect_decide_correction(user, question, folded):
    candidates = _pending_two_level(user, AttendanceCorrection)
    picked, reply = _pick_one(
        user, question, folded, candidates, "giải trình chấm công",
        lambda r: f"- {r.employee.full_name}: {_fmt_date_full(r.work_date)}")
    if reply:
        return reply
    name = picked.employee.full_name if picked.employee else "—"
    decision, note, reply = _decision(folded, question, "giải trình", name)
    if reply:
        return reply
    is_reject = decision == "reject"
    details = [
        {"label": "Người giải trình", "value": name},
        {"label": "Ngày chấm công", "value": _fmt_date_full(picked.work_date)},
        {"label": "Lý do", "value": picked.reason or "—"},
        {"label": "Quyết định", "value": "Từ chối" if is_reject else "Duyệt"},
    ]
    if note:
        details.append({"label": "Ghi chú", "value": note})
    return {
        "answer": _confirm_answer("từ chối" if is_reject else "duyệt", "giải trình"),
        "action": {
            "type": "decide_correction",
            "title": "Từ chối giải trình chấm công" if is_reject else "Duyệt giải trình chấm công",
            "summary": f"{'Từ chối' if is_reject else 'Duyệt'} giải trình chấm công "
                       f"ngày {_fmt_date_full(picked.work_date)} của {name}.",
            "details": details,
            "payload": {"request_id": picked.id, "decision": decision,
                        "note": note or None},
        },
    }


def _detect_decide_swap(user, question, folded):
    role = _role(user)
    if role not in ("manager", "hr", "admin"):
        return {"answer": "Bạn không có quyền duyệt đơn đổi ca. "
                          "Hãy nhờ quản lý phòng hoặc HR xử lý nhé.", "action": None}
    candidates = (ShiftSwapRequest.query
                  .options(joinedload(ShiftSwapRequest.requester),
                           joinedload(ShiftSwapRequest.target))
                  .filter(ShiftSwapRequest.status == ShiftSwapRequest.STATUS_PENDING)
                  .order_by(ShiftSwapRequest.id).all())
    if role == "manager":
        from app.blueprints.chat.tools import _scoped_employee_ids
        ids, _, _ = _scoped_employee_ids(user)
        id_set = set(ids or [])
        candidates = [c for c in candidates
                      if c.requester_id in id_set or c.target_id in id_set]
    # _request_matches_employee đọc .employee; gắn tạm requester để tái dùng.
    for c in candidates:
        c.employee = c.requester
    picked, reply = _pick_one(
        user, question, folded, candidates, "đổi ca",
        lambda r: f"- {r.requester.full_name} ↔ {r.target.full_name}: "
                  f"{_fmt_date_full(r.work_date)}")
    if reply:
        return reply
    req_name = picked.requester.full_name if picked.requester else "—"
    tgt_name = picked.target.full_name if picked.target else "—"
    decision, note, reply = _decision(folded, question, "đổi ca", req_name)
    if reply:
        return reply
    is_reject = decision == "reject"
    details = [
        {"label": "Người xin đổi ca", "value": req_name},
        {"label": "Người đổi cùng", "value": tgt_name},
        {"label": "Ngày đổi ca", "value": _fmt_date_full(picked.work_date)},
        {"label": "Ghi chú đơn", "value": picked.note or "—"},
        {"label": "Quyết định", "value": "Từ chối" if is_reject else "Duyệt"},
    ]
    return {
        "answer": _confirm_answer("từ chối" if is_reject else "duyệt", "đổi ca"),
        "action": {
            "type": "decide_shift_swap",
            "title": "Từ chối đơn đổi ca" if is_reject else "Duyệt đơn đổi ca",
            "summary": f"{'Từ chối' if is_reject else 'Duyệt'} đổi ca giữa {req_name} "
                       f"và {tgt_name} ngày {_fmt_date_full(picked.work_date)}.",
            "details": details,
            "payload": {"request_id": picked.id, "decision": decision,
                        "note": note or None},
        },
    }


def _detect_create_onboarding_plan(user, question, folded):
    if _role(user) not in ("hr", "admin", "manager"):
        return {"answer": "Tạo kế hoạch onboarding là việc của HR/quản lý — "
                          "bạn không có quyền thực hiện.", "action": None}
    target, _ambiguous = _find_employee_by_mention(question)
    if target is None:
        return {"answer": "Bạn muốn tạo kế hoạch onboarding cho nhân viên nào? "
                          "Nhắn rõ họ tên hoặc mã NV giúp mình nhé.", "action": None}
    if _role(user) == "manager":
        from app.blueprints.chat.tools import _scoped_employee_ids
        ids, _, _ = _scoped_employee_ids(user)
        if target.id not in set(ids or []):
            return {"answer": f"{target.full_name} không thuộc phòng bạn quản lý "
                              "nên bạn không tạo được kế hoạch onboarding cho bạn ấy.",
                    "action": None}
    existing = OnboardingPlan.query.filter_by(employee_id=target.id).first()
    if existing is not None:
        return {"answer": f"{target.full_name} đã có kế hoạch onboarding rồi — "
                          "bạn hỏi mình 'tiến độ onboarding' để xem chi tiết nhé.",
                "action": None}
    return {
        "answer": "Mình đã soạn thẻ tạo kế hoạch onboarding. Bạn kiểm tra rồi bấm "
                  "“Xác nhận thực hiện” để sinh kế hoạch từ mẫu chuẩn nhé.",
        "action": {
            "type": "create_onboarding_plan",
            "title": "Tạo kế hoạch onboarding",
            "summary": f"Tạo kế hoạch hội nhập cho {target.full_name} ({target.code}).",
            "details": [
                {"label": "Nhân viên", "value": f"{target.full_name} ({target.code})"},
                {"label": "Phòng ban",
                 "value": target.department.name if target.department else "—"},
                {"label": "Nguồn mẫu", "value": "Mẫu onboarding chuẩn theo phòng ban"},
            ],
            "payload": {"employee_id": target.id},
        },
    }


def _detect_mark_notifications_read(user, question, folded):
    unread = Notification.query.filter_by(user_id=user.id, is_read=False).count()
    if unread == 0:
        return {"answer": "Bạn không có thông báo chưa đọc nào.", "action": None}
    return {
        "answer": f"Bạn có {unread} thông báo chưa đọc. Bấm “Xác nhận thực hiện” "
                  "để đánh dấu đã đọc tất cả nhé.",
        "action": {
            "type": "mark_notifications_read",
            "title": "Đánh dấu đã đọc thông báo",
            "summary": f"Đánh dấu đã đọc {unread} thông báo của bạn.",
            "details": [{"label": "Số thông báo chưa đọc", "value": str(unread)}],
            "payload": {},
        },
    }


def detect_enterprise_action(user, question: str, folded: str) -> dict | None:
    if _is_decide_intent(folded):
        if "tang ca" in folded:
            return _detect_decide_overtime(user, question, folded)
        if "giai trinh" in folded:
            return _detect_decide_correction(user, question, folded)
        if "doi ca" in folded:
            return _detect_decide_swap(user, question, folded)
    if ("onboarding" in folded and any(k in folded for k in (
            "tao ke hoach", "tao plan", "lap ke hoach", "khoi tao", "sinh ke hoach"))):
        return _detect_create_onboarding_plan(user, question, folded)
    if any(k in folded for k in ("danh dau da doc", "doc het thong bao",
                                 "xoa thong bao chua doc")):
        return _detect_mark_notifications_read(user, question, folded)
    return None


# ---------------------------------------------------------------------------
# Execute — kiểm tra lại toàn bộ qua service gốc
# ---------------------------------------------------------------------------

def _payload_decision(payload):
    decision = str(payload.get("decision") or "").strip().lower()
    if decision not in ("approve", "reject"):
        raise ApiError(400, "VALIDATION_ERROR", "Quyết định không hợp lệ.",
                       [{"field": "decision", "message": "Chỉ approve/reject."}])
    return decision


def execute_enterprise_action(user, action_type: str, payload: dict) -> dict | None:
    role = _role(user)
    if action_type in ("decide_overtime", "decide_correction"):
        from app.blueprints.shifts import services as shift_services
        decision = _payload_decision(payload)
        request_id = payload.get("request_id")
        note = payload.get("note")
        if action_type == "decide_overtime":
            fn = (shift_services.overtime_hr_decision if role in ("hr", "admin")
                  else shift_services.overtime_manager_decision)
            label = "tăng ca"
        else:
            fn = (shift_services.correction_hr_decision if role in ("hr", "admin")
                  else shift_services.correction_manager_decision)
            label = "giải trình chấm công"
        obj = fn(user, request_id,
                 "approved" if decision == "approve" else "rejected", note)
        verb = "Đã duyệt" if decision == "approve" else "Đã từ chối"
        return {"result_text": f"{verb} đơn {label} #{obj.id} "
                               f"(trạng thái hiện tại: {obj.status}).",
                "request_id": obj.id, "status": obj.status}
    if action_type == "decide_shift_swap":
        from app.blueprints.shift_swaps import services as swap_services
        decision = _payload_decision(payload)
        swap = db.session.get(ShiftSwapRequest, payload.get("request_id"))
        if swap is None:
            raise ApiError(404, "SWAP_NOT_FOUND", "Không tìm thấy đơn đổi ca.")
        if decision == "approve":
            swap = swap_services.approve_swap(swap, user)
        else:
            swap = swap_services.reject_swap(swap, user, note=payload.get("note"))
        verb = "Đã duyệt" if decision == "approve" else "Đã từ chối"
        return {"result_text": f"{verb} đơn đổi ca #{swap.id} "
                               f"(trạng thái hiện tại: {swap.status}).",
                "request_id": swap.id, "status": swap.status}
    if action_type == "create_onboarding_plan":
        if role not in ("hr", "admin", "manager"):
            raise ApiError(403, "FORBIDDEN",
                           "Chỉ HR/Admin/quản lý mới tạo được kế hoạch onboarding.")
        from app.blueprints.onboarding import services as onboarding_services
        employee_id = payload.get("employee_id")
        if role == "manager":
            from app.blueprints.chat.tools import _scoped_employee_ids
            ids, _, _ = _scoped_employee_ids(user)
            if employee_id not in set(ids or []):
                raise ApiError(403, "FORBIDDEN",
                               "Nhân viên không thuộc phòng bạn quản lý.")
        plan = onboarding_services.create_plan_manual({"employee_id": employee_id})
        emp = db.session.get(Employee, employee_id)
        task_count = len(plan.tasks or [])
        return {"result_text": f"Đã tạo kế hoạch onboarding cho "
                               f"{emp.full_name if emp else 'nhân viên'} "
                               f"với {task_count} đầu việc.",
                "plan_id": plan.id, "task_count": task_count}
    if action_type == "mark_notifications_read":
        updated = (Notification.query.filter_by(user_id=user.id, is_read=False)
                   .update({"is_read": True}, synchronize_session=False))
        db.session.commit()
        return {"result_text": f"Đã đánh dấu đã đọc {updated} thông báo.",
                "updated": updated}
    return None
