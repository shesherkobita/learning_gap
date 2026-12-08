"""Store generated quiz metadata and explanations in existing quiz tables."""
from alembic import op
import sqlalchemy as sa

revision = "0005_gemini_generated_quizzes"
down_revision = "0004_teacher_portal"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("assessment", sa.Column("title", sa.String(160), nullable=True))
    op.add_column("assessment", sa.Column("topic_id", sa.BigInteger, sa.ForeignKey("topic.topic_id", ondelete="CASCADE"), nullable=True))
    op.add_column("assessment", sa.Column("difficulty", sa.String(10), nullable=True))
    op.add_column("assessment", sa.Column("generated_at", sa.DateTime(timezone=True), nullable=True))
    op.create_check_constraint("ck_assessment_generated_difficulty", "assessment", "difficulty IS NULL OR difficulty IN ('Easy','Medium','Hard')")
    op.add_column("question", sa.Column("explanation", sa.Text, nullable=True))
    op.add_column("quiz_attempt", sa.Column("assessment_id", sa.BigInteger, sa.ForeignKey("assessment.assessment_id", ondelete="CASCADE"), nullable=True))
    op.create_index("idx_quiz_attempt_assessment", "quiz_attempt", ["assessment_id", "student_id"])
    op.create_index("idx_generated_assessment_owner", "assessment", ["student_id", "type", "generated_at"])


def downgrade():
    op.drop_index("idx_generated_assessment_owner", table_name="assessment")
    op.drop_index("idx_quiz_attempt_assessment", table_name="quiz_attempt")
    op.drop_column("quiz_attempt", "assessment_id")
    op.drop_column("question", "explanation")
    op.drop_constraint("ck_assessment_generated_difficulty", "assessment", type_="check")
    op.drop_column("assessment", "generated_at")
    op.drop_column("assessment", "difficulty")
    op.drop_column("assessment", "topic_id")
    op.drop_column("assessment", "title")
