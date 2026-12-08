from fastapi import APIRouter, Depends, HTTPException, Request
import re
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.schemas.courses import CourseRequestInput
from app.db.session import get_db
from app.routers.dashboard import current
from app.curriculum_enrollment import auto_enroll_curriculum_courses

router = APIRouter(prefix="/api/student", tags=["student courses"])

def normalize_grade(value: str | None) -> str:
    grade=(value or "").strip().casefold()
    grade=re.sub(r"^(?:class|grade)\s*", "", grade)
    return re.sub(r"\s+", " ", grade)

@router.get("/courses")
def student_courses(request: Request, db: Session = Depends(get_db)):
    account = current(request, db, "student")
    sid = account["student_id"]
    if auto_enroll_curriculum_courses(db, sid):
        db.commit()
    student = db.execute(text('SELECT name,"class" AS class_name FROM student WHERE student_id=:id'), {"id": sid}).mappings().one()
    enrolled = db.execute(text("""
        SELECT c.course_id,c.title,c.description,c.department,c.target_class,t.name AS teacher_name,
               e.enrolled_at,0 AS progress
        FROM course_enrollment e JOIN course c ON c.course_id=e.course_id
        JOIN teacher t ON t.teacher_id=c.teacher_id
        WHERE e.student_id=:sid ORDER BY e.enrolled_at DESC
    """), {"sid": sid}).mappings().all()
    available = db.execute(text("""
        SELECT c.course_id,c.title,c.description,c.department,c.target_class,t.name AS teacher_name,
               cs.subject_id,cs.subject_name,c.student_group,
               COUNT(DISTINCT e.student_id) AS enrolled_count
        FROM course c JOIN teacher t ON t.teacher_id=c.teacher_id
        JOIN curriculum_subject mapping ON mapping.curriculum_subject_id=c.curriculum_subject_id
        JOIN curriculum_subject_catalog cs ON cs.subject_id=mapping.subject_id
        JOIN student_curriculum_declaration d ON d.student_id=:sid
        LEFT JOIN course_enrollment e ON e.course_id=c.course_id
        WHERE c.is_published=TRUE AND mapping.grade=CAST(regexp_replace(:class_name,'[^0-9]','','g') AS smallint)
          AND c.student_group IN (d.student_group,'All Groups')
          AND (mapping.is_required=TRUE OR cs.subject_id IN (d.religion_subject_id,d.fourth_subject_id,COALESCE(d.main_subject_id,-1)))
          AND NOT (mapping.grade<=8 AND cs.subject_name='Science')
          AND NOT EXISTS (SELECT 1 FROM course_enrollment mine WHERE mine.student_id=:sid AND mine.subject_id=cs.subject_id)
        GROUP BY c.course_id,t.name,cs.subject_id,cs.subject_name ORDER BY c.title,t.name
    """), {"sid": sid, "class_name": student["class_name"]}).mappings().all()
    requests = db.execute(text("SELECT request_id,title,department,target_class,description,reason,status,created_at FROM course_request WHERE student_id=:sid ORDER BY created_at DESC"), {"sid": sid}).mappings().all()
    has_declaration = db.execute(text("SELECT 1 FROM student_curriculum_declaration WHERE student_id=:sid"), {"sid": sid}).first() is not None
    return {"account": {"name": student["name"], "role": "student"}, "class_name": student["class_name"], "has_declaration": has_declaration, "enrolled": [dict(row) for row in enrolled], "available": [dict(row) for row in available], "requests": [dict(row) for row in requests]}

@router.post("/courses/{course_id}/enroll", status_code=201)
def enroll(course_id: int, request: Request, db: Session = Depends(get_db)):
    account = current(request, db, "student")
    sid = account["student_id"]
    row = db.execute(text("""
      SELECT c.course_id,c.target_class,s.class AS student_class,cs.subject_id
      FROM course c JOIN student s ON s.student_id=:sid
      JOIN curriculum_subject mapping ON mapping.curriculum_subject_id=c.curriculum_subject_id
      JOIN curriculum_subject_catalog cs ON cs.subject_id=mapping.subject_id
      JOIN student_curriculum_declaration d ON d.student_id=s.student_id
      WHERE c.course_id=:course_id AND c.is_published=TRUE
        AND c.student_group IN (d.student_group,'All Groups')
        AND mapping.grade=CAST(regexp_replace(s.class,'[^0-9]','','g') AS smallint)
        AND (mapping.is_required=TRUE OR cs.subject_id IN (d.religion_subject_id,d.fourth_subject_id,COALESCE(d.main_subject_id,-1)))
        AND NOT (mapping.grade<=8 AND cs.subject_name='Science')
    """), {"sid": sid, "course_id": course_id}).mappings().first()
    if not row:
        raise HTTPException(404, "This course is not available")
    if row["target_class"] and normalize_grade(row["target_class"]) != normalize_grade(row["student_class"]):
        raise HTTPException(403, "This course is for a different class")
    result = db.execute(text("INSERT INTO course_enrollment(course_id,student_id,subject_id) VALUES (:course_id,:sid,:subject) ON CONFLICT DO NOTHING RETURNING enrollment_id"), {"course_id": course_id, "sid": sid, "subject": row["subject_id"]}).scalar_one_or_none()
    db.commit()
    if result is None:
        raise HTTPException(409, "You already selected a teacher for this subject")
    return {"ok": True, "message": "You are enrolled. The course is now in My Courses."}

@router.post("/course-requests", status_code=201)
def create_course_request(data: CourseRequestInput, request: Request, db: Session = Depends(get_db)):
    account = current(request, db, "student")
    sid = account["student_id"]
    result = db.execute(text("""
        INSERT INTO course_request(student_id,title,department,target_class,description,reason)
        VALUES (:sid,:title,:department,:target_class,:description,:reason)
        RETURNING request_id,status,created_at
    """), {"sid": sid, **data.model_dump()}).mappings().one()
    db.commit()
    return {"request": dict(result)}
