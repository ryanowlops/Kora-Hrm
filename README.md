<p align="center">
  <img src="client/public/logo.jpg" alt="Kora — People Operations" width="112" style="border-radius: 20px;" />
</p>

<h1 align="center">Kora — People Operations (Web HRM AI)</h1>

<p align="center">
  Nền tảng quản trị nhân sự toàn diện tích hợp <strong>Kora AI</strong> — trợ lý RAG tra cứu quy chế nội bộ,
  phân tích dữ liệu DB thời gian thực và thực thi tác vụ 2 bước theo phân quyền RBAC 4 vai trò.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Frontend-React%2019%20%2B%20Vite%205-18181B?style=flat-square" alt="Frontend React 19 + Vite 5" />
  <img src="https://img.shields.io/badge/Backend-Flask%203%20%2B%20SQLAlchemy%202-0F766E?style=flat-square" alt="Backend Flask 3" />
  <img src="https://img.shields.io/badge/Database-PostgreSQL%20%2F%20SQLite-336791?style=flat-square" alt="Database" />
  <img src="https://img.shields.io/badge/AI-RAG%20Hybrid%20%2B%2024%20Tools%20%2B%2011%20Actions-0F766E?style=flat-square" alt="Kora AI" />
  <img src="https://img.shields.io/badge/Deploy-Docker%20%7C%20Vercel%20%7C%20Render-2496ED?style=flat-square" alt="Deploy" />
</p>

<p align="center">
  <a href="#tổng-quan-hệ-thống">Tổng quan</a> ·
  <a href="#kora-ai--rag--agent-thực-thi">Kora AI</a> ·
  <a href="#tài-khoản-demo--phân-quyền-rbac">Tài khoản demo</a> ·
  <a href="#cài-đặt--chạy-local">Cài đặt</a> ·
  <a href="#cấu-hình-ai">Cấu hình AI</a> ·
  <a href="#kiểm-thử">Kiểm thử</a> ·
  <a href="#cấu-trúc-dự-án">Cấu trúc</a>
</p>

---

## Tổng quan hệ thống

**Kora** bao phủ trọn vòng đời nhân sự trên một nền tảng duy nhất với giao diện tối giản chuẩn doanh nghiệp (Warm Stone `#F7F7F5` · Charcoal `#18181B` · Deep Forest Teal `#0F766E`), phân tách rõ không gian làm việc theo 4 vai trò (**Admin**, **HR**, **Manager**, **Employee**):

| Nhóm nghiệp vụ | Module chính |
|---|---|
| **Nhân sự cốt lõi** | Hồ sơ nhân viên, hợp đồng lao động, phòng ban & chức vụ, sơ đồ tổ chức trực quan (zoom/tree/matrix), lịch team, ngày lễ |
| **Chấm công & Lương** | Check-in/out web & **QR + GPS** (HMAC đổi hàng ngày + mã 6 số dự phòng), phân ca tuần, đơn tăng ca & giải trình chấm công (duyệt 2 cấp), đổi ca, nghỉ phép (duyệt 2 cấp), tính & khóa kỳ lương, phiếu lương cá nhân |
| **Tuyển dụng & Thử việc** | Đăng tin tuyển dụng, trang nghề nghiệp công khai (`/jobs`), **AI sàng lọc CV PDF**, **AI tạo JD & bộ câu hỏi phỏng vấn 3 vòng**, phỏng vấn thử AI cho ứng viên, thư mời nhận việc (Offer Letter), quản lý thử việc |
| **Hiệu suất & Phát triển** | Chu kỳ đánh giá **KPI / OKR**, check-in tiến độ, đào tạo nội bộ & khóa học bắt buộc, bản đồ năng lực (Skill Matrix + Radar chart), hội nhập (Onboarding) & nghỉ việc (Offboarding) có checklist bàn giao tự động |
| **Vận hành & Hồ sơ** | Kho tài liệu & hồ sơ điện tử, yêu cầu cấp giấy xác nhận công tác/lương, quản lý tài sản/thiết bị, kỷ luật, báo cáo nhân sự xuất CSV (UTF-8 BOM), **Báo cáo điều hành AI** (`/briefing`), phân tích **rủi ro nghỉ việc 60 ngày** (`/attrition-risk`) |
| **Văn hóa & Gắn kết** | Bảng tin nội bộ, Kudos & tường vinh danh, điểm thưởng & cửa hàng đổi quà (Gamification), huy hiệu thành tích, khảo sát xung & eNPS ẩn danh, Hành trình của tôi, Màn hình sảnh TV (`/display`) |

---

## Kora AI — RAG + Agent thực thi

Kora AI hoạt động theo kiến trúc **3 tầng tách biệt**, luôn ép phân quyền RBAC tại tầng server và tuân thủ nguyên tắc **cấm tuyệt đối xoá dữ liệu DB** (kiểm chứng tự động bởi `tests/test_chat_no_delete.py`):

### 1. RAG Hybrid + Rerank (Tra cứu quy chế nội bộ)
- **Kho tri thức lưu DB (`KbDocument` / `KbChunk`)**: HR/Admin tải lên PDF/TXT, chỉnh sửa trực tiếp nội dung trong DB (`PUT /api/v1/kb/documents/<id>`) để tự động tách đoạn (`max_chars=850`, `overlap=120`, tôn trọng ranh giới `Điều/Chương/Mục`) và tái lập vector embedding.
- **Truy hồi lai (Hybrid RRF)**: kết hợp Vector Cosine Similarity (`0.65`) + BM25 tiếng Việt ưu tiên tiêu đề (`0.35`) bằng Reciprocal Rank Fusion (`k=60`), xếp hạng lại có điều kiện bằng LLM, ghi nhớ ngữ cảnh 3 lượt gần nhất.
- **Chống bịa nguồn**: tự động ẩn trích dẫn khi câu trả lời từ chối do thiếu thông tin; hiển thị đoạn trích nguyên văn mở rộng được ngay dưới câu trả lời.

### 2. 24 công cụ tra cứu & phân tích DB thời gian thực
Trả lời trực tiếp từ dữ liệu thật kèm thẻ thống kê trực quan (`AgentReportCard` — KPI, thanh tiến độ, bảng chi tiết, link mở nhanh module):

- **Điều hành & Quản trị (Admin / HR / Manager theo scope)**: Thống kê nhân sự tổng hợp, phân tích rủi ro nghỉ việc (`people_ai`), phễu tuyển dụng & vị trí mở, báo cáo chấm công hôm nay / theo tháng, hợp đồng sắp hết hạn (60 ngày), tổng hợp bảng lương, danh sách thử việc, thống kê tăng ca, tài sản công ty, tiến độ đào tạo, hiệu suất & OKR, tra cứu hồ sơ theo mã NV / họ tên / phòng ban, đơn đang chờ duyệt.
- **Cá nhân & Chung (Mọi vai trò)**: Số dư phép năm, phiếu lương cá nhân, chấm công tháng, lịch ca tuần này, thiết bị đang giữ, khóa học & OKR của tôi, điểm thưởng & Top 5 bảng xếp hạng, ngày lễ trong năm, sinh nhật & nhân sự mới tháng này, thông báo công ty, tra ngày/giờ Việt Nam tức thì (`<10ms`).

### 3. 11 hành động thực thi 2 bước (Có thẻ xác nhận)
Kora AI chỉ **đề xuất thẻ xác nhận** ở `POST /api/v1/chat/ask` và chỉ ghi DB khi người dùng bấm **"Xác nhận thực hiện"** tại `POST /api/v1/chat/actions/execute` (server kiểm tra lại toàn bộ quyền & nghiệp vụ):

| Vai trò | Hành động hỗ trợ |
|---|---|
| **Mọi nhân viên có hồ sơ** | Chấm công vào (`check_in`), chấm công ra (`check_out`), tạo đơn nghỉ phép (`create_leave`), đăng ký tăng ca (`create_overtime`), xin đổi ca (`create_shift_swap`), giải trình chấm công (`create_correction`), xin giấy xác nhận công tác/lương (`create_certificate`), tặng kudos (`create_kudos`) |
| **Manager / HR / Admin** | Duyệt hoặc từ chối đơn nghỉ phép đúng cấp (`decide_leave`) |
| **Chỉ HR / Admin** | Đăng thông báo toàn công ty (`create_announcement`), khởi tạo Báo cáo điều hành tuần/tháng (`generate_briefing`) |

---

## Tài khoản demo & phân quyền RBAC

Dữ liệu mẫu sinh bởi `server/seed.py` (chạy lại nhiều lần không trùng) gồm **50 nhân viên / 5 phòng ban** (Kinh doanh, Kỹ thuật, Nhân sự, Marketing, Kế toán):

| Vai trò | Email | Mật khẩu | Phạm vi dữ liệu |
|---|---|---|---|
| **Admin** | `admin@hrm.local` | `Admin@123` | Toàn công ty + quản trị tài khoản hệ thống (tài khoản thuần quản trị, không gắn hồ sơ NV) |
| **HR** | `hr@hrm.local` | `Hr@12345` | Toàn công ty: nhân sự, tuyển dụng, kho tri thức RAG, bảng lương, duyệt cấp cuối |
| **Manager** | `manager@hrm.local` | `Manager@123` | Chỉ nhân sự thuộc phòng ban / nhóm mình quản lý, duyệt cấp 1 |
| **Employee** | `employee@hrm.local` | `Employee@123` | Chỉ dữ liệu cá nhân (tự phục vụ: chấm công, nghỉ phép, phiếu lương, đào tạo, điểm thưởng) |

- Nhóm HR mở rộng (mật khẩu `Hr@12345`): `hang.pt@hrm.local`, `tuan.vm@hrm.local`, `linh.dn@hrm.local`, `bao.bq@hrm.local`, `tam.ht@hrm.local`.
- 40 nhân viên `NV0011`–`NV0050` đăng nhập theo mẫu `ten.ho@hrm.local` (trưởng nhóm: `Manager@123`, nhân viên: `Employee@123`).
- Trang tuyển dụng công khai không cần đăng nhập: `http://localhost:5173/jobs`.

---

## Công nghệ sử dụng

| Tầng | Stack chính |
|---|---|
| **Frontend** (`client/`) | React 19, Vite 5, React Router 6, TanStack Query 5, Tailwind CSS 3.4, Motion (`motion/react`), Lucide Icons, Recharts, `qrcode.react` |
| **Backend** (`server/`) | Python 3.11+, Flask 3, SQLAlchemy 2, Flask-Migrate, Flask-JWT-Extended 4, Marshmallow 3, Flask-Limiter 3, `pypdf` |
| **Cơ sở dữ liệu** | SQLite (dev local mặc định) / PostgreSQL + `psycopg2-binary` (production) |
| **Mobile** (`mobile/`) | Android (Kotlin / Gradle) kết nối chung REST API `/api/v1` — xem [docs/mobile-app.md](docs/mobile-app.md) |
| **AI Provider** | Giao thức OpenAI-compatible (Google AI Studio Gemini hoặc OpenAI) cho Chat & Embedding |

---

## Cài đặt & chạy local

Yêu cầu tối thiểu: **Git**, **Python 3.11+**, **Node.js 18+** (hoặc chỉ **Docker** nếu dùng Compose).

### Cách 1 — Khởi động tự động 1 lệnh

**Windows (PowerShell):**
```powershell
.\run.ps1
```
*(hoặc chạy trực tiếp `run.bat` / `CHAY-DU-AN.bat`)*

**macOS / Linux:**
```bash
./run.sh
```

Script tự tạo virtualenv, cài thư viện, chạy `seed.py`, khởi động Flask (`:5000`) và Vite (`:5173`).

### Cách 2 — Docker Compose

```bash
docker compose up --build
```

### Cách 3 — Chạy thủ công từng phần

**Backend (cổng `5000`):**
```bash
cd server
python -m venv .venv
# Windows (PowerShell): .venv\Scripts\Activate.ps1
# macOS / Linux:        source .venv/bin/activate
pip install -r requirements.txt
pip install tzdata   # cần thiết trên Windows để hỗ trợ múi giờ Asia/Ho_Chi_Minh
python seed.py       # khởi tạo DB + dữ liệu mẫu (idempotent)
python run.py
```

**Frontend (cổng `5173`, tự proxy `/api` sang `http://127.0.0.1:5000`):**
```bash
cd client
npm install
npm run dev
```

Mở trình duyệt tại **`http://localhost:5173`**.

---

## Cấu hình AI

Sao chép `server/.env.example` thành `server/.env` (tuyệt đối không commit `.env`):

### Dùng Google AI Studio (Gemini — khuyến nghị)
```env
AI_PROVIDER=openai
AI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai
AI_MODEL=gemini-3.5-flash-lite
AI_EMBEDDING_MODEL=gemini-embedding-001
AI_API_KEY=<khoa-api-google-ai-studio>
```

### Dùng OpenAI
```env
AI_PROVIDER=openai
AI_MODEL=gpt-4o-mini
AI_EMBEDDING_MODEL=text-embedding-3-small
AI_API_KEY=<khoa-api-openai>
```

> Khi chưa đặt `AI_API_KEY`: toàn bộ nghiệp vụ HRM, 24 tool tra cứu DB (nhận diện ý định tất định), 11 hành động 2 bước và tìm kiếm RAG BM25 vẫn chạy bình thường. Sau khi thêm key, mở **Kora AI → Kho tri thức → Bổ sung Vector** để tạo embedding cho các tài liệu sẵn có.

Chi tiết toàn bộ biến môi trường xem tại [docs/env.md](docs/env.md).

---

## Kiểm thử

**Backend (`pytest`):**
```bash
cd server
# Kiểm thử trọng tâm Kora AI (RAG, RBAC, 24 tools, 11 actions, chống N+1, cấm xoá DB)
.venv/Scripts/python -m pytest tests/test_agent_capabilities.py tests/test_rag_optimization.py tests/test_chat_no_delete.py tests/test_chat_query_counts.py -q

# Chạy toàn bộ test suite
.venv/Scripts/python -m pytest -q
```

**Frontend (production build check):**
```bash
cd client
npm run build
```

---

## Cấu trúc dự án

```text
web-hrm-ai/
├── client/                         # Frontend React 19 + Vite 5 + Tailwind CSS
│   ├── public/                     # logo.jpg, agent-avatar.jpg
│   └── src/
│       ├── app/                    # AuthContext, router (lazy-loaded 40+ pages)
│       ├── components/             # UI Kit (Card, StatCard, Modal, Button...) + motion
│       ├── features/               # Module theo nghiệp vụ (dashboard, chatbot, orgchart, ...)
│       ├── layouts/                # AppLayout (sidebar RBAC 4 vai trò, topbar, tìm kiếm ⌘K)
│       └── styles/                 # tokens.css, base.css, astryx.css, tailwind.css
├── server/                         # Backend Flask 3 + SQLAlchemy 2
│   ├── app/
│   │   ├── ai_service/             # Provider abstraction (Chat + Embedding + Retry)
│   │   ├── blueprints/             # 35+ module API REST (/api/v1/*)
│   │   │   └── chat/               # RAG hybrid (services.py), 24 tools, 11 actions
│   │   └── models/                 # SQLAlchemy models theo miền nghiệp vụ
│   ├── tests/                      # Pytest suite (RBAC, RAG, actions, query counts, no-delete)
│   ├── seed.py                     # Seed 50 NV / 5 phòng ban / 4 vai trò (idempotent)
│   └── run.py                      # Entrypoint dev server (port 5000)
├── mobile/                         # Ứng dụng Android (Kotlin/Gradle)
├── docs/                           # Tài liệu kiến trúc, mở rộng, triển khai, bảo mật
├── docker-compose.yml              # Chạy full-stack bằng Docker
└── run.ps1 / run.bat / run.sh      # Script khởi động nhanh 1 lệnh
```

---

## Tài liệu tham khảo (`docs/`)

- Kiến trúc & thiết kế: [architecture-current.md](docs/architecture-current.md) · [architecture.md](docs/architecture.md) · [frontend-design-v4.md](docs/frontend-design-v4.md)
- Nâng cấp AI & RAG: [rag-upgrade.md](docs/rag-upgrade.md) · [feature-expansion-v6.md](docs/feature-expansion-v6.md)
- Mở rộng tính năng: [feature-expansion-v2.md](docs/feature-expansion-v2.md) · [feature-expansion-v3.md](docs/feature-expansion-v3.md) · [feature-expansion-v4.md](docs/feature-expansion-v4.md) · [feature-expansion-v5.md](docs/feature-expansion-v5.md)
- Triển khai & vận hành: [deployment.md](docs/deployment.md) · [env.md](docs/env.md) · [operations-status.md](docs/operations-status.md) · [security.md](docs/security.md)
- Ứng dụng di động: [mobile-app.md](docs/mobile-app.md) · [mobile-api-map.md](docs/mobile-api-map.md)

---

## Bảo mật & nguyên tắc thiết kế

- **RBAC thực thi tại Backend**: mọi route và mọi tool của Kora AI tự giới hạn phạm vi dữ liệu (`employee` / `manager` / `hr` / `admin`); UI chỉ điều hướng hiển thị.
- **AI không bao giờ xoá dữ liệu DB**: guard test `tests/test_chat_no_delete.py` quét toàn bộ `chat/`, `people_ai/`, `ai/` và fail nếu có bất kỳ lệnh xoá bản ghi nào.
- **Bảo vệ bí mật**: khóa API AI chỉ nằm trên server (`server/.env`), không truyền xuống trình duyệt; mật khẩu demo chỉ dùng cho môi trường dev/demo.
- **Upload an toàn**: kiểm tra allowlist định dạng và giới hạn dung lượng cho CV, tài liệu quy chế và hồ sơ điện tử.
