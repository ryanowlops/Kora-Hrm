"""Enterprise Agent Orchestrator cho Kora AI:
- Phân rã yêu cầu đa mục tiêu (multi-intent planner, tối đa 4 bước / lượt).
- Thực thi tuần tự có đo thời gian thực (ms) + ép phạm vi RBAC từng bước.
- Hợp nhất câu trả lời, widget phân tích (KPI/Biểu đồ/Bảng/Xuất file) và sinh
  gợi ý bước tiếp theo (proactive follow-ups) theo vai trò + ngữ cảnh thật.
"""
from __future__ import annotations

import json
import re
import time
from flask import current_app

from app.blueprints.chat import exports as chat_exports
from app.blueprints.chat import tools as chat_tools
from app.blueprints.chat import tools_extra

PLANNER_WHITELIST = {
    "executive_report",
    "payroll_deep_analytics",
    "attendance_deep_analytics",
    "workforce_deep_analytics",
    "attrition_risk",
    "expiring_contracts",
    "recruitment_stats",
    "attendance_report",
    "payslip",
    "leave_balance",
    "assets_overview",
    "training_overview",
    "performance_overview",
    "rewards_leaderboard",
    "birthdays_milestones",
    "my_schedule",
    "export_file",
    "department_compare",
    "employee_leave_history",
    "department_headcount",
    "top_performers",
    "who_on_leave",
    "probation_overview",
    "employee_lookup",
    "disciplinary_records",
    "document_search",
    "onboarding_progress",
    "offboarding_progress",
    "interview_sessions",
    "shift_overview",
    "employee_skills",
    "my_notifications",
    "offer_letters",
    "recognition_feed",
    "org_chart",
    "skill_gap_analysis",
    "succession_candidates",
    "workforce_forecast",
    "payroll_cost_compare",
    "org_health_report",
    "upcoming_events",
    "engagement_surveys",
    "top_candidates",
    "audit_activity",
    "statistics_report",
}

_LLM_PLANNER_SYSTEM_PROMPT = (
    "Bạn là bộ lập kế hoạch (Multi-Step Planner) cho Kora AI — trợ lý nhân sự doanh nghiệp.\n"
    "Nhiệm vụ: phân tích câu hỏi ghép/tự do của người dùng và chọn TỐI ĐA 4 công cụ cần chạy theo thứ tự.\n"
    "Danh sách công cụ ĐƯỢC PHÉP (CHỈ dùng đúng tên này):\n"
    "- executive_report: tổng hợp nhân sự, phòng ban, check-in, đơn phép, tuyển dụng\n"
    "- payroll_deep_analytics: phân tích quỹ lương theo phòng ban, TB/trung vị, so sánh MoM, OT\n"
    "- attendance_deep_analytics: chưa check-in hôm nay, top đi muộn, top OT, tỷ lệ đúng giờ theo phòng\n"
    "- workforce_deep_analytics: thâm niên, turnover, lọc lương/năm vào làm/thiếu HĐ, đối chiếu phòng ban\n"
    "- attrition_risk: phân tích rủi ro / nguy cơ nghỉ việc\n"
    "- expiring_contracts: hợp đồng sắp hết hạn / cần gia hạn\n"
    "- recruitment_stats: tuyển dụng, vị trí mở, phễu ứng viên\n"
    "- attendance_report: báo cáo chấm công, đi muộn, chuyên cần\n"
    "- payslip: bảng lương / phiếu lương\n"
    "- leave_balance: số dư phép năm còn lại\n"
    "- assets_overview: tài sản, laptop, thiết bị\n"
    "- training_overview: đào tạo, khóa học\n"
    "- performance_overview: OKR, KPI, hiệu suất\n"
    "- rewards_leaderboard: điểm thưởng, kudos, BXH\n"
    "- birthdays_milestones: sinh nhật, nhân sự mới\n"
    "- my_schedule: lịch ca làm việc\n"
    "- department_compare: so sánh 2 phòng ban (sĩ số, đi muộn, phép)\n"
    "- employee_leave_history: lịch sử đơn nghỉ của 1 nhân viên theo tên/mã\n"
    "- department_headcount: sĩ số từng phòng ban\n"
    "- top_performers: dữ kiện hiệu suất/OKR/kudos (không xếp hạng cá nhân)\n"
    "- who_on_leave: ai đang nghỉ phép hôm nay/ngày cụ thể\n"
    "- probation_overview: nhân viên đang thử việc, sắp hết hạn thử việc\n"
    "- employee_lookup: tra cứu hồ sơ 1 nhân viên theo tên/mã\n"
    "- disciplinary_records: biên bản kỷ luật\n"
    "- document_search: tài liệu hồ sơ nhân viên, sắp hết hạn\n"
    "- onboarding_progress: tiến độ onboarding nhân viên mới\n"
    "- offboarding_progress: tiến độ bàn giao nghỉ việc\n"
    "- interview_sessions: phiên phỏng vấn AI, điểm phỏng vấn\n"
    "- shift_overview: phân ca sắp tới, đổi ca chờ duyệt\n"
    "- employee_skills: kỹ năng nhân viên theo phòng\n"
    "- my_notifications: thông báo chưa đọc của người hỏi\n"
    "- offer_letters: thư mời nhận việc/offer (HR/Admin)\n"
    "- recognition_feed: kudos, khen thưởng gần đây\n"
    "- org_chart: sơ đồ tổ chức, quản lý trực tiếp, span of control\n"
    "- skill_gap_analysis: khoảng trống kỹ năng, phụ thuộc đơn\n"
    "- succession_candidates: ứng viên kế nhiệm nội bộ\n"
    "- workforce_forecast: dự báo biến động/turnover nhân sự\n"
    "- payroll_cost_compare: chi phí lương theo phòng, so sánh kỳ\n"
    "- org_health_report: báo cáo sức khoẻ tổ chức tổng hợp\n"
    "- upcoming_events: sự kiện sắp tới (lễ, nghỉ, onboarding, hạn tuyển dụng)\n"
    "- engagement_surveys: khảo sát gắn kết/eNPS\n"
    "- top_candidates: danh sách ứng viên theo thời gian tạo hồ sơ\n"
    "- audit_activity: nhật ký kiểm toán (Admin/HR)\n"
    "- statistics_report: thống kê phân phối/xu hướng/tỷ trọng/bất thường theo tháng/quý/phòng\n"
    "- export_file: xuất file báo cáo (kèm dataset: employees|attendance|payroll|leave|contracts|recruitment|attrition|assets|training và fmt: excel|csv|word|pdf|json)\n"
    "Quy tắc:\n"
    "1. Nếu câu hỏi chỉ hỏi quy chế/chính sách thuần (không cần tra DB) hoặc chỉ cần 1 công cụ đơn giản, trả {\"plan\": []}.\n"
    "2. Chỉ trả JSON thuần dạng {\"plan\": [{\"tool\": \"...\", \"dataset\": \"...\", \"fmt\": \"...\"}]}, không giải thích."
)

ROLE_SCOPE_LABELS = {
    "admin": "Toàn công ty (Admin)",
    "hr": "Toàn công ty (HR)",
    "manager": "Phòng ban quản lý (Manager)",
    "employee": "Dữ liệu cá nhân (Employee)",
}

TOOL_LABELS = {
    "executive_report": "Tổng hợp KPI & nhân sự",
    "payroll_deep_analytics": "Phân tích sâu quỹ lương & MoM",
    "attendance_deep_analytics": "Phân tích sâu chuyên cần & OT",
    "workforce_deep_analytics": "Phân tích cơ cấu, thâm niên & lọc động",
    "recruitment_stats": "Phễu tuyển dụng & ứng viên",
    "attendance_report": "Thống kê chuyên cần",
    "attrition_risk": "Phân tích rủi ro nghỉ việc",
    "expiring_contracts": "Quét hợp đồng sắp hết hạn",
    "employee_lookup": "Tra cứu hồ sơ nhân viên",
    "assets_overview": "Kiểm kê tài sản & thiết bị",
    "training_overview": "Thống kê đào tạo & khóa học",
    "performance_overview": "Tổng quan OKR & hiệu suất",
    "rewards_leaderboard": "Điểm thưởng & BXH vinh danh",
    "birthdays_milestones": "Sinh nhật & nhân sự mới",
    "my_schedule": "Lịch ca làm việc",
    "leave_balance": "Tra cứu số dư phép năm",
    "department_leave_average": "Trung bình ngày phép theo phòng",
    "payslip": "Tra cứu bảng / phiếu lương",
    "my_attendance": "Tra cứu chấm công cá nhân",
    "team_overview": "Tổng quan nhân sự phòng",
    "department_headcount": "Cơ cấu phòng ban",
    "export_file": "Khởi tạo file xuất báo cáo",
    "agent_capabilities": "Liệt kê năng lực Kora AI",
    "department_compare": "So sánh hai phòng ban",
    "employee_leave_history": "Lịch sử nghỉ của nhân viên",
    "top_performers": "Dữ kiện hiệu suất nhân sự",
    "who_on_leave": "Ai đang nghỉ phép",
    "probation_overview": "Tổng quan thử việc",
    "disciplinary_records": "Biên bản kỷ luật",
    "document_search": "Tra cứu tài liệu hồ sơ",
    "onboarding_progress": "Tiến độ onboarding",
    "offboarding_progress": "Tiến độ offboarding",
    "interview_sessions": "Phiên phỏng vấn AI",
    "shift_overview": "Ca làm & đổi ca",
    "employee_skills": "Kỹ năng nhân viên",
    "my_notifications": "Thông báo của bạn",
    "offer_letters": "Thư mời nhận việc",
    "recognition_feed": "Kudos & khen thưởng",
    "org_chart": "Sơ đồ tổ chức",
    "skill_gap_analysis": "Khoảng trống kỹ năng",
    "succession_candidates": "Kế nhiệm nội bộ",
    "workforce_forecast": "Dự báo biến động nhân sự",
    "payroll_cost_compare": "Chi phí lương theo phòng",
    "org_health_report": "Sức khoẻ tổ chức",
    "upcoming_events": "Sự kiện sắp tới",
    "engagement_surveys": "Khảo sát gắn kết",
    "top_candidates": "Ứng viên nổi bật",
    "audit_activity": "Nhật ký kiểm toán",
    "statistics_report": "Thống kê & phân tích số liệu",

    "holidays": "Ngày lễ",
    "announcements": "Thông báo công ty",
    "overtime_summary": "Tổng hợp tăng ca",
    "pending_approvals": "Đơn chờ duyệt",
    "attendance": "Chấm công cá nhân",
    "who_on_leave": "Ai đang nghỉ phép",
}


_LLM_REASONING_CUES = (
    "phan tich", "so sanh", "de xuat", "nhan xet", "nhan dinh",
    "giai thich", "tai sao", "vi sao", "nguyen nhan", "giai phap",
    "khuyen nghi", "nen lam gi", "lam the nao de", "uu nhuoc",
    "danh gia", "tu van", "viet email", "soan thong bao",
    "soan email", "tom tat cho sep", "tom tat", "tong hop va",
    "rui ro", "cai thien", "toi uu", "chien luoc", "ke hoach",
    "xu huong", "du bao", "uu tien", "bang chung", "vi du cu the",
)


def has_reasoning_cue(question: str) -> bool:
    """Câu hỏi cần suy luận/phân tích (không trả mẫu cứng Fast-Path)."""
    folded = chat_tools._fold(question or "")
    return any(cue in folded for cue in _LLM_REASONING_CUES)


def decide_model_routing(
    question: str,
    has_deterministic_tool: bool = False,
    has_action: bool = False,
) -> dict:
    """Tự động quyết định câu hỏi nào cần gọi LLM và câu nào chạy Fast-Path (0 LLM)."""
    if has_action:
        return {
            "used_llm": False,
            "reason": "action_fast_path",
            "label": "Fast-Path (0 LLM)",
        }
    folded = chat_tools._fold(question or "")
    reasoning = has_reasoning_cue(question)
    if has_deterministic_tool and not reasoning:
        return {
            "used_llm": False,
            "reason": "deterministic_fast_path",
            "label": "Fast-Path (0 LLM)",
        }
    if has_deterministic_tool and reasoning:
        return {
            "used_llm": True,
            "reason": "llm_reasoning_synthesis",
            "label": "DB + LLM Phân tích",
        }
    if _should_use_llm_planner(question):
        return {
            "used_llm": True,
            "reason": "llm_multi_step_planner",
            "label": "LLM Planner",
        }
    return {
        "used_llm": True,
        "reason": "llm_rag_synthesis",
        "label": "RAG + LLM",
    }


def _scope_of(user) -> str:
    return ROLE_SCOPE_LABELS.get(getattr(user, "role", "employee"), "Dữ liệu cá nhân")


def _detect_multi_intents(question: str) -> list[tuple[str, dict]]:
    """Phát hiện các yêu cầu ghép trong 1 câu (vd: 'thống kê nhân sự và rủi ro nghỉ việc rồi xuất excel').
    Trả danh sách rỗng nếu chỉ là câu đơn để nhường luồng single-pass siêu nhanh.
    """
    folded = chat_tools._fold(question)
    # Multi-hop phụ thuộc: tìm phòng đông nhất trước, rồi đào sâu rủi ro/
    # chuyên cần của chính phòng đó (kết quả bước 1 nuôi bước sau).
    if ("dong nhat" in folded or "phong nao lon nhat" in folded) and any(
            k in folded for k in ("rui ro", "nghi viec", "chuyen can", "di muon", "de xuat")):
        return [("department_headcount", {}), ("attrition_risk", {}),
                ("attendance_deep_analytics", {})]
    if "so sanh" in folded and "phong" in folded and any(
            k in folded for k in ("rui ro", "de xuat", "nhan xet")):
        return [("department_compare", {}), ("attrition_risk", {})]
    # Phòng ban + nghỉ phép + rủi ro (câu hội đồng hay hỏi ghép 3 ý).
    if "phong" in folded and any(
            k in folded for k in ("nghi phep", "dang nghi", "lich nghi")) and any(
            k in folded for k in ("rui ro", "nghi viec", "de xuat")):
        return [("department_headcount", {}), ("who_on_leave", {}),
                ("attrition_risk", {})]
    # Nhân viên cụ thể (mã NV) + lịch sử nghỉ + hiệu suất.
    if re.search(r"\bnv\d{3,}\b", folded) and any(
            k in folded for k in ("lich su nghi", "nghi phep", "ngay nghi")) and any(
            k in folded for k in ("hieu suat", "okr", "kpi", "danh gia")):
        return [("employee_lookup", {}), ("employee_leave_history", {}),
                ("performance_overview", {})]
    # Thử việc + hợp đồng sắp hết hạn + rủi ro nhân sự.
    if "thu viec" in folded and (
            # Câu đơn "thử việc sắp hết hạn" chỉ cần 1 tool; ghép thật khi
            # nhắc thêm hợp đồng + rủi ro/gia hạn hoặc có liên từ ghép ý.
            ("hop dong" in folded
             and any(k in folded for k in ("rui ro", "gia han")))
            or (any(c in folded for c in (" va ", " kem ", " dong thoi "))
                and any(k in folded for k in ("hop dong", "rui ro", "gia han")))):
        return [("probation_overview", {}), ("expiring_contracts", {}),
                ("attrition_risk", {})]
    # Top hiệu suất + rủi ro giữ chân người giỏi.
    if any(k in folded for k in ("hieu suat tot", "xuat sac", "top nhan vien")) and any(
            k in folded for k in ("giu chan", "rui ro", "nghi viec", "de xuat")):
        return [("top_performers", {}), ("attrition_risk", {})]
    # Chỉ kích hoạt multi-step planner khi câu có dấu hiệu ghép ý rõ ràng
    if not any(sep in folded for sep in (" va ", " roi ", " kem ", " dong thoi ", " cung voi ", ",", "+")):
        return []

    month, year = chat_tools._parse_month_year(folded)
    plan: list[tuple[str, dict]] = []
    seen: set[str] = set()

    def add(name: str, kw: dict | None = None):
        if name not in seen and len(plan) < 4:
            seen.add(name)
            plan.append((name, kw or {}))

    if any(k in folded for k in ("tong hop nhan su", "thong ke nhan su", "tat ca nhan vien", "bao cao nhan su", "bao cao tong hop")):
        add("executive_report")
    if any(k in folded for k in ("rui ro nghi viec", "nguy co nghi viec", "attrition")):
        add("attrition_risk")
    if any(k in folded for k in ("hop dong sap het han", "hop dong het han", "hop dong", "hdld")):
        add("expiring_contracts")
    if any(k in folded for k in ("tuyen dung", "ung vien")):
        add("recruitment_stats")
    if any(k in folded for k in ("cham cong", "chuyen can", "di muon")):
        add("attendance_report", {"month": month, "year": year})
    if any(k in folded for k in ("bang luong", "phieu luong", "luong thang")):
        add("payslip", {"month": month, "year": year})
    if "phep" in folded and "trung binh" in folded and "phong" in folded:
        add("department_leave_average")
    elif any(k in folded for k in ("phep nam", "ngay phep", "so du phep")):
        add("leave_balance")
    if any(k in folded for k in ("tai san", "thiet bi")):
        add("assets_overview")
    if any(k in folded for k in ("dao tao", "khoa hoc")):
        add("training_overview")
    if any(k in folded for k in ("okr", "kpi", "hieu suat")):
        add("performance_overview")
    if any(k in folded for k in ("diem thuong", "bang xep hang", "kudos")):
        add("rewards_leaderboard")

    # Nếu cuối câu yêu cầu xuất file kèm theo báo cáo -> thêm bước export_file
    if any(k in folded for k in ("xuat file", "xuat excel", "xuat csv", "xuat word", "xuat pdf", "export")):
        fmt = (
            "word" if any(k in folded for k in ("word", "doc")) else
            "csv" if "csv" in folded else
            "pdf" if "pdf" in folded else
            "json" if "json" in folded else "excel"
        )
        ds = (
            "attrition" if "attrition_risk" in seen else
            "contracts" if "expiring_contracts" in seen else
            "recruitment" if "recruitment_stats" in seen else
            "attendance" if "attendance_report" in seen else
            "payroll" if "payslip" in seen else
            "employees"
        )
        add("export_file", {"dataset": ds, "fmt": fmt, "month": month, "year": year})

    # Câu ghép 2 ý tự nhiên: tách mệnh đề theo dấu nối, detect từng ý.
    if len(plan) < 2:
        clauses = re.split(r"\s+(?:và|rồi|đồng thời|kèm)\s+|,", question or "")
        for clause in clauses:
            if len(clause.strip()) < 8:
                continue
            det = chat_tools.detect_intent(clause)
            if det:
                add(det[0], det[1] or {})
    # Chỉ dùng multi-step khi thật sự có >= 2 bước độc lập
    return plan if len(plan) >= 2 else []


def _should_use_llm_planner(question: str) -> bool:
    """Chỉ gọi LLM Planner cho câu tự do dài có dấu hiệu nhiều ý hoặc yêu cầu tổng hợp gửi sếp."""
    q = (question or "").strip()
    if len(q) < 24:
        return False
    folded = chat_tools._fold(q)
    # Tránh tốn LLM cho câu hỏi quy chế thuần túy
    if any(k in folded for k in ("quy che", "quy dinh", "chinh sach", "luat lao dong")) and "xuat" not in folded:
        return False
    multi_cues = (
        " va ", " roi ", " kem ", " dong thoi ", " cung voi ", ",", "+",
        "tinh hinh", "gui sep", "tong hop", "gom ra file", "bao cao day du",
    )
    return any(cue in folded for cue in multi_cues)


def _extract_json_obj(raw: str) -> dict | None:
    if not raw:
        return None
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE | re.DOTALL).strip()
    try:
        obj = json.loads(text)
        return obj if isinstance(obj, dict) else None
    except Exception:
        m = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if not m:
            return None
        try:
            obj = json.loads(m.group(0))
            return obj if isinstance(obj, dict) else None
        except Exception:
            return None


def _plan_with_llm(user, question: str, model_override: str | None = None) -> tuple[list[tuple[str, dict]], int, str | None]:
    """Lập kế hoạch đa bước bằng LLM cho câu hỏi ghép tự do — ép whitelist chặt 100%."""
    if not _should_use_llm_planner(question):
        return [], 0, None
    try:
        from app import ai_service
        provider = ai_service.get_provider(model_override=model_override)
    except Exception:
        return [], 0, None
    if provider is None or not getattr(provider, "is_available", False):
        return [], 0, None

    effective_model = getattr(provider, "model", None) or model_override
    t0 = time.perf_counter()
    role = getattr(user, "role", "employee")
    try:
        raw = provider.chat_completion(
            _LLM_PLANNER_SYSTEM_PROMPT,
            f"Vai trò người dùng: {role}\nYêu cầu: {question}",
            max_tokens=220,
        )
    except Exception:
        current_app.logger.warning("Agent LLM planner failed, falling back.")
        return [], 0, None
    planner_ms = max(1, round((time.perf_counter() - t0) * 1000))

    parsed = _extract_json_obj(raw)
    items = (parsed or {}).get("plan")
    if not isinstance(items, list):
        return [], planner_ms, effective_model

    folded = chat_tools._fold(question)
    month, year = chat_tools._parse_month_year(folded)
    plan: list[tuple[str, dict]] = []
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        tool_name = str(item.get("tool") or "").strip()
        if tool_name not in PLANNER_WHITELIST or tool_name in seen:
            continue
        kw: dict = {}
        if tool_name in ("attendance_report", "payslip"):
            kw = {"month": month, "year": year}
        elif tool_name == "export_file":
            ds = str(item.get("dataset") or "employees").strip().lower()
            if ds not in chat_exports.DATASET_LABELS:
                ds = "employees"
            fmt = str(item.get("fmt") or "excel").strip().lower()
            if fmt not in chat_exports.SUPPORTED_FORMATS:
                fmt = "excel"
            kw = {"dataset": ds, "fmt": fmt, "month": month, "year": year}
        seen.add(tool_name)
        plan.append((tool_name, kw))
        if len(plan) >= 4:
            break

    return (plan if len(plan) >= 2 else []), planner_ms, effective_model


def _run_single_tool(user, name: str, kwargs: dict, question: str) -> tuple[str | None, dict | None]:
    """Chạy 1 tool qua cache chống trùng (TTL ngắn, khoá theo quyền).

    export_file không cache (file phải phản ánh dữ liệu lúc tải).
    """
    from app.blueprints.chat import tool_budget
    if name == "export_file":
        return _run_single_tool_uncached(user, name, kwargs, question)
    key = tool_budget.cache_key(user, name, kwargs or {}, question)
    hit = tool_budget.cache_get(key)
    if hit is not None:
        text, widget, age = hit
        return text + tool_budget.cached_note(age), widget
    text, widget = _run_single_tool_uncached(user, name, kwargs, question)
    tool_budget.cache_put(key, text, widget)
    return text, widget


def _run_single_tool_uncached(user, name: str, kwargs: dict, question: str) -> tuple[str | None, dict | None]:
    from app.blueprints.chat.deep_analytics import DEEP_ANALYTICS_TOOLS
    if name in DEEP_ANALYTICS_TOOLS:
        return DEEP_ANALYTICS_TOOLS[name](user, question=question, **kwargs)
    if name in tools_extra.EXTRA_RICH_TOOLS:
        return tools_extra.EXTRA_RICH_TOOLS[name](user, question=question, **kwargs)
    from app.blueprints.chat.tools_enterprise import ENTERPRISE_TOOLS
    if name in ENTERPRISE_TOOLS:
        return ENTERPRISE_TOOLS[name](user, question=question, **kwargs)
    from app.blueprints.chat.tools_modules import MODULE_TOOLS
    if name in MODULE_TOOLS:
        return MODULE_TOOLS[name](user, question=question, **kwargs)
    if name == "executive_report":
        return chat_tools._executive_report_rich(user)
    if name == "recruitment_stats":
        return chat_tools._recruitment_stats_rich(user)
    if name == "attendance_report":
        return chat_tools._attendance_report_rich(user, month=kwargs.get("month"), year=kwargs.get("year"))
    handler = chat_tools.TOOLS.get(name)
    if handler is None:
        return None, None
    text = handler(user, question=question, **kwargs)
    widget = None
    if name == "payslip" and text and "chỉ xem được" not in text:
        widget = tools_extra.build_payslip_widget(user, month=kwargs.get("month"), year=kwargs.get("year"))
    elif name == "leave_balance":
        widget = tools_extra.build_leave_balance_widget(user)
    return text, widget


def suggest_followups(role: str, tools_used: list[str], mode: str) -> list[str]:
    """Đề xuất 3 bước hành động tiếp theo thông minh theo vai trò & ngữ cảnh vừa trả lời."""
    is_exec = role in ("admin", "hr")
    is_mgr = role == "manager"
    used = set(tools_used)

    if mode == "action":
        return (
            ["Xem báo cáo tổng hợp nhân sự", "Báo cáo chấm công hôm nay"]
            if (is_exec or is_mgr)
            else ["Tôi còn bao nhiêu ngày phép?", "Chấm công tháng này của tôi"]
        )

    if "executive_report" in used or "team_overview" in used:
        out = ["Xuất file Excel danh sách nhân viên", "Phân tích rủi ro nghỉ việc"]
        out.append("Tạo báo cáo điều hành tháng này" if is_exec else "Duyệt đơn đang chờ của team tôi")
        return out
    if "attrition_risk" in used:
        return ["Xuất file Word rủi ro nghỉ việc", "Danh sách hợp đồng sắp hết hạn", "Báo cáo chấm công hôm nay"]
    if "expiring_contracts" in used:
        return ["Xuất file Excel hợp đồng", "Phân tích rủi ro nghỉ việc", "Thống kê cho tôi tất cả nhân viên"]
    if "recruitment_stats" in used:
        return ["Xuất file Excel tuyển dụng", "Thống kê cho tôi tất cả nhân viên", "Tạo báo cáo điều hành tháng này"]
    if "attendance_report" in used:
        return ["Xuất báo cáo chấm công ra Excel", "Hôm nay ai đang nghỉ phép?", "Duyệt đơn đang chờ"]
    if "export_file" in used:
        return (
            ["Phân tích rủi ro nghỉ việc", "Thống kê tuyển dụng", "Báo cáo chấm công hôm nay"]
            if (is_exec or is_mgr)
            else ["Tôi còn bao nhiêu ngày phép?", "Phiếu lương tháng này của tôi"]
        )
    if "leave_balance" in used:
        return ["Xin nghỉ phép ngày mai lý do việc gia đình", "Phiếu lương tháng này của tôi", "Chấm công tháng này của tôi"]
    if "payslip" in used:
        return (
            ["Xuất bảng lương tháng này ra Excel", "Thống kê cho tôi tất cả nhân viên"]
            if (is_exec or is_mgr)
            else ["Tôi còn bao nhiêu ngày phép?", "Xin giấy xác nhận lương để làm hồ sơ ngân hàng"]
        )

    # Mặc định theo role
    if is_exec:
        return ["Thống kê cho tôi tất cả nhân viên", "Phân tích rủi ro nghỉ việc", "Xuất file Excel danh sách nhân viên"]
    if is_mgr:
        return ["Duyệt đơn đang chờ của team tôi", "Báo cáo chấm công hôm nay", "Phân tích rủi ro nghỉ việc"]
    return ["Chấm công vào giúp tôi", "Tôi còn bao nhiêu ngày phép?", "Phiếu lương tháng này của tôi"]


def _departments_in_text(text: str) -> list[str]:
    """Tên phòng ban xuất hiện trong kết quả tool (theo thứ tự xuất hiện)."""
    try:
        from app.models import Department
        folded = chat_tools._fold(text or "")
        hits = []
        for dept in Department.query.all():
            if dept.name and chat_tools._fold(dept.name) in folded:
                hits.append((folded.index(chat_tools._fold(dept.name)), dept.name))
        return [name for _, name in sorted(hits)][:3]
    except Exception:
        return []


def try_run_multi_step(user, question: str, model_override: str | None = None,
                       effort: str = "medium", memory_block: str = "",
                       history: list | None = None,
                       allow_llm_planner: bool = True) -> dict | None:
    """Thực thi kế hoạch đa bước (ưu tiên deterministic siêu nhanh, fallback sang LLM Planner cho câu tự do)."""
    from app.blueprints.auth.permissions import has_permission
    if not has_permission(user, "ai.multi_step"):
        return None
    used_llm_planner = False
    planner_ms = 1
    planner_model: str | None = None
    plan = _detect_multi_intents(question)
    if not plan and allow_llm_planner and (model_override or "").strip() != "fast_path":
        plan, planner_ms, planner_model = _plan_with_llm(user, question, model_override=model_override)
        used_llm_planner = bool(plan)
    if not plan:
        return None

    t0 = time.perf_counter()
    role = getattr(user, "role", "employee")
    scope = _scope_of(user)
    trace: list[dict] = [
        {
            "step": 1,
            "tool": "llm_planner" if used_llm_planner else "planner",
            "label": "AI Planner lập kế hoạch đa bước" if used_llm_planner else "Lập kế hoạch đa bước & kiểm tra RBAC",
            "status": "ok",
            "durationMs": planner_ms,
            "detail": f"{len(plan)} tác vụ · Phạm vi: {scope}",
        }
    ]

    sections: list[str] = []
    primary_widget: dict | None = None
    merged_metrics: list[dict] = []
    merged_insights: list[str] = []
    export_cfg: dict | None = None
    tools_used: list[str] = []

    # Tool độc lập (câu ghép mệnh đề, không export) chạy song song;
    # kế hoạch phụ thuộc (multi-hop nuôi ngữ cảnh) giữ tuần tự.
    from app.blueprints.chat import tool_budget as _tb
    _independent = (
        len(plan) >= 2
        and all(n != "export_file" for n, _ in plan)
        and _tb.clause_count(question) >= 2
        # SQLite (test/dev 1 kết nối dùng chung) không an toàn đa
        # thread: chạy tuần tự, kết quả như nhau, không mất section.
        and not current_app.config.get("TESTING")
        and not str(current_app.config.get(
            "SQLALCHEMY_DATABASE_URI", "")).startswith("sqlite")
    )
    _parallel: dict[int, tuple] = {}
    if _independent:
        from concurrent.futures import ThreadPoolExecutor
        from flask import current_app as _ca
        _app = _ca._get_current_object()
        _uid = getattr(user, "id", None)

        def _run_thread(item):
            idx_, (name_, kwargs_) = item
            with _app.app_context():
                from app.extensions import db as _db
                from app.models import User as _User
                u = _db.session.get(_User, _uid) if _uid else user
                st_ = time.perf_counter()
                try:
                    text_, widget_ = _run_single_tool(u, name_, kwargs_, question)
                    return idx_, text_, widget_, None, max(
                        1, round((time.perf_counter() - st_) * 1000))
                except Exception as exc_:  # noqa: BLE001
                    return idx_, None, None, exc_, max(
                        1, round((time.perf_counter() - st_) * 1000))
                finally:
                    _db.session.remove()

        with ThreadPoolExecutor(max_workers=min(4, len(plan))) as pool:
            for idx_, text_, widget_, exc_, ms_ in pool.map(
                    _run_thread, list(enumerate(plan, start=2))):
                _parallel[idx_] = (text_, widget_, exc_, ms_)

    context_notes: list[str] = []
    for idx, (name, kwargs) in enumerate(plan, start=2):
        st = time.perf_counter()
        try:
            # Multi-hop: kết quả bước trước (phòng ban/names nổi bật) làm
            # đầu vào cho bước sau thay vì chạy các tool độc lập mù.
            step_question = question
            if context_notes:
                step_question = (f"{question}\n[Ngữ cảnh từ bước trước: "
                                 f"{'; '.join(context_notes)}]")
            if idx in _parallel:
                text, widget, _exc, _ms = _parallel[idx]
                if _exc is not None or not text:
                    # Step song song lỗi/rỗng (vd SQLite 1 kết nối dùng
                    # chung nhiều thread): chạy lại tuần tự 1 lần thay
                    # vì bỏ mất hẳn một ý của câu ghép.
                    text, widget = _run_single_tool(
                        user, name, kwargs, step_question)
            else:
                text, widget = _run_single_tool(user, name, kwargs, step_question)
            if text:
                for dept_name in _departments_in_text(text):
                    note = f"phòng {dept_name}"
                    if note not in context_notes:
                        context_notes.append(note)
            ms = max(1, round((time.perf_counter() - st) * 1000))
            if text:
                sections.append(text.strip())
                tools_used.append(name)
            if widget:
                if primary_widget is None and (widget.get("bars") or widget.get("table")):
                    primary_widget = dict(widget)
                for m in (widget.get("metrics") or [])[:2]:
                    if len(merged_metrics) < 4:
                        merged_metrics.append(m)
                for ins in (widget.get("insights") or [])[:2]:
                    if ins not in merged_insights and len(merged_insights) < 4:
                        merged_insights.append(ins)
                if widget.get("export"):
                    export_cfg = widget["export"]
            trace.append({
                "step": idx,
                "tool": name,
                "label": TOOL_LABELS.get(name, name),
                "status": "ok" if text else "skipped",
                "durationMs": ms,
                "detail": "Hoàn tất truy vấn DB",
            })
        except Exception as exc:
            ms = max(1, round((time.perf_counter() - st) * 1000))
            current_app.logger.warning("Agent step %s failed: %s", name, type(exc).__name__)
            trace.append({
                "step": idx,
                "tool": name,
                "label": TOOL_LABELS.get(name, name),
                "status": "error",
                "durationMs": ms,
                "detail": "Bỏ qua do lỗi truy vấn",
            })

    if not sections:
        return None

    # Gắn thông tin tổng hợp vào widget chính
    if primary_widget is not None:
        if merged_metrics and len(primary_widget.get("metrics") or []) < 4:
            primary_widget["metrics"] = merged_metrics
        if merged_insights:
            primary_widget["insights"] = merged_insights
        if export_cfg:
            primary_widget["export"] = export_cfg
        primary_widget["title"] = f"Báo cáo tổng hợp đa chiều ({len(tools_used)} nguồn dữ liệu)"

    answer = "\n\n---\n\n".join(sections)
    follow_ups = suggest_followups(role, tools_used, mode="live_data")
    model_used = planner_model if used_llm_planner else "Fast-Path (0 LLM)"
    routing = {
        "used_llm": bool(used_llm_planner),
        "reason": "llm_multi_step_planner" if used_llm_planner else "deterministic_multi_step",
        "label": "LLM Planner" if used_llm_planner else "Fast-Path (0 LLM)",
    }

    # Câu phân tích/đề xuất: LLM tổng hợp trên dữ liệu tool thật, không trả
    # nguyên mẫu cứng ghép các khối. Lỗi LLM -> giữ bản ghép deterministic.
    if (model_override or "").strip() != "fast_path" and (
            has_reasoning_cue(question) or effort == "high"):
        try:
            from app import ai_service
            override = model_override if model_override not in (None, "", "auto") else None
            provider = ai_service.get_provider(model_override=override)
            if provider is not None and getattr(provider, "is_available", False):
                history_block = ""
                if history:
                    turns = "\n".join(f"- Người hỏi: {q}\n  Kora: {a}" for q, a in history[-6:])
                    history_block = f"Hội thoại gần đây:\n{turns}\n\n"
                synth = provider.chat_completion(
                    "Bạn là Kora — đồng nghiệp HR sắc sảo, nói chuyện tự nhiên. "
                    "Chỉ dùng số liệu trong dữ liệu công cụ dưới đây cho mọi con số/tên riêng "
                    "của công ty, không bịa. Trả lời thẳng câu hỏi: kết luận trước, rồi bằng "
                    "chứng số liệu, nguyên nhân khả thi (nêu rõ là suy luận), và đề xuất hành "
                    "động cụ thể kèm thứ tự ưu tiên nếu câu hỏi yêu cầu. Kiến thức quản trị "
                    "chung được dùng nhưng phải tách rõ khỏi số liệu công ty. "
                    "Viết như đồng nghiệp HR thật: câu đơn giản nói ngắn, câu phức tạp mới đào sâu, "
                    "không mở đầu mẫu cứng, không khung Kết luận/Bằng chứng/Đề xuất lặp lại, "
                    "gạch đầu dòng chỉ cho danh sách/số liệu song song.",
                    f"{memory_block}{history_block}Câu hỏi: {question}\n\n"
                    f"Dữ liệu thật từ hệ thống:\n{answer}",
                    temperature=0.35, json_mode=False,
                    max_tokens=1600 if effort == "high" else 1000)
                if synth and synth.strip():
                    from app.blueprints.chat import trust as _trust
                    synth = _trust.strip_unsupported_number_sentences(
                        synth.strip(), answer, question)
                    answer = synth + "\n\n---\n\n**Số liệu chi tiết:**\n\n" + answer
                    model_used = (getattr(provider, "last_used_model", None)
                                  or getattr(provider, "model", None) or model_used)
                    routing = {"used_llm": True, "reason": "llm_reasoning_synthesis",
                               "label": f"DB + {model_used}"}
                    trace.append({"step": len(trace) + 1, "tool": "llm_synthesis",
                                  "label": "LLM phân tích & đề xuất", "status": "ok",
                                  "durationMs": 1, "detail": model_used})
        except Exception:
            current_app.logger.warning("Multi-step LLM synthesis skipped.")

    total_ms = max(1, round((time.perf_counter() - t0) * 1000))
    return {
        "answer": answer,
        "widget": primary_widget,
        "model_used": model_used,
        "agent_meta": {
            "mode": "multi_step",
            "role": role,
            "scope": scope,
            "totalMs": total_ms,
            "steps": trace,
            "followUps": follow_ups,
            "modelUsed": model_used,
            "routing": routing,
        },
    }


def build_single_step_meta(
    user,
    tool_label: str,
    tool_key: str,
    mode: str,
    duration_ms: int,
    detail: str = "",
    routing: dict | None = None,
    model_used: str | None = None,
) -> dict:
    """Chuẩn hoá metadata chuỗi suy luận (trace) & gợi ý tiếp theo cho luồng đơn bước / RAG / Action."""
    role = getattr(user, "role", "employee")
    scope = _scope_of(user)
    route_info = routing or {
        "used_llm": False,
        "reason": "deterministic_fast_path",
        "label": "Fast-Path (0 LLM)",
    }
    steps = [
        {
            "step": 1,
            "tool": "rbac_guard",
            "label": "Xác thực phân quyền RBAC",
            "status": "ok",
            "durationMs": 1,
            "detail": scope,
        },
        {
            "step": 2,
            "tool": tool_key,
            "label": tool_label,
            "status": "ok",
            "durationMs": max(1, duration_ms),
            "detail": detail or "Hoàn tất",
        },
    ]
    meta = {
        "mode": mode,
        "role": role,
        "scope": scope,
        "totalMs": max(1, duration_ms),
        "steps": steps,
        "followUps": suggest_followups(role, [tool_key], mode=mode),
        "routing": route_info,
    }
    if model_used:
        meta["modelUsed"] = model_used
    return meta
