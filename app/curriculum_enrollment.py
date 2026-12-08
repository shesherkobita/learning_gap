"""Synchronize a student's declared curriculum with available course offers."""

from sqlalchemy import text


def auto_enroll_curriculum_courses(db, student_id: int) -> int:
    """Enroll the student in one published teacher offer per eligible subject.

    If several teachers offer the same subject, choose the least-enrolled offer
    (then use stable tie-breakers). Existing subject selections are preserved.
    """
    reconciled = db.execute(text("""
        UPDATE course_enrollment enrollment
        SET subject_id=subject.subject_id
        FROM course c
        JOIN curriculum_subject mapping ON mapping.curriculum_subject_id=c.curriculum_subject_id
        JOIN curriculum_subject_catalog subject ON subject.subject_id=mapping.subject_id
        WHERE enrollment.student_id=:sid AND enrollment.course_id=c.course_id
          AND enrollment.subject_id IS NULL
          AND NOT EXISTS (
            SELECT 1 FROM course_enrollment already
            WHERE already.student_id=enrollment.student_id
              AND already.subject_id=subject.subject_id
          )
    """), {"sid": student_id}).rowcount or 0

    eligible = db.execute(text("""
        WITH student_context AS (
          SELECT s.student_id,
                 CAST(regexp_replace(s.class, '[^0-9]', '', 'g') AS smallint) AS grade,
                 d.student_group,d.religion_subject_id,d.main_subject_id,d.fourth_subject_id
          FROM student s
          JOIN student_curriculum_declaration d ON d.student_id=s.student_id
          WHERE s.student_id=:sid
        ), offers AS (
          SELECT c.course_id,subject.subject_id,
                 COUNT(DISTINCT existing.student_id) AS enrolled_count,
                 ROW_NUMBER() OVER (
                   PARTITION BY subject.subject_id
                   ORDER BY COUNT(DISTINCT existing.student_id),c.created_at,t.name,c.course_id
                 ) AS offer_rank
          FROM student_context sc
          JOIN curriculum_subject mapping
            ON mapping.grade=sc.grade
           AND mapping.student_group IN ('General','All Groups',sc.student_group)
          JOIN curriculum_subject_catalog subject ON subject.subject_id=mapping.subject_id
          JOIN course c ON c.curriculum_subject_id=mapping.curriculum_subject_id
           AND c.student_group IN (sc.student_group,'All Groups')
           AND c.is_published=TRUE
           AND CAST(NULLIF(regexp_replace(COALESCE(c.target_class,''), '[^0-9]', '', 'g'),'') AS smallint)=sc.grade
          JOIN teacher t ON t.teacher_id=c.teacher_id
          LEFT JOIN course_enrollment existing ON existing.course_id=c.course_id
          WHERE (mapping.is_required=TRUE OR subject.subject_id IN
                 (sc.religion_subject_id,sc.main_subject_id,sc.fourth_subject_id))
            AND NOT (sc.grade<=8 AND subject.subject_name='Science')
            AND NOT EXISTS (
              SELECT 1 FROM course_enrollment mine
              WHERE mine.student_id=sc.student_id AND mine.subject_id=subject.subject_id
            )
          GROUP BY c.course_id,subject.subject_id,c.created_at,t.name
        )
        SELECT course_id,subject_id FROM offers WHERE offer_rank=1
    """), {"sid": student_id}).mappings().all()

    inserted = 0
    for offer in eligible:
        result = db.execute(text("""
          INSERT INTO course_enrollment(course_id,student_id,subject_id)
          VALUES (:course_id,:sid,:subject_id)
          ON CONFLICT DO NOTHING
        """), {"course_id": offer["course_id"], "sid": student_id,
               "subject_id": offer["subject_id"]})
        inserted += max(result.rowcount or 0, 0)
    return reconciled + inserted
