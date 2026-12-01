"""
Kiểm thử đơn vị và tích hợp API cho Learning Service (Phân hệ 3 - Đào tạo).
Bao phủ các yêu cầu PSE-FR-11, PSE-FR-12 (UC-12), PSE-FR-13 (UC-13), PSE-FR-14 (UC-14)
và các quy tắc bất biến INV-LRN-01..06, INV-SEC-02.
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import os
import sys
from typing import Optional
import unittest
from unittest.mock import patch

import httpx
import jwt
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

# Đảm bảo import được package backend/app của services/learning
LEARNING_BACKEND_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "backend")
)
if LEARNING_BACKEND_DIR not in sys.path:
    sys.path.insert(0, LEARNING_BACKEND_DIR)

# Thiết lập DATABASE_URL mặc định sang SQLite trước khi import app.database (tránh yêu cầu psycopg khi test độc lập)
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")

from app.config import settings  # noqa: E402
from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Grade, Material  # noqa: E402
from app.schemas import GradeCreate, GradeUpdate, MaterialCreate  # noqa: E402


def _make_jwt(
    user_id: int,
    role: str,
    email: str,
    full_name: str = "Test User",
    token_type: Optional[str] = None,
    expired: bool = False,
) -> str:
    """Tạo JWT HS256 hợp lệ (hoặc hết hạn / refresh) khớp cấu hình Admission Service."""
    now = datetime.now(timezone.utc)
    exp = now - timedelta(minutes=5) if expired else now + timedelta(minutes=15)
    payload = {
        "sub": str(user_id),
        "user_id": user_id,
        "email": email,
        "role": role,
        "full_name": full_name,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    if token_type:
        payload["token_type"] = token_type
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def _mock_admission_and_student_get(url: str, params=None, headers=None):
    """
    Mô phỏng phản hồi thực tế của Admission Service (:8081) và Student Service (:8082)
    khớp với dữ liệu seed trong scripts/init-db.sql.
    """
    classes_db = {
        1: {"id": 1, "code": "CLS-IELTS-01", "teacher_id": 3, "status": "OPEN"},
        2: {"id": 2, "code": "CLS-IELTS-02", "teacher_id": 4, "status": "OPEN"},
        3: {"id": 3, "code": "CLS-TOEIC-01", "teacher_id": 3, "status": "OPEN"},
        99: {"id": 99, "code": "CLS-DONE-99", "teacher_id": 3, "status": "COMPLETED"},
    }
    students_db = {
        1: {"id": 1, "student_id": 1, "user_id": 5, "student_code": "HV-2026-0001", "status": "STUDYING"},
        2: {"id": 2, "student_id": 2, "user_id": 6, "student_code": "HV-2026-0002", "status": "STUDYING"},
        3: {"id": 3, "student_id": 3, "user_id": 7, "student_code": "HV-2026-0003", "status": "STUDYING"},
        99: {"id": 99, "student_id": 99, "user_id": 99, "student_code": "HV-2026-0099", "status": "DROPPED"},
    }

    req = httpx.Request("GET", url, params=params)

    # Admission: GET /api/admission/internal/classes/{id} hoặc /api/admission/classes/{id}
    if "/api/admission/internal/classes/" in url or "/api/admission/classes/" in url:
        tail = url.rstrip("/").split("/")[-1]
        if tail.isdigit():
            cid = int(tail)
            if cid in classes_db:
                return httpx.Response(200, json={"success": True, "data": classes_db[cid]}, request=req)
            return httpx.Response(
                404,
                json={"success": False, "error": {"code": "ADM_CLASS_NOT_FOUND", "message": "Không tìm thấy lớp học"}},
                request=req,
            )

    # Admission: GET /api/admission/classes
    if url.rstrip("/").endswith("/api/admission/classes"):
        return httpx.Response(
            200,
            json={"success": True, "data": list(classes_db.values())},
            request=req,
        )

    # Admission: GET /api/admission/internal/enrollments
    if "/api/admission/internal/enrollments" in url:
        sid = int(params["student_id"]) if params and "student_id" in params else None
        if sid == 5:
            return httpx.Response(
                200,
                json={"success": True, "data": [{"id": 1, "student_id": 5, "class_id": 1, "status": "APPROVED"}]},
                request=req,
            )
        if sid == 6:
            return httpx.Response(
                200,
                json={"success": True, "data": [{"id": 2, "student_id": 6, "class_id": 1, "status": "APPROVED"}]},
                request=req,
            )
        return httpx.Response(200, json={"success": True, "data": []}, request=req)

    # Student: GET /api/student/internal/students/{id}
    if "/api/student/internal/students/" in url:
        tail = url.rstrip("/").split("/")[-1]
        if tail.isdigit():
            sid = int(tail)
            if sid in students_db:
                return httpx.Response(200, json={"success": True, "data": students_db[sid]}, request=req)
            return httpx.Response(
                404,
                json={"success": False, "error": {"code": "STU_NOT_FOUND", "message": "Học viên không tồn tại"}},
                request=req,
            )

    # Student: GET /api/student/internal/students?user_id=...
    if url.rstrip("/").endswith("/api/student/internal/students"):
        uid = int(params["user_id"]) if params and "user_id" in params else None
        for stu in students_db.values():
            if stu["user_id"] == uid:
                return httpx.Response(200, json={"success": True, "data": stu}, request=req)
        return httpx.Response(
            404,
            json={"success": False, "error": {"code": "STU_NOT_FOUND", "message": "Không tìm thấy hồ sơ"}},
            request=req,
        )

    return httpx.Response(404, json={"success": False, "error": {"code": "NOT_FOUND", "message": "Not found"}}, request=req)


class LearningSchemaValidationTests(unittest.TestCase):
    """Kiểm thử đơn vị tầng Pydantic Schema (VAL-LRN-*, VAL-WEIGHT-*, VAL-MAT-*)."""

    def test_val_lrn_score_boundaries(self):
        """VAL-LRN--1..101: Chặn điểm < 0 hoặc > max_score (mặc định 100), cho phép biên [0, 100]."""
        # Biên hợp lệ: 0 và 100 (thang 100), và 9.0/10.0
        g_zero = GradeCreate(class_id=1, student_id=1, assessment_name="Quiz 0", score=Decimal("0"))
        self.assertEqual(g_zero.score, Decimal("0"))

        g_hundred = GradeCreate(class_id=1, student_id=1, assessment_name="Final 100", score=Decimal("100"))
        self.assertEqual(g_hundred.score, Decimal("100"))

        g_scale10 = GradeCreate(
            class_id=1, student_id=1, assessment_name="Quiz 10", score=Decimal("9.0"), max_score=Decimal("10.0")
        )
        self.assertEqual(g_scale10.max_score, Decimal("10.0"))

        # Biên lỗi: score = -1, score = -0.01, score = 101, score > max_score, max_score = 0, max_score = 1000
        for bad_kwargs in [
            {"score": Decimal("-1")},
            {"score": Decimal("-0.01")},
            {"score": Decimal("101")},
            {"score": Decimal("10.5"), "max_score": Decimal("10.0")},
            {"score": Decimal("5"), "max_score": Decimal("0")},
            {"score": Decimal("5"), "max_score": Decimal("-10")},
            {"score": Decimal("500"), "max_score": Decimal("1000")},
        ]:
            with self.subTest(bad_kwargs=bad_kwargs):
                with self.assertRaises(ValidationError) as ctx:
                    GradeCreate(class_id=1, student_id=1, assessment_name="Bad", **bad_kwargs)
                self.assertIn("LRN_INVALID_SCORE", str(ctx.exception))

    def test_val_weight_boundaries(self):
        """VAL-WEIGHT-0..1.1: Chặn trọng số <= 0 hoặc > 1, cho phép [0.01, 1.00]."""
        for ok_weight in [Decimal("0.01"), Decimal("0.2"), Decimal("0.5"), Decimal("1.0")]:
            g = GradeCreate(
                class_id=1, student_id=1, assessment_name="W", score=Decimal("80"), weight=ok_weight
            )
            self.assertEqual(g.weight, ok_weight)

        for bad_weight in [Decimal("0"), Decimal("-0.1"), Decimal("0.001"), Decimal("1.1")]:
            with self.subTest(bad_weight=bad_weight):
                with self.assertRaises(ValidationError) as ctx:
                    GradeCreate(
                        class_id=1, student_id=1, assessment_name="W", score=Decimal("80"), weight=bad_weight
                    )
                self.assertIn("LRN_INVALID_WEIGHT", str(ctx.exception))

    def test_val_grade_update_boundaries(self):
        """Kiểm tra GradeUpdate schema chặn điểm âm, quá 999.99 và weight ngoài [0.01, 1.00]."""
        ok = GradeUpdate(score=Decimal("88.5"), max_score=Decimal("100"), weight=Decimal("0.4"))
        self.assertEqual(ok.score, Decimal("88.5"))

        with self.assertRaises(ValidationError):
            GradeUpdate(score=Decimal("-1"))
        with self.assertRaises(ValidationError):
            GradeUpdate(score=Decimal("101"), max_score=Decimal("100"))
        with self.assertRaises(ValidationError):
            GradeUpdate(score=Decimal("80"), weight=Decimal("0"))
        with self.assertRaises(ValidationError):
            GradeUpdate(score=Decimal("80"), weight=Decimal("1.1"))

    def test_val_material_empty_file_url(self):
        """INV-LRN-04: Không cho phép file_url rỗng hoặc chỉ có khoảng trắng."""
        with self.assertRaises(ValidationError) as ctx:
            MaterialCreate(class_id=1, title="Slide 1", file_url="   ")
        self.assertIn("LRN_EMPTY_FILE_URL", str(ctx.exception))


class LearningApiIntegrationTests(unittest.TestCase):
    """Kiểm thử tích hợp HTTP API qua FastAPI TestClient cho phân hệ Learning (P3)."""

    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )

        @event.listens_for(cls.engine, "connect")
        def _attach_learning_schema(dbapi_conn, _connection_record):
            dbapi_conn.execute("ATTACH DATABASE ':memory:' AS learning")
            dbapi_conn.create_function("btrim", 1, lambda s: s.strip() if isinstance(s, str) else s)

        Base.metadata.create_all(bind=cls.engine)
        with cls.engine.begin() as conn:
            conn.execute(
                text(
                    """
                    CREATE VIEW IF NOT EXISTS learning.v_student_grade_summary AS
                    SELECT
                        class_id,
                        student_id,
                        COUNT(id) AS total_assessments,
                        ROUND(SUM(score * COALESCE(weight, 1.0)) / NULLIF(SUM(COALESCE(weight, 1.0)), 0), 2) AS weighted_avg_score,
                        ROUND(SUM((score * 1.0 / max_score * 100.0) * COALESCE(weight, 1.0)) / NULLIF(SUM(COALESCE(weight, 1.0)), 0), 2) AS average_percentage,
                        CASE
                            WHEN (SUM((score * 1.0 / max_score * 100.0) * COALESCE(weight, 1.0)) / NULLIF(SUM(COALESCE(weight, 1.0)), 0)) >= 50
                            THEN 'Pass'
                            ELSE 'Fail'
                        END AS result
                    FROM learning.grades
                    GROUP BY class_id, student_id
                    """
                )
            )
            conn.execute(
                text(
                    """
                    CREATE VIEW IF NOT EXISTS learning.v_class_pass_rate AS
                    SELECT
                        class_id,
                        COUNT(DISTINCT student_id) AS total_students,
                        COUNT(DISTINCT CASE WHEN result = 'Pass' THEN student_id END) AS pass_count,
                        COUNT(DISTINCT CASE WHEN result = 'Fail' THEN student_id END) AS fail_count,
                        ROUND(
                            COUNT(DISTINCT CASE WHEN result = 'Pass' THEN student_id END) * 100.0
                            / NULLIF(COUNT(DISTINCT student_id), 0),
                            2
                        ) AS pass_rate_percentage
                    FROM learning.v_student_grade_summary
                    GROUP BY class_id
                    """
                )
            )

        cls.TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=cls.engine)

        def override_get_db():
            db = cls.TestingSessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        cls.client = TestClient(app)

        cls.teacher1_token = _make_jwt(3, "TEACHER", "teacher@english.edu.vn", "Thầy John Smith")
        cls.teacher2_token = _make_jwt(4, "TEACHER", "teacher2@english.edu.vn", "Cô Sarah Connor")
        cls.staff_token = _make_jwt(2, "STAFF", "staff@english.edu.vn", "Nguyễn Thị Học Vụ")
        cls.student1_token = _make_jwt(5, "STUDENT", "student@english.edu.vn", "Trần Văn Nam")
        cls.student2_token = _make_jwt(6, "STUDENT", "mai.le@gmail.com", "Lê Thị Mai")
        cls.refresh_token = _make_jwt(3, "TEACHER", "teacher@english.edu.vn", "Thầy John Smith", token_type="REFRESH")
        cls.expired_token = _make_jwt(3, "TEACHER", "teacher@english.edu.vn", "Thầy John Smith", expired=True)

    @classmethod
    def tearDownClass(cls):
        app.dependency_overrides.clear()
        cls.engine.dispose()

    def setUp(self):
        with self.engine.begin() as conn:
            conn.execute(text("DELETE FROM learning.grades"))
            conn.execute(text("DELETE FROM learning.materials"))

        # Dữ liệu khởi tạo phục vụ các ca kiểm thử
        db = self.TestingSessionLocal()
        try:
            db.add_all(
                [
                    Grade(
                        class_id=1,
                        student_id=1,
                        assessment_name="Quiz 1 (Grammar)",
                        score=Decimal("9.0"),
                        max_score=Decimal("10.0"),
                        weight=Decimal("0.2"),
                        feedback="Tốt",
                        graded_by=3,
                    ),
                    Grade(
                        class_id=1,
                        student_id=2,
                        assessment_name="Midterm Test",
                        score=Decimal("40.0"),
                        max_score=Decimal("100.0"),
                        weight=Decimal("0.8"),
                        feedback="Cần cố gắng thêm",
                        graded_by=3,
                    ),
                    Grade(
                        class_id=2,
                        student_id=3,
                        assessment_name="Quiz 1",
                        score=Decimal("80.0"),
                        max_score=Decimal("100.0"),
                        weight=Decimal("0.5"),
                        feedback="Khá",
                        graded_by=4,
                    ),
                    Material(
                        class_id=1,
                        title="Giáo trình IELTS Unit 1",
                        material_type="DOCUMENT",
                        file_url="https://example.com/ielts-u1.pdf",
                        uploaded_by=3,
                    ),
                    Material(
                        class_id=2,
                        title="Tài liệu lớp Intensive",
                        material_type="SLIDE",
                        file_url="https://example.com/intensive-s1.pdf",
                        uploaded_by=4,
                    ),
                ]
            )
            db.commit()
        finally:
            db.close()

        def _mock_retry(url, params=None, extra_headers=None):
            return _mock_admission_and_student_get(url, params, extra_headers)

        self.patcher_adm = patch("app.clients.admission._get_with_retry", side_effect=_mock_retry)
        self.patcher_stu = patch("app.clients.student._get_with_retry", side_effect=_mock_retry)
        self.patcher_adm.start()
        self.patcher_stu.start()

    def tearDown(self):
        self.patcher_adm.stop()
        self.patcher_stu.stop()

    def _auth(self, token: str) -> dict:
        return {"Authorization": f"Bearer {token}"}

    # ---- Health & Auth ----
    def test_health_and_auth_guards(self):
        """Kiểm tra healthcheck, chặn thiếu token (401), token hết hạn (401) và refresh token (401)."""
        r_health = self.client.get("/api/learning/health")
        self.assertEqual(r_health.status_code, 200)
        self.assertTrue(r_health.json()["success"])

        r_no_auth = self.client.get("/api/learning/grades")
        self.assertEqual(r_no_auth.status_code, 401)
        self.assertEqual(r_no_auth.json()["error"]["code"], "AUTH_UNAUTHORIZED")

        r_expired = self.client.get("/api/learning/grades", headers=self._auth(self.expired_token))
        self.assertEqual(r_expired.status_code, 401)
        self.assertEqual(r_expired.json()["error"]["code"], "AUTH_TOKEN_EXPIRED")

        r_refresh = self.client.get("/api/learning/grades", headers=self._auth(self.refresh_token))
        self.assertEqual(r_refresh.status_code, 401)
        self.assertEqual(r_refresh.json()["error"]["code"], "AUTH_INVALID_TOKEN")

    # ---- PSE-FR-12 (UC-12): Nhập & kiểm tra điểm ----
    def test_tc12_create_grade_rejects_invalid_scores_and_weights(self):
        """VAL-LRN--1..101 & VAL-WEIGHT-0..1.1: Chặn điểm < 0, > 100 và weight ngoài (0, 1] qua HTTP 400."""
        bad_payloads = [
            ("VAL-LRN--1", {"score": -1, "max_score": 100, "weight": 0.5}, "LRN_INVALID_SCORE"),
            ("VAL-LRN--0.01", {"score": -0.01, "max_score": 100, "weight": 0.5}, "LRN_INVALID_SCORE"),
            ("VAL-LRN-100.01", {"score": 100.01, "max_score": 100, "weight": 0.5}, "LRN_INVALID_SCORE"),
            ("VAL-LRN-101", {"score": 101, "max_score": 100, "weight": 0.5}, "LRN_INVALID_SCORE"),
            ("VAL-LRN-MAX0", {"score": 50, "max_score": 0, "weight": 0.5}, "LRN_INVALID_SCORE"),
            ("VAL-WEIGHT-NEG", {"score": 85, "max_score": 100, "weight": -0.1}, "LRN_INVALID_WEIGHT"),
            ("VAL-WEIGHT-0", {"score": 85, "max_score": 100, "weight": 0}, "LRN_INVALID_WEIGHT"),
            ("VAL-WEIGHT-1.1", {"score": 85, "max_score": 100, "weight": 1.1}, "LRN_INVALID_WEIGHT"),
            ("VAL-WEIGHT-TINY", {"score": 85, "max_score": 100, "weight": 0.001}, "LRN_INVALID_WEIGHT"),
        ]
        for case_id, extra, expected_code in bad_payloads:
            with self.subTest(case_id=case_id):
                body = {
                    "class_id": 1,
                    "student_id": 1,
                    "assessment_name": f"Test {case_id}",
                    **extra,
                }
                res = self.client.post("/api/learning/grades", json=body, headers=self._auth(self.teacher1_token))
                self.assertEqual(res.status_code, 400, res.text)
                data = res.json()
                self.assertFalse(data["success"])
                self.assertEqual(data["error"]["code"], expected_code)

    def test_tc12_create_grade_valid_boundaries_and_staff_role(self):
        """PSE-FR-12: Chấp nhận biên hợp lệ score=0, score=100, weight=0.01, weight=1.0 và quyền STAFF."""
        valid_cases = [
            ("VAL-LRN-0", {"score": 0, "max_score": 100, "weight": 0.01}, self.teacher1_token),
            ("VAL-LRN-100", {"score": 100, "max_score": 100, "weight": 1.0}, self.teacher1_token),
            ("VAL-STAFF-OK", {"score": 75.5, "max_score": 100, "weight": 0.5}, self.staff_token),
        ]
        for case_id, extra, token in valid_cases:
            with self.subTest(case_id=case_id):
                res = self.client.post(
                    "/api/learning/grades",
                    json={
                        "class_id": 1,
                        "student_id": 1,
                        "assessment_name": f"Boundary {case_id}",
                        **extra,
                    },
                    headers=self._auth(token),
                )
                self.assertEqual(res.status_code, 201, res.text)
                self.assertTrue(res.json()["success"])

        # Lớp không tồn tại -> 404 LRN_CLASS_NOT_FOUND
        res_no_class = self.client.post(
            "/api/learning/grades",
            json={"class_id": 999, "student_id": 1, "assessment_name": "Quiz X", "score": 80},
            headers=self._auth(self.teacher1_token),
        )
        self.assertEqual(res_no_class.status_code, 404)
        self.assertEqual(res_no_class.json()["error"]["code"], "LRN_CLASS_NOT_FOUND")

    def test_tc12_teacher_permission_and_completed_class_guard(self):
        """INV-LRN-03 / INV-SEC-02: Chặn giáo viên chấm lớp khác, chặn học viên nhập điểm, chặn lớp COMPLETED."""
        # Teacher 2 (dạy lớp 2) cố tình nhập điểm lớp 1 -> 403 LRN_FORBIDDEN_CLASS
        res_wrong_teacher = self.client.post(
            "/api/learning/grades",
            json={
                "class_id": 1,
                "student_id": 1,
                "assessment_name": "Midterm",
                "score": 80,
                "max_score": 100,
                "weight": 0.5,
            },
            headers=self._auth(self.teacher2_token),
        )
        self.assertEqual(res_wrong_teacher.status_code, 403)
        self.assertEqual(res_wrong_teacher.json()["error"]["code"], "LRN_FORBIDDEN_CLASS")

        # Student cố tình nhập điểm -> 403 LRN_FORBIDDEN_CLASS
        res_student_post = self.client.post(
            "/api/learning/grades",
            json={
                "class_id": 1,
                "student_id": 1,
                "assessment_name": "Hack Score",
                "score": 100,
            },
            headers=self._auth(self.student1_token),
        )
        self.assertEqual(res_student_post.status_code, 403)
        self.assertEqual(res_student_post.json()["error"]["code"], "LRN_FORBIDDEN_CLASS")

        # Teacher 1 nhập điểm vào lớp 99 đã COMPLETED -> 403 LRN_FORBIDDEN_CLASS
        res_completed = self.client.post(
            "/api/learning/grades",
            json={
                "class_id": 99,
                "student_id": 1,
                "assessment_name": "Final",
                "score": 90,
            },
            headers=self._auth(self.teacher1_token),
        )
        self.assertEqual(res_completed.status_code, 403)
        self.assertEqual(res_completed.json()["error"]["code"], "LRN_FORBIDDEN_CLASS")

    def test_tc12a_happy_path_create_and_tc12b_duplicate_and_update(self):
        """TC-12A & TC-12B: Teacher đúng lớp nhập điểm hợp lệ (201), chặn trùng đầu điểm (409), cập nhật (200/403/400)."""
        # TC-12A: Teacher 1 nhập điểm cho học viên 1 ở lớp 1
        res_create = self.client.post(
            "/api/learning/grades",
            json={
                "class_id": 1,
                "student_id": 1,
                "assessment_name": "Final Exam",
                "score": 88.5,
                "max_score": 100.0,
                "weight": 0.8,
                "feedback": "Đạt yêu cầu đầu ra",
            },
            headers=self._auth(self.teacher1_token),
        )
        self.assertEqual(res_create.status_code, 201, res_create.text)
        body = res_create.json()
        self.assertTrue(body["success"])
        self.assertEqual(body["data"]["score"], 88.5)
        self.assertEqual(body["data"]["graded_by"], 3)
        grade_id = body["data"]["id"]

        # TC-12B: Nhập trùng đầu điểm (class_id=1, student_id=1, assessment_name="Final Exam") -> 409
        res_dup = self.client.post(
            "/api/learning/grades",
            json={
                "class_id": 1,
                "student_id": 1,
                "assessment_name": "Final Exam",
                "score": 95.0,
                "max_score": 100.0,
                "weight": 0.8,
            },
            headers=self._auth(self.teacher1_token),
        )
        self.assertEqual(res_dup.status_code, 409)
        self.assertEqual(res_dup.json()["error"]["code"], "LRN_DUPLICATE_ASSESSMENT")

        # Teacher 2 sửa điểm của lớp 1 -> 403 LRN_FORBIDDEN_CLASS
        res_put_forbidden = self.client.put(
            f"/api/learning/grades/{grade_id}",
            json={"score": 92.0},
            headers=self._auth(self.teacher2_token),
        )
        self.assertEqual(res_put_forbidden.status_code, 403)
        self.assertEqual(res_put_forbidden.json()["error"]["code"], "LRN_FORBIDDEN_CLASS")

        # Teacher 1 sửa điểm vượt max_score hiện có (100) -> 400 LRN_INVALID_SCORE
        res_put_invalid = self.client.put(
            f"/api/learning/grades/{grade_id}",
            json={"score": 105.0},
            headers=self._auth(self.teacher1_token),
        )
        self.assertEqual(res_put_invalid.status_code, 400)
        self.assertEqual(res_put_invalid.json()["error"]["code"], "LRN_INVALID_SCORE")

        # Teacher 1 sửa điểm hợp lệ -> 200 OK
        res_put_ok = self.client.put(
            f"/api/learning/grades/{grade_id}",
            json={"score": 91.0, "feedback": "Đã phúc khảo"},
            headers=self._auth(self.teacher1_token),
        )
        self.assertEqual(res_put_ok.status_code, 200)
        self.assertEqual(res_put_ok.json()["data"]["score"], 91.0)
        self.assertEqual(res_put_ok.json()["data"]["feedback"], "Đã phúc khảo")

    def test_tc12_rejects_non_studying_student(self):
        """Chặn nhập điểm cho học viên không ở trạng thái STUDYING (DROPPED -> 404 LRN_STUDENT_NOT_FOUND)."""
        res = self.client.post(
            "/api/learning/grades",
            json={"class_id": 1, "student_id": 99, "assessment_name": "Quiz 2", "score": 70},
            headers=self._auth(self.teacher1_token),
        )
        self.assertEqual(res.status_code, 404)
        self.assertEqual(res.json()["error"]["code"], "LRN_STUDENT_NOT_FOUND")

    # ---- PSE-FR-13 (UC-13): Xem điểm cá nhân & cô lập dữ liệu ----
    def test_tc13_student_isolation_and_teacher_class_scope(self):
        """INV-LRN-02 & R-ID-1: Student 1 (user_id=5 -> student_id=1) chỉ xem điểm của mình, chặn xem student_id=2."""
        res_own = self.client.get("/api/learning/grades", headers=self._auth(self.student1_token))
        self.assertEqual(res_own.status_code, 200)
        items = res_own.json()["data"]["items"]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["student_id"], 1)

        res_other = self.client.get(
            "/api/learning/grades?student_id=2", headers=self._auth(self.student1_token)
        )
        self.assertEqual(res_other.status_code, 403)
        self.assertEqual(res_other.json()["error"]["code"], "LRN_FORBIDDEN_STUDENT_GRADES")

        # Teacher 2 gọi GET grades?class_id=1 -> 403
        res_t2_cls1 = self.client.get(
            "/api/learning/grades?class_id=1", headers=self._auth(self.teacher2_token)
        )
        self.assertEqual(res_t2_cls1.status_code, 403)

        # Teacher 2 gọi GET grades (không truyền class_id) -> chỉ thấy điểm lớp 2
        res_t2_all = self.client.get("/api/learning/grades", headers=self._auth(self.teacher2_token))
        self.assertEqual(res_t2_all.status_code, 200)
        t2_items = res_t2_all.json()["data"]["items"]
        self.assertTrue(all(item["class_id"] == 2 for item in t2_items))

    # ---- PSE-FR-11 & PSE-FR-14: Học liệu & Báo cáo tổng kết ----
    def test_tc11_and_tc14_materials_and_reports(self):
        """PSE-FR-11 & PSE-FR-14: Cô lập học liệu STUDENT và tính toán Pass/Fail chuẩn hóa thang 100%."""
        # Student 1 chỉ thấy học liệu lớp 1 (đã APPROVED), không thấy lớp 2
        res_mats = self.client.get("/api/learning/materials", headers=self._auth(self.student1_token))
        self.assertEqual(res_mats.status_code, 200)
        mats = res_mats.json()["data"]["items"]
        self.assertEqual(len(mats), 1)
        self.assertEqual(mats[0]["class_id"], 1)

        # Student 1 thử lọc học liệu lớp 2 -> 403
        res_mats_forbidden = self.client.get(
            "/api/learning/materials?class_id=2", headers=self._auth(self.student1_token)
        )
        self.assertEqual(res_mats_forbidden.status_code, 403)

        # Teacher 1 xem báo cáo lớp 1: HV 1 có 9/10 = 90% (Pass), HV 2 có 40/100 = 40% (Fail) -> 50% Pass
        res_rep = self.client.get(
            "/api/learning/reports/class-summary?class_id=1",
            headers=self._auth(self.teacher1_token),
        )
        self.assertEqual(res_rep.status_code, 200, res_rep.text)
        rep = res_rep.json()["data"]
        self.assertEqual(rep["total_students"], 2)
        self.assertEqual(rep["pass_count"], 1)
        self.assertEqual(rep["fail_count"], 1)
        self.assertEqual(rep["pass_rate_percentage"], 50.0)

        # Teacher 2 xem báo cáo lớp 1 -> 403 LRN_FORBIDDEN_CLASS
        res_rep_forbidden = self.client.get(
            "/api/learning/reports/class-summary?class_id=1",
            headers=self._auth(self.teacher2_token),
        )
        self.assertEqual(res_rep_forbidden.status_code, 403)


if __name__ == "__main__":
    unittest.main(verbosity=2)
