"""Add a normalized curriculum, student subject choices, and teacher offerings."""
from __future__ import annotations

import csv
from pathlib import Path

from alembic import op
import sqlalchemy as sa


revision = "0006_curriculum_declarations"
down_revision = "0005_gemini_generated_quizzes"
branch_labels = None
depends_on = None


def _subjects_in_row(value: str) -> list[str]:
    # The supplied curriculum sheet contains a few rows with alternatives.
    # Those must become individual choices in the database/UI.
    return [part.strip() for part in value.split(" / ") if part.strip()]


def _grades(value: str) -> list[int]:
    if value.strip() == "Class 9-10":
        return [9, 10]
    return [int(value.strip().removeprefix("Class "))]


def _seed_curriculum(connection):
    subject_table = sa.table(
        "curriculum_subject_catalog",
        sa.column("subject_id", sa.BigInteger),
        sa.column("subject_name", sa.String),
        sa.column("teacher_department", sa.String),
    )
    curriculum_table = sa.table(
        "curriculum_subject",
        sa.column("curriculum_subject_id", sa.BigInteger),
        sa.column("grade", sa.SmallInteger),
        sa.column("student_group", sa.String),
        sa.column("subject_id", sa.BigInteger),
        sa.column("category", sa.String),
        sa.column("is_required", sa.Boolean),
    )
    choice_table = sa.table(
        "curriculum_subject_choice",
        sa.column("curriculum_subject_id", sa.BigInteger),
        sa.column("choice_group", sa.String),
        sa.column("eligible_group", sa.String),
    )

    base = Path(__file__).resolve().parents[2]
    source = base / "database" / "curriculum_subjects.csv"
    with source.open(encoding="utf-8-sig", newline="") as csv_file:
        rows = list(csv.DictReader(csv_file))

    subject_ids: dict[tuple[str, str], int] = {}
    curriculum_ids: dict[tuple[int, str, str, str], int] = {}
    inserted_choices: set[tuple[int, str, str | None]] = set()
    for row in rows:
        original_group = row["Group"].strip()
        group = "All Groups" if original_group == "All Groups (Elective)" else original_group
        category = row["Category"].strip()
        names = _subjects_in_row(row["Subject_Name_English"])
        for grade in _grades(row["Class"]):
            for name in names:
                subject_key = (name, row["Department"].strip())
                if subject_key not in subject_ids:
                    result = connection.execute(
                        sa.insert(subject_table).values(
                            subject_name=name,
                            teacher_department=subject_key[1],
                        ).returning(subject_table.c.subject_id)
                    )
                    subject_ids[subject_key] = result.scalar_one()

                subject_id = subject_ids[subject_key]
                curriculum_key = (grade, group, name, subject_key[1])
                if curriculum_key not in curriculum_ids:
                    is_required = category in ("Compulsory", "Group Compulsory", "Continuous Assessment")
                    # The accepted Class 6–8 declaration list does not include
                    # Science as an automatically assigned course.
                    if grade <= 8 and name == "Science":
                        is_required = False
                    result = connection.execute(
                        sa.insert(curriculum_table).values(
                            grade=grade,
                            student_group=group,
                            subject_id=subject_id,
                            category=category,
                            is_required=is_required,
                        ).returning(curriculum_table.c.curriculum_subject_id)
                    )
                    curriculum_ids[curriculum_key] = result.scalar_one()

                curriculum_id = curriculum_ids[curriculum_key]
                choice_groups: list[tuple[str, str | None]] = []
                if category == "Compulsory (Select One)":
                    choice_groups.append(("religion", None))
                elif category == "Optional":
                    choice_groups.append(("optional_subject", "General"))
                elif category == "4th Subject (Optional)":
                    choice_groups.append(("fourth_subject", None))
                    if grade in (9, 10) and group == "All Groups" and name in {
                        "Higher Mathematics", "Biology", "Agriculture Studies", "Home Science", "Arts and Crafts"
                    }:
                        choice_groups.append(("science_main", "Science"))
                elif category == "Group Compulsory / 4th Subject":
                    choice_groups.extend([
                        ("science_main", "Science"),
                        ("fourth_subject", "Science"),
                    ])

                for choice_group, eligible_group in choice_groups:
                    choice_key = (curriculum_id, choice_group, eligible_group)
                    if choice_key in inserted_choices:
                        continue
                    inserted_choices.add(choice_key)
                    connection.execute(
                        sa.insert(choice_table).values(
                            curriculum_subject_id=curriculum_id,
                            choice_group=choice_group,
                            eligible_group=eligible_group,
                        )
                    )


def upgrade():
    op.create_table(
        "curriculum_subject_catalog",
        sa.Column("subject_id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("subject_name", sa.String(180), nullable=False),
        sa.Column("teacher_department", sa.String(80), nullable=False),
        sa.UniqueConstraint("subject_name", "teacher_department", name="uq_curriculum_subject_catalog"),
    )
    op.create_table(
        "curriculum_subject",
        sa.Column("curriculum_subject_id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("grade", sa.SmallInteger, nullable=False),
        sa.Column("student_group", sa.String(40), nullable=False),
        sa.Column("subject_id", sa.BigInteger, sa.ForeignKey("curriculum_subject_catalog.subject_id", ondelete="CASCADE"), nullable=False),
        sa.Column("category", sa.String(50), nullable=False),
        sa.Column("is_required", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.UniqueConstraint("grade", "student_group", "subject_id", name="uq_curriculum_grade_group_subject"),
        sa.CheckConstraint("grade BETWEEN 6 AND 10", name="ck_curriculum_grade_range"),
        sa.CheckConstraint("student_group IN ('General','All Groups','Science','Business Studies','Humanities')", name="ck_curriculum_student_group"),
    )
    op.create_index("idx_curriculum_grade_group", "curriculum_subject", ["grade", "student_group", "is_required"])
    op.create_table(
        "curriculum_subject_choice",
        sa.Column("curriculum_subject_id", sa.BigInteger, sa.ForeignKey("curriculum_subject.curriculum_subject_id", ondelete="CASCADE"), primary_key=True),
        sa.Column("choice_group", sa.String(32), primary_key=True),
        sa.Column("eligible_group", sa.String(40), nullable=True),
        sa.CheckConstraint("choice_group IN ('religion','optional_subject','science_main','fourth_subject')", name="ck_curriculum_choice_group"),
    )
    op.create_table(
        "student_curriculum_declaration",
        sa.Column("student_id", sa.BigInteger, sa.ForeignKey("student.student_id", ondelete="CASCADE"), primary_key=True),
        sa.Column("student_group", sa.String(40), nullable=False),
        sa.Column("religion_subject_id", sa.BigInteger, sa.ForeignKey("curriculum_subject_catalog.subject_id"), nullable=False),
        sa.Column("main_subject_id", sa.BigInteger, sa.ForeignKey("curriculum_subject_catalog.subject_id"), nullable=True),
        sa.Column("fourth_subject_id", sa.BigInteger, sa.ForeignKey("curriculum_subject_catalog.subject_id"), nullable=False),
        sa.Column("declared_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.current_timestamp()),
        sa.CheckConstraint("student_group IN ('General','Science','Business Studies','Humanities')", name="ck_student_declaration_group"),
        sa.CheckConstraint("main_subject_id IS NULL OR main_subject_id <> fourth_subject_id", name="ck_student_main_fourth_distinct"),
    )
    # An account no longer has one assigned teacher; students select teachers
    # independently for each subject after declaring their curriculum.
    op.alter_column("student", "teacher_id", existing_type=sa.BigInteger(), nullable=True)

    # Teachers from the old demo data used Physics as a department. The supplied
    # curriculum classifies Physics under the Science teaching department.
    op.execute("UPDATE teacher SET department='Science' WHERE lower(trim(department)) IN ('physics','biology','chemistry')")
    op.execute("UPDATE course c SET department=t.department FROM teacher t WHERE t.teacher_id=c.teacher_id AND lower(trim(t.department))='science' AND lower(trim(c.department)) IN ('physics','biology','chemistry')")

    op.add_column("course", sa.Column("curriculum_subject_id", sa.BigInteger, nullable=True))
    op.add_column("course", sa.Column("student_group", sa.String(40), nullable=True))
    op.create_foreign_key("fk_course_curriculum_subject", "course", "curriculum_subject", ["curriculum_subject_id"], ["curriculum_subject_id"], ondelete="SET NULL")
    op.add_column("course_enrollment", sa.Column("subject_id", sa.BigInteger, nullable=True))
    op.create_foreign_key("fk_course_enrollment_subject", "course_enrollment", "curriculum_subject_catalog", ["subject_id"], ["subject_id"], ondelete="SET NULL")

    bind = op.get_bind()
    _seed_curriculum(bind)

    # Backfill existing course offerings only where their class and department
    # identify a single common curriculum subject (or their title is an exact match).
    op.execute("""
      WITH exact_match AS (
        SELECT c.course_id,MIN(cs.curriculum_subject_id) AS curriculum_subject_id
        FROM course c
        JOIN curriculum_subject cs ON cs.grade=NULLIF(regexp_replace(c.target_class,'[^0-9]','','g'),'')::smallint
          AND cs.student_group IN ('General','All Groups')
        JOIN curriculum_subject_catalog s ON s.subject_id=cs.subject_id
        WHERE lower(trim(s.subject_name))=lower(trim(c.title)) AND lower(trim(s.teacher_department))=lower(trim(c.department))
        GROUP BY c.course_id
      )
      UPDATE course c SET curriculum_subject_id=e.curriculum_subject_id FROM exact_match e WHERE e.course_id=c.course_id
    """)
    op.drop_constraint("uq_course_teacher_title", "course", type_="unique")
    op.create_index("uq_course_teacher_curriculum_subject_group", "course", ["teacher_id", "curriculum_subject_id", "student_group"], unique=True, postgresql_where=sa.text("curriculum_subject_id IS NOT NULL AND student_group IS NOT NULL"))

    op.execute("""
      UPDATE course_enrollment e SET subject_id=cs.subject_id
      FROM course c JOIN curriculum_subject cs ON cs.curriculum_subject_id=c.curriculum_subject_id
      WHERE e.course_id=c.course_id AND e.subject_id IS NULL
    """)
    # Preserve legacy enrollments while ensuring a student has at most one
    # curriculum-linked course for a subject going forward.
    op.execute("""
      WITH ranked AS (
        SELECT enrollment_id,ROW_NUMBER() OVER (PARTITION BY student_id,subject_id ORDER BY enrolled_at,enrollment_id) AS n
        FROM course_enrollment WHERE subject_id IS NOT NULL
      )
      UPDATE course_enrollment e SET subject_id=NULL FROM ranked r
      WHERE e.enrollment_id=r.enrollment_id AND r.n>1
    """)
    op.create_index("uq_course_enrollment_student_subject", "course_enrollment", ["student_id", "subject_id"], unique=True, postgresql_where=sa.text("subject_id IS NOT NULL"))


def downgrade():
    op.drop_index("uq_course_enrollment_student_subject", table_name="course_enrollment")
    op.drop_index("uq_course_teacher_curriculum_subject_group", table_name="course")
    op.create_unique_constraint("uq_course_teacher_title", "course", ["teacher_id", "title"])
    op.drop_constraint("fk_course_enrollment_subject", "course_enrollment", type_="foreignkey")
    op.drop_column("course_enrollment", "subject_id")
    op.drop_constraint("fk_course_curriculum_subject", "course", type_="foreignkey")
    op.drop_column("course", "student_group")
    op.drop_column("course", "curriculum_subject_id")
    op.alter_column("student", "teacher_id", existing_type=sa.BigInteger(), nullable=False)
    op.drop_table("student_curriculum_declaration")
    op.drop_table("curriculum_subject_choice")
    op.drop_index("idx_curriculum_grade_group", table_name="curriculum_subject")
    op.drop_table("curriculum_subject")
    op.drop_table("curriculum_subject_catalog")
