"""Seed curriculum chapter topics with class and group eligibility."""

import csv
from pathlib import Path

from alembic import op
import sqlalchemy as sa


revision = "0008_class_group_quiz_topics"
down_revision = "0007_repair_course_announcement"
branch_labels = None
depends_on = None


def _grades(class_value: str) -> list[int]:
    value = class_value.strip()
    return [9, 10] if value == "9-10" else [int(value.removeprefix("Class "))]


def upgrade():
    op.add_column("topic", sa.Column("grade", sa.SmallInteger(), nullable=True))
    op.add_column("topic", sa.Column("student_group", sa.String(24), nullable=True))
    op.add_column("topic", sa.Column("subject_name", sa.String(160), nullable=True))

    bind = op.get_bind()
    constraints = sa.inspect(bind).get_unique_constraints("topic")
    for constraint in constraints:
        if constraint.get("column_names") == ["topic_name"]:
            op.drop_constraint(constraint["name"], "topic", type_="unique")
    op.create_index(
        "uq_topic_chapter_scope",
        "topic",
        ["topic_name", "grade", "student_group", "subject_name"],
        unique=True,
        postgresql_where=sa.text("grade IS NOT NULL"),
    )

    chapter_file = Path(__file__).resolve().parents[2] / "database" / "nctb_class_6_to_10_chapters.csv"
    with chapter_file.open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            chapter = row["Chapter"].strip()
            if not chapter or chapter.lower() == "not yet added":
                continue
            for grade in _grades(row["Class"]):
                group_name = row["Group"].strip() or "General"
                description = (
                    f"Class {grade}; {group_name} group; subject: {row['Subject']}; "
                    f"chapter: {chapter}. Generate questions only from this chapter and at a level "
                    "appropriate for this class."
                )
                bind.execute(
                    sa.text("""
                        INSERT INTO topic(topic_name,description,grade,student_group,subject_name)
                        VALUES (:name,:description,:grade,:group_name,:subject)
                        ON CONFLICT DO NOTHING
                    """),
                    {
                        "name": chapter,
                        "description": description,
                        "grade": grade,
                        "group_name": group_name,
                        "subject": row["Subject"].strip(),
                    },
                )


def downgrade():
    op.drop_index("uq_topic_chapter_scope", table_name="topic")
    op.execute("DELETE FROM topic WHERE grade IS NOT NULL")
    op.drop_column("topic", "subject_name")
    op.drop_column("topic", "student_group")
    op.drop_column("topic", "grade")
    if not any(c.get("column_names") == ["topic_name"] for c in sa.inspect(op.get_bind()).get_unique_constraints("topic")):
        op.create_unique_constraint("topic_topic_name_key", "topic", ["topic_name"])
