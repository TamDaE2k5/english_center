# KẾT QUẢ KIỂM THỬ PHÂN HỆ P1 — TUYỂN SINH, KHẢO THÍ & ĐỊNH DANH (`Admission Service`)

> **Phân hệ**: P1 — Tuyển sinh, Khảo thí & Định danh (`services/admission/`)  
> **Công nghệ**: Java 21, Spring Boot 3.3.4, Spring Security 6 (JWT), Spring Data JPA, PostgreSQL 16, Vanilla HTML5/CSS3/ES6+  
> **Ngày thực hiện kiểm thử**: 2026-12-02  
> **Nhánh mã nguồn**: `feature/admission` (tích hợp trên `dev`)  
> **Thư mục bằng chứng**: `04. Testing/P1_TuyenSinh/` (`logs/*.log`, `*.png`)

---

## 1. Tổng Quan & Môi Trường Kiểm Thử

### 1.1. Môi trường thực thi thực tế
- **Hệ điều hành & Runtime**: Linux, OpenJDK `21.0.13.1`, Apache Maven `3.9.16`, Node.js `v22.22.1`, Python `3.14.4`.
- **Hệ quản trị CSDL**: PostgreSQL `16.16` (Alpine container `ec-postgres`, cổng `5432`).
  - CSDL chạy hệ thống sống: `english_center` (khởi tạo từ `scripts/init-db.sql` + `AdmissionSchemaInitializer` tự động đồng bộ 6 migration scripts).
  - CSDL kiểm thử tích hợp độc lập: `admission_qa_v1` (nạp `scripts/init-db.sql` và 6 script SQL bổ sung trong `services/admission/backend/src/main/resources/db/`).
- **Cụm Docker Compose (6 containers)**: `ec-postgres`, `ec-admission` (8081), `ec-student` (8082), `ec-learning` (8083), `ec-finance` (8084), `ec-gateway` (Nginx 8080).
- **Trình duyệt kiểm thử UI**: Mozilla Firefox `161.0` headless điều khiển qua Geckodriver `0.37.1` (khung hình `1440x900`).

### 1.2. Tổng hợp kết quả toàn bộ các tầng kiểm thử

| Tầng kiểm thử | Công cụ / Lệnh thực thi | Số lượng | Pass | Fail | Skip | Log bằng chứng |
|---|---|---:|---:|---:|---:|---|
| **1. Unit & HTTP Security (Java)** | `mvn test` (25 test classes) | 119 | 119 | 0 | 0 | `logs/03_admission_backend_maven_postgres.log` |
| **2. PostgreSQL 16 Integration (`ADMISSION_PG_TEST=true`)** | `AdmissionPostgresTest` (DB `admission_qa_v1`) | 112 | 112 | 0 | 0 | `logs/03_admission_backend_maven_postgres.log` |
| **3. Frontend Business Regression (Node.js)** | `node services/admission/frontend/tests/regression.cjs` | 18 | 18 | 0 | 0 | `logs/02_frontend_node_regression.log` |
| **4. Frontend Session & Token Lifecycle (Node.js)** | `node services/admission/frontend/tests/session.cjs` | 19 | 19 | 0 | 0 | `logs/02_frontend_node_regression.log` |
| **5. System Invariant Tests (Python)** | `python3 -m unittest discover -s tests/invariants` | 15 | 15 | 0 | 0 | `logs/01_invariant_tests.log` |
| **6. Live API Gateway E2E Smoke** | HTTP requests qua `http://127.0.0.1:8080` | 17 | 17 | 0 | 0 | `logs/04_e2e_api_gateway_smoke.log` |
| **7. Live UI Rendering & Navigation** | Firefox 161 + Geckodriver qua `http://127.0.0.1:8080` | 9 trang | 9 | 0 | 0 | `logs/05_ui_firefox_smoke.log` |
| **TỔNG CỘNG** | **Tất cả các bộ kiểm thử** | **309** | **309** | **0** | **0** | **5 file logs + 9 ảnh `.png`** |

---

## 2. Danh Mục Test Case Chi Tiết & Kết Quả Thực Thi

### 2.1. Nhóm IAM — Xác thực, Token Rotation, Phân quyền & Kiểm toán (`FR-IAM-01` .. `FR-IAM-07`)

| Mã TC | Tên Test Case | Tham chiếu FR / INV | Đầu vào & Điều kiện | Kết quả mong đợi | Kết quả thực tế | Bằng chứng (`Method` / `Log`) |
|---|---|---|---|---|---|---|
| **TC-P1-01** | Đăng nhập hợp lệ cấp JWT kép | `FR-IAM-03`, `NFR-SEC-01` | `POST /auth/login` với `admin@english.edu.vn` / `staff@english.edu.vn` / `student@english.edu.vn` | HTTP 200, trả `access_token`, `refresh_token`, `user.role`, ghi audit `LOGIN_SUCCESS` | **PASS** (HTTP 200, đúng role & token) | `AuthServiceTest.testLogin_Success`, `TC-API-01..03` |
| **TC-P1-02** | Đăng nhập sai mật khẩu & Chống Brute-force | `FR-IAM-07`, `BI-SEC-01` | Gửi sai mật khẩu 1 lần và 5 lần liên tiếp | Lần sai trả 401 `AUTH_INVALID_CREDENTIALS`; `LOGIN_FAILED` được commit sau rollback; quá 5 lần trả 403 | **PASS** | `TC-API-04`, `AdmissionPostgresTest.failedLoginAuditSurvivesBusinessRejection`, `repeatedFailedLoginsStillTriggerBruteForceProtection` |
| **TC-P1-03** | Làm mới phiên (Refresh Token Rotation) & Chống Replay | `FR-IAM-04` | Gọi `POST /api/admission/auth/refresh` lấy cặp mới, sau đó gửi lại refresh token cũ (hoặc 2 luồng đồng thời) | Cấp cặp mới, thu hồi token cũ; replay token cũ trả 401 và thu hồi chuỗi phiên | **PASS** (HTTP 200 -> Replay HTTP 401) | `TC-API-06`, `TC-API-07`, `AdmissionPostgresTest.sessionConcurrentRefreshRotatesOnceAndRevokesOnReplay` |
| **TC-P1-04** | Chặn dùng Refresh Token làm Access Bearer & Khóa user | `FR-IAM-05`, `NFR-SEC-01` | Gắn refresh token vào `Authorization: Bearer` hoặc khóa user (`is_active=false`) rồi gọi API bằng access JWT cũ | Từ chối 401/403 ngay lập tức; `GET /auth/me` trả thông tin từ DB hiện tại | **PASS** | `AdmissionPostgresTest.sessionRejectsRefreshTokenAsBearer`, `disabledUserCannotUsePreviouslyIssuedAccessToken`, `TC-API-05` |
| **TC-P1-05** | Đăng ký học viên, Xác minh Email & Quên/Đổi mật khẩu | `FR-IAM-01`, `FR-IAM-06` | `POST /auth/register`, token VERIFY/SETUP/RESET qua SMTP loopback, đổi mật khẩu cần `current_password` | Token băm trong DB, dùng 1 lần, đúng `purpose`, hết hạn 15 phút bị từ chối, gửi đồng thời chỉ 1 thành công | **PASS** (SMTP loopback thật trên PG16) | `AdmissionPostgresTest.emailSetupAndPasswordRecoveryAreSingleUse`, `expiredEmailLinkIsRejected`, `verificationIsAtomicUnderConcurrentRequests` |
| **TC-P1-06** | Tạo nhân sự Staff/Teacher & Bắt buộc đổi mật khẩu lần đầu | `FR-IAM-02` | ADMIN tạo nhân sự với đủ trường BA; nhân sự đăng nhập lần đầu dùng access JWT gọi API nghiệp vụ | Tạo user thành công + audit; nhân sự chưa đổi mật khẩu bị chặn `403 AUTH_PASSWORD_CHANGE_REQUIRED` ngoài nhóm auth | **PASS** | `AdmissionPostgresTest.staffCreateRequiresBaFieldsAndRejectsInvalidInput`, `staffFirstPasswordGateAndFreshLogin`, `staffFirstPasswordCanRefreshAndLogoutWithoutUnlocking` |

### 2.2. Nhóm Cơ Sở Vật Chất & Đào Tạo — Phòng học, Khóa học, Lớp học (`FR-FAC-01..03`, `FR-ACA-01..05`)

| Mã TC | Tên Test Case | Tham chiếu FR / INV | Đầu vào & Điều kiện | Kết quả mong đợi | Kết quả thực tế | Bằng chứng (`Method` / `Log`) |
|---|---|---|---|---|---|---|
| **TC-P1-07** | Danh mục khóa học & Chống trùng mã khóa học | `FR-ACA-01`, `INV-ADM-02` | `GET /courses`; `POST /courses` với `code` đã tồn tại (`ENG-COMM-BAS`) | GET trả 4 khóa seed; POST trùng mã trả HTTP 409 `ADM_COURSE_CODE_EXISTS` | **PASS** (HTTP 409 `ADM_COURSE_CODE_EXISTS`) | `TC-API-08`, `TC-API-09`, `CourseServiceTest`, `test_inv_adm_02_course_code_unique` |
| **TC-P1-08** | Quản lý phòng học, lọc chi nhánh & RBAC | `FR-FAC-01` | STAFF gọi `GET /rooms` (có/không `branch_name`), STUDENT gọi `GET /rooms` | STAFF nhận HTTP 200 (4 phòng); STUDENT bị chặn HTTP 403 | **PASS** (STAFF 200, STUDENT 403) | `TC-API-10`, `TC-API-11`, `AdmissionPostgresTest.roomsHttpWithoutFiltersReturnsNullableBranchForStaffAndAdmin`, `roomsHttpRejectsUnauthorizedRoles` |
| **TC-P1-09** | Bảo vệ sức chứa phòng hai chiều (`Room` $\leftrightarrow$ `Class`) | `FR-FAC-03` | Giảm `room.capacity` nhỏ hơn `max_students` của lớp đang gán, hoặc tạo lớp vượt `capacity` | Từ chối cập nhật phòng/lớp; đồng bộ khóa tài nguyên khi resize phòng đồng thời với tạo/sửa lớp | **PASS** | `AdmissionPostgresTest.bookingCannotShrinkRoomBelowAssignedClass`, `bookingRoomResizeRacingCreatePreservesCapacity`, `ClassServiceTest` |
| **TC-P1-10** | Phát hiện xung đột lịch Phòng & Giảng viên (Conflict Engine) | `FR-ACA-03` | Hai lớp trùng phòng hoặc trùng giảng viên có giao thoa `day_pattern` (vd `DAILY` vs `MON_WED_FRI`) và giờ học; tạo lớp đồng thời trên PG | Chặn xung đột trùng phòng/GV; cho phép giờ kề nhau hoặc ngày/khoảng ngày rời nhau; serialize qua transaction advisory lock | **PASS** | `ConflictEngineTest` (5/5), `AdmissionPostgresTest.bookingConcurrentRoomCreatesSerialize`, `bookingConcurrentTeacherCreatesSerialize`, `bookingAdjacentTimesRemainAllowed` |
| **TC-P1-11** | Tính slot khả dụng thời gian thực & Hủy lớp Cascade | `FR-ACA-04`, `FR-ACA-05` | `GET /classes/{id}/capacity`; hủy lớp `OPEN` có đơn `PENDING`/`APPROVED` | Trả đúng `available_slots = max - approved - active_held`; hủy lớp cascade sang `CANCELLED`/`CANCELLED_REFUND_PENDING` và tạo yêu cầu đối soát | **PASS** | `TC-API-12`, `TC-API-13`, `AdmissionPostgresTest.cancellationCascadesAndIsIdempotentOnPostgres`, `cancellationRacingApprovalCannotResurrectEnrollment` |

### 2.3. Nhóm Khảo Thí Đầu Vào (`FR-TST-01` .. `FR-TST-05`)

| Mã TC | Tên Test Case | Tham chiếu FR / INV | Đầu vào & Điều kiện | Kết quả mong đợi | Kết quả thực tế | Bằng chứng (`Method` / `Log`) |
|---|---|---|---|---|---|---|
| **TC-P1-12** | Quản lý bộ đề, câu hỏi & Khởi tạo lượt thi công khai | `FR-TST-01`, `FR-TST-02` | `GET /tests/sets`; STUDENT start bài thi (`POST /tests/public/{id}/start`) | Đề thi ẩn đáp án đúng, trả `attempt_id`, `attempt_token`, `expires_at`, `server_now`; chặn ẩn danh đoán ID | **PASS** | `TC-API-17`, `TestManagementServiceTest`, `PlacementPublicApiTest`, `PublicPlacementServiceTest` (10/10) |
| **TC-P1-13** | Chấm điểm server, Chặn nộp quá hạn & Nộp đồng thời | `FR-TST-03`, `FR-TST-04` | Nộp bài đúng hạn, nộp bài sau `expires_at`, hoặc 2 luồng nộp đồng thời cùng lượt | Server tự chấm 3 kỹ năng (Listening/Reading/Grammar) 1 lần duy nhất; quá hạn trả HTTP 400 `ADM_ATTEMPT_EXPIRED` | **PASS** | `AdmissionPostgresTest.guestPlacementRoundTripUsesCapabilityAndPersistsResult`, `placementLateSubmitCommitsExpiryWithoutGrading`, `placementConcurrentSubmitGradesOnce` |
| **TC-P1-14** | Quy tắc đề xuất khóa học theo dải điểm | `FR-TST-05` | Tạo rule có dải điểm chồng lấn; ánh xạ điểm nộp bài sang khóa học & lớp còn chỗ | Chặn rule overlap (`ADM_RULE_OVERLAP`); trả đúng khóa học + lớp còn slot khả dụng | **PASS** | `RecommendationServiceTest` (3/3), `regression.cjs` |

### 2.4. Nhóm Tuyển Sinh, Giữ Chỗ 48h, Webhook & Đồng Bộ (`FR-ENR-01` .. `FR-ENR-08`)

| Mã TC | Tên Test Case | Tham chiếu FR / INV | Đầu vào & Điều kiện | Kết quả mong đợi | Kết quả thực tế | Bằng chứng (`Method` / `Log`) |
|---|---|---|---|---|---|---|
| **TC-P1-15** | Bảo vệ sĩ số trần `max_students` & Tranh chấp slot cuối | `FR-ENR-02`, `INV-ADM-01` | Hai transaction PostgreSQL cùng đăng ký slot cuối cùng của lớp | Khóa hàng lớp (`PESSIMISTIC_WRITE`), chỉ 1 đơn `PENDING` commit, transaction còn lại nhận `ADM_CLASS_FULL` | **PASS** | `AdmissionPostgresTest.concurrentRegistrationCannotOversellLastSlot`, `EnrollmentServiceTest`, `test_inv_adm_01_cannot_exceed_max_students` |
| **TC-P1-16** | State Machine đơn đăng ký & Từ chối đơn quá hạn | `FR-ENR-03`, `FR-ENR-04`, `INV-ADM-03` | Duyệt đơn `CANCELLED`/`REJECTED` hoặc đơn `PENDING` quá deadline dù job nền chưa chạy | Từ chối chuyển thẳng sang `APPROVED` (`ADM_INVALID_STATE_TRANSITION` / `ADM_HOLD_EXPIRED`) | **PASS** | `AdmissionPostgresTest.overduePendingCannotBeApprovedAndLateWebhookIsReconciled`, `test_inv_adm_03_state_machine_transition` |
| **TC-P1-17** | Gia hạn giữ chỗ 48h có Snapshot Deadline (`expected_hold_expires_at`) | `FR-ENR-05` | `POST /enrollments/{id}/extend-hold`: gửi thiếu snapshot, gửi lặp cùng snapshot, hoặc gia hạn đơn quá hạn/NULL | Thiếu/quá hạn trả 400; gửi lặp cùng snapshot trả 409 `ADM_HOLD_CONFLICT`; hết hạn vs gia hạn đồng thời an toàn dưới khóa | **PASS** | `AdmissionPostgresTest.holdRejectsOverdueBeforeScheduler`, `holdDuplicateCannotExtendTwice`, `holdConcurrentSnapshotsOnlyExtendOnce`, `holdExpirationWaitsForExtensionAndRechecksDeadline` |
| **TC-P1-18** | Ghi nhận yêu cầu xác nhận tiền mặt tại quầy | `FR-ENR-07` | STAFF gửi `POST /enrollments/{id}/approve-manual` (`CASH`) | Ghi yêu cầu `NEEDS_FINANCE_CONFIRMATION` (HTTP 202) + audit, **không** tự duyệt `APPROVED` khi chưa có bằng chứng Finance; chống dùng trùng mã phiếu thu | **PASS** | `AdmissionPostgresTest.cashRequestCannotApproveWithoutFinanceEvidence`, `concurrentReceiptAcrossEnrollmentsCannotBeReused` |
| **TC-P1-19** | Webhook thanh toán từ Finance: Bảo mật, Idempotency & Validation | `FR-ENR-06` | `POST /webhooks/payment-success` thiếu/sai `X-Internal-Secret`; sai `invoice_code`, `amount <= 0`, `PARTIAL`, replay cùng `event_id` | Sai secret trả 401/403; sai invoice/amount không duyệt; replay cùng `event_id` idempotent (chỉ 1 biên nhận) | **PASS** | `WebhookSecurityTest` (3/3), `AdmissionPostgresTest.callbackWrongInvoiceMustNotApprove`, `callbackConcurrentDuplicateCreatesOneReceipt` |
| **TC-P1-20** | Outbox đồng bộ hồ sơ sang Student Service (`Retry Worker`) | `FR-ENR-08` | Student Service giả lập timeout / HTTP 503 / HTTP 404 / lỗi ack | Outbox nguyên tử với approval; worker dùng `SKIP LOCKED` + lease + backoff tối đa 5 lần; timeout không replay mù quáng | **PASS** (Client Student được mock trong PG fixture) | `AdmissionPostgresTest.retryOfflineRestartThenSuccess`, `retryHttp503IsBounded`, `retryConcurrentClaimAndCrashRecovery` |

### 2.5. Nhóm Xuất Dữ Liệu, BI Dashboard, Frontend & Invariants (`FR-OPS-01..02`, `BI-*`, `INV-*`)

| Mã TC | Tên Test Case | Tham chiếu FR / INV | Đầu vào & Điều kiện | Kết quả mong đợi | Kết quả thực tế | Bằng chứng (`Method` / `Log`) |
|---|---|---|---|---|---|---|
| **TC-P1-21** | Xuất CSV danh sách lớp & Kết quả khảo thí | `FR-OPS-01`, `FR-OPS-02` | STAFF/ADMIN gọi `GET /exports/classes/{id}/roster?format=csv`; TEACHER hoặc ID âm gọi endpoint | STAFF/ADMIN nhận HTTP 200 UTF-8 BOM (`ID tài khoản Admission`); TEACHER bị chặn 403; ID sai trả 400 | **PASS** (HTTP 200, 163 bytes) | `TC-API-15`, `ExportHttpSecurityTest`, `CsvExportSecurityTest`, `AdmissionPostgresTest.exportRosterUsesAdmissionUserIdsAndDoesNotWrite` |
| **TC-P1-22** | Báo cáo BI Tuyển sinh (`Funnel`, `Courses-Revenue`, `Security`) | `BI-FUN-*`, `BI-OCC-01`, `BI-USR-01`, `BI-SEC-01` | STAFF gọi `bi/funnel`, `bi/courses-revenue`, `bi/security-engagement`; ADMIN gọi cả 3 | STAFF 200 ở 2 endpoint đầu và 403 ở `security-engagement`; ADMIN 200 cả 3; KPI doanh thu trả `null / UNAVAILABLE` | **PASS** | `TC-API-16`, `BiAnalyticsServiceTest`, `AdmissionPostgresTest.biCohortFormulasUseIndependentExpectedValues`, `biApiPermissionsAndFilters` |
| **TC-P1-23** | Kiểm thử hồi quy & Vòng đời phiên Frontend (Node.js) | `NFR-MNT-01`, `H05`, `H06`, `H07` | Chạy `regression.cjs` (18 ca) và `session.cjs` (19 ca) | Anti-XSS tên khóa học, countdown dùng `server_now`, Web Locks chống replay refresh tab, logout thu hồi token | **PASS** (37/37 tests) | `logs/02_frontend_node_regression.log` |
| **TC-P1-24** | Bộ kiểm thử Bất biến toàn hệ thống (`tests/invariants`) | `INV-SYS-*`, `INV-SEC-*`, `INV-ADM-*` | `python3 -m unittest discover -s tests/invariants -p "test_*.py" -v` | Kiểm tra `snake_case`, 4 schema độc lập, không lộ secret, giới hạn sĩ số, unique code, state machine | **PASS** (15/15 tests) | `logs/01_invariant_tests.log` |
| **TC-P1-25** | Kiểm thử hiển thị giao diện thực tế qua Gateway (`:8080`) | `FR-ADM-*`, `NFR-ARC-02` | Firefox 161 headless đăng nhập Admin 1-Click và mở lần lượt 9 màn hình Portal + Admission | Tất cả 9 trang tải dữ liệu thật từ PostgreSQL qua Nginx Gateway, không lỗi JS/layout | **PASS** (9/9 trang) | `logs/05_ui_firefox_smoke.log` + `01_*.png` .. `09_*.png` |

---

## 3. Thư Mục Ảnh Chụp Màn Hình Giao Diện Thực Tế (`.png`)

Tất cả ảnh được chụp trực tiếp bằng **Mozilla Firefox 161.0** kết nối qua **Nginx Gateway (`http://127.0.0.1:8080`)** tới backend **Spring Boot (`ec-admission`)** và **PostgreSQL 16 (`ec-postgres`)**:

1. `01_login_page.png` — Trang đăng nhập hệ thống (`/shared/login.html`) với 4 nút đăng nhập nhanh theo vai trò.
2. `02_portal_dashboard.png` — Trang chủ Tổng quan hệ thống (`/`) sau khi đăng nhập tài khoản `ADMIN`.
3. `03_admission_courses.png` — Quản lý Khóa học (`/admission/courses.html`) hiển thị 4 khóa học từ DB (`ENG-COMM-BAS`, `ENG-IELTS-FOUND`, `ENG-IELTS-INT`, `ENG-TOEIC-600`).
4. `04_admission_classes.png` — Quản lý Lớp học (`/admission/classes.html`) hiển thị sĩ số/slot thực tế và nút xuất CSV.
5. `05_admission_rooms.png` — Quản lý Phòng học & Lịch trống (`/admission/rooms.html`).
6. `06_admission_enrollments.png` — Bàn Tuyển sinh & Giữ chỗ 48h (`/admission/enrollments.html`) hiển thị trạng thái `APPROVED`, `PENDING` kèm đồng hồ đếm ngược `47h 57m 27s`, mã hóa đơn và nút thao tác `Yêu cầu xác nhận tiền mặt` / `Gia hạn` / `Hủy`.
7. `07_admission_placement_test.png` — Cổng Khảo thí Đầu vào Trực tuyến (`/admission/test.html`).
8. `08_admission_bi_dashboard.png` — Báo cáo Tuyển sinh BI (`/admission/bi-dashboard.html`) hiển thị phễu chuyển đổi, tỷ lệ duyệt `66.67%`, lấp đầy `3.17%`, và cảnh báo nguồn Finance `Chưa khả dụng`.
9. `09_admission_account.png` — Trang Tài khoản Admission (`/admission/account.html`).

---

## 4. Ghi Nhận Giới Hạn Kiểm Thử & Các Hạng Mục Cần Lưu Ý

Để đảm bảo tính trung thực kỹ thuật, kết quả `309/309 PASS` nêu trên đi kèm các ranh giới kiểm chứng sau:
1. **Cô lập trong `AdmissionPostgresTest` (`112 tests`)**: CSDL PostgreSQL 16, Spring Boot HTTP server, JPA transaction và SMTP loopback đều chạy thật; tuy nhiên `FinanceServiceClient` và `StudentServiceClient` được mock ở mức client và cron job `HoldSlotExpirationJob` (5 phút) được tắt trong fixture để kiểm tra trực tiếp service/SQL hết hạn dưới barrier.
2. **Tích hợp liên service Finance – Admission (`PARTIAL` / `BLOCKED` về hợp đồng cuối)**: Luồng xác nhận tiền mặt (`CASH`) ghi nhận yêu cầu `NEEDS_FINANCE_CONFIRMATION` (HTTP 202) và các chỉ số `BI-REV-01/02` (dư nợ / thực thu) trả `null / UNAVAILABLE` cho đến khi hoàn thiện đối soát E2E đầy đủ với `Finance Service`.
3. **Seed Data `finance.vouchers` theo mốc thời gian**: Khi chạy `scripts/init-db.sql` vào tháng 12/2026 (`2026-12-02`), dòng seed `KHAI_GIANG_2026` có `expires_at = '2026-11-30 23:59:59'` nhỏ hơn `CURRENT_TIMESTAMP` (`valid_from`), kích hoạt ràng buộc `chk_voucher_dates` của schema `finance`. Trong DB kiểm thử `admission_qa_v1`, mốc hết hạn voucher được nới sang `2026-12-31 23:59:59` (chỉ trong bộ nạp QA, không sửa code nghiệp vụ) để nạp trọn vẹn toàn bộ schema.
