# CHƯƠNG 5. XÂY DỰNG VÀ KIỂM THỬ HỆ THỐNG — PHẦN PHÂN HỆ P4 (QUẢN LÝ TÀI CHÍNH & HỌC PHÍ)

> **Hướng dẫn ghép báo cáo**: Nội dung dưới đây là phần viết hoàn chỉnh của **Phân hệ P4 — Quản lý Tài chính & Học phí (`Finance Service`)** để ghép trực tiếp vào Chương 5 của Báo cáo tổng. Toàn bộ số liệu, ca kiểm thử, tệp log (`logs/01..05`) và hình ảnh minh chứng (`01..09.png`) đều trích xuất từ lần chạy thực tế tại thư mục `04. Testing/P4_TaiChinh/`.

---

## 5.4. Kết quả xây dựng module tài chính

Module Quản lý Tài chính và Học phí là Phân hệ 4 của hệ thống, được xây dựng dưới dạng dịch vụ độc lập `Finance Service`. Module phụ trách toàn bộ vòng đời dòng tiền học phí của trung tâm, bao gồm cấu hình biểu phí và mã ưu đãi, tự động sinh hóa đơn chia kỳ, thu tiền mặt tại quầy, đối soát chuyển khoản VietQR, quản lý ví bảo lưu, phê duyệt hoàn tiền ba cấp và báo cáo doanh thu thực thu theo phương pháp Cash-basis.

### 5.4.1. Kiến trúc triển khai, lựa chọn chức năng trọng tâm và phân công thực hiện

Module Tài chính được triển khai thành một microservice độc lập chạy trong container `ec-finance` tại cổng nội bộ `8084`, định tuyến công khai qua Nginx API Gateway với tiền tố `/api/finance/`. Công nghệ sử dụng gồm Python 3.11, FastAPI, SQLAlchemy và PostgreSQL 16. Dữ liệu nghiệp vụ được cô lập hoàn toàn trong schema riêng `finance` tuân thủ bất biến `INV-SYS-02`, gồm 9 bảng nghiệp vụ (`tuition_fees`, `vouchers`, `invoices`, `invoice_items`, `installments`, `payments`, `student_wallets`, `wallet_transactions`, `refund_requests`) và 2 khung nhìn BI (`vw_bi_cash_revenue_monthly`, `vw_bi_voucher_campaigns`). Trường `student_id` trong `finance.invoices` lưu `user_id` của phân hệ Tuyển sinh, tách biệt với `profile_id` của phân hệ Học viên.

| Thành phần | Đường dẫn mã nguồn (`services/finance/`) | Chức năng chính |
|---|---|---|
| Backend API | `backend/main.py`, `auth.py`, `schemas.py` và `routers/{tuition, vouchers, invoices, payments, wallets, refunds, bi}.py` | Cung cấp 30 API chuẩn `snake_case`, xác thực JWT/RBAC, khóa dòng `SELECT ... FOR UPDATE`, nhận webhook VietQR và gọi callback sang Admission |
| Giao diện người dùng | `frontend/{tuition.html, invoices.html, bi-dashboard.html, js/finance-ui.js}` | Quản trị biểu phí và voucher, danh sách hóa đơn, cửa sổ thu tiền mặt nhập mã biên lai chống trùng, mã QR động, hoàn tiền ba cấp và Dashboard BI |
| Bộ kiểm thử tự động | `backend/tests/{test_finance_api.py, run_p4_live_e2e.py}`, `frontend/tests/regression.cjs` | Kiểm thử hợp đồng API, kiểm thử hồi quy chống XSS trên giao diện và 12 ca kiểm thử tích hợp đầu cuối trên Docker Compose |

Nhằm đáp ứng yêu cầu xây dựng và kiểm thử chuyên sâu cho ít nhất 20% yêu cầu quan trọng nhất của toàn hệ thống, nhóm dự án lựa chọn 6 trên tổng số 20 yêu cầu cốt lõi để hiện thực hóa sâu, đạt tỷ lệ 30%. Trong đó, Phân hệ 4 đảm nhận chức năng trọng tâm `PSE-FR-17` về thu tiền mặt chống ghi trùng biên lai kết hợp xử lý luồng liên thông `ISS-06/07` giữa ba phân hệ Finance, Admission và Student, đồng thời hoàn thiện đầy đủ năm yêu cầu còn lại từ `PSE-FR-15` đến `PSE-FR-20`. Bảng phân công thực hiện được trình bày dưới đây:

| Thành viên | Vai trò | Nội dung công việc thực hiện trong Chương 5 | Đầu ra bàn giao |
|---|---|---|---|
| **Lê Thị Thùy Chi** | Phụ trách chính xây dựng chức năng trọng tâm, tích hợp và kiểm thử | • Xây dựng và vá lỗi chức năng cốt lõi `PSE-FR-17` trên `payments.py` và `schemas.py`: chặn trùng mã biên lai trả HTTP 409 `FIN_DUPLICATE_TRANSACTION`, chặn số tiền không hợp lệ trả `FIN_INVALID_AMOUNT`.<br>• Khắc phục lỗi liên thông `ISS-06/07` từ Finance sang Admission và Student: chuẩn hóa mốc `paid_at` giữ nguyên micro giây, kiểm chứng tách biệt `user_id` và `profile_id`, sửa lỗi hạn voucher trong `scripts/init-db.sql`.<br>• Hoàn thiện giao diện quản lý hóa đơn, cửa sổ thu tiền mặt tại quầy trên `invoices.html` và giao diện báo cáo `bi-dashboard.html`.<br>• Thiết kế, lập trình kịch bản `run_p4_live_e2e.py` gồm 12 ca kiểm thử tích hợp đầu cuối, trực tiếp chạy kiểm thử trên Docker Compose, thu thập log thật `01..05.log`, chụp bộ 9 ảnh minh chứng `01..09.png` và biên soạn báo cáo Chương 5. | Mã nguồn `payments.py`, `schemas.py`, `invoices.html`, `run_p4_live_e2e.py`; bộ hồ sơ `TestCase_KetQua_P4_TaiChinh`; thư mục `logs/`, 9 ảnh `.png` và báo cáo Chương 5 |
| **Vũ Hoàng Phúc** | Phối hợp phát triển Backend và kiểm thử hợp đồng | • Xây dựng và chuẩn hóa các API nghiệp vụ phụ trợ gồm biểu phí `PSE-FR-15`, sinh hóa đơn chia kỳ `PSE-FR-16`, đối soát VietQR `PSE-FR-18`, ví bảo lưu và hoàn tiền ba cấp `PSE-FR-19`, báo cáo doanh thu `PSE-FR-20`.<br>• Thiết lập cơ chế khóa dòng bi quan `SELECT ... FOR UPDATE` trên hóa đơn và voucher chống xung đột giao dịch đồng thời.<br>• Phối hợp chạy kiểm thử hợp đồng Backend trên `test_finance_api.py` và kiểm thử hồi quy chống XSS trên `regression.cjs`. | Mã nguồn các router `tuition.py`, `vouchers.py`, `invoices.py`, `wallets.py`, `refunds.py`, `bi.py`; kết quả kiểm thử hợp đồng và hồi quy giao diện |

### 5.4.2. Kết quả hiện thực hóa các chức năng trọng tâm và bản vá kỹ thuật

**Thứ nhất, chức năng thu tiền mặt tại quầy chống ghi trùng biên lai theo yêu cầu `PSE-FR-17` và các bất biến `INV-FIN-01`, `INV-FIN-02`:**
- Nhân viên học vụ hoặc kế toán thu tiền qua API `POST /api/finance/payments/cash`.
- Hệ thống cho phép thu từng phần với trạng thái `PARTIAL` cho tới khi tất toán đủ với trạng thái `PAID`.
- Trong mỗi lần thu, hệ thống khóa dòng hóa đơn bằng câu lệnh `SELECT ... FOR UPDATE` để tránh tranh chấp.
- Số tiền nhỏ hơn hoặc bằng 0 bị từ chối với mã lỗi `FIN_INVALID_AMOUNT`.
- Hóa đơn đã tất toán bị chặn thu thêm với mã lỗi `FIN_INVOICE_ALREADY_PAID`.
- Mã biên lai nhập vào được đối chiếu với các trường `receipt_number`, `transaction_ref` và `transfer_reference` trong bảng `finance.payments`.
- Nếu mã đã tồn tại, hệ thống trả về HTTP 409 Conflict kèm mã lỗi `FIN_DUPLICATE_TRANSACTION`, không tạo thêm bản ghi và không cộng sai số tiền đã thu.

**Thứ hai, khắc phục lỗi liên thông `ISS-06/07` giữa ba phân hệ Tài chính, Tuyển sinh và Học viên:**
- Khi hóa đơn chuyển sang trạng thái `PAID`, Finance chuẩn hóa thời điểm thanh toán `paid_at` về định dạng ISO-8601 LocalDateTime theo giờ UTC, không kèm hậu tố múi giờ và giữ nguyên độ chính xác tới micro giây.
- Cách làm này giúp mốc thanh toán không bị làm tròn về trước thời điểm tạo đơn khi việc tạo đơn và thu tiền diễn ra trong cùng một giây.
- Finance gọi API `POST /api/admission/webhooks/payment-success` kèm khóa nội bộ `X-Internal-Secret` và trả về rõ ràng kết quả đồng bộ gồm `admission_callback.synced` và `enrollment_status`.
- Admission duyệt đơn sang `APPROVED` rồi chuyển yêu cầu sang Student Service để tạo hồ sơ học viên mang mã dạng `HV-YYYY-NNNN`, đảm bảo liên kết đúng giữa `user_id` và `profile_id`.
- Khi Finance từ chối giao dịch với các mã lỗi 409, 422 hoặc 403, toàn bộ giao dịch được hoàn tác, đơn tuyển sinh giữ nguyên trạng thái `PENDING` và Student không tạo hồ sơ.

**Thứ ba, hoàn thiện các nghiệp vụ tài chính còn lại từ `PSE-FR-15` đến `PSE-FR-20` và sửa lỗi dữ liệu mẫu:**
- Sửa lỗi dữ liệu mẫu: ngày hết hạn của voucher `KHAI_GIANG_2026` trong tệp `scripts/init-db.sql` bị gán cứng, khiến ràng buộc `chk_voucher_dates` báo lỗi khi khởi tạo cơ sở dữ liệu sau ngày 30/11/2026; nhóm đã chuyển sang mốc động `CURRENT_TIMESTAMP + INTERVAL '30 days'`.
- `PSE-FR-15`: tra cứu biểu phí và kiểm tra voucher.
- `PSE-FR-16`: tự động sinh hóa đơn chia kỳ, không trùng lặp theo `enrollment_id`.
- `PSE-FR-18`: sinh mã VietQR động và đối soát webhook ngân hàng không cộng trùng.
- `PSE-FR-19`: khóa rút tiền mặt từ ví bảo lưu và hoàn tiền ba cấp, chặn trường hợp học quá ba buổi.
- `PSE-FR-20`: báo cáo doanh thu thực thu.

---

## 5.5. Kiểm thử hệ thống module tài chính

### 5.5.1. Tổng quan về kiểm thử phần mềm

#### 5.5.1.1. Khái niệm và mục tiêu của kiểm thử phần mềm
Kiểm thử phần mềm là quá trình thẩm định và xác minh có hệ thống nhằm đánh giá mức độ đáp ứng của phần mềm so với đặc tả yêu cầu, các yêu cầu phi chức năng và các quy tắc bất biến nghiệp vụ đã thiết kế. Với module Tài chính, kiểm thử hướng tới ba mục tiêu chính: phát hiện và ngăn chặn sớm các sai lệch tài chính như ghi trùng biên lai hoặc cộng trùng tiền từ webhook; bảo đảm dữ liệu nhất quán giữa Finance, Admission và Student, không phát sinh hồ sơ học viên ảo khi thanh toán thất bại; và xác nhận phân quyền RBAC cùng cô lập dữ liệu học viên trước khi hợp nhất lên nhánh `dev`.

#### 5.5.1.2. Các cấp độ và phương pháp kiểm thử áp dụng
Nhóm kết hợp kiểm thử hộp trắng để rà soát mã nguồn, hợp đồng API, ràng buộc bất biến và chống tấn công XSS cùng kiểm thử hộp đen gửi yêu cầu HTTP thực tế qua API Gateway theo phân lớp tương đương và giá trị biên trên 5 tầng kiểm thử liên hoàn: Invariant Tests, Frontend Regression Tests, Backend Contract Tests, Live API Gateway E2E Tests và Live UI Verification.

### 5.5.2. Mô hình kiểm thử được áp dụng trong đề tài

Đề tài áp dụng mô hình kim tự tháp kiểm thử kết hợp với mô hình chữ V rút gọn. Mỗi yêu cầu nghiệp vụ từ `PSE-FR-15` đến `PSE-FR-20` cùng lỗi liên thông `ISS-06/07` đều được ánh xạ tới các ca kiểm thử cụ thể và tự động hóa thành kịch bản tái chạy được.

#### 5.5.2.1. Kế hoạch kiểm thử
- **Môi trường kiểm thử**: Hệ thống Docker Compose gồm 6 container `ec-postgres` (`:5432`), `ec-admission` (`:8081`), `ec-student` (`:8082`), `ec-learning` (`:8083`), `ec-finance` (`:8084`) và `ec-gateway` (`:8080`).
- **Công cụ kiểm thử**: `Python unittest`, `Node.js node:test`, kịch bản tự động `run_p4_live_e2e.py` và trình duyệt Chromium `1440x900`.
- **Tiêu chí nghiệm thu**: 100% ca kiểm thử ở tất cả các tầng đạt `PASS`, lưu đầy đủ 5 tệp log `01..05.log` và 9 ảnh chụp `01..09.png` trong `04. Testing/P4_TaiChinh/`.

#### 5.5.2.2. Kết quả kiểm thử

| Tầng kiểm thử | Phạm vi kiểm tra | Kết quả | Tệp log minh chứng |
|---|---|---|---|
| 1. Kiểm thử bất biến hệ thống | 15 quy tắc bất biến về tài chính, bảo mật và kiến trúc | **15/15 PASS** | `logs/01_invariant_tests.log` |
| 2. Kiểm thử hồi quy giao diện | Chống XSS trên `tuition.html`, `invoices.html`, `bi-dashboard.html` | **3/3 PASS** | `logs/02_frontend_node_regression.log` |
| 3. Kiểm thử hợp đồng Backend | Cấu trúc 30 API, khóa nội bộ, quy tắc `PSE-FR-17` và `ISS-06/07` | **5/5 PASS** | `logs/03_finance_backend_contract.log` |
| 4. Kiểm thử tích hợp đầu cuối | 12 kịch bản thực tế qua API Gateway cổng `8080` | **12/12 PASS** | `logs/04_e2e_api_gateway_smoke.log` |
| 5. Kiểm tra trực quan UI & API | 9 màn hình thực tế & đối chiếu log đồng bộ container | **9/9 PASS** | `logs/05_docker_services_sync.log` + `01..09.png` |

**Bảng chi tiết kết quả 12 ca kiểm thử tích hợp đầu cuối:**

| Mã TC | Yêu cầu | Kịch bản kiểm thử | Kết quả thực tế | Đánh giá |
|---|---|---|---|---|
| **TC-17A** | `PSE-FR-17` | Thu tiền mặt từng phần (PARTIAL) và tất toán đủ (PAID) kèm callback duyệt đơn | Đợt 1: HTTP 201 (PARTIAL, paid=3650000.0); Đợt 2: HTTP 201 (PAID, paid=7650000.0, callback_synced=True, enrollment=APPROVED) | **PASS** |
| **TC-17B** | `PSE-FR-17` | Chặn ghi trùng mã biên lai (receipt_number / transaction_ref) | HTTP 409, code=FIN_DUPLICATE_TRANSACTION, invoice paid_amount=0.0 | **PASS** |
| **TC-17C** | `PSE-FR-17` | Chặn số tiền âm/bằng 0 và chặn thu thêm vào hóa đơn đã PAID (INV-FIN-01) | 1. HTTP 422 (FIN_INVALID_AMOUNT); 2. HTTP 409 (FIN_INVOICE_ALREADY_PAID) | **PASS** |
| **TC-17D** | `PSE-FR-17` | Kiểm soát phân quyền RBAC API thu tiền mặt (Chặn STUDENT & chưa đăng nhập) | 1. HTTP 403 (AUTH_FORBIDDEN); 2. HTTP 401 (AUTH_UNAUTHORIZED) | **PASS** |
| **TC-INT-01** | `TC-INT / ISS-06/07` | Luồng E2E liên thông Admission -> Finance -> Admission -> Student (user_id vs profile_id) | invoice=INV-2026-0101 (PAID), enrollment #4=APPROVED, is_synced=True, user_id=8 -> profile_id=4 (HV-2026-0100) | **PASS** |
| **TC-INT-02** | `TC-INT / ISS-06/07` | Tránh lỗi ISS-06/07: Finance lỗi không được duyệt đơn hay báo tạo hồ sơ thành công | Finance HTTP 409; Admission status=PENDING, is_synced=False; Student profile exists=False | **PASS** |
| **TC-15A** | `PSE-FR-15` | Tra cứu biểu phí & kiểm tra hợp lệ Voucher (KHAI_GIANG_2026) | TuitionFees=4 dòng; discount=850000.0; mã sai HTTP 404 | **PASS** |
| **TC-16A** | `PSE-FR-16` | Tự động sinh hóa đơn chia 2 kỳ & Idempotency theo enrollment_id | Lần 1: invoice_id=7; Lần 2: invoice_id=7 (trùng khớp 100%) | **PASS** |
| **TC-18A** | `PSE-FR-18` | Sinh mã VietQR động & Đối soát Webhook ngân hàng Idempotent (INV-FIN-05) | QR OK (INV-2026-0100-K1); WH1=PAID; WH2 is_idempotent=True, paid=5000000.0 | **PASS** |
| **TC-19A** | `PSE-FR-19` | Ví bảo lưu khóa rút tiền mặt & Quy trình hoàn tiền 3 cấp (INV-FIN-06/07) | is_withdrawable=False; 5 buổi HTTP 422; luồng 3 cấp -> COMPLETED, hóa đơn=REFUNDED | **PASS** |
| **TC-20A** | `PSE-FR-20` | Báo cáo BI Doanh thu thực thu Cash-basis & Chỉ số liên kết Admission | HTTP 200; realized_revenue=30,350,000 VND; pipeline_revenue=12,300,000 VND | **PASS** |
| **TC-SEC-01** | `INV-SEC-01` | Cô lập dữ liệu Học viên (Chỉ xem hóa đơn/ví của chính mình) | Trả 2 hóa đơn (100% đúng user_id=5); xem ví #6 trả HTTP 403 | **PASS** |

**Danh mục 9 ảnh chụp minh chứng giao diện và API thực tế (`04. Testing/P4_TaiChinh/`):**
- `01_login_page.png` — Trang đăng nhập tập trung Hệ thống Quản lý Trung tâm Anh ngữ
- `02_portal_dashboard.png` — Trang tổng quan điều hướng trung tâm sau khi đăng nhập
- `03_finance_tuition_vouchers.png` — Quản lý Biểu phí khóa học và Chiến dịch Voucher (`PSE-FR-15`)
- `04_finance_invoices_list.png` — Danh sách Hóa đơn học phí với trạng thái `PENDING`, `PAID`, `REFUNDED` (`PSE-FR-16`)
- `05_finance_cash_payment_modal.png` — Cửa sổ Thu tiền mặt tại quầy nhập mã biên lai chống ghi trùng (`PSE-FR-17`)
- `06_finance_vietqr_modal.png` — Cửa sổ Sinh mã VietQR động theo kỳ đóng phí (`PSE-FR-18`)
- `07_finance_wallet_lookup.png` — Tra cứu Ví bảo lưu học viên khóa rút tiền mặt (`PSE-FR-19`)
- `08_finance_bi_dashboard.png` — Dashboard BI Doanh thu thực thu Cash-basis & Hiệu quả Voucher (`PSE-FR-20`)
- `09_finance_swagger_api.png` — Tài liệu OpenAPI 3.1 / Swagger UI của Finance Service (`:8084/docs`)
