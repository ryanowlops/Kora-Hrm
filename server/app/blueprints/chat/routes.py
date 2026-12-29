"""Routes cho Chatbot HR — tiền tố /api/v1/chat (docs B3.2, FR-10).

    POST /chat/ask        Hỏi đáp: {"question": "..."} ->
                          {"answer", "sources", "mode", "retrieval_mode"}
                          mode = "live_data" (tra dữ liệu thật theo quyền
                          người hỏi qua tool layer — feature-expansion-v3
                          mục 5.1) hoặc "rag" (hỏi đáp tài liệu như cũ;
                          retrieval_mode = hybrid_rerank/hybrid/embedding/
                          keyword/none).
    GET  /chat/history    Lịch sử hỏi đáp của chính mình (phân trang)
    POST /chat/actions/execute
                          Thực thi hành động chatbot đã ĐỀ XUẤT và được
                          người dùng bấm xác nhận ở FE (v5 mục A):
                          {"type", "payload"} -> {"result_text",
                          "leave_request"}. Tầng execute kiểm tra lại
                          toàn bộ quyền + nghiệp vụ qua leave services;
                          lỗi giữ nguyên ApiError của leave.

Mọi vai trò đã đăng nhập đều dùng được (A2); mỗi người chỉ xem được
lịch sử của mình. Giới hạn độ dài câu hỏi ngay ở route để chặn lạm dụng.
"""
from flask import Response, jsonify, request

from app.blueprints.auth.guards import load_current_user, require_permission, require_roles
from app.blueprints.chat import bp, exports, services
from app.errors import ApiError
from app.extensions import limiter, user_or_ip_key

MAX_QUESTION_CHARS = 2000


@bp.post("/ask")
@limiter.limit("30 per minute", key_func=user_or_ip_key)
@require_permission("ai.chat")
def ask():
    user = load_current_user()
    payload = request.get_json(silent=True) or {}
    question = (payload.get("question") or "").strip()
    if not question:
        raise ApiError(400, "VALIDATION_ERROR", "Vui lòng nhập câu hỏi.",
                       [{"field": "question", "message": "Câu hỏi không được để trống."}])
    if len(question) > MAX_QUESTION_CHARS:
        raise ApiError(400, "VALIDATION_ERROR",
                       f"Câu hỏi quá dài (tối đa {MAX_QUESTION_CHARS} ký tự).",
                       [{"field": "question", "message": "Câu hỏi vượt quá độ dài cho phép."}])
    return jsonify(services.ask_question(user=user, question=question))


@bp.post("/actions/execute")
@require_permission("ai.execute_actions")
def execute_action():
    user = load_current_user()
    payload = request.get_json(silent=True) or {}
    action_type = (payload.get("type") or "").strip()
    if not action_type:
        raise ApiError(400, "VALIDATION_ERROR", "Thiếu loại hành động cần thực hiện.",
                       [{"field": "type", "message": "type không được để trống."}])
    return jsonify(services.execute_action(
        user=user, action_type=action_type,
        payload=payload.get("payload") or {}))


@bp.get("/history")
@require_roles()
def history():
    user = load_current_user()
    page = request.args.get("page", 1, type=int)
    limit = request.args.get("limit", 20, type=int)
    return jsonify(services.get_history(user_id=user.id, page=page, limit=limit))


@bp.get("/export")
@require_permission("ai.export_files")
def export_file():
    """Xuất file báo cáo trực tiếp từ Kora AI (Excel .xls, CSV, Word .doc, A4 PDF/HTML, JSON)."""
    user = load_current_user()
    dataset = (request.args.get("dataset") or "employees").strip().lower()
    fmt = (request.args.get("format") or "excel").strip().lower()
    month = request.args.get("month", type=int)
    year = request.args.get("year", type=int)
    inline = request.args.get("inline") in ("1", "true", "yes")
    content, content_type, filename = exports.export_report(
        user=user, dataset=dataset, fmt=fmt, month=month, year=year,
    )
    if inline:
        if fmt == "csv":
            from app.blueprints.documents import office_preview

            raw_bytes = content if isinstance(content, (bytes, bytearray)) else str(content).encode("utf-8")
            html_str = office_preview.render_csv_to_html(raw_bytes, title=filename)
            resp = Response(html_str.encode("utf-8"), mimetype="text/html; charset=utf-8")
            resp.headers["Content-Disposition"] = "inline"
            resp.headers["X-Export-Filename"] = filename
            return resp
        if fmt in ("excel", "word", "html", "pdf"):
            resp = Response(content, mimetype="text/html; charset=utf-8")
            resp.headers["Content-Disposition"] = "inline"
            resp.headers["X-Export-Filename"] = filename
            return resp
    disposition = "inline" if inline and fmt in ("html", "pdf") else f'attachment; filename="{filename}"'
    resp = Response(content, mimetype=content_type.split(";")[0].strip())
    resp.headers["Content-Disposition"] = disposition
    resp.headers["X-Export-Filename"] = filename
    return resp


@bp.get("/proactive")
@require_roles()
def proactive_pulse():
    """Thông báo chủ động của Kora AI khi nhân viên/quản lý vừa mở ứng dụng."""
    from datetime import date, timedelta
    from app.blueprints.chat import tools as chat_tools
    from app.models import Attendance, Contract, LeaveRequest, Notification

    user = load_current_user()
    role = getattr(user, "role", "employee")
    today = date.today()

    unread_rows = (
        Notification.query.filter_by(user_id=user.id, is_read=False)
        .order_by(Notification.created_at.desc())
        .limit(5)
        .all()
    )
    unread_total = Notification.query.filter_by(user_id=user.id, is_read=False).count()

    notifications = [
        {
            "id": n.id,
            "type": n.type,
            "title": n.title,
            "content": n.content or "",
            "createdAt": n.created_at.isoformat() if n.created_at else None,
        }
        for n in unread_rows
    ]

    nudges = []
    # 1) Nhắc chấm công nếu nhân viên có hồ sơ mà hôm nay chưa check-in
    if user.employee_id:
        att = Attendance.query.filter_by(employee_id=user.employee_id, work_date=today).first()
        if att is None or att.check_in_at is None:
            nudges.append({
                "id": "checkin-today",
                "tone": "amber",
                "title": "Bạn chưa chấm công vào hôm nay",
                "detail": "Bấm để Kora hỗ trợ chấm công vào ca nhanh trong 2 bước.",
                "prompt": "Chấm công vào giúp tôi",
            })

    # 2) Nhắc duyệt đơn phép chờ (Manager / HR / Admin)
    if role in ("manager", "hr", "admin"):
        emp_ids, _, _ = chat_tools._scoped_employee_ids(user)
        lq = LeaveRequest.query.filter(
            LeaveRequest.status == ("pending" if role == "manager" else "manager_approved")
        )
        if emp_ids is not None:
            lq = lq.filter(LeaveRequest.employee_id.in_(emp_ids)) if emp_ids else lq.filter(False)
        pending_cnt = lq.count()
        if pending_cnt > 0:
            nudges.append({
                "id": "pending-leaves",
                "tone": "teal",
                "title": f"Có {pending_cnt} đơn nghỉ phép chờ duyệt",
                "detail": "Bấm để Kora liệt kê và duyệt nhanh ngay trong khung chat.",
                "prompt": "Duyệt đơn đang chờ",
            })

    # 3) Cảnh báo hợp đồng sắp hết hạn (HR / Admin)
    if role in ("hr", "admin"):
        exp_cnt = Contract.query.filter(
            Contract.end_date.isnot(None),
            Contract.end_date >= today,
            Contract.end_date <= today + timedelta(days=30),
        ).count()
        if exp_cnt > 0:
            nudges.append({
                "id": "expiring-contracts",
                "tone": "rose",
                "title": f"{exp_cnt} hợp đồng sắp hết hạn (≤30 ngày)",
                "detail": "Xem danh sách chi tiết hoặc xuất file Excel rà soát.",
                "prompt": "Danh sách hợp đồng sắp hết hạn",
            })

    return jsonify({
        "unreadCount": unread_total,
        "notifications": notifications,
        "nudges": nudges,
    })
