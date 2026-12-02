# -*- coding: utf-8 -*-
"""
Bộ kịch bản Kiểm thử Tích hợp & E2E thực tế cho Phân hệ 4 (Finance Service - PSE-FR-15..20).
Chạy trực tiếp trên hệ thống Docker Compose đang vận hành (Gateway :8080, Admission :8081, Student :8082, Finance :8084).
Ghi log chi tiết Request/Response và tổng hợp kết quả JSON để xuất báo cáo Excel/Word cho 04. Testing/P4_TaiChinh/.
"""

import json
import os
import sys
import time
from datetime import datetime
import requests

GATEWAY = os.getenv("GATEWAY_URL", "http://localhost:8080")
INTERNAL_SECRET = "english_center_internal_secret_2026"

LOG_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", "04. Testing", "P4_TaiChinh", "logs")
)
os.makedirs(LOG_DIR, exist_ok=True)


def login(email: str, password: str) -> dict:
    r = requests.post(f"{GATEWAY}/auth/login", json={"email": email, "password": password}, timeout=10)
    assert r.status_code == 200, f"Login failed for {email}: {r.status_code} {r.text}"
    body = r.json()
    data = body.get("data", body)
    return {
        "token": data.get("access_token") or data.get("token"),
        "user": data.get("user", {}),
    }


def auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


def run_all_tests():
    results = []
    log_lines = []

    def log(msg: str):
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = f"[{ts}] {msg}"
        print(line)
        log_lines.append(line)

    def record(tc_id, fr_code, title, precond, steps, expected, actual, passed, http_info=""):
        results.append({
            "tc_id": tc_id,
            "fr_code": fr_code,
            "title": title,
            "precondition": precond,
            "steps": steps,
            "expected": expected,
            "actual": actual,
            "status": "PASS" if passed else "FAIL",
            "http_info": http_info,
            "executed_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        })
        log(f"{'PASS' if passed else 'FAIL'} | {tc_id} ({fr_code}): {title} -> {actual}")

    log("=== BẮT ĐẦU CHẠY KIỂM THỬ THỰC TẾ PHÂN HỆ 4 (FINANCE SERVICE) ===")
    log(f"Gateway URL: {GATEWAY}")

    # Đăng nhập các vai trò chuẩn từ seed data
    admin_auth = login("admin@english.edu.vn", "admin123")
    staff_auth = login("staff@english.edu.vn", "staff123")
    student1_auth = login("student@english.edu.vn", "student123")
    log(
        f"Đăng nhập thành công: ADMIN(id={admin_auth['user'].get('user_id') or admin_auth['user'].get('id')}), "
        f"STAFF(id={staff_auth['user'].get('user_id') or staff_auth['user'].get('id')}), "
        f"STUDENT(id={student1_auth['user'].get('user_id') or student1_auth['user'].get('id')})"
    )

    # =========================================================================
    # TC-17A: Thu tiền mặt từng phần (PARTIAL) -> tất toán đủ (PAID) + Callback
    # =========================================================================
    try:
        inv_res = requests.get(f"{GATEWAY}/api/finance/invoices?invoice_code=INV-2026-003", headers=auth_headers(staff_auth["token"]), timeout=10)
        inv3 = inv_res.json()["data"][0]
        inv3_id = inv3["id"]
        final_amt = float(inv3["final_amount"])  # 7,650,000
        part1 = 3650000.0
        part2 = final_amt - part1

        # Đợt 1: Thu một phần -> PARTIAL, chưa gọi callback Admission
        r1 = requests.post(
            f"{GATEWAY}/api/finance/payments/cash",
            headers=auth_headers(staff_auth["token"]),
            json={
                "invoice_id": inv3_id,
                "amount": part1,
                "receipt_number": "PT-2026-17A-01",
                "notes": "TC-17A: Thu tiền mặt đợt 1 tại quầy",
            },
            timeout=10,
        )
        b1 = r1.json()
        log(f"TC-17A Đợt 1 HTTP {r1.status_code}: {json.dumps(b1, ensure_ascii=False)}")

        # Đợt 2: Thu nốt phần còn lại -> PAID + Callback Admission duyệt đơn
        r2 = requests.post(
            f"{GATEWAY}/api/finance/payments/cash",
            headers=auth_headers(staff_auth["token"]),
            json={
                "invoice_code": "INV-2026-003",
                "amount": part2,
                "receipt_number": "PT-2026-17A-02",
                "notes": "TC-17A: Thu tiền mặt đợt 2 tất toán hóa đơn",
            },
            timeout=10,
        )
        b2 = r2.json()
        log(f"TC-17A Đợt 2 HTTP {r2.status_code}: {json.dumps(b2, ensure_ascii=False)}")

        cb2 = b2.get("data", {}).get("admission_callback", {})
        ok = (
            r1.status_code == 201
            and b1["data"]["invoice_status"] == "PARTIAL"
            and float(b1["data"]["invoice_paid_amount"]) == part1
            and b1["data"]["admission_callback"]["attempted"] is False
            and r2.status_code == 201
            and b2["data"]["invoice_status"] == "PAID"
            and float(b2["data"]["invoice_paid_amount"]) == final_amt
            and float(b2["data"]["invoice_remaining_amount"]) == 0.0
            and cb2.get("attempted") is True
            and cb2.get("synced") is True
            and cb2.get("enrollment_status") == "APPROVED"
        )
        record(
            "TC-17A", "PSE-FR-17",
            "Thu tiền mặt từng phần (PARTIAL) và tất toán đủ (PAID) kèm callback duyệt đơn",
            "Đăng nhập STAFF; hóa đơn INV-2026-003 ở trạng thái PENDING (final_amount = 7,650,000 VND, enrollment_id = 3)",
            "1. POST /api/finance/payments/cash thu 3,650,000 (PT-2026-17A-01)\n2. POST /api/finance/payments/cash thu 4,000,000 (PT-2026-17A-02)",
            "Đợt 1: HTTP 201, status=PARTIAL, chưa callback Admission.\nĐợt 2: HTTP 201, status=PAID, paid=7,650,000, callback Admission synced=true, enrollment_status=APPROVED.",
            f"Đợt 1: HTTP {r1.status_code} ({b1['data']['invoice_status']}, paid={b1['data']['invoice_paid_amount']}); Đợt 2: HTTP {r2.status_code} ({b2['data']['invoice_status']}, paid={b2['data']['invoice_paid_amount']}, callback_synced={cb2.get('synced')}, enrollment={cb2.get('enrollment_status')})",
            ok,
            f"HTTP {r1.status_code} -> HTTP {r2.status_code}",
        )
    except Exception as e:
        record("TC-17A", "PSE-FR-17", "Thu tiền mặt từng phần và tất toán đủ", "-", "-", "PASS", f"Exception: {e}", False)

    # =========================================================================
    # TC-17B: Chặn ghi trùng mã biên lai (receipt_number) -> HTTP 409
    # =========================================================================
    try:
        # Tạo thêm 1 hóa đơn PENDING để test trùng mã biên lai PT-2026-17A-01
        inv_dup_res = requests.post(
            f"{GATEWAY}/api/finance/invoices",
            headers=auth_headers(staff_auth["token"]),
            json={"student_id": 5, "course_id": 1, "amount": 5000000, "notes": "Hóa đơn test TC-17B"},
            timeout=10,
        )
        inv_dup_id = inv_dup_res.json()["data"]["id"]

        # Gửi mã biên lai PT-2026-17A-01 đã tồn tại
        r_dup = requests.post(
            f"{GATEWAY}/api/finance/payments/cash",
            headers=auth_headers(staff_auth["token"]),
            json={
                "invoice_id": inv_dup_id,
                "amount": 2000000,
                "receipt_number": "PT-2026-17A-01",
            },
            timeout=10,
        )
        b_dup = r_dup.json()
        log(f"TC-17B Duplicate Receipt HTTP {r_dup.status_code}: {json.dumps(b_dup, ensure_ascii=False)}")

        # Kiểm tra hóa đơn test vẫn còn paid_amount = 0
        inv_check = requests.get(f"{GATEWAY}/api/finance/invoices/{inv_dup_id}", headers=auth_headers(staff_auth["token"]), timeout=10).json()["data"]
        ok = (
            r_dup.status_code == 409
            and b_dup.get("success") is False
            and b_dup.get("error", {}).get("code") == "FIN_DUPLICATE_TRANSACTION"
            and float(inv_check["paid_amount"]) == 0.0
        )
        record(
            "TC-17B", "PSE-FR-17",
            "Chặn ghi trùng mã biên lai (receipt_number / transaction_ref)",
            "Đã có giao dịch mang mã biên lai PT-2026-17A-01 trong finance.payments",
            "POST /api/finance/payments/cash với receipt_number='PT-2026-17A-01'",
            "HTTP 409 Conflict, error.code='FIN_DUPLICATE_TRANSACTION', không cộng tiền vào hóa đơn mới",
            f"HTTP {r_dup.status_code}, code={b_dup.get('error', {}).get('code')}, invoice paid_amount={inv_check['paid_amount']}",
            ok,
            f"HTTP {r_dup.status_code}",
        )
    except Exception as e:
        record("TC-17B", "PSE-FR-17", "Chặn ghi trùng mã biên lai", "-", "-", "HTTP 409", f"Exception: {e}", False)

    # =========================================================================
    # TC-17C: Chặn số tiền <= 0 (INV-FIN-01) và chặn thu trên hóa đơn đã PAID
    # =========================================================================
    try:
        r_neg = requests.post(
            f"{GATEWAY}/api/finance/payments/cash",
            headers=auth_headers(staff_auth["token"]),
            json={"invoice_id": inv_dup_id, "amount": -500000, "receipt_number": "PT-NEG-01"},
            timeout=10,
        )
        b_neg = r_neg.json()
        log(f"TC-17C Negative Amount HTTP {r_neg.status_code}: {json.dumps(b_neg, ensure_ascii=False)}")

        r_paid = requests.post(
            f"{GATEWAY}/api/finance/payments/cash",
            headers=auth_headers(staff_auth["token"]),
            json={"invoice_code": "INV-2026-001", "amount": 1000000, "receipt_number": "PT-PAID-OVER-01"},
            timeout=10,
        )
        b_paid = r_paid.json()
        log(f"TC-17C Already Paid HTTP {r_paid.status_code}: {json.dumps(b_paid, ensure_ascii=False)}")

        ok = (
            r_neg.status_code in (400, 422)
            and b_neg.get("error", {}).get("code") == "FIN_INVALID_AMOUNT"
            and r_paid.status_code == 409
            and b_paid.get("error", {}).get("code") == "FIN_INVOICE_ALREADY_PAID"
        )
        record(
            "TC-17C", "PSE-FR-17",
            "Chặn số tiền âm/bằng 0 và chặn thu thêm vào hóa đơn đã PAID (INV-FIN-01)",
            "Hóa đơn INV-2026-001 đã ở trạng thái PAID",
            "1. Gửi amount = -500000\n2. Gửi thu tiền mới vào hóa đơn INV-2026-001 đã PAID",
            "1. HTTP 422 FIN_INVALID_AMOUNT\n2. HTTP 409 FIN_INVOICE_ALREADY_PAID",
            f"1. HTTP {r_neg.status_code} ({b_neg.get('error', {}).get('code')}); 2. HTTP {r_paid.status_code} ({b_paid.get('error', {}).get('code')})",
            ok,
            f"HTTP {r_neg.status_code} / {r_paid.status_code}",
        )
    except Exception as e:
        record("TC-17C", "PSE-FR-17", "Chặn số tiền âm và hóa đơn đã PAID", "-", "-", "422 / 409", f"Exception: {e}", False)

    # =========================================================================
    # TC-17D: Kiểm soát phân quyền RBAC trên API thu tiền mặt
    # =========================================================================
    try:
        r_stu = requests.post(
            f"{GATEWAY}/api/finance/payments/cash",
            headers=auth_headers(student1_auth["token"]),
            json={"invoice_id": inv_dup_id, "amount": 1000000, "receipt_number": "PT-UNAUTH-01"},
            timeout=10,
        )
        r_noauth = requests.post(
            f"{GATEWAY}/api/finance/payments/cash",
            json={"invoice_id": inv_dup_id, "amount": 1000000, "receipt_number": "PT-UNAUTH-02"},
            timeout=10,
        )
        log(f"TC-17D RBAC STUDENT={r_stu.status_code}, NO_TOKEN={r_noauth.status_code}")
        ok = r_stu.status_code == 403 and r_noauth.status_code == 401
        record(
            "TC-17D", "PSE-FR-17",
            "Kiểm soát phân quyền RBAC API thu tiền mặt (Chặn STUDENT & chưa đăng nhập)",
            "Tài khoản STUDENT và request không có JWT Token",
            "1. STUDENT gọi POST /api/finance/payments/cash\n2. Không truyền Authorization header",
            "1. HTTP 403 AUTH_FORBIDDEN\n2. HTTP 401 AUTH_UNAUTHORIZED",
            f"1. HTTP {r_stu.status_code} ({r_stu.json().get('error', {}).get('code')}); 2. HTTP {r_noauth.status_code} ({r_noauth.json().get('error', {}).get('code')})",
            ok,
            f"HTTP {r_stu.status_code} / {r_noauth.status_code}",
        )
    except Exception as e:
        record("TC-17D", "PSE-FR-17", "Kiểm soát phân quyền RBAC", "-", "-", "403 / 401", f"Exception: {e}", False)

    # =========================================================================
    # TC-INT-01: Luồng liên thông đầy đủ Admission -> Finance -> Admission -> Student (ISS-06/07 & user_id != profile_id)
    # =========================================================================
    try:
        uniq = int(time.time()) % 100000
        test_email = f"hv_e2e_{uniq}@english.edu.vn"

        # 1. Tạo học viên & đơn đăng ký mới tại quầy qua Admission (class_id=2)
        r_enr = requests.post(
            f"{GATEWAY}/api/admission/enrollments",
            headers=auth_headers(staff_auth["token"]),
            json={
                "class_id": 2,
                "full_name": f"Nguyen E2E Test {uniq}",
                "email": test_email,
                "phone": "0912345678",
                "source": "WALK_IN",
            },
            timeout=15,
        )
        b_enr = r_enr.json()
        log(f"TC-INT-01 Create Enrollment HTTP {r_enr.status_code}: {json.dumps(b_enr, ensure_ascii=False)}")
        enr_data = b_enr["data"]
        enr_id = enr_data.get("enrollment_id") or enr_data.get("id")
        enr_user_id = enr_data["student_id"]
        enr_inv_code = enr_data["invoice_code"]

        # 2. Tra cứu hóa đơn Finance sinh tự động
        r_fin_inv = requests.get(
            f"{GATEWAY}/api/finance/invoices?invoice_code={enr_inv_code}",
            headers=auth_headers(staff_auth["token"]),
            timeout=10,
        )
        fin_inv = r_fin_inv.json()["data"][0]
        fin_amount = float(fin_inv["final_amount"])

        # 3. Thu tiền mặt 100% tại Finance -> Tự động callback sang Admission duyệt đơn & đồng bộ tạo hồ sơ Student
        r_cash_e2e = requests.post(
            f"{GATEWAY}/api/finance/payments/cash",
            headers=auth_headers(staff_auth["token"]),
            json={
                "invoice_code": enr_inv_code,
                "amount": fin_amount,
                "receipt_number": f"PT-E2E-{uniq}",
                "notes": "TC-INT-01: Tất toán liên thông Admission -> Finance -> Admission -> Student",
            },
            timeout=15,
        )
        b_cash_e2e = r_cash_e2e.json()
        log(f"TC-INT-01 Cash Payment HTTP {r_cash_e2e.status_code}: {json.dumps(b_cash_e2e, ensure_ascii=False)}")

        # 4. Kiểm tra lại trạng thái đơn ở Admission & hồ sơ ở Student (chờ Outbox Worker đồng bộ tối đa 12s, xác minh user_id vs profile_id)
        adm_enr_after = {}
        matched_profile = None
        for _ in range(24):
            r_adm_check = requests.get(f"{GATEWAY}/api/admission/enrollments/{enr_id}", headers=auth_headers(staff_auth["token"]), timeout=10)
            adm_enr_after = r_adm_check.json()["data"]
            r_stu_list = requests.get(f"{GATEWAY}/api/student/students", headers=auth_headers(staff_auth["token"]), timeout=10)
            stu_profiles = r_stu_list.json().get("data", [])
            matched_profile = next((s for s in stu_profiles if s.get("user_id") == enr_user_id or s.get("email") == test_email), None)
            if adm_enr_after.get("is_synced_to_student") is True and matched_profile is not None:
                break
            time.sleep(0.5)
        log(f"TC-INT-01 Admission after: status={adm_enr_after.get('status')}, is_synced_to_student={adm_enr_after.get('is_synced_to_student')} | Student profile: {matched_profile}")

        cb = b_cash_e2e["data"].get("admission_callback", {})
        ok = (
            r_enr.status_code in (200, 201)
            and r_cash_e2e.status_code == 201
            and b_cash_e2e["data"]["invoice_status"] == "PAID"
            and cb.get("synced") is True
            and adm_enr_after.get("status") == "APPROVED"
            and adm_enr_after.get("is_synced_to_student") is True
            and matched_profile is not None
            and matched_profile.get("user_id") == enr_user_id
        )
        profile_id_str = matched_profile.get("id") if matched_profile else "None"
        student_code_str = matched_profile.get("student_code") if matched_profile else "None"
        record(
            "TC-INT-01", "TC-INT / ISS-06/07",
            "Luồng E2E liên thông Admission -> Finance -> Admission -> Student (user_id vs profile_id)",
            "Cả 4 services đang chạy trên Docker Compose; tạo học viên mới đăng ký lớp CLS-IELTS-02",
            f"1. POST /api/admission/enrollments (email={test_email})\n2. POST /api/finance/payments/cash (PT-E2E-{uniq})\n3. Kiểm tra Admission APPROVED & Student Profile",
            "Hóa đơn PAID -> Callback Admission APPROVED -> Tạo hồ sơ Student (HV-YYYY-NNNN) đúng user_id (user_id != profile_id tách biệt)",
            f"invoice={enr_inv_code} (PAID), enrollment #{enr_id}={adm_enr_after.get('status')}, is_synced={adm_enr_after.get('is_synced_to_student')}, user_id={enr_user_id} -> profile_id={profile_id_str} ({student_code_str})",
            ok,
            f"HTTP {r_enr.status_code} -> {r_cash_e2e.status_code} -> APPROVED/SYNCED",
        )
    except Exception as e:
        record("TC-INT-01", "TC-INT / ISS-06/07", "Luồng E2E liên thông 3 phân hệ", "-", "-", "APPROVED & SYNCED", f"Exception: {e}", False)

    # =========================================================================
    # TC-INT-02: Khi Finance báo lỗi (409 trùng biên lai), Admission KHÔNG duyệt & Student KHÔNG tạo hồ sơ (ISS-06/07)
    # =========================================================================
    try:
        uniq2 = uniq + 1
        test_email2 = f"hv_fail_{uniq2}@english.edu.vn"
        r_enr2 = requests.post(
            f"{GATEWAY}/api/admission/enrollments",
            headers=auth_headers(staff_auth["token"]),
            json={
                "class_id": 2,
                "full_name": f"Tran Fail Test {uniq2}",
                "email": test_email2,
                "phone": "0988777666",
                "source": "WALK_IN",
            },
            timeout=15,
        )
        enr2 = r_enr2.json()["data"]
        enr2_id = enr2.get("enrollment_id") or enr2.get("id")
        enr2_uid = enr2["student_id"]
        enr2_inv_code = enr2["invoice_code"]

        # Cố tình gửi trùng mã biên lai PT-E2E-{uniq} -> Finance phải lỗi 409
        r_fail_pay = requests.post(
            f"{GATEWAY}/api/finance/payments/cash",
            headers=auth_headers(staff_auth["token"]),
            json={
                "invoice_code": enr2_inv_code,
                "amount": 8500000,
                "receipt_number": f"PT-E2E-{uniq}",
            },
            timeout=10,
        )
        log(f"TC-INT-02 Finance Error HTTP {r_fail_pay.status_code}: {r_fail_pay.text}")

        # Kiểm tra Admission vẫn PENDING và Student KHÔNG có hồ sơ
        adm2_after = requests.get(f"{GATEWAY}/api/admission/enrollments/{enr2_id}", headers=auth_headers(staff_auth["token"]), timeout=10).json()["data"]
        stu2_list = requests.get(f"{GATEWAY}/api/student/students", headers=auth_headers(staff_auth["token"]), timeout=10).json().get("data", [])
        stu2_found = any(s.get("user_id") == enr2_uid or s.get("email") == test_email2 for s in stu2_list)

        ok = (
            r_fail_pay.status_code == 409
            and adm2_after.get("status") == "PENDING"
            and adm2_after.get("is_synced_to_student") is False
            and not stu2_found
        )
        record(
            "TC-INT-02", "TC-INT / ISS-06/07",
            "Tránh lỗi ISS-06/07: Finance lỗi không được duyệt đơn hay báo tạo hồ sơ thành công",
            f"Đơn mới #{enr2_id} ở trạng thái PENDING với hóa đơn {enr2_inv_code}",
            f"Gửi POST /api/finance/payments/cash với mã biên lai bị trùng PT-E2E-{uniq}, kiểm tra lại Admission & Student",
            "Finance trả 409 FIN_DUPLICATE_TRANSACTION; Admission giữ nguyên PENDING (is_synced_to_student=false); Student KHÔNG tạo hồ sơ",
            f"Finance HTTP {r_fail_pay.status_code}; Admission status={adm2_after.get('status')}, is_synced={adm2_after.get('is_synced_to_student')}; Student profile exists={stu2_found}",
            ok,
            f"HTTP {r_fail_pay.status_code} -> PENDING/NOT_SYNCED",
        )
    except Exception as e:
        record("TC-INT-02", "TC-INT / ISS-06/07", "Finance lỗi không tạo hồ sơ Student", "-", "-", "409 & PENDING", f"Exception: {e}", False)

    # =========================================================================
    # TC-15A: Quản lý biểu phí & kiểm tra Voucher (PSE-FR-15)
    # =========================================================================
    try:
        r_tf = requests.get(f"{GATEWAY}/api/finance/tuition-fees", headers=auth_headers(staff_auth["token"]), timeout=10)
        r_v_ok = requests.post(
            f"{GATEWAY}/api/finance/vouchers/validate",
            headers=auth_headers(student1_auth["token"]),
            json={"code": "KHAI_GIANG_2026", "order_amount": 8500000},
            timeout=10,
        )
        r_v_404 = requests.post(
            f"{GATEWAY}/api/finance/vouchers/validate",
            headers=auth_headers(student1_auth["token"]),
            json={"code": "INVALID_CODE_999", "order_amount": 8500000},
            timeout=10,
        )
        b_v = r_v_ok.json()
        log(f"TC-15A TuitionFees={r_tf.status_code}, VoucherOK={r_v_ok.status_code} ({b_v.get('data', {}).get('discount_applied')}), Voucher404={r_v_404.status_code}")
        ok = (
            r_tf.status_code == 200
            and len(r_tf.json().get("data", [])) >= 1
            and r_v_ok.status_code == 200
            and float(b_v["data"]["discount_applied"]) == 850000.0
            and r_v_404.status_code == 404
        )
        record(
            "TC-15A", "PSE-FR-15",
            "Tra cứu biểu phí & kiểm tra hợp lệ Voucher (KHAI_GIANG_2026)",
            "Có dữ liệu biểu phí và voucher KHAI_GIANG_2026 (giảm 10%)",
            "1. GET /api/finance/tuition-fees\n2. POST /api/finance/vouchers/validate (hợp lệ & không tồn tại)",
            "Biểu phí 200; Voucher giảm đúng 850,000 VND; mã sai trả 404",
            f"TuitionFees={len(r_tf.json().get('data', []))} dòng; discount={b_v.get('data', {}).get('discount_applied')}; mã sai HTTP {r_v_404.status_code}",
            ok,
            f"HTTP {r_tf.status_code} / {r_v_ok.status_code} / {r_v_404.status_code}",
        )
    except Exception as e:
        record("TC-15A", "PSE-FR-15", "Biểu phí & Voucher", "-", "-", "PASS", f"Exception: {e}", False)

    # =========================================================================
    # TC-16A: Tự động sinh hóa đơn & Idempotency theo enrollment_id (PSE-FR-16)
    # =========================================================================
    try:
        auto_enr_id = 9000 + (uniq % 500)
        payload_auto = {"enrollment_id": auto_enr_id, "student_id": 4, "course_id": 1, "installments_count": 2}
        ra1 = requests.post(f"{GATEWAY}/api/finance/invoices/auto-generate", headers=auth_headers(staff_auth["token"]), json=payload_auto, timeout=10)
        ra2 = requests.post(f"{GATEWAY}/api/finance/invoices/auto-generate", headers=auth_headers(staff_auth["token"]), json=payload_auto, timeout=10)
        id1 = ra1.json()["data"]["invoice_id"]
        id2 = ra2.json()["data"]["invoice_id"]
        log(f"TC-16A AutoGen #1={id1} ({ra1.status_code}), #2={id2} ({ra2.status_code})")
        ok = ra1.status_code == 201 and id1 == id2
        record(
            "TC-16A", "PSE-FR-16",
            "Tự động sinh hóa đơn chia 2 kỳ & Idempotency theo enrollment_id",
            f"enrollment_id = {auto_enr_id} chưa có hóa đơn",
            "Gọi POST /api/finance/invoices/auto-generate 2 lần liên tiếp cùng enrollment_id",
            "Cả 2 lần trả về cùng 1 invoice_id (không sinh hóa đơn trùng lặp)",
            f"Lần 1: invoice_id={id1}; Lần 2: invoice_id={id2} (trùng khớp 100%)",
            ok,
            f"HTTP {ra1.status_code} / {ra2.status_code}",
        )
    except Exception as e:
        record("TC-16A", "PSE-FR-16", "Auto-generate invoice idempotency", "-", "-", "PASS", f"Exception: {e}", False)

    # =========================================================================
    # TC-18A: Sinh mã VietQR động & Webhook gạch nợ Idempotent (PSE-FR-18 / INV-FIN-05)
    # =========================================================================
    try:
        r_qr = requests.get(f"{GATEWAY}/api/finance/invoices/{inv_dup_id}/vietqr", headers=auth_headers(staff_auth["token"]), timeout=10)
        qr_data = r_qr.json()["data"]
        bank_tx = f"FT_E2E_{uniq}"
        wh_payload = {
            "bank_transaction_id": bank_tx,
            "amount": float(qr_data["amount_due"]),
            "content": qr_data["transfer_content"],
            "qr_reference_code": qr_data["payment_ref_code"],
        }
        r_wh1 = requests.post(f"{GATEWAY}/api/finance/webhooks/vietqr", json=wh_payload, timeout=10)
        r_wh2 = requests.post(f"{GATEWAY}/api/finance/webhooks/vietqr", json=wh_payload, timeout=10)
        b_wh1 = r_wh1.json()
        b_wh2 = r_wh2.json()
        log(f"TC-18A QR={r_qr.status_code}, WH1={r_wh1.status_code} ({b_wh1['data']['invoice_status']}), WH2={r_wh2.status_code} (idempotent={b_wh2['data']['is_idempotent']})")
        ok = (
            r_qr.status_code == 200
            and "img.vietqr.io" in qr_data["qr_image_url"]
            and r_wh1.status_code == 200
            and b_wh1["data"]["invoice_status"] == "PAID"
            and r_wh2.status_code == 200
            and b_wh2["data"]["is_idempotent"] is True
            and float(b_wh2["data"]["invoice_paid_amount"]) == float(qr_data["amount_due"])
        )
        record(
            "TC-18A", "PSE-FR-18",
            "Sinh mã VietQR động & Đối soát Webhook ngân hàng Idempotent (INV-FIN-05)",
            f"Hóa đơn #{inv_dup_id} ở trạng thái UNPAID",
            "1. GET /api/finance/invoices/{id}/vietqr\n2. Gửi POST /api/finance/webhooks/vietqr 2 lần cùng bank_transaction_id",
            "Sinh QR hợp lệ; Webhook lần 1 chuyển PAID; lần 2 trả 200 OK (is_idempotent=true), không cộng tiền 2 lần",
            f"QR OK ({qr_data['payment_ref_code']}); WH1={b_wh1['data']['invoice_status']}; WH2 is_idempotent={b_wh2['data']['is_idempotent']}, paid={b_wh2['data']['invoice_paid_amount']}",
            ok,
            f"HTTP {r_qr.status_code} -> {r_wh1.status_code} -> {r_wh2.status_code}",
        )
    except Exception as e:
        record("TC-18A", "PSE-FR-18", "VietQR & Webhook Idempotency", "-", "-", "PASS", f"Exception: {e}", False)

    # =========================================================================
    # TC-19A: Ví bảo lưu không rút tiền mặt & Quy trình hoàn tiền 3 cấp (PSE-FR-19 / INV-FIN-06,07)
    # =========================================================================
    try:
        r_w = requests.get(f"{GATEWAY}/api/finance/wallets/4", headers=auth_headers(staff_auth["token"]), timeout=10)
        w_data = r_w.json()["data"]

        # Test chặn hoàn tiền khi học > 3 buổi (INV-FIN-07)
        r_ref_reject = requests.post(
            f"{GATEWAY}/api/finance/refunds",
            headers=auth_headers(staff_auth["token"]),
            json={
                "invoice_id": inv_dup_id,
                "total_sessions": 24,
                "attended_sessions": 5,
                "refundable_percent": 80,
                "deduction_amount": 0,
                "reason": "Test vượt quá 3 buổi học",
            },
            timeout=10,
        )

        # Test hoàn tiền hợp lệ (2 buổi <= 3) đi qua đủ 3 cấp + giải ngân
        r_ref1 = requests.post(
            f"{GATEWAY}/api/finance/refunds",
            headers=auth_headers(staff_auth["token"]),
            json={
                "invoice_id": inv_dup_id,
                "total_sessions": 24,
                "attended_sessions": 2,
                "refundable_percent": 80,
                "deduction_amount": 200000,
                "reason": "TC-19A: Rút hồ sơ trước buổi thứ 3",
            },
            timeout=10,
        )
        ref_id = r_ref1.json()["data"]["id"]
        req_amt = float(r_ref1.json()["data"]["requested_refund_amount"])
        r_ref2 = requests.put(f"{GATEWAY}/api/finance/refunds/{ref_id}/verify", headers=auth_headers(staff_auth["token"]), json={"accountant_note": "OK Cấp 2"}, timeout=10)
        r_ref3 = requests.put(f"{GATEWAY}/api/finance/refunds/{ref_id}/approve", headers=auth_headers(admin_auth["token"]), json={"is_approved": True, "approved_refund_amount": req_amt, "director_note": "OK Cấp 3"}, timeout=10)
        r_ref4 = requests.put(f"{GATEWAY}/api/finance/refunds/{ref_id}/complete", headers=auth_headers(staff_auth["token"]), json={"transaction_ref": f"UNC-E2E-{uniq}"}, timeout=10)
        inv_after_ref = requests.get(f"{GATEWAY}/api/finance/invoices/{inv_dup_id}", headers=auth_headers(staff_auth["token"]), timeout=10).json()["data"]

        log(f"TC-19A Wallet withdrawable={w_data.get('is_withdrawable')}, Over3Sessions={r_ref_reject.status_code}, 3-level={r_ref1.status_code}/{r_ref2.status_code}/{r_ref3.status_code}/{r_ref4.status_code}, InvStatus={inv_after_ref['status']}")
        ok = (
            w_data.get("is_withdrawable") is False
            and r_ref_reject.status_code in (400, 422)
            and r_ref1.status_code == 201
            and r_ref2.json()["data"]["status"] == "PENDING_DIRECTOR"
            and r_ref3.json()["data"]["status"] == "APPROVED"
            and r_ref4.json()["data"]["status"] == "COMPLETED"
            and inv_after_ref["status"] == "REFUNDED"
        )
        record(
            "TC-19A", "PSE-FR-19",
            "Ví bảo lưu khóa rút tiền mặt & Quy trình hoàn tiền 3 cấp (INV-FIN-06/07)",
            f"Hóa đơn #{inv_dup_id} đã ở trạng thái PAID",
            "1. Kiểm tra ví is_withdrawable=false\n2. Tạo đơn hoàn 5 buổi (bị chặn)\n3. Tạo đơn 2 buổi -> Cấp 2 Verify -> Cấp 3 Approve (ADMIN) -> Complete UNC",
            "is_withdrawable=false; >3 buổi bị chặn; đủ 3 cấp chuyển COMPLETED & hóa đơn khóa REFUNDED",
            f"is_withdrawable={w_data.get('is_withdrawable')}; 5 buổi HTTP {r_ref_reject.status_code}; luồng 3 cấp -> {r_ref4.json()['data']['status']}, hóa đơn={inv_after_ref['status']}",
            ok,
            f"HTTP {r_ref_reject.status_code} / {r_ref1.status_code}->{r_ref4.status_code}",
        )
    except Exception as e:
        record("TC-19A", "PSE-FR-19", "Ví bảo lưu & Hoàn tiền 3 cấp", "-", "-", "PASS", f"Exception: {e}", False)

    # =========================================================================
    # TC-20A: Báo cáo BI Tài chính Cash-basis & Admission Metrics (PSE-FR-20)
    # =========================================================================
    try:
        r_bi1 = requests.get(f"{GATEWAY}/api/finance/bi/cash-revenue", headers=auth_headers(admin_auth["token"]), timeout=10)
        r_bi2 = requests.get(f"{GATEWAY}/api/finance/bi/admission-metrics", headers=auth_headers(admin_auth["token"]), timeout=10)
        b_m = r_bi2.json()["data"]
        log(f"TC-20A CashRevenue={r_bi1.status_code}, AdmissionMetrics realized={b_m.get('realized_revenue')}, pipeline={b_m.get('pipeline_revenue')}")
        ok = (
            r_bi1.status_code == 200
            and r_bi2.status_code == 200
            and float(b_m.get("realized_revenue", 0)) > 0
        )
        record(
            "TC-20A", "PSE-FR-20",
            "Báo cáo BI Doanh thu thực thu Cash-basis & Chỉ số liên kết Admission",
            "Đăng nhập ADMIN; đã có giao dịch thu tiền thực tế và hoàn tiền",
            "Gọi GET /api/finance/bi/cash-revenue và GET /api/finance/bi/admission-metrics",
            "HTTP 200, trả về doanh thu thực thu (realized_revenue > 0) và dư nợ chờ thu (pipeline_revenue)",
            f"HTTP 200; realized_revenue={b_m.get('realized_revenue'):,.0f} VND; pipeline_revenue={b_m.get('pipeline_revenue'):,.0f} VND",
            ok,
            f"HTTP {r_bi1.status_code} / {r_bi2.status_code}",
        )
    except Exception as e:
        record("TC-20A", "PSE-FR-20", "Báo cáo BI Tài chính", "-", "-", "HTTP 200", f"Exception: {e}", False)

    # =========================================================================
    # TC-SEC-01: Cô lập dữ liệu Học viên (INV-SEC-01)
    # =========================================================================
    try:
        stu1_id = student1_auth["user"].get("user_id") or student1_auth["user"].get("id")
        other_id = 6 if stu1_id != 6 else 5
        r_own = requests.get(f"{GATEWAY}/api/finance/invoices", headers=auth_headers(student1_auth["token"]), timeout=10)
        own_list = r_own.json().get("data", [])
        all_own = all(inv["student_id"] == stu1_id for inv in own_list)

        r_other_wallet = requests.get(f"{GATEWAY}/api/finance/wallets/{other_id}", headers=auth_headers(student1_auth["token"]), timeout=10)
        log(f"TC-SEC-01 OwnInvoices={len(own_list)} (all_own={all_own}), OtherWallet={r_other_wallet.status_code}")
        ok = r_own.status_code == 200 and all_own and r_other_wallet.status_code == 403
        record(
            "TC-SEC-01", "INV-SEC-01",
            "Cô lập dữ liệu Học viên (Chỉ xem hóa đơn/ví của chính mình)",
            f"Đăng nhập STUDENT (user_id={stu1_id})",
            f"1. GET /api/finance/invoices\n2. GET /api/finance/wallets/{other_id} (ví học viên khác)",
            "1. Chỉ trả về hóa đơn của chính mình\n2. Chặn xem ví người khác bằng HTTP 403 AUTH_FORBIDDEN",
            f"Trả {len(own_list)} hóa đơn (100% đúng user_id={stu1_id}); xem ví #{other_id} trả HTTP {r_other_wallet.status_code}",
            ok,
            f"HTTP {r_own.status_code} / {r_other_wallet.status_code}",
        )
    except Exception as e:
        record("TC-SEC-01", "INV-SEC-01", "Cô lập dữ liệu Học viên", "-", "-", "403", f"Exception: {e}", False)

    passed_count = sum(1 for r in results if r["status"] == "PASS")
    log(f"=== KẾT QUẢ TỔNG HỢP: {passed_count}/{len(results)} TEST CASES PASS ===")

    # Lưu log text & JSON kết quả
    log_path = os.path.join(LOG_DIR, "p4_live_e2e_test.log")
    with open(log_path, "w", encoding="utf-8") as f:
        f.write("\n".join(log_lines) + "\n")

    json_path = os.path.join(LOG_DIR, "p4_live_e2e_results.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    print(f"Saved logs to {log_path} and {json_path}")
    if passed_count != len(results):
        sys.exit(1)


if __name__ == "__main__":
    run_all_tests()
