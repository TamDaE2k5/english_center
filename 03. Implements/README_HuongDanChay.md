# HƯỚNG DẪN CÀI ĐẶT, CHẠY HỆ THỐNG & ĐÓNG GÓI MÃ NGUỒN (`dev`)

> **Dự án**: Hệ thống Quản lý Trung tâm Anh ngữ (English Center Management System)  
> **Kiến trúc**: Microservices Polyglot Monorepo (Java 21 Spring Boot 3.3 + Python 3.11 FastAPI + Vanilla Web + PostgreSQL 16 + Nginx Gateway)  
> **Nhánh mã nguồn**: `dev` (Commit gốc đóng gói: `660203a`)  
> **Liên kết Repository**: `https://github.com/TamDaE2k5/english_center/tree/dev`  
> **Bản chụp mã nguồn (Snapshot)**: `03. Implements/english_center_dev_snapshot.zip` (`2.0 MB`, xuất từ `git archive dev`)

---

## 1. Yêu cầu môi trường
- **Docker** & **Docker Compose** (khuyến nghị Docker Engine 24+ / Docker Desktop).
- **Python 3.11+** (nếu chạy bộ kiểm thử bất biến `tests/invariants/` trên máy host).
- Các cổng mạng trống trên máy: `8080`, `8081`, `8082`, `8083`, `8084`, `5432`.

---

## 2. Cấu trúc các dịch vụ & Cổng truy cập

| Thành phần | Container | Cổng | Công nghệ | Vai trò |
|---|---|---:|---|---|
| **API Gateway & Web** | `ec-gateway` | `8080` | Nginx Alpine | Điểm truy cập duy nhất, định tuyến API & phục vụ Frontend |
| **P1: Admission Service** | `ec-admission` | `8081` | Java 21 / Spring Boot 3.3 | Xác thực JWT, Khóa học, Lớp học, Phòng, Khảo thí, Tuyển sinh |
| **P2: Student Service** | `ec-student` | `8082` | Python 3.11 / FastAPI | Hồ sơ học viên, Điểm danh buổi học, Yêu cầu học vụ |
| **P3: Learning Service** | `ec-learning` | `8083` | Python 3.11 / FastAPI | Kho học liệu/Slide, Sổ điểm đánh giá, Báo cáo kết quả |
| **P4: Finance Service** | `ec-finance` | `8084` | Python 3.11 / FastAPI | Biểu phí, Voucher, Hóa đơn, Thanh toán, Ví & Hoàn tiền |
| **Database** | `ec-postgres` | `5432` | PostgreSQL 16 Alpine | 4 schema độc lập (`admission`, `student`, `learning`, `finance`) |

---

## 3. Các bước khởi chạy hệ thống (Docker Compose)

### Bước 1: Giải nén snapshot hoặc clone repository nhánh `dev`
```bash
# Cách A: Clone từ GitHub nhánh dev
git clone -b dev https://github.com/TamDaE2k5/english_center.git
cd english_center

# Cách B: Giải nén từ file đóng gói 03. Implements/english_center_dev_snapshot.zip
unzip english_center_dev_snapshot.zip -d english_center_dev
cd english_center_dev
```

### Bước 2: Cấu hình biến môi trường (`.env`)
```bash
cp .env.example .env
```
*(Nếu đã có sẵn file `.env` ở thư mục gốc thì có thể giữ nguyên cho môi trường local dev).*

### Bước 3: Khởi chạy toàn bộ 6 containers
```bash
docker compose up -d --build
```
Kiểm tra trạng thái các container:
```bash
docker compose ps
```
Khi cả 6 container (`ec-postgres`, `ec-admission`, `ec-student`, `ec-learning`, `ec-finance`, `ec-gateway`) đều ở trạng thái `Up`/`healthy`, hệ thống đã sẵn sàng.

---

## 4. Địa chỉ truy cập & Tài khoản thử nghiệm (1-Click Login)

- **Trang chủ Portal**: `http://localhost:8080/`
- **Trang đăng nhập**: `http://localhost:8080/shared/login.html`
- **Phân hệ P1 — Tuyển sinh**: `http://localhost:8080/admission/courses.html`
- **Phân hệ P2 — Học viên**: `http://localhost:8080/student/students.html`
- **Phân hệ P3 — Học tập**: `http://localhost:8080/learning/materials.html`
- **Phân hệ P4 — Tài chính**: `http://localhost:8080/finance/invoices.html`

| Vai trò | Email | Mật khẩu |
|---|---|---|
| **ADMIN** | `admin@english.edu.vn` | `admin123` |
| **STAFF (Học vụ)** | `staff@english.edu.vn` | `staff123` |
| **TEACHER (Giáo viên)** | `teacher@english.edu.vn` | `teacher123` |
| **STUDENT (Học viên)** | `student@english.edu.vn` | `student123` |

---

## 5. Kiểm thử xác minh sau khi chạy

### 5.1. Chạy bộ Invariant Tests (15 quy tắc bất biến)
```bash
python3 -m unittest discover -s tests/invariants -p "test_*.py" -v
```
Kết quả mong đợi: `Ran 15 tests ... OK`.

### 5.2. Xem lại log chạy E2E liên thông 4 phân hệ
- Log E2E thực tế: `04. Testing/E2E_LienPhanHe/e2e_4_services_flow.log`
- Báo cáo tóm tắt E2E: `04. Testing/E2E_LienPhanHe/E2E_LienPhanHe_KetQua.md`

### 5.3. Dừng hệ thống
```bash
docker compose down
```
*(Nếu muốn xóa luôn volume dữ liệu DB để nạp lại từ đầu: `docker compose down -v`).*
