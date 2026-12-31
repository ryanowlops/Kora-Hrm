"""Kết xuất báo cáo chuyên nghiệp: Excel .xlsx thật (openpyxl, số dạng số,
biểu đồ, freeze/filter), Word .docx thật (python-docx), PDF thật (fpdf2 +
font DejaVu subset tiếng Việt), CSV UTF-8 BOM, JSON có meta.

Mọi định dạng đều mang tiêu đề, thời điểm xuất, phạm vi quyền, KPI,
nhận định và ghi chú giới hạn dòng (nếu bị cắt). Dữ liệu đã được ép
RBAC ở exports.build_dataset trước khi tới đây.
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
from datetime import date, datetime
from html import escape

_ASSETS = os.path.join(os.path.dirname(__file__), "assets")
_TEAL = "0F766E"
_DARK = "18181B"
_MONEY_RE = re.compile(r"^(-?[\d.]+)\s*đ$")
_PCT_RE = re.compile(r"^(-?[\d.,]+)%$")
_NUM_RE = re.compile(r"^-?\d{1,3}(?:\.\d{3})*(?:,\d+)?$|^-?\d+(?:[.,]\d+)?$")
_DATE_RE = re.compile(r"^(\d{2})/(\d{2})/(\d{4})$")


def _meta_lines(data: dict) -> list[str]:
    lines = [data.get("subtitle", "")]
    if data.get("exported_at"):
        lines.append(f"Thời điểm xuất: {data['exported_at']}")
    if data.get("scope"):
        lines.append(f"Phạm vi quyền: {data['scope']}")
    lines.append(f"Số dòng dữ liệu: {len(data.get('rows', []))}")
    if data.get("truncated"):
        lines.append(
            f"Lưu ý: dữ liệu vượt giới hạn xuất, file chỉ chứa "
            f"{len(data['rows'])} dòng đầu theo thứ tự báo cáo.")
    return [line for line in lines if line]


def _typed(value):
    """Chuỗi hiển thị -> giá trị có kiểu (số/tiền/%/ngày) cho Excel/Word/PDF."""
    if value is None:
        return ""
    if isinstance(value, (int, float)):
        return value
    text = str(value).strip()
    if text[:1] in ("=", "+", "-", "@"):
        return "'" + text
    m = _MONEY_RE.match(text)
    if m:
        try:
            return int(m.group(1).replace(".", ""))
        except ValueError:
            return text
    m = _PCT_RE.match(text)
    if m:
        try:
            return float(m.group(1).replace(".", "").replace(",", ".")) / 100
        except ValueError:
            return text
    m = _DATE_RE.match(text)
    if m:
        try:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        except ValueError:
            return text
    if _NUM_RE.match(text) and any(ch.isdigit() for ch in text):
        cleaned = text.replace(".", "").replace(",", ".")
        try:
            return int(cleaned) if "." not in cleaned else float(cleaned)
        except ValueError:
            return text
    return text


def _is_money_col(col: str) -> bool:
    return any(k in col.lower() for k in
               ("lương", "thực lĩnh", "khấu trừ", "quỹ", "chi phí", "tiền"))


# ------------------------- CSV / JSON -------------------------

def _safe_cell(value):
    """Chống formula injection: ô bắt đầu = + - @ tab CR -> thêm dấu nháy."""
    text = "" if value is None else str(value)
    if text[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def render_csv(data: dict) -> tuple[bytes, str, str]:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([_safe_cell(c) for c in data["columns"]])
    for row in data["rows"]:
        writer.writerow([_safe_cell(c) for c in row])
    payload = ("\ufeff" + buf.getvalue()).encode("utf-8")
    return payload, "text/csv; charset=utf-8", f"{data['filename_base']}.csv"


def render_json(data: dict) -> tuple[bytes, str, str]:
    structured = {
        "title": data["title"],
        "subtitle": data["subtitle"],
        "exported_at": data.get("exported_at"),
        "scope": data.get("scope"),
        "row_count": len(data["rows"]),
        "truncated": bool(data.get("truncated")),
        "kpis": data["kpis"],
        "insights": data.get("insights", []),
        "columns": data["columns"],
        "rows": [dict(zip(data["columns"], r)) for r in data["rows"]],
    }
    payload = json.dumps(structured, ensure_ascii=False, indent=2).encode("utf-8")
    return payload, "application/json; charset=utf-8", f"{data['filename_base']}.json"


# ------------------------- Excel .xlsx thật -------------------------

def render_excel(data: dict) -> tuple[bytes, str, str]:
    from openpyxl import Workbook
    from openpyxl.chart import BarChart, Reference
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = "Báo cáo"
    thin = Side(style="thin", color="E4E4E7")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    ncols = max(len(data["columns"]), 2)

    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=ncols)
    title_cell = ws.cell(row=1, column=1, value=data["title"])
    title_cell.font = Font(name="Calibri", size=14, bold=True, color=_DARK)
    row = 2
    for line in _meta_lines(data):
        ws.merge_cells(start_row=row, start_column=1, end_row=row,
                       end_column=ncols)
        c = ws.cell(row=row, column=1, value=line)
        c.font = Font(name="Calibri", size=10, color="71717A")
        row += 1
    row += 1
    for kpi in data.get("kpis", []):
        a = ws.cell(row=row, column=1, value=kpi["label"])
        a.font = Font(name="Calibri", bold=True)
        a.fill = PatternFill("solid", fgColor="F7F7F5")
        a.border = border
        b = ws.cell(row=row, column=2, value=_typed(kpi["value"]))
        b.font = Font(name="Calibri", bold=True, color=_TEAL)
        b.border = border
        if isinstance(b.value, (int, float)):
            b.number_format = '#,##0'
        row += 1
    if data.get("insights"):
        row += 1
        ws.cell(row=row, column=1, value="Nhận định tổng quan").font = \
            Font(name="Calibri", bold=True, color=_TEAL)
        row += 1
        for ins in data["insights"]:
            ws.merge_cells(start_row=row, start_column=1, end_row=row,
                           end_column=ncols)
            c = ws.cell(row=row, column=1, value=f"• {ins}")
            c.alignment = Alignment(wrap_text=True, vertical="top")
            row += 1
    row += 1
    header_row = row
    for j, col in enumerate(data["columns"], start=1):
        c = ws.cell(row=header_row, column=j, value=col)
        c.font = Font(name="Calibri", bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=_TEAL)
        c.alignment = Alignment(horizontal="left", vertical="center")
        c.border = border
    for i, r in enumerate(data["rows"]):
        for j, value in enumerate(r, start=1):
            typed = _typed(value)
            c = ws.cell(row=header_row + 1 + i, column=j, value=typed)
            c.font = Font(name="Calibri", size=11)
            c.border = border
            if i % 2 == 1:
                c.fill = PatternFill("solid", fgColor="F7F7F5")
            col_name = data["columns"][j - 1] if j - 1 < len(data["columns"]) else ""
            if isinstance(typed, date):
                c.number_format = "dd/mm/yyyy"
            elif isinstance(typed, (int, float)):
                if str(value).strip().endswith("%"):
                    c.number_format = "0.0%"
                elif _is_money_col(col_name):
                    c.number_format = '#,##0" đ"'
                else:
                    c.number_format = '#,##0.##'
    last_row = header_row + len(data["rows"])
    if data["rows"]:
        ws.auto_filter.ref = (f"A{header_row}:"
                              f"{get_column_letter(ncols)}{last_row}")
        ws.freeze_panes = f"A{header_row + 1}"
    # Độ rộng cột theo nội dung (trần 42 ký tự).
    for j, col in enumerate(data["columns"], start=1):
        width = max([len(str(col))] +
                    [len(str(r[j - 1])) for r in data["rows"][:200]
                     if j - 1 < len(r)])
        ws.column_dimensions[get_column_letter(j)].width = min(
            max(width + 2, 12), 42)
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.orientation = "landscape" if ncols > 6 else "portrait"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth = 1
    ws.print_title_rows = f"{header_row}:{header_row}"

    # Biểu đồ cột: cột số đầu tiên theo cột nhãn đầu tiên (tối đa 15 nhóm).
    numeric_col = None
    for j in range(2, ncols + 1):
        vals = [_typed(r[j - 1]) for r in data["rows"][:15] if j - 1 < len(r)]
        if vals and all(isinstance(v, (int, float)) for v in vals):
            numeric_col = j
            break
    if numeric_col and len(data["rows"]) >= 2:
        chart = BarChart()
        chart.type = "col"
        chart.title = data["columns"][numeric_col - 1]
        chart.style = 10
        chart.height = 7.5
        chart.width = 14
        chart_data = Reference(ws, min_col=numeric_col,
                               min_row=header_row,
                               max_row=min(last_row, header_row + 15))
        cats = Reference(ws, min_col=1, min_row=header_row + 1,
                         max_row=min(last_row, header_row + 15))
        chart.add_data(chart_data, titles_from_data=True)
        chart.set_categories(cats)
        chart.legend = None
        ws.add_chart(chart, f"A{last_row + 2}")

    buf = io.BytesIO()
    wb.save(buf)
    return (buf.getvalue(),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            f"{data['filename_base']}.xlsx")


# ------------------------- Word .docx thật -------------------------

def render_word(data: dict) -> tuple[bytes, str, str]:
    from docx import Document
    from docx.enum.section import WD_ORIENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt, RGBColor

    doc = Document()
    section = doc.sections[0]
    if len(data["columns"]) > 6:
        section.orientation = WD_ORIENT.LANDSCAPE
        section.page_width, section.page_height = \
            section.page_height, section.page_width
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10.5)

    brand = doc.add_paragraph()
    run = brand.add_run("KORA · PEOPLE OPERATIONS")
    run.bold = True
    run.font.size = Pt(9)
    run.font.color.rgb = RGBColor(0x0F, 0x76, 0x6E)
    heading = doc.add_heading(data["title"], level=1)
    for run in heading.runs:
        run.font.color.rgb = RGBColor(0x18, 0x18, 0x1B)
    for line in _meta_lines(data):
        p = doc.add_paragraph(line)
        p.paragraph_format.space_after = Pt(2)
        for run in p.runs:
            run.font.size = Pt(9.5)
            run.font.color.rgb = RGBColor(0x71, 0x71, 0x7A)

    if data.get("kpis"):
        doc.add_heading("Chỉ số tổng quan", level=2)
        table = doc.add_table(rows=1, cols=2)
        table.style = "Light Grid Accent 1"
        hdr = table.rows[0].cells
        hdr[0].text, hdr[1].text = "Chỉ số", "Giá trị"
        for kpi in data["kpis"]:
            cells = table.add_row().cells
            cells[0].text = str(kpi["label"])
            cells[1].text = str(kpi["value"])
    if data.get("insights"):
        doc.add_heading("Nhận định tổng quan", level=2)
        for ins in data["insights"]:
            doc.add_paragraph(str(ins), style="List Bullet")
    doc.add_heading("Dữ liệu chi tiết", level=2)
    table = doc.add_table(rows=1, cols=len(data["columns"]))
    table.style = "Light Grid Accent 1"
    for j, col in enumerate(data["columns"]):
        cell = table.rows[0].cells[j]
        cell.text = str(col)
        for par in cell.paragraphs:
            for run in par.runs:
                run.bold = True
    for r in data["rows"]:
        cells = table.add_row().cells
        for j, value in enumerate(r):
            cells[j].text = str(value)
    foot = doc.add_paragraph(
        f"Hệ thống Kora HRM · Xuất tự động theo phân quyền RBAC · "
        f"Tổng số dòng: {len(data['rows'])}")
    foot.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for run in foot.runs:
        run.font.size = Pt(8.5)
        run.font.color.rgb = RGBColor(0x71, 0x71, 0x7A)

    buf = io.BytesIO()
    doc.save(buf)
    return (buf.getvalue(),
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            f"{data['filename_base']}.docx")


# ------------------------- PDF thật -------------------------

def render_pdf(data: dict) -> tuple[bytes, str, str]:
    from fpdf import FPDF

    landscape = len(data["columns"]) > 6
    pdf = FPDF(orientation="L" if landscape else "P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=14)
    pdf.add_font("dejavu", "", os.path.join(_ASSETS, "DejaVuSans-VI.ttf"))
    pdf.add_font("dejavu", "B", os.path.join(_ASSETS, "DejaVuSans-Bold-VI.ttf"))
    pdf.set_title(data["title"])
    pdf.add_page()
    width = pdf.w - pdf.l_margin - pdf.r_margin

    pdf.set_font("dejavu", "B", 8)
    pdf.set_text_color(0x0F, 0x76, 0x6E)
    pdf.cell(0, 5, "KORA · PEOPLE OPERATIONS", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("dejavu", "B", 15)
    pdf.set_text_color(0x18, 0x18, 0x1B)
    pdf.multi_cell(0, 7, data["title"], new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("dejavu", "", 9)
    pdf.set_text_color(0x71, 0x71, 0x7A)
    for line in _meta_lines(data):
        pdf.multi_cell(0, 4.5, line, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)
    pdf.set_text_color(0x18, 0x18, 0x1B)

    if data.get("kpis"):
        pdf.set_font("dejavu", "B", 11)
        pdf.cell(0, 6, "Chỉ số tổng quan", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("dejavu", "", 9.5)
        for kpi in data["kpis"]:
            pdf.cell(width * 0.55, 5, str(kpi["label"]), border=1)
            pdf.set_font("dejavu", "B", 9.5)
            pdf.cell(0, 5, str(kpi["value"]), border=1,
                     new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("dejavu", "", 9.5)
        pdf.ln(2)
    if data.get("insights"):
        pdf.set_font("dejavu", "B", 11)
        pdf.cell(0, 6, "Nhận định tổng quan", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("dejavu", "", 9.5)
        for ins in data["insights"]:
            pdf.multi_cell(0, 5, f"• {ins}", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2)

    pdf.set_font("dejavu", "B", 11)
    pdf.cell(0, 6, "Dữ liệu chi tiết", new_x="LMARGIN", new_y="NEXT")
    ncols = len(data["columns"])
    # Độ rộng cột tỉ lệ theo độ dài nội dung mẫu.
    weights = []
    for j, col in enumerate(data["columns"]):
        longest = max([len(str(col))] +
                      [len(str(r[j])) for r in data["rows"][:100] if j < len(r)])
        weights.append(min(max(longest, 6), 34))
    total_w = sum(weights) or 1
    col_widths = [max(width * w / total_w, 14) for w in weights]
    scale = width / sum(col_widths)
    col_widths = [w * scale for w in col_widths]

    def header():
        pdf.set_font("dejavu", "B", 8.5)
        pdf.set_fill_color(0x0F, 0x76, 0x6E)
        pdf.set_text_color(255, 255, 255)
        for j, col in enumerate(data["columns"]):
            pdf.cell(col_widths[j], 6, str(col)[:40], border=1, fill=True)
        pdf.ln()
        pdf.set_text_color(0x18, 0x18, 0x1B)
        pdf.set_font("dejavu", "", 8.5)

    header()
    for i, r in enumerate(data["rows"]):
        if pdf.get_y() > pdf.h - 20:
            pdf.add_page()
            header()
        fill = i % 2 == 1
        if fill:
            pdf.set_fill_color(0xF7, 0xF7, 0xF5)
        for j, value in enumerate(r):
            text = str(value)
            # Cắt theo bề rộng cột để không tràn ô.
            max_chars = max(4, int(col_widths[j] / 1.9))
            if len(text) > max_chars:
                text = text[:max_chars - 1] + "…"
            pdf.cell(col_widths[j], 5.5, text, border=1, fill=fill)
        pdf.ln()
    pdf.ln(3)
    pdf.set_font("dejavu", "", 8.5)
    pdf.set_text_color(0x71, 0x71, 0x7A)
    pdf.cell(0, 5,
             f"Hệ thống Kora HRM · Xuất tự động theo phân quyền RBAC · "
             f"Tổng số dòng: {len(data['rows'])}",
             new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output()), "application/pdf", f"{data['filename_base']}.pdf"


# ------------------------- HTML xem trước / in -------------------------

def render_document_html(data: dict, for_word: bool = False) -> tuple[bytes, str, str]:
    """Bản xem trước A4 trên trình duyệt (in/lưu PDF bằng trình duyệt).

    for_word giữ tương thích cũ nhưng nay Word đi đường .docx thật;
    hàm này chỉ còn phục vụ xem trước HTML.
    """
    if for_word:
        return render_word(data)
    kpis_html = "".join(
        f"<div class='kpi'><div class='kpi-l'>{escape(str(k['label']))}</div>"
        f"<div class='kpi-v'>{escape(str(k['value']))}</div></div>"
        for k in data.get("kpis", []))
    insights_html = ""
    if data.get("insights"):
        items = "".join(f"<li>{escape(str(i))}</li>" for i in data["insights"])
        insights_html = (f"<div class='insights'><div class='sec-title'>"
                         f"NHẬN ĐỊNH TỔNG QUAN</div><ul>{items}</ul></div>")
    meta_html = "<br>".join(escape(line) for line in _meta_lines(data))
    th_html = "".join(f"<th>{escape(str(c))}</th>" for c in data["columns"])
    rows_html = "".join(
        "<tr>" + "".join(f"<td>{escape(str(v))}</td>" for v in r) + "</tr>"
        for r in data["rows"])
    html = f"""<!DOCTYPE html>
<html lang="vi"><head><meta charset="UTF-8">
<title>{escape(data['title'])}</title>
<style>
  @page {{ size: A4; margin: 16mm 14mm; }}
  body {{ font-family: 'Segoe UI', Arial, sans-serif; color: #18181B;
         background: #F4F4F0; margin: 0; padding: 24px 16px;
         font-size: 10.5pt; line-height: 1.45; }}
  .toolbar {{ max-width: 820px; margin: 0 auto 16px; display: flex;
    justify-content: space-between; align-items: center; background: #18181B;
    color: #FFF; padding: 10px 16px; border-radius: 12px; }}
  .btn-print {{ background: #0F766E; color: #FFF; border: none;
    border-radius: 8px; padding: 7px 14px; font-weight: 600; cursor: pointer; }}
  .sheet {{ max-width: 820px; margin: 0 auto; background: #FFF;
    padding: 32px 36px; border-radius: 14px;
    box-shadow: 0 8px 30px rgba(0,0,0,0.06); }}
  .brand {{ font-size: 11px; font-weight: 700; letter-spacing: 1.8px;
    color: #0F766E; text-transform: uppercase; }}
  h1 {{ margin: 4px 0 2px; font-size: 18pt; }}
  .sub {{ color: #71717A; font-size: 9.5pt; }}
  .kpis {{ display: flex; gap: 10px; flex-wrap: wrap; margin: 16px 0; }}
  .kpi {{ flex: 1; min-width: 120px; background: #F7F7F5;
    border: 1px solid #E4E4E7; border-radius: 8px; padding: 10px 12px; }}
  .kpi-l {{ font-size: 8.5pt; color: #71717A; text-transform: uppercase; }}
  .kpi-v {{ font-size: 15pt; font-weight: 700; color: #0F766E; }}
  .insights {{ background: #F0FDFA; border-left: 3px solid #0F766E;
    padding: 10px 14px; border-radius: 6px; margin-bottom: 16px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 9.5pt; }}
  th {{ background: #18181B; color: #FFF; text-align: left;
    padding: 7px 8px; border: 1px solid #18181B; }}
  td {{ padding: 6px 8px; border: 1px solid #E4E4E7; }}
  tr:nth-child(even) td {{ background: #FAF9F6; }}
  .foot {{ margin-top: 20px; font-size: 8.5pt; color: #71717A; }}
  @media print {{ body {{ background: #FFF; padding: 0; }}
    .no-print {{ display: none !important; }}
    .sheet {{ box-shadow: none; padding: 0; }} }}
</style></head><body>
<div class="no-print toolbar"><span>Kora · People Operations — Bản xem trước A4</span>
<button onclick="window.print()" class="btn-print">In / Lưu PDF</button></div>
<div class="sheet">
  <div class="brand">Kora · People Operations</div>
  <h1>{escape(data['title'])}</h1>
  <div class="sub">{meta_html}</div>
  <div class="kpis">{kpis_html}</div>
  {insights_html}
  <table><thead><tr>{th_html}</tr></thead><tbody>{rows_html}</tbody></table>
  <div class="foot">Hệ thống Kora HRM · Xuất tự động theo phân quyền RBAC ·
  Tổng số dòng: {len(data['rows'])}</div>
</div></body></html>"""
    return html.encode("utf-8"), "text/html; charset=utf-8", \
        f"{data['filename_base']}.html"
