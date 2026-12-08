import re

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.routers.dashboard import current
from app.schemas.curriculum import CurriculumDeclarationInput
from app.curriculum_enrollment import auto_enroll_curriculum_courses

router = APIRouter(tags=["curriculum"])
GROUPS = ("Science", "Business Studies", "Humanities")


def grade_number(class_name: str) -> int:
    match = re.search(r"\d+", class_name or "")
    if not match or int(match.group()) not in range(6, 11):
        raise HTTPException(422, "Your account needs a valid class from 6 to 10")
    return int(match.group())


def _choice(db, grade, group, kind, subject_id):
    return db.execute(text("""
      SELECT 1 FROM curriculum_subject_choice ch
      JOIN curriculum_subject cs ON cs.curriculum_subject_id=ch.curriculum_subject_id
      WHERE cs.grade=:grade AND ch.choice_group=:kind AND cs.subject_id=:subject
        AND cs.student_group IN (:group,'All Groups','General')
        AND (ch.eligible_group IS NULL OR ch.eligible_group=:group)
    """), {"grade": grade, "group": group, "kind": kind, "subject": subject_id}).first() is not None


@router.get("/api/student/curriculum/options")
def curriculum_options(request: Request, db: Session = Depends(get_db)):
    account = current(request, db, "student")
    student = db.execute(text('SELECT "class" AS class_name FROM student WHERE student_id=:id'), {"id": account["student_id"]}).mappings().one()
    grade = grade_number(student["class_name"])
    groups = ["General"] if grade <= 8 else list(GROUPS)
    rows = db.execute(text("""
      SELECT ch.choice_group,ch.eligible_group,cs.student_group,cs.category,
             s.subject_id,s.subject_name,s.teacher_department
      FROM curriculum_subject_choice ch
      JOIN curriculum_subject cs ON cs.curriculum_subject_id=ch.curriculum_subject_id
      JOIN curriculum_subject_catalog s ON s.subject_id=cs.subject_id
      WHERE cs.grade=:grade ORDER BY ch.choice_group,s.subject_name
    """), {"grade": grade}).mappings().all()
    declaration = db.execute(text("SELECT student_group,religion_subject_id,main_subject_id,fourth_subject_id FROM student_curriculum_declaration WHERE student_id=:id"), {"id": account["student_id"]}).mappings().first()
    return {"grade": grade, "groups": groups, "choices": [dict(r) for r in rows], "declaration": dict(declaration) if declaration else None}


@router.post("/api/student/curriculum/declaration")
def save_curriculum_declaration(data: CurriculumDeclarationInput, request: Request, db: Session = Depends(get_db)):
    account = current(request, db, "student")
    student = db.execute(text('SELECT "class" AS class_name FROM student WHERE student_id=:id'), {"id": account["student_id"]}).mappings().one()
    grade = grade_number(student["class_name"])
    group = data.student_group
    if grade <= 8 and group != "General":
        raise HTTPException(422, "Classes 6 to 8 use the General curriculum")
    if grade >= 9 and group not in GROUPS:
        raise HTTPException(422, "Choose Science, Business Studies, or Humanities")
    previous = db.execute(text("SELECT student_group,religion_subject_id,main_subject_id,fourth_subject_id FROM student_curriculum_declaration WHERE student_id=:sid"), {"sid": account["student_id"]}).mappings().first()
    if previous and db.execute(text("SELECT 1 FROM course_enrollment WHERE student_id=:sid LIMIT 1"), {"sid": account["student_id"]}).first():
        candidate_fourth = data.optional_subject_id if grade <= 8 else data.fourth_subject_id
        candidate_main = None if grade <= 8 else data.main_subject_id
        if (previous["student_group"], previous["religion_subject_id"], previous["main_subject_id"], previous["fourth_subject_id"]) != (group, data.religion_subject_id, candidate_main, candidate_fourth):
            raise HTTPException(409, "Subject choices cannot be changed after enrolling in courses")
    if not _choice(db, grade, group, "religion", data.religion_subject_id):
        raise HTTPException(422, "Choose a religion subject available for your class")
    if grade <= 8:
        if data.optional_subject_id is None or data.fourth_subject_id is not None or data.main_subject_id is not None:
            raise HTTPException(422, "Choose one optional subject")
        if not _choice(db, grade, group, "optional_subject", data.optional_subject_id):
            raise HTTPException(422, "Choose an available optional subject")
        fourth_id, main_id = data.optional_subject_id, None
    else:
        if data.fourth_subject_id is None or data.optional_subject_id is not None:
            raise HTTPException(422, "Choose exactly one fourth subject")
        if not _choice(db, grade, group, "fourth_subject", data.fourth_subject_id):
            raise HTTPException(422, "Choose a fourth subject available for your group")
        if group == "Science":
            if data.main_subject_id is None or not _choice(db, grade, group, "science_main", data.main_subject_id):
                raise HTTPException(422, "Science students must choose one main subject")
            if data.main_subject_id == data.fourth_subject_id:
                raise HTTPException(422, "Main and fourth subjects must be different")
        elif data.main_subject_id is not None:
            raise HTTPException(422, "Only Science students choose a main subject")
        fourth_id, main_id = data.fourth_subject_id, data.main_subject_id
    db.execute(text("""
      INSERT INTO student_curriculum_declaration(student_id,student_group,religion_subject_id,main_subject_id,fourth_subject_id)
      VALUES (:sid,:group,:religion,:main,:fourth)
      ON CONFLICT (student_id) DO UPDATE SET student_group=EXCLUDED.student_group,
        religion_subject_id=EXCLUDED.religion_subject_id,main_subject_id=EXCLUDED.main_subject_id,
        fourth_subject_id=EXCLUDED.fourth_subject_id,declared_at=CURRENT_TIMESTAMP
    """), {"sid": account["student_id"], "group": group, "religion": data.religion_subject_id, "main": main_id, "fourth": fourth_id})
    auto_enrolled = auto_enroll_curriculum_courses(db, account["student_id"])
    db.commit()
    return {"ok": True, "redirect": "/student/dashboard", "courses_synced": auto_enrolled,
            "message": "Subjects saved. Your available required and selected courses are now enrolled."}


@router.get("/api/student/curriculum/eligible-subjects")
def eligible_subjects(request: Request, db: Session = Depends(get_db)):
    account = current(request, db, "student")
    student = db.execute(text('SELECT "class" AS class_name FROM student WHERE student_id=:id'), {"id": account["student_id"]}).mappings().one()
    grade = grade_number(student["class_name"])
    declaration = db.execute(text("SELECT student_group,religion_subject_id,main_subject_id,fourth_subject_id FROM student_curriculum_declaration WHERE student_id=:id"), {"id": account["student_id"]}).mappings().first()
    if not declaration:
        raise HTTPException(409, "Complete your subject declaration first")
    subjects = db.execute(text("""
      SELECT DISTINCT cs.curriculum_subject_id,s.subject_id,s.subject_name
      FROM curriculum_subject cs
      JOIN curriculum_subject_catalog s ON s.subject_id=cs.subject_id
      JOIN student_curriculum_declaration d ON d.student_id=:sid
      WHERE cs.grade=:grade AND cs.student_group IN ('General','All Groups',d.student_group)
        AND ((cs.is_required=TRUE AND NOT (:grade<=8 AND s.subject_name='Science'))
          OR s.subject_id IN (d.religion_subject_id,d.fourth_subject_id,COALESCE(d.main_subject_id,-1)))
      ORDER BY s.subject_name
    """), {"sid": account["student_id"], "grade": grade}).mappings().all()
    return {"grade": grade, "group": declaration["student_group"], "subjects": [dict(r) for r in subjects]}
