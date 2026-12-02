# KẾT QUẢ KIỂM THỬ E2E LIÊN PHÂN HỆ (4 MICROSERVICES)

> **Luồng kiểm thử**: `Admission (:8081)` $\rightarrow$ `Finance (:8084)` $\rightarrow$ `Admission Webhook` $\rightarrow$ `Student (:8082)` $\rightarrow$ `Learning (:8083)` qua **Nginx API Gateway (`http://127.0.0.1:8080`)**  
> **Ngày chạy**: `2026-12-02`  
> **Log gốc**: `04. Testing/E2E_LienPhanHe/e2e_4_services_flow.log`, `04. Testing/E2E_LienPhanHe/invariants_verification.log`

---

## 1. Diễn biến luồng chạy E2E thực tế

| Bước | Phân hệ | Thao tác API qua Gateway (`:8080`) | Kết quả thực tế quan sát được | Trạng thái |
|:---:|---|---|---|---|
| **0** | IAM (`Admission`) | `POST /auth/login` cho `STAFF`, `TEACHER` (`id=3`), `STUDENT` (`user_id=5`) | Nhận đủ JWT hợp lệ cho cả 3 vai trò | **PASS** |
| **1** | **P1: Admission** | `POST /api/admission/enrollments` (`class_id=3`, `CLS-TOEIC-01`, `source=WALK_IN`) | HTTP `201`, tạo `enrollment_id=35`, trạng thái `PENDING`, `hold_expires_at` +48h, tự động gọi Finance sinh `invoice_code=INV-2026-0100` | **PASS** |
| **2a** | **P4: Finance** | `GET /api/finance/invoices` $\rightarrow$ `POST /api/finance/payments` (`4,200,000 VND`) | Tìm thấy hóa đơn `id=1` (`INV-2026-0100`), thanh toán HTTP `201`, trạng thái hóa đơn chuyển `PAID` | **PASS** |
| **2b** | **P4: Finance** (`INV-FIN-02`) | Gửi lặp `POST /api/finance/payments` với cùng `transaction_ref` | HTTP `201` idempotent: `"Giao dịch đã được ghi nhận trước đó (Idempotent)"`, không cộng tiền 2 lần | **PASS** |
| **3** | **P1 $\rightarrow$ P2: Webhook & Hồ sơ** | `GET /api/admission/enrollments/35` & `GET /api/student/students/me` | Đơn `35` tự động chuyển sang `APPROVED` qua webhook từ Finance; hồ sơ học viên `student_id=1`, `student_code=HV-2026-0001`, trạng thái `STUDYING` | **PASS** |
| **4a** | **P2: Student** | `POST /api/student/attendance` (Giáo viên `id=3` điểm danh ngày `2026-12-16`) | HTTP `201`, ghi nhận trạng thái `PRESENT` thành công | **PASS** |
| **4b** | **P2: Student** (`INV-STU-01`) | Gửi lặp `POST /api/student/attendance` cùng lớp/học viên/ngày | HTTP `400`, mã lỗi `STU_DUPLICATE_ATTENDANCE` | **PASS** |
| **5a** | **P3: Learning** (`INV-LRN-01`) | `POST /api/learning/grades` với `score=15.0 > max_score=10.0` | HTTP `400`, mã lỗi `LRN_INVALID_SCORE` | **PASS** |
| **5b** | **P3: Learning** | `POST /api/learning/grades` với `score=8.5 / 10.0` + `GET /api/learning/reports/student-summary` | Tạo điểm HTTP `201` và truy xuất báo cáo tổng hợp học viên HTTP `200` | **PASS** |

---

## 2. Kết quả kiểm thử bất biến kèm theo
- Chạy `python3 -m unittest discover -s tests/invariants -p "test_*.py" -v`: **15/15 PASS (`OK`)**.
- Toàn bộ giao tiếp liên phân hệ giữa 4 container Python/Java hoạt động thông suốt trên mạng Docker nội bộ và qua Nginx Gateway `:8080`.
