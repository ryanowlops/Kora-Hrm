"""Zero-dependency Office & document HTML preview renderer.

Hỗ trợ render trực tiếp sang HTML sạch để xem inline trên Web (<iframe>) và
Mobile (Android WebView):
  - .docx (OOXML Word: paragraphs, headings, bold/italic, tables)
  - .xlsx (OOXML Excel: multi-sheet tabs + styled spreadsheet tables)
  - .doc / .xls (HTML-based Office exports từ Kora/Word/Excel)
  - .csv (bảng tính gọn có header cố định)
  - .txt / .html
"""
from __future__ import annotations

import csv
import html
import io
import os
import re
import zipfile
import xml.etree.ElementTree as ET

_STYLE = """
<style>
  * { box-sizing: border-box; }
  body {
    margin: 0; padding: 18px 20px;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
    font-size: 13.5px; line-height: 1.55; color: #18181b; background: #f6f6f3;
  }
  .page {
    max-width: 820px; margin: 0 auto; background: #ffffff;
    border: 1px solid #e4e4e7; border-radius: 14px; padding: 24px 26px;
    box-shadow: 0 2px 10px rgba(0,0,0,0.04);
  }
  .doc-meta {
    display: flex; align-items: center; justify-content: space-between;
    border-bottom: 1px solid #e4e4e7; padding-bottom: 10px; margin-bottom: 16px;
    font-size: 12px; color: #71717a;
  }
  .badge {
    display: inline-block; padding: 2px 9px; border-radius: 999px;
    background: #f0fdfa; color: #0f766e; font-weight: 600; font-size: 11px;
    border: 1px solid #99f6e4;
  }
  h1, h2, h3 { color: #18181b; margin: 14px 0 6px; line-height: 1.3; }
  p { margin: 6px 0; }
  .tbl-wrap { overflow-x: auto; margin: 12px 0; border: 1px solid #e4e4e7; border-radius: 10px; }
  table { border-collapse: collapse; width: 100%; font-size: 12.5px; background: #fff; }
  th, td { border: 1px solid #e4e4e7; padding: 7px 10px; text-align: left; vertical-align: top; }
  th { background: #18181b; color: #fff; font-weight: 600; white-space: nowrap; }
  tr:nth-child(even) td { background: #fafaf8; }
  .sheet-title {
    margin: 18px 0 8px; font-size: 13px; font-weight: 700; color: #0f766e;
    display: inline-block; padding: 3px 10px; background: #f0fdfa; border-radius: 8px;
  }
  pre {
    white-space: pre-wrap; word-break: break-word; font-family: ui-monospace, Consolas, monospace;
    font-size: 12.5px; background: #fafaf8; padding: 14px; border-radius: 10px; border: 1px solid #e4e4e7;
  }
</style>
"""


def _wrap_html(title: str, badge: str, inner_html: str) -> str:
    safe_title = html.escape(title or "Tài liệu")
    safe_badge = html.escape(badge)
    return (
        f"<!doctype html><html lang='vi'><head><meta charset='utf-8'>"
        f"<meta name='viewport' content='width=device-width, initial-scale=1'>"
        f"<title>{safe_title}</title>{_STYLE}</head><body>"
        f"<div class='page'>"
        f"<div class='doc-meta'><strong>{safe_title}</strong><span class='badge'>{safe_badge}</span></div>"
        f"{inner_html}"
        f"</div></body></html>"
    )


def render_csv_to_html(raw_bytes: bytes, title: str = "Bảng tính CSV") -> str:
    text = raw_bytes.decode("utf-8-sig", errors="replace")
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        return _wrap_html(title, "CSV", "<p>Tệp trống.</p>")
    head = rows[0]
    body = rows[1:501]
    thead = "".join(f"<th>{html.escape(c)}</th>" for c in head)
    tbody = "".join(
        "<tr>" + "".join(f"<td>{html.escape(c)}</td>" for c in r) + "</tr>"
        for r in body
    )
    note = f"<p style='font-size:11.5px;color:#71717a'>Hiển thị {len(body)}/{len(rows)-1} dòng.</p>" if len(rows) > 501 else ""
    return _wrap_html(title, "CSV", f"<div class='tbl-wrap'><table><thead><tr>{thead}</tr></thead><tbody>{tbody}</tbody></table></div>{note}")


def render_docx_to_html(raw_bytes: bytes, title: str = "Tài liệu Word") -> str:
    w_ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    ns = {"w": w_ns}
    with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
        if "word/document.xml" not in zf.namelist():
            return _wrap_html(title, "DOCX", "<p>Không tìm thấy nội dung document.xml trong tệp DOCX.</p>")
        root = ET.fromstring(zf.read("word/document.xml"))

    body = root.find("w:body", ns)
    if body is None:
        return _wrap_html(title, "DOCX", "<p>Tài liệu trống.</p>")

    parts: list[str] = []

    def render_p(p_el) -> str:
        chunks = []
        for r in p_el.findall("w:r", ns):
            rpr = r.find("w:rPr", ns)
            is_b = rpr is not None and rpr.find("w:b", ns) is not None
            is_i = rpr is not None and rpr.find("w:i", ns) is not None
            txt = "".join(t.text or "" for t in r.findall("w:t", ns))
            if r.find("w:tab", ns) is not None:
                txt = txt + " &emsp; "
            if not txt:
                continue
            escaped = html.escape(txt)
            if is_b:
                escaped = f"<strong>{escaped}</strong>"
            if is_i:
                escaped = f"<em>{escaped}</em>"
            chunks.append(escaped)
        joined = "".join(chunks).strip()
        if not joined:
            return ""
        p_style = p_el.find("w:pPr/w:pStyle", ns)
        style_val = (p_style.attrib.get(f"{{{w_ns}}}val") or "").lower() if p_style is not None else ""
        if "heading1" in style_val or "title" in style_val:
            return f"<h2>{joined}</h2>"
        if "heading2" in style_val or "heading3" in style_val:
            return f"<h3>{joined}</h3>"
        return f"<p>{joined}</p>"

    for child in body:
        tag = child.tag.split("}")[-1]
        if tag == "p":
            html_p = render_p(child)
            if html_p:
                parts.append(html_p)
        elif tag == "tbl":
            rows_html = []
            for r_idx, tr in enumerate(child.findall("w:tr", ns)):
                cells = []
                cell_tag = "th" if r_idx == 0 else "td"
                for tc in tr.findall("w:tc", ns):
                    inner = "<br>".join(filter(None, (render_p(p) for p in tc.findall("w:p", ns))))
                    cells.append(f"<{cell_tag}>{inner}</{cell_tag}>")
                rows_html.append("<tr>" + "".join(cells) + "</tr>")
            if rows_html:
                parts.append(f"<div class='tbl-wrap'><table>{''.join(rows_html)}</table></div>")

    return _wrap_html(title, "Word · DOCX", "\n".join(parts) or "<p>Tài liệu trống.</p>")


def _col_ref_to_idx(ref: str) -> int:
    letters = "".join(ch for ch in ref if ch.isalpha()).upper()
    idx = 0
    for ch in letters:
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return max(0, idx - 1)


def render_xlsx_to_html(raw_bytes: bytes, title: str = "Bảng tính Excel") -> str:
    main_ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    ns = {"s": main_ns}
    with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
        names = set(zf.namelist())
        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in names:
            ss_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in ss_root.findall("s:si", ns):
                shared_strings.append("".join(t.text or "" for t in si.iter(f"{{{main_ns}}}t")))

        sheet_files = sorted(
            n for n in names if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")
        )
        if not sheet_files:
            return _wrap_html(title, "Excel · XLSX", "<p>Không tìm thấy trang tính nào.</p>")

        sheet_titles: list[str] = []
        if "xl/workbook.xml" in names:
            wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
            for sh in wb_root.findall(".//s:sheet", ns):
                sheet_titles.append(sh.attrib.get("name") or "Sheet")

        blocks: list[str] = []
        for idx, sfile in enumerate(sheet_files[:5]):
            sname = sheet_titles[idx] if idx < len(sheet_titles) else f"Sheet {idx + 1}"
            sroot = ET.fromstring(zf.read(sfile))
            parsed_rows: list[list[str]] = []
            max_cols = 0
            for row_el in sroot.findall(".//s:sheetData/s:row", ns)[:300]:
                row_map: dict[int, str] = {}
                for c_el in row_el.findall("s:c", ns):
                    c_ref = c_el.attrib.get("r", "")
                    c_idx = _col_ref_to_idx(c_ref) if c_ref else len(row_map)
                    c_type = c_el.attrib.get("t", "")
                    val = ""
                    if c_type == "inlineStr":
                        val = "".join(t.text or "" for t in c_el.iter(f"{{{main_ns}}}t"))
                    else:
                        v_el = c_el.find("s:v", ns)
                        raw_v = v_el.text if v_el is not None and v_el.text is not None else ""
                        if c_type == "s" and raw_v.isdigit():
                            si_idx = int(raw_v)
                            val = shared_strings[si_idx] if si_idx < len(shared_strings) else raw_v
                        else:
                            val = raw_v
                    row_map[c_idx] = val
                    if c_idx + 1 > max_cols:
                        max_cols = c_idx + 1
                if row_map:
                    parsed_rows.append([row_map.get(c, "") for c in range(max_cols)])
            if not parsed_rows:
                continue
            head = parsed_rows[0]
            body = parsed_rows[1:]
            thead = "".join(f"<th>{html.escape(c)}</th>" for c in head)
            tbody = "".join(
                "<tr>" + "".join(f"<td>{html.escape(c)}</td>" for c in (r + [""] * (len(head) - len(r)))[:len(head)]) + "</tr>"
                for r in body
            )
            blocks.append(
                f"<div class='sheet-title'>{html.escape(sname)}</div>"
                f"<div class='tbl-wrap'><table><thead><tr>{thead}</tr></thead><tbody>{tbody}</tbody></table></div>"
            )

    return _wrap_html(title, "Excel · XLSX", "\n".join(blocks) or "<p>Bảng tính trống.</p>")


def render_bytes_preview_html(raw: bytes, original_filename: str) -> str | None:
    """Render nội dung file Office / CSV / TXT / HTML sang HTML xem trực tiếp.
    Trả None nếu định dạng cần phục vụ binary gốc (PDF, ảnh).
    """
    ext = os.path.splitext(original_filename or "")[1].lower().lstrip(".")
    if ext in ("pdf", "png", "jpg", "jpeg", "gif", "webp"):
        return None

    if ext == "docx":
        return render_docx_to_html(raw, title=original_filename)
    if ext == "xlsx":
        return render_xlsx_to_html(raw, title=original_filename)
    if ext == "csv":
        return render_csv_to_html(raw, title=original_filename)
    if ext in ("html", "htm"):
        return raw.decode("utf-8-sig", errors="replace")
    if ext in ("doc", "xls"):
        head_probe = raw[:512].lstrip().lower()
        if b"<html" in head_probe or b"<!doctype" in head_probe or b"<table" in head_probe:
            return raw.decode("utf-8-sig", errors="replace")
        decoded = raw.decode("utf-16le", errors="ignore")
        readable = "\n".join(line.strip() for line in re.findall(r"[\w\s,.;:!?()/\-–%]{6,}", decoded)[:120])
        if readable:
            return _wrap_html(original_filename, ext.upper(), f"<pre>{html.escape(readable)}</pre>")
        return _wrap_html(
            original_filename,
            ext.upper(),
            "<p>Định dạng nhị phân Office cũ không hỗ trợ render chi tiết. Vui lòng bấm Tải xuống để mở bằng Microsoft Office.</p>",
        )
    if ext in ("txt", "json", "md", "log"):
        text = raw.decode("utf-8-sig", errors="replace")
        return _wrap_html(original_filename, ext.upper(), f"<pre>{html.escape(text[:60000])}</pre>")

    return _wrap_html(
        original_filename,
        ext.upper() or "FILE",
        "<p>Định dạng này chưa hỗ trợ xem trực tiếp. Vui lòng bấm Tải xuống.</p>",
    )


def render_file_preview_html(abs_path: str, original_filename: str) -> str | None:
    with open(abs_path, "rb") as f:
        return render_bytes_preview_html(f.read(), original_filename)
