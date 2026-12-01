from datetime import datetime
from decimal import Decimal
from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MaterialType = Literal["DOCUMENT", "VIDEO", "EXERCISE", "SLIDE"]


class MaterialCreate(BaseModel):
    class_id: int = Field(..., gt=0)
    title: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    material_type: MaterialType = "DOCUMENT"
    file_url: str = Field(...)
    original_filename: Optional[str] = Field(default=None, max_length=255)
    file_size: Optional[int] = Field(default=None, ge=0)

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Tiêu đề học liệu không được để trống")
        return cleaned

    @field_validator("file_url")
    @classmethod
    def validate_file_url(cls, v: str) -> str:
        cleaned = v.strip() if v is not None else ""
        if not cleaned:
            raise ValueError("LRN_EMPTY_FILE_URL: Đường dẫn file_url không được để trống (INV-LRN-04)")
        return cleaned


class MaterialResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    class_id: int
    title: str
    description: Optional[str] = None
    material_type: str
    file_url: str
    original_filename: Optional[str] = None
    file_size: Optional[int] = None
    uploaded_by: Optional[int] = None
    uploaded_at: datetime
    updated_at: datetime


class GradeCreate(BaseModel):
    class_id: int = Field(..., gt=0)
    student_id: int = Field(..., gt=0)
    assessment_name: str = Field(..., min_length=1, max_length=255)
    score: Decimal = Field(..., allow_inf_nan=False)
    max_score: Decimal = Field(default=Decimal("100.0"), allow_inf_nan=False)
    weight: Optional[Decimal] = Field(default=Decimal("1.0"), allow_inf_nan=False)
    feedback: Optional[str] = None

    @field_validator("assessment_name")
    @classmethod
    def validate_assessment_name(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Tên đầu điểm không được để trống")
        return cleaned

    @model_validator(mode="after")
    def validate_invariants(self):
        # Bước 1: Kiểm tra thang điểm tối đa (NUMERIC(5,2) tối đa 999.99, tối thiểu 0.01)
        if self.max_score < Decimal("0.01") or self.max_score > Decimal("999.99"):
            raise ValueError(
                "LRN_INVALID_SCORE: Thang điểm max_score phải nằm trong khoảng [0.01, 999.99] (INV-LRN-01)"
            )
        # Bước 2: Kiểm tra điểm số thỏa mãn 0 <= score <= max_score (INV-LRN-01)
        if self.score < Decimal("0") or self.score > self.max_score:
            raise ValueError(
                "LRN_INVALID_SCORE: Điểm số phải thỏa mãn 0 <= score <= max_score và max_score > 0 (INV-LRN-01)"
            )
        # Bước 3: Kiểm tra trọng số trong (0, 1] phù hợp cột NUMERIC(3,2) (>= 0.01)
        if self.weight is not None and (self.weight < Decimal("0.01") or self.weight > Decimal("1")):
            raise ValueError(
                "LRN_INVALID_WEIGHT: Trọng số weight phải nằm trong khoảng [0.01, 1.00]"
            )
        return self


class GradeUpdate(BaseModel):
    score: Decimal = Field(..., allow_inf_nan=False)
    max_score: Optional[Decimal] = Field(default=None, allow_inf_nan=False)
    weight: Optional[Decimal] = Field(default=None, allow_inf_nan=False)
    feedback: Optional[str] = None

    @model_validator(mode="after")
    def validate_update_fields(self):
        # Bước 1: Kiểm tra max_score hợp lệ nếu có truyền lên
        if self.max_score is not None and (
            self.max_score < Decimal("0.01") or self.max_score > Decimal("999.99")
        ):
            raise ValueError(
                "LRN_INVALID_SCORE: Thang điểm max_score phải nằm trong khoảng [0.01, 999.99] (INV-LRN-01)"
            )
        # Bước 2: Chặn điểm âm hoặc vượt quá giới hạn DB
        if self.score < Decimal("0") or self.score > Decimal("999.99"):
            raise ValueError("LRN_INVALID_SCORE: Điểm số không hợp lệ (INV-LRN-01)")
        if self.max_score is not None and self.score > self.max_score:
            raise ValueError(
                "LRN_INVALID_SCORE: Điểm số không được vượt quá max_score (INV-LRN-01)"
            )
        # Bước 3: Kiểm tra trọng số trong [0.01, 1.00]
        if self.weight is not None and (self.weight < Decimal("0.01") or self.weight > Decimal("1")):
            raise ValueError(
                "LRN_INVALID_WEIGHT: Trọng số weight phải nằm trong khoảng [0.01, 1.00]"
            )
        return self


class GradeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    class_id: int
    student_id: int
    assessment_name: str
    score: float
    max_score: float
    weight: Optional[float] = 1.0
    feedback: Optional[str] = None
    graded_by: Optional[int] = None
    graded_at: datetime
    updated_at: datetime


class StudentGradeSummaryItem(BaseModel):
    class_id: int
    student_id: int
    total_assessments: int
    weighted_avg_score: float
    average_percentage: float
    result: str


class ClassPassRateSummary(BaseModel):
    class_id: int
    total_students: int
    pass_count: int
    fail_count: int
    pass_rate_percentage: float
    student_summaries: list[StudentGradeSummaryItem] = []