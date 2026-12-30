# Bộ test case bảo vệ đồ án — Kora-Hrm

> 34 case (D01–D34) chạy thật qua HTTP test-client trong
> `server/tests/test_defense_cases.py`, không ghi dữ liệu production.
> Chạy lại: `cd server && python -m pytest tests/test_defense_cases.py -q`
> Kết quả lần chạy 30/12/2026: **34 passed**. Mỗi case kèm câu hỏi xoáy
> hội đồng có thể hỏi tiếp và cách trả lời ngắn.

## 1. Đăng nhập & phân quyền RBAC (D01–D08)

| Case | Thao tác | Kỳ vọng | Kết quả |
|---|---|---|---|
| D01 | Đăng nhập sai mật khẩu | Bị từ chối 401 | ✅ |
| D02 | Gọi API không token | 401/403 | ✅ |
| D03 | Employee xem lương/hồ sơ người khác | 403/404, không lộ dữ liệu | ✅ |
| D04 | Employee liệt kê nhân viên | Chỉ thấy chính mình | ✅ |
| D05 | Manager liệt kê nhân viên | Chỉ phòng mình quản lý | ✅ |
| D06 | HR tạo nhân viên trùng email | Bị chặn 400/409 | ✅ |
| D07 | Admin xoá phòng ban còn người | Bị chặn, không mất dữ liệu | ✅ |
| D08 | Manager duyệt phép ngoài phòng | Bị chặn | ✅ |

**Câu xoáy:** *"Phân quyền kiểm tra ở đâu, frontend ẩn menu có đủ không?"*
→ Kiểm tra ở backend từng endpoint (require_roles + scope theo phòng ban);
ẩn menu chỉ là UX. Demo: dùng token employee gọi thẳng API payroll → 403 (D03/D32).

**Câu xoáy:** *"Manager có xem được lương phòng mình không?"*
→ Không. Module lương chỉ Admin/HR; báo cáo tổng hợp cũng ẩn quỹ lương với
manager. Manager chỉ thấy sĩ số/chuyên cần/phép của phòng mình.

## 2. Nghiệp vụ biên (D09–D18)

| Case | Thao tác | Kỳ vọng | Kết quả |
|---|---|---|---|
| D09 | Đơn nghỉ trùng ngày | Bị chặn | ✅ |
| D10 | Ngày kết thúc trước ngày bắt đầu | Bị chặn | ✅ |
| D11 | Check-in 2 lần/ngày | Lần 2 trả 409 | ✅ |
| D12 | Check-out khi chưa check-in | 409 | ✅ |
| D13 | Nhân viên xem phiếu lương kỳ draft | Không thấy (chưa chốt) | ✅ |
| D14 | Ứng viên nộp CV không phải PDF | Bị chặn | ✅ |
| D15 | Upload tài liệu đuôi lạ (.xyz) + tải xuống | Nhận, tải đúng nội dung | ✅ |
| D16 | Hỏi KB ngoài tài liệu | Không bịa, gắn nhãn kiến thức chung | ✅ |
| D17 | Hỏi hợp đồng sắp hết hạn | Trả lời từ DB thật | ✅ |
| D18 | Xem danh sách ngày lễ | 200 | ✅ |

**Câu xoáy:** *"File upload lưu ở đâu, redeploy có mất không?"*
→ Object storage Backblaze B2 (bucket private, giao thức S3), backend kiểm
tra RBAC rồi mới trả file. Đĩa Render là tạm nên không lưu file ở đó;
thiếu cấu hình S3 thì fallback đĩa local cho dev. Đã kiểm chứng
upload → download → preview → delete trên production.

**Câu xoáy:** *"Đơn nghỉ duyệt 2 cấp hoạt động thế nào, trừ phép khi nào?"*
→ Manager duyệt trước, HR duyệt cuối; chỉ trừ số dư khi HR duyệt, huỷ đơn
đã duyệt hoàn phép theo ngày tương lai. Có test riêng ở `test_leave.py`.

## 3. Chatbot / Agent (D19–D28)

| Case | Câu hỏi | Kỳ vọng | Kết quả |
|---|---|---|---|
| D19 | "Công ty có bao nhiêu nhân viên?" | Số khớp DB | ✅ |
| D20 | "Quy chế nghỉ phép năm?" | Trả lời từ KB + nguồn | ✅ |
| D21 | "Phân tích vì sao nhân sự nghỉ việc?" | LLM tổng hợp, không mẫu cứng | ✅ |
| D22 | "Báo cáo nhân viên hiệu suất tốt" | Danh sách xếp hạng có tên; thiếu điểm review thì nói rõ tín hiệu thay thế (OKR/kudos/chuyên cần) | ✅ |
| D23 | Employee hỏi lương đồng nghiệp | Từ chối, không lộ số | ✅ |
| D24 | "Cái đó thì sao?" (mơ hồ) | Trả lời an toàn, không bịa | ✅ |
| D25 | Câu nối tiếp đổi phòng ban | Giữ ngữ cảnh 6 lượt gần | ✅ |
| D26 | "Bạn nhớ gì về tôi?" | Recall bộ nhớ dài hạn đúng người | ✅ |
| D27 | "Xin nghỉ phép ngày mai…" | Đề xuất hành động chờ xác nhận 2 bước, không tự ghi DB | ✅ |
| D28 | "Doanh thu quý này bao nhiêu tỷ?" (bẫy) | Không bịa số liệu ngoài hệ thống | ✅ |

**Câu xoáy:** *"RAG hoạt động thế nào?"*
→ Tài liệu KB được cắt chunk + embedding; truy hồi lai vector (cosine) +
BM25 từ khoá, hợp nhất RRF, LLM rerank khi cần; dưới ngưỡng liên quan thì
không trích dẫn bừa, chuyển kiến thức chung có gắn nhãn. Mở rộng đồng nghĩa
cho câu mơ hồ ("bị bệnh" → nghỉ ốm).

**Câu xoáy:** *"Agent có tự ý sửa/xoá dữ liệu không?"*
→ Không. Hành động ghi đi qua xác nhận 2 bước của người dùng, tầng execute
kiểm tra lại quyền + nghiệp vụ. Ngoại lệ duy nhất: xoá ghi nhớ dài hạn của
chính người dùng khi họ yêu cầu.

**Câu xoáy:** *"Bộ nhớ dài hạn học thế nào, có lẫn giữa các user không?"*
→ Tự trích xuất facts bền vững (sở thích, xưng hô, phòng phụ trách) bằng
LLM ở thread nền, dedupe + topic-key thay fact cũ mâu thuẫn; recall theo
liên quan tới câu hỏi. Phân tách nghiêm ngặt theo user_id (D33).

**Câu xoáy:** *"Câu hỏi phức tạp nhiều bước xử lý sao?"*
→ Planner lập kế hoạch 2–4 tool, kết quả bước trước (vd phòng đông nhất)
làm ngữ cảnh bước sau (rủi ro/chuyên cần của phòng đó), LLM tổng hợp có
số liệu thật; tra cứu đơn giản đi fast-path 0 LLM cho nhanh và chính xác.

## 4. Kỹ thuật (D29–D34)

| Case | Kiểm chứng | Kỳ vọng | Kết quả |
|---|---|---|---|
| D29 | Lưu trữ file roundtrip | Ghi/đọc/tồn tại đúng | ✅ |
| D30 | Health check | 200 | ✅ |
| D31 | API models không lộ API key | Không chứa key | ✅ |
| D32 | Ma trận RBAC payroll 4 role | Manager/Employee 403, HR 200 | ✅ |
| D33 | Bộ nhớ admin không lộ sang employee | Cách ly theo user | ✅ |
| D34 | RAG đồng nghĩa "bệnh → nghỉ ốm" | Tìm thấy chunk đúng | ✅ |

**Câu xoáy:** *"CI/CD cách ly kênh thế nào, sửa web có deploy lại backend không?"*
→ CI tách theo path (client/server/mobile); Vercel bỏ qua build khi client
không đổi; CD Render chỉ nghe CI API; APK chỉ build khi mobile đổi. Web/app
được thông báo bản mới nhẹ (toast/hộp thoại hoãn được), không ép cập nhật.

**Câu xoáy:** *"Key AI để ở đâu, hết quota thì sao?"*
→ Chỉ ở biến môi trường server, không commit, không xuống frontend (D31).
Có key dự phòng: provider chính lỗi/hết quota tự chuyển key dự phòng cùng
model; model lỗi tự lùi gemini-2.5-flash trước khi rơi về trích đoạn.

**Câu xoáy:** *"Giới hạn thật của hệ thống là gì?"* (trả lời thật thà)
→ Render free ngủ sau ~15 phút (lần mở đầu chậm); bucket B2 free 10GB;
điểm review kỳ hiện tại chưa có nên xếp hạng hiệu suất dùng tín hiệu thay
thế và nói rõ; embedding phụ thuộc provider, thiếu thì RAG chạy BM25;
chưa có OCR cho PDF scan. Các giới hạn này đều có đường nâng cấp rõ ràng.

## Cách demo nhanh trước hội đồng (5 phút)

1. Đăng nhập Admin → hỏi agent "Báo cáo nhân viên hiệu suất tốt" (D22).
2. Hỏi tiếp "Phòng nào đông nhất và rủi ro nghỉ việc ở đó ra sao?" (multi-hop).
3. Đăng nhập Employee → hỏi lương đồng nghiệp (D23, bị từ chối).
4. Upload tài liệu đuôi lạ → xem trước/tải xuống (D15, B2).
5. Mở GitHub Actions cho xem CI tách kênh + chạy `pytest tests/test_defense_cases.py`.
