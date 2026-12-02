# CHƯƠNG 5. KIỂM THỬ VÀ ĐÁNH GIÁ HỆ THỐNG — PHẦN PHÂN HỆ P1 (TUYỂN SINH, KHẢO THÍ & ĐỊNH DANH)

> **Hướng dẫn ghép báo cáo**: Nội dung dưới đây gồm **Mục 5.1** và **Mục 5.2** dành cho **Phân hệ P1 — Tuyển sinh, Khảo thí & Định danh (`Admission Service`)**, có thể ghép trực tiếp vào Chương 5 của Báo cáo tổng. Toàn bộ số liệu, mã test, tệp log và hình ảnh minh chứng đều trích xuất từ kết quả thực thi thực tế tại thư mục `04. Testing/P1_TuyenSinh/`.

---

## 5.1. Kế hoạch và Kịch bản Kiểm thử Phân hệ P1 (Admission & Identity Service)

### 5.1.1. Mục tiêu và Phạm vi kiểm thử

Công tác kiểm thử đối với phân hệ **P1 — Tuyển sinh, Khảo thí & Định danh (`services/admission/`)** hướng tới 4 mục tiêu trọng tâm:

1. **Xác minh tính đúng đắn của các yêu cầu chức năng (`FR-IAM-*`, `FR-FAC-*`, `FR-ACA-*`, `FR-TST-*`, `FR-ENR-*`, `FR-OPS-*`)**: Đảm bảo toàn bộ quy trình nghiệp vụ từ xác thực định danh, quản lý khóa học/phòng học/lớp học, khảo thí đầu vào 3 kỹ năng cho đến tiếp nhận đơn, giữ chỗ 48 giờ và xét duyệt nhập học hoạt động đúng đặc tả.
2. **Bảo vệ tuyệt đối các Quy tắc Bất biến (System Invariants)**: Đặc biệt là ngăn chặn vượt sĩ số tối đa (`INV-ADM-01`), duy trì tính duy nhất mã khóa học (`INV-ADM-02`), tuân thủ máy trạng thái đơn đăng ký (`INV-ADM-03`), chuẩn định dạng `snake_case` (`INV-SYS-01`), cô lập schema dữ liệu (`INV-SYS-02`) và kiểm soát truy cập theo vai trò (`INV-SEC-01..03`).
3. **Kiểm chứng khả năng chịu tranh chấp đồng thời (Concurrency & Idempotency)**: Kiểm tra hành vi khóa bi quan (`PESSIMISTIC_WRITE`) và PostgreSQL transaction advisory lock trong các tình huống hai giao dịch cùng đăng ký slot cuối, đặt trùng phòng/giáo viên, xoay vòng Refresh Token song song, gia hạn giữ chỗ 48 giờ và xử lý trùng lặp webhook thanh toán.
4. **Kiểm tra tích hợp qua API Gateway và Giao diện Web**: Xác minh luồng gọi API qua cổng Nginx (`:8080`), định dạng JSON chuẩn `{success, data/error, message}`, xử lý ngoại lệ tập trung không lộ StackTrace và khả năng hiển thị trên trình duyệt thực tế.

### 5.1.2. Môi trường và Công cụ kiểm thử

Hệ thống kiểm thử cho phân hệ P1 được thiết lập theo kiến trúc đa tầng trên môi trường thực tế như sau:

| Thành phần | Cấu hình / Phiên bản sử dụng | Vai trò trong kiểm thử |
|---|---|---|
| **Backend Runtime** | OpenJDK `21.0.13.1`, Apache Maven `3.9.16`, Spring Boot `3.3.4` | Biên dịch và thực thi Unit Test, HTTP Security Test và Spring Boot Integration Test. |
| **Cơ sở dữ liệu** | PostgreSQL `16.16` (Alpine container `ec-postgres`, cổng `5432`) | CSDL `english_center` phục vụ kiểm thử sống qua Gateway; CSDL `admission_qa_v1` độc lập (nạp `scripts/init-db.sql` + 6 migration SQL) chạy `AdmissionPostgresTest`. |
| **Container & Gateway** | Docker Compose 6 containers (`ec-postgres`, `ec-admission`, `ec-student`, `ec-learning`, `ec-finance`, `ec-gateway`) | Kiểm thử E2E qua Nginx API Gateway (`http://127.0.0.1:8080`) với cấu hình định tuyến và static mount thực tế. |
| **Frontend Test Runner** | Node.js `v22.22.1` (`node --test`) | Chạy bộ kiểm thử hồi quy giao diện (`regression.cjs`) và vòng đời phiên/token (`session.cjs`). |
| **Invariant Checker** | Python `3.14.4` (`unittest`) | Thực thi bộ kiểm thử 15 bất biến toàn hệ thống tại `tests/invariants/`. |
| **Browser Verification** | Mozilla Firefox `161.0` (headless) + Geckodriver `0.37.1` | Kiểm tra khả năng render dữ liệu thật và chụp ảnh bằng chứng `.png` cho 9 trang giao diện. |

### 5.1.3. Thiết kế Kịch bản Kiểm thử (Test Cases)

Bộ kịch bản kiểm thử cho phân hệ P1 được tổ chức thành **5 nhóm nghiệp vụ** với tổng cộng **25 nhóm kịch bản tổng hợp (`TC-P1-01` đến `TC-P1-25`)**, bao phủ **309 lượt kiểm tra tự động và E2E**:

1. **Nhóm 1 — Định danh, Xác thực & Kiểm toán (`TC-P1-01` .. `TC-P1-06`)**:
   - Đăng nhập cấp cặp JWT kép (`Access Token 15m` / `Refresh Token 7d`), kiểm tra `/auth/me`.
   - Từ chối sai mật khẩu (`401 AUTH_INVALID_CREDENTIALS`), ghi nhận nhật ký `LOGIN_FAILED` bền vững sau rollback và kích hoạt khóa tạm thời (`403`) khi sai 5 lần liên tiếp.
   - Cơ chế Refresh Token Rotation và chặn replay token cũ dưới điều kiện tranh chấp đồng thời.
   - Chặn sử dụng Refresh Token ở header `Authorization: Bearer`, vô hiệu hóa ngay lập tức Access JWT khi tài khoản bị khóa (`is_active = false`).
   - Quy trình đăng ký học viên, gửi email xác minh/đặt lại mật khẩu (token băm dùng 1 lần, hạn 15 phút) qua SMTP loopback; quy trình ADMIN tạo nhân sự bắt buộc đổi mật khẩu lần đầu (`403 AUTH_PASSWORD_CHANGE_REQUIRED`).

2. **Nhóm 2 — Cơ sở vật chất & Đào tạo (`TC-P1-07` .. `TC-P1-11`)**:
   - Kiểm tra danh mục khóa học và chặn trùng mã khóa học (`409 ADM_COURSE_CODE_EXISTS` — `INV-ADM-02`).
   - Kiểm tra phân quyền danh mục phòng học (`STAFF`/`ADMIN` được phép `200`, `STUDENT` bị chặn `403`) và bảo vệ sức chứa hai chiều giữa `rooms.capacity` và `classes.max_students`.
   - Động cơ chống xung đột lịch (`ConflictEngine`) cho phòng học và giảng viên theo mẫu ngày (`DAILY`, `MON_WED_FRI`, `SAT_SUN`) và khung giờ, đồng bộ bằng PostgreSQL transaction advisory lock khi mở/cập nhật lớp song song.
   - Tính toán số chỗ khả dụng thời gian thực (`available_slots = max_students - approved - active_held`) và quy trình hủy lớp cascade sang trạng thái đơn tương ứng.

3. **Nhóm 3 — Khảo thí Đầu vào (`TC-P1-12` .. `TC-P1-14`)**:
   - Khởi tạo lượt thi công khai (`attempt_id`, `attempt_token`, `server_now`, `expires_at`), ẩn đáp án đúng khỏi đề thi và chặn truy cập ẩn danh đoán ID.
   - Chấm điểm tự động trên server tách riêng 3 kỹ năng (`LISTENING`, `READING`, `GRAMMAR`), chặn nộp bài quá hạn (`400 ADM_ATTEMPT_EXPIRED`) và đảm bảo nộp đồng thời chỉ chấm một lần.
   - Kiểm tra quy tắc đề xuất khóa học theo dải điểm (chặn trùng lấn dải điểm `ADM_RULE_OVERLAP`) và trả về lớp học còn chỗ.

4. **Nhóm 4 — Tuyển sinh, Giữ chỗ 48h, Webhook & Đồng bộ (`TC-P1-15` .. `TC-P1-20`)**:
   - Tranh chấp slot cuối cùng giữa 2 transaction đồng thời trên PostgreSQL (`INV-ADM-01`): chỉ một giao dịch tạo đơn `PENDING` thành công, giao dịch còn lại nhận `ADM_CLASS_FULL`.
   - Kiểm tra State Machine (`INV-ADM-03`): chặn chuyển đơn `CANCELLED`/`REJECTED`/`EXPIRED` sang `APPROVED`.
   - Gia hạn giữ chỗ 48 giờ có điều kiện tiên quyết `expected_hold_expires_at` (`409 ADM_HOLD_CONFLICT` khi gửi lặp, `400 ADM_HOLD_EXPIRED` khi quá hạn dù job quét chưa chạy).
   - Tiếp nhận yêu cầu xác nhận tiền mặt (`202 NEEDS_FINANCE_CONFIRMATION`), kiểm tra bảo mật `X-Internal-Secret` và tính idempotent của webhook thanh toán, cùng Outbox Retry Worker đồng bộ hồ sơ sang `Student Service`.

5. **Nhóm 5 — Xuất dữ liệu, Báo cáo BI, Frontend & Invariants (`TC-P1-21` .. `TC-P1-25`)**:
   - Xuất file CSV UTF-8 BOM danh sách lớp và bảng điểm khảo thí kèm kiểm soát phân quyền (`STAFF`/`ADMIN`).
   - Kiểm tra dữ liệu phễu chuyển đổi, tỷ lệ lấp đầy, tỷ lệ đăng nhập lỗi (`BI-FUN`, `BI-OCC`, `BI-USR`, `BI-SEC`) và tách biệt quyền xem chỉ số bảo mật (`ADMIN` only).
   - Kiểm thử hồi quy Frontend (`regression.cjs`, `session.cjs`), bộ 15 bất biến (`tests/invariants/`), kiểm thử E2E qua Gateway và kiểm tra hiển thị giao diện thực tế bằng trình duyệt Firefox.

---

## 5.2. Kết quả Kiểm thử và Đánh giá Phân hệ P1

### 5.2.1. Tổng hợp kết quả thực thi kiểm thử

Sau khi hoàn tất xây dựng và chạy đồng bộ toàn bộ các bộ kiểm thử vào ngày **02/12/2026**, phân hệ P1 đạt tỷ lệ vượt qua **309/309 (100%)** lượt kiểm tra trên tất cả các tầng, **không có lỗi (`0 Failed`) và không có test bị bỏ qua (`0 Skipped`)**:

| STT | Bộ kiểm thử | Phạm vi xác minh | Tổng số | Đạt (Pass) | Lỗi (Fail) | Bỏ qua (Skip) | Tệp log minh chứng (`04. Testing/P1_TuyenSinh/`) |
|:---:|---|---|---:|---:|---:|---:|---|
| 1 | **Java Unit & Security Tests** | 25 lớp test (`AuthServiceTest`, `EnrollmentServiceTest`, `ConflictEngineTest`, `CourseServiceTest`, `ClassServiceTest`, `RoomServiceTest`, `PlacementTestServiceTest`, `ExportHttpSecurityTest`, `WebhookSecurityTest`,...) | 119 | 119 | 0 | 0 | `logs/03_admission_backend_maven_postgres.log` |
| 2 | **PostgreSQL 16 Integration (`AdmissionPostgresTest`)** | Chạy thật với PostgreSQL 16.16 (`admission_qa_v1`), HTTP server cổng ngẫu nhiên, SMTP loopback và đa luồng concurrency barrier | 112 | 112 | 0 | 0 | `logs/03_admission_backend_maven_postgres.log` |
| 3 | **Frontend Regression (`regression.cjs`)** | Anti-XSS, đồng bộ `server_now` bài thi, giữ chỗ 48h, yêu cầu CASH, BI dashboard | 18 | 18 | 0 | 0 | `logs/02_frontend_node_regression.log` |
| 4 | **Frontend Session (`session.cjs`)** | Token theo tab, Web Locks chống refresh replay, hàng đợi retry 401, logout thu hồi token | 19 | 19 | 0 | 0 | `logs/02_frontend_node_regression.log` |
| 5 | **System Invariants (`tests/invariants/`)** | 15 quy tắc bất biến P0/P1 xuyên 4 microservice (`INV-ADM-*`, `INV-SEC-*`, `INV-SYS-*`, `INV-STU-*`, `INV-LRN-*`, `INV-FIN-*`) | 15 | 15 | 0 | 0 | `logs/01_invariant_tests.log` |
| 6 | **Live API Gateway E2E Smoke** | 17 kịch bản HTTP thật qua `http://127.0.0.1:8080` (`ec-gateway` $\rightarrow$ `ec-admission` $\rightarrow$ `ec-postgres`) | 17 | 17 | 0 | 0 | `logs/04_e2e_api_gateway_smoke.log` |
| 7 | **Live Browser UI (Firefox 161)** | Kiểm tra tải trang và dữ liệu thật trên 9 trang giao diện Portal & Admission | 9 | 9 | 0 | 0 | `logs/05_ui_firefox_smoke.log` + `01_*.png` .. `09_*.png` |
| | **TỔNG CỘNG** | **Toàn bộ 7 tầng kiểm thử phân hệ P1** | **309** | **309** | **0** | **0** | **`04. Testing/P1_TuyenSinh/`** |

### 5.2.2. Phân tích bằng chứng kiểm thử trọng yếu

1. **Bảo toàn tính toàn vẹn dữ liệu và chống tranh chấp trên PostgreSQL 16**:
   - Trong bài test `concurrentRegistrationCannotOversellLastSlot`, khi hai luồng giao dịch đồng thời đăng ký vào vị trí trống cuối cùng của lớp học, cơ chế khóa hàng `PESSIMISTIC_WRITE` trên bản ghi lớp giúp hệ thống tuần tự hóa kiểm tra sĩ số: đúng 1 giao dịch tạo được đơn `PENDING` và giao dịch thứ hai nhận mã lỗi `ADM_CLASS_FULL` (không vượt `max_students`).
   - Các bài test `bookingConcurrentRoomCreatesSerialize`, `bookingConcurrentTeacherCreatesSerialize` và `holdExpirationWaitsForExtensionAndRechecksDeadline` xác nhận PostgreSQL transaction advisory lock và row lock ngăn chặn đặt trùng lịch phòng/giáo viên cũng như xung đột giữa tác vụ hết hạn giữ chỗ và thao tác gia hạn.
2. **Bảo mật xác thực, phân quyền và chuẩn hóa hợp đồng API**:
   - Qua Gateway `http://127.0.0.1:8080`, kiểm thử sống (`TC-API-01` .. `TC-API-17`) xác nhận tài khoản `ADMIN`, `STAFF`, `STUDENT` đăng nhập nhận đúng JWT, Refresh Token Rotation thu hồi token cũ ngay khi xoay vòng và từ chối `HTTP 401` nếu tái sử dụng token cũ (`TC-API-07`).
   - Các ranh giới phân quyền được thực thi nghiêm ngặt: `STUDENT` truy cập `/api/admission/rooms` bị từ chối `HTTP 403`; `STAFF` truy cập `/api/admission/bi/security-engagement` bị từ chối `HTTP 403` (chỉ `ADMIN` nhận `HTTP 200`); tạo khóa học trùng mã nhận `HTTP 409 ADM_COURSE_CODE_EXISTS`.
3. **Giao diện người dùng thực tế hoạt động đồng bộ với Backend**:
   - Kiểm thử trực quan bằng Mozilla Firefox `161.0` trên 9 trang (`01_login_page.png` đến `09_admission_account.png`) cho thấy dữ liệu seed và dữ liệu vận hành hiển thị chính xác: danh mục 4 khóa học (`courses.html`), 3 lớp học kèm sĩ số/slot (`classes.html`), danh sách phòng học (`rooms.html`), bàn tuyển sinh với bộ đếm ngược giữ chỗ `47h 57m 27s` (`enrollments.html` — ảnh `06_admission_enrollments.png`), và trang Báo cáo BI hiển thị tỷ lệ đơn duyệt `66.67%`, tỷ lệ lấp đầy `3.17%` (`bi-dashboard.html` — ảnh `08_admission_bi_dashboard.png`).

### 5.2.3. Đánh giá mức độ hoàn thiện và các giới hạn ghi nhận

- **Điểm đạt**: Phân hệ P1 (`Admission Service`) đã hoàn thiện đầy đủ toàn bộ các luồng lõi về định danh IAM, quản lý cơ sở vật chất/khóa học/lớp học, khảo thí đầu vào, đăng ký giữ chỗ 48 giờ, xuất CSV và báo cáo BI nội bộ; đạt **309/309** kiểm thử tự động và E2E sống qua Docker Compose.
- **Giới hạn và điểm cần lưu ý khi nghiệm thu liên phân hệ**:
  1. Trong `AdmissionPostgresTest`, hai client liên service (`FinanceServiceClient`, `StudentServiceClient`) được giả lập ở mức HTTP client và cron quét hết hạn 5 phút được tắt trong fixture để kiểm soát thời điểm kiểm tra transaction hết hạn một cách xác định.
  2. Các chỉ số tài chính trên BI (`BI-REV-01` dư nợ, `BI-REV-02` doanh thu thực thu) và luồng xác nhận thu tiền mặt (`CASH`) hiện giữ trạng thái chờ hợp đồng dữ liệu đầy đủ từ phía `Finance Service` (API trả `UNAVAILABLE` / `202 NEEDS_FINANCE_CONFIRMATION` thay vì tự suy diễn số liệu).
  3. Một số chức năng quản trị phụ trợ trên UI (trang quản trị biên soạn ngân hàng đề và trang quản trị nhân sự chuyên biệt cho Admin) hiện chủ yếu thao tác qua REST API backend; có thể bổ sung màn hình giao diện tương ứng trong các đợt nâng cấp tiếp theo.
  4. **Lưu ý dữ liệu khởi tạo theo thời gian**: Trong `scripts/init-db.sql`, bản ghi seed voucher `KHAI_GIANG_2026` có `expires_at = '2026-11-30 23:59:59'`; khi khởi tạo CSDL mới sau ngày 30/11/2026 (như ngày chạy kiểm thử 02/12/2026), giá trị mặc định `valid_from = CURRENT_TIMESTAMP` lớn hơn `expires_at` dẫn đến vi phạm ràng buộc `chk_voucher_dates` ở schema `finance` (không ảnh hưởng đến schema `admission`, nhưng cần cập nhật ngày hiệu lực seed voucher khi triển khai mới).
