from pydantic import BaseModel, Field


class CurriculumDeclarationInput(BaseModel):
    student_group: str
    religion_subject_id: int = Field(ge=1)
    optional_subject_id: int | None = Field(default=None, ge=1)
    main_subject_id: int | None = Field(default=None, ge=1)
    fourth_subject_id: int | None = Field(default=None, ge=1)


class CourseOfferInput(BaseModel):
    grade: int = Field(ge=6, le=10)
    subject_id: int = Field(ge=1)


class CourseEnrollmentInput(BaseModel):
    course_id: int = Field(ge=1)


class CourseOfferUpdateInput(BaseModel):
    description: str = Field(min_length=1, max_length=4000)
    syllabus: str = Field(default="", max_length=12000)
