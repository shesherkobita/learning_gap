"""Repair the course announcement table if it was missed by an earlier setup."""

from alembic import op


revision = "0007_repair_course_announcement"
down_revision = "0006_curriculum_declarations"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE IF NOT EXISTS course_announcement (
            announcement_id BIGSERIAL PRIMARY KEY,
            course_id BIGINT NOT NULL REFERENCES course(course_id) ON DELETE CASCADE,
            title VARCHAR(160) NOT NULL,
            body TEXT NOT NULL,
            created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)


def downgrade():
    op.execute("DROP TABLE IF EXISTS course_announcement")
