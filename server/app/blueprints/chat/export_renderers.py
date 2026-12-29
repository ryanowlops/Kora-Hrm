"""Bộ kết xuất báo cáo đa định dạng (CSV UTF-8 BOM, Excel .xls, Word .doc, A4 PDF/HTML, JSON)."""
from __future__ import annotations

import csv
import io
import json
from html import escape

# ------------------------- Format Renderers -------------------------


def render_csv(data: dict) -> tuple[bytes, str, str]:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(data["columns"])
    for row in data["rows"]:
        writer.writerow(row)
    payload = ("\ufeff" + buf.getvalue()).encode("utf-8")
    return payload, "text/csv; charset=utf-8", f"{data['filename_base']}.csv"


def render_json(data: dict) -> tuple[bytes, str, str]:
    structured = {
        "title": data["title"],
        "subtitle": data["subtitle"],
        "kpis": data["kpis"],
        "insights": data.get("insights", []),
        "columns": data["columns"],
        "rows": [dict(zip(data["columns"], r)) for r in data["rows"]],
    }
    payload = json.dumps(structured, ensure_ascii=False, indent=2).encode("utf-8")
    return payload, "application/json; charset=utf-8", f"{data['filename_base']}.json"


def render_excel(data: dict) -> tuple[bytes, str, str]:
    """Excel HTML Workbook (.xls) có style Kora Teal + UTF-8 BOM, mở chuẩn 100% trong Excel/Calc."""
    kpi_html = "".join(
        f"<tr><td style='font-weight:bold;background:#F7F7F5;border:1px solid #D4D4D8'>{escape(str(k['label']))}</td>"
        f"<td style='font-weight:bold;color:#0F766E;border:1px solid #D4D4D8'>{escape(str(k['value']))}</td></tr>"
        for k in data.get("kpis", [])
    )
    th_html = "".join(
        f"<th style='background:#0F766E;color:#FFFFFF;font-weight:bold;padding:6px 10px;border:1px solid #0F766E;text-align:left'>{escape(str(c))}</th>"
        for c in data["columns"]
    )
    rows_html = []
    for idx, r in enumerate(data["rows"]):
        bg = "#F7F7F5" if idx % 2 == 1 else "#FFFFFF"
        tds = "".join(
            f"<td style='background:{bg};padding:5px 10px;border:1px solid #E4E4E7'>{escape(str(v))}</td>"
            for v in r
        )
        rows_html.append(f"<tr>{tds}</tr>")

    html = f"""<html xmlns:o="urn:schemas-microsoft-com:office:office"
xmlns:x="urn:schemas-microsoft-com:office:excel"
xmlns="http://www.w3.org/TR/REC-html40">
<head><meta charset="UTF-8"><style>
body {{ font-family: Calibri, Arial, sans-serif; font-size: 11pt; color: #18181B; }}
table {{ border-collapse: collapse; }}
</style></head>
<body>
<h2 style="color:#18181B;margin-bottom:4px">{escape(data['title'])}</h2>
<p style="color:#71717A;margin-top:0">{escape(data['subtitle'])}</p>
<table style="margin-bottom:14px">{kpi_html}</table>
<table>
<thead><tr>{th_html}</tr></thead>
<tbody>{''.join(rows_html)}</tbody>
</table>
</body></html>"""
    return ("\ufeff" + html).encode("utf-8"), "application/vnd.ms-excel; charset=utf-8", f"{data['filename_base']}.xls"


def render_document_html(data: dict, for_word: bool = False) -> tuple[bytes, str, str]:
    """Báo cáo A4 chuyên nghiệp cho cả Word (.doc) lẫn Xem & In / Lưu PDF (inline HTML)."""
    kpis_html = "".join(
        f"<div class='kpi'><div class='kpi-l'>{escape(str(k['label']))}</div>"
        f"<div class='kpi-v'>{escape(str(k['value']))}</div></div>"
        for k in data.get("kpis", [])
    )
    insights_html = ""
    if data.get("insights"):
        items = "".join(f"<li>{escape(str(i))}</li>" for i in data["insights"])
        insights_html = f"<div class='insights'><div class='sec-title'>NHẬN ĐỊNH TỔNG QUAN</div><ul>{items}</ul></div>"

    th_html = "".join(f"<th>{escape(str(c))}</th>" for c in data["columns"])
    rows_html = "".join(
        "<tr>" + "".join(f"<td>{escape(str(v))}</td>" for v in r) + "</tr>"
        for r in data["rows"]
    )
    toolbar = "" if for_word else """
    <div class="no-print toolbar">
      <span class="tb-brand">Kora · People Operations — Bản xem trước A4</span>
      <button onclick="window.print()" class="btn-print">In / Lưu PDF</button>
    </div>"""

    html = f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="UTF-8">
<title>{escape(data['title'])}</title>
<style>
  @page {{ size: A4; margin: 16mm 14mm; }}
  * {{ box-sizing: border-box; }}
  body {{ font-family: 'Segoe UI', Arial, sans-serif; color: #18181B; background: {'#FFFFFF' if for_word else '#F4F4F0'}; margin: 0; padding: {'0' if for_word else '24px 16px'}; font-size: 10.5pt; line-height: 1.45; }}
  .toolbar {{ max-width: 820px; margin: 0 auto 16px; display: flex; justify-content: space-between; align-items: center; background: #18181B; color: #FFF; padding: 10px 16px; border-radius: 12px; }}
  .tb-brand {{ font-size: 13px; font-weight: 600; }}
  .btn-print {{ background: #0F766E; color: #FFF; border: none; border-radius: 8px; padding: 7px 14px; font-size: 12.5px; font-weight: 600; cursor: pointer; }}
  .sheet {{ max-width: 820px; margin: 0 auto; background: #FFF; padding: {'10px' if for_word else '32px 36px'}; border-radius: {'0' if for_word else '14px'}; box-shadow: {'none' if for_word else '0 8px 30px rgba(0,0,0,0.06)'}; }}
  .head {{ display: flex; justify-content: space-between; align-items: flex-end; border-bottom: 2px solid #18181B; padding-bottom: 12px; margin-bottom: 18px; }}
  .brand {{ font-size: 11px; font-weight: 700; letter-spacing: 1.8px; color: #0F766E; text-transform: uppercase; }}
  h1 {{ margin: 4px 0 2px; font-size: 18pt; color: #18181B; }}
  .sub {{ color: #71717A; font-size: 9.5pt; }}
  .kpis {{ display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 16px; }}
  .kpi {{ flex: 1; min-width: 120px; background: #F7F7F5; border: 1px solid #E4E4E7; border-radius: 8px; padding: 10px 12px; }}
  .kpi-l {{ font-size: 8.5pt; color: #71717A; text-transform: uppercase; }}
  .kpi-v {{ font-size: 15pt; font-weight: 700; color: #0F766E; margin-top: 2px; }}
  .insights {{ background: #F0FDFA; border-left: 3px solid #0F766E; padding: 10px 14px; border-radius: 6px; margin-bottom: 16px; }}
  .sec-title {{ font-size: 8.5pt; font-weight: 700; letter-spacing: 1px; color: #0F766E; margin-bottom: 4px; }}
  .insights ul {{ margin: 4px 0 0 18px; padding: 0; font-size: 9.5pt; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 6px; font-size: 9.5pt; }}
  th {{ background: #18181B; color: #FFF; text-align: left; padding: 7px 8px; font-weight: 600; border: 1px solid #18181B; }}
  td {{ padding: 6px 8px; border: 1px solid #E4E4E7; vertical-align: top; }}
  tr:nth-child(even) td {{ background: #FAF9F6; }}
  .foot {{ margin-top: 20px; padding-top: 10px; border-top: 1px solid #E4E4E7; font-size: 8.5pt; color: #71717A; display: flex; justify-content: space-between; }}
  @media print {{ body {{ background: #FFF; padding: 0; }} .no-print {{ display: none !important; }} .sheet {{ box-shadow: none; padding: 0; max-width: 100%; }} }}
</style>
</head>
<body>
{toolbar}
<div class="sheet">
  <div class="head">
    <div>
      <div class="brand">Kora · People Operations</div>
      <h1>{escape(data['title'])}</h1>
      <div class="sub">{escape(data['subtitle'])}</div>
    </div>
  </div>
  <div class="kpis">{kpis_html}</div>
  {insights_html}
  <table>
    <thead><tr>{th_html}</tr></thead>
    <tbody>{rows_html}</tbody>
  </table>
  <div class="foot">
    <span>Hệ thống Kora HRM · Xuất tự động theo phân quyền RBAC</span>
    <span>Tổng số dòng: {len(data['rows'])}</span>
  </div>
</div>
</body>
</html>"""
    if for_word:
        return ("\ufeff" + html).encode("utf-8"), "application/msword; charset=utf-8", f"{data['filename_base']}.doc"
    return html.encode("utf-8"), "text/html; charset=utf-8", f"{data['filename_base']}.html"


