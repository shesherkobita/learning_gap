import json
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.routers.dashboard import current
from app.curriculum_enrollment import auto_enroll_curriculum_courses
from app.schemas.teacher import (MaterialInput, AnnouncementInput, AssessmentInput,
    GradeEntryInput, GradeWeightsInput, StudentAssessmentSubmission, ManualGradeInput)
from app.schemas.curriculum import CourseOfferInput, CourseOfferUpdateInput

router = APIRouter(tags=["teacher portal"])

def teacher_account(request, db):
    account = current(request, db, "teacher")
    teacher = db.execute(
        text("SELECT department FROM teacher WHERE teacher_id=:id"),
        {"id": account["teacher_id"]},
    ).mappings().first()
    if not teacher:
        raise HTTPException(404, "Teacher profile not found")
    return {**dict(account), "department": teacher["department"]}

def owned_course(db, teacher_id, course_id):
    row=db.execute(text("SELECT course_id,title FROM course WHERE course_id=:course AND teacher_id=:teacher"),{"course":course_id,"teacher":teacher_id}).mappings().first()
    if not row: raise HTTPException(404,"Class not found")
    return row

def owned_assessment(db, teacher_id, assessment_id):
    row=db.execute(text("SELECT a.assessment_id,a.course_id,a.total_points FROM teacher_assessment a JOIN course c ON c.course_id=a.course_id WHERE a.assessment_id=:id AND c.teacher_id=:teacher"),{"id":assessment_id,"teacher":teacher_id}).mappings().first()
    if not row: raise HTTPException(404,"Assessment not found")
    return row

@router.get("/api/teacher/classes")
def list_classes(request:Request,db:Session=Depends(get_db)):
    teacher=teacher_account(request,db); tid=teacher["teacher_id"]
    rows=db.execute(text("""
      SELECT c.course_id,c.title,c.description,c.department,c.target_class,c.syllabus,c.is_published,c.created_at,c.curriculum_subject_id,c.student_group,
        COUNT(DISTINCT e.student_id) AS student_count,
        (SELECT COUNT(*) FROM course_material m WHERE m.course_id=c.course_id) AS material_count,
        (SELECT COUNT(*) FROM course_announcement a WHERE a.course_id=c.course_id) AS announcement_count
      FROM course c LEFT JOIN course_enrollment e ON e.course_id=c.course_id
      WHERE c.teacher_id=:tid GROUP BY c.course_id ORDER BY c.created_at DESC
    """),{"tid":tid}).mappings().all()
    return {"classes":[dict(r) for r in rows]}

@router.get("/api/teacher/curriculum-subjects")
def curriculum_subjects(grade: int, request: Request, db: Session = Depends(get_db)):
    teacher=teacher_account(request,db)
    if grade not in range(6,11): raise HTTPException(422,"Choose a grade from 6 to 10")
    rows=db.execute(text("""
      SELECT DISTINCT s.subject_id,s.subject_name
      FROM curriculum_subject cs JOIN curriculum_subject_catalog s ON s.subject_id=cs.subject_id
      WHERE cs.grade=:grade
        AND lower(s.teacher_department)=lower(:department)
        AND NOT (:grade<=8 AND s.subject_name='Science')
      ORDER BY s.subject_name
    """),{"grade":grade,"department":teacher["department"]}).mappings().all()
    return {"courses":[dict(row) for row in rows]}

@router.post("/api/teacher/classes",status_code=201)
def create_class(data:CourseOfferInput,request:Request,db:Session=Depends(get_db)):
    teacher=teacher_account(request,db)
    subjects=db.execute(text("""
      SELECT cs.curriculum_subject_id,cs.grade,cs.student_group,s.subject_id,s.subject_name,s.teacher_department
      FROM curriculum_subject cs JOIN curriculum_subject_catalog s ON s.subject_id=cs.subject_id
      WHERE cs.grade=:grade AND s.subject_id=:subject_id
        AND lower(s.teacher_department)=lower(:department)
        AND NOT (:grade<=8 AND s.subject_name='Science')
      ORDER BY cs.student_group
    """),{"grade":data.grade,"subject_id":data.subject_id,"department":teacher["department"]}).mappings().all()
    if not subjects:
        raise HTTPException(404,"Choose a course from your department for the selected class")

    created=[]
    for subject in subjects:
        course_id=db.execute(text("""
          INSERT INTO course(teacher_id,title,description,department,target_class,is_published,syllabus,curriculum_subject_id,student_group)
          VALUES (:tid,:title,'',:department,:target,TRUE,NULL,:curriculum_subject_id,:group)
          ON CONFLICT DO NOTHING RETURNING course_id
        """),{"tid":teacher["teacher_id"],"title":subject["subject_name"],"department":teacher["department"],
             "target":f"Class {data.grade}","curriculum_subject_id":subject["curriculum_subject_id"],
             "group":subject["student_group"]}).scalar_one_or_none()
        if course_id is not None:
            created.append(course_id)
    if not created:
        db.rollback()
        raise HTTPException(409,"You already added this course for the selected class")

    # Sync current students immediately so a newly published offer appears in
    # their dashboard and My Courses without waiting for another enrollment job.
    student_ids = db.execute(text("""
      SELECT s.student_id
      FROM student s JOIN student_curriculum_declaration d ON d.student_id=s.student_id
      WHERE CAST(regexp_replace(s.class,'[^0-9]','','g') AS smallint)=:grade
    """), {"grade": data.grade}).scalars().all()
    for student_id in student_ids:
        auto_enroll_curriculum_courses(db, student_id)

    db.commit()
    return {"course_ids":created,"is_published":True,"message":"Course added and published for matching students"}

@router.put("/api/teacher/classes/{course_id}")
def update_class(course_id:int,data:CourseOfferUpdateInput,request:Request,db:Session=Depends(get_db)):
    teacher=teacher_account(request,db); owned_course(db,teacher["teacher_id"],course_id)
    db.execute(text("UPDATE course SET description=:description,syllabus=:syllabus,updated_at=CURRENT_TIMESTAMP WHERE course_id=:id"),{"description":data.description,"syllabus":data.syllabus,"id":course_id})
    db.commit();return {"ok":True}

@router.patch("/api/teacher/classes/{course_id}/publish")
def publish_class(course_id:int,request:Request,published:bool=True,db:Session=Depends(get_db)):
    teacher=teacher_account(request,db); owned_course(db,teacher["teacher_id"],course_id)
    db.execute(text("UPDATE course SET is_published=:published,updated_at=CURRENT_TIMESTAMP WHERE course_id=:id"),{"published":published,"id":course_id});db.commit()
    return {"ok":True,"is_published":published}

@router.get("/api/teacher/classes/{course_id}/content")
def class_content(course_id:int,request:Request,db:Session=Depends(get_db)):
    teacher=teacher_account(request,db);owned_course(db,teacher["teacher_id"],course_id)
    materials=db.execute(text("SELECT material_id,title,material_type,resource_url,created_at FROM course_material WHERE course_id=:id ORDER BY created_at DESC"),{"id":course_id}).mappings().all()
    announcements=db.execute(text("SELECT announcement_id,title,body,created_at FROM course_announcement WHERE course_id=:id ORDER BY created_at DESC"),{"id":course_id}).mappings().all()
    students=db.execute(text("SELECT s.student_id,s.name,s.email,s.class FROM student s JOIN course_enrollment e ON e.student_id=s.student_id WHERE e.course_id=:id ORDER BY s.name"),{"id":course_id}).mappings().all()
    return {"materials":[dict(r) for r in materials],"announcements":[dict(r) for r in announcements],"students":[dict(r) for r in students]}

@router.post("/api/teacher/classes/{course_id}/materials",status_code=201)
def add_material(course_id:int,data:MaterialInput,request:Request,db:Session=Depends(get_db)):
    teacher=teacher_account(request,db);owned_course(db,teacher["teacher_id"],course_id)
    mid=db.execute(text("INSERT INTO course_material(course_id,title,material_type,resource_url) VALUES (:course,:title,:kind,:url) RETURNING material_id"),{"course":course_id,"title":data.title,"kind":data.material_type,"url":data.resource_url}).scalar_one();db.commit()
    return {"material_id":mid,"ok":True}

@router.post("/api/teacher/classes/{course_id}/announcements",status_code=201)
def add_announcement(course_id:int,data:AnnouncementInput,request:Request,db:Session=Depends(get_db)):
    teacher=teacher_account(request,db);owned_course(db,teacher["teacher_id"],course_id)
    aid=db.execute(text("INSERT INTO course_announcement(course_id,title,body) VALUES (:course,:title,:body) RETURNING announcement_id"),{"course":course_id,"title":data.title,"body":data.body}).scalar_one();db.commit()
    return {"announcement_id":aid,"ok":True}

@router.get("/api/teacher/assessments")
def list_assessments(request:Request,db:Session=Depends(get_db)):
    teacher=teacher_account(request,db)
    rows=db.execute(text("""
      SELECT a.assessment_id,a.course_id,a.title,a.description,a.kind,a.due_at,a.total_points,a.rubric,a.is_published,c.title AS class_title,
       (SELECT COUNT(*) FROM teacher_assessment_question q WHERE q.assessment_id=a.assessment_id) AS question_count,
       (SELECT COUNT(*) FROM teacher_submission s WHERE s.assessment_id=a.assessment_id AND s.status='submitted') AS pending_count,
       (SELECT COUNT(*) FROM teacher_submission s WHERE s.assessment_id=a.assessment_id) AS submission_count
      FROM teacher_assessment a JOIN course c ON c.course_id=a.course_id WHERE c.teacher_id=:tid ORDER BY a.due_at NULLS LAST,a.created_at DESC
    """),{"tid":teacher["teacher_id"]}).mappings().all()
    classes=db.execute(text("SELECT course_id,title FROM course WHERE teacher_id=:tid ORDER BY title"),{"tid":teacher["teacher_id"]}).mappings().all()
    return {"assessments":[dict(r) for r in rows],"classes":[dict(r) for r in classes]}

@router.post("/api/teacher/assessments",status_code=201)
def create_assessment(data:AssessmentInput,request:Request,db:Session=Depends(get_db)):
    teacher=teacher_account(request,db);owned_course(db,teacher["teacher_id"],data.course_id)
    if not data.questions: raise HTTPException(422,"Add at least one question or assignment prompt")
    assessment_id=db.execute(text("INSERT INTO teacher_assessment(course_id,title,description,kind,due_at,total_points,rubric) VALUES (:course,:title,:description,:kind,:due,:points,:rubric) RETURNING assessment_id"),{"course":data.course_id,"title":data.title,"description":data.description,"kind":data.kind,"due":data.due_at,"points":data.total_points,"rubric":data.rubric}).scalar_one()
    for q in data.questions:
        db.execute(text("INSERT INTO teacher_assessment_question(assessment_id,question_text,answer_type,choices,correct_answer,points) VALUES (:assessment,:text,:type,:choices,:answer,:points)"),{"assessment":assessment_id,"text":q.question_text,"type":q.answer_type,"choices":json.dumps(q.choices) if q.choices else None,"answer":q.correct_answer,"points":q.points})
    db.commit();return {"assessment_id":assessment_id,"is_published":False,"message":"Assessment saved as a draft"}

@router.patch("/api/teacher/assessments/{assessment_id}/publish")
def publish_assessment(assessment_id:int,request:Request,db:Session=Depends(get_db)):
    teacher=teacher_account(request,db);owned_assessment(db,teacher["teacher_id"],assessment_id)
    db.execute(text("UPDATE teacher_assessment SET is_published=NOT is_published WHERE assessment_id=:id"),{"id":assessment_id});db.commit();return {"ok":True}

@router.get("/api/teacher/assessments/{assessment_id}/submissions")
def assessment_submissions(assessment_id:int,request:Request,db:Session=Depends(get_db)):
    teacher=teacher_account(request,db);owned_assessment(db,teacher["teacher_id"],assessment_id)
    rows=db.execute(text("SELECT s.submission_id,s.student_id,st.name,st.email,st.class,s.answers,s.points_earned,s.status,s.feedback,s.submitted_at,a.total_points FROM teacher_submission s JOIN student st ON st.student_id=s.student_id JOIN teacher_assessment a ON a.assessment_id=s.assessment_id WHERE s.assessment_id=:id ORDER BY s.submitted_at DESC"),{"id":assessment_id}).mappings().all()
    questions=db.execute(text("SELECT question_id,question_text,answer_type,choices,correct_answer,points FROM teacher_assessment_question WHERE assessment_id=:id ORDER BY question_id"),{"id":assessment_id}).mappings().all()
    question_details={q["question_id"]:{**dict(q),"choices":json.loads(q["choices"]) if q["choices"] else []} for q in questions}
    submissions=[]
    for row in rows:
        answers=json.loads(row["answers"] or "{}")
        responses=[]
        for qid,q in question_details.items():
            if str(qid) in answers:
                responses.append({**q,"answer":answers[str(qid)]})
        submissions.append({**dict(row),"responses":responses})
    return {"submissions":submissions}

@router.patch("/api/teacher/submissions/{submission_id}/grade")
def grade_submission(submission_id:int,data:ManualGradeInput,request:Request,db:Session=Depends(get_db)):
    teacher=teacher_account(request,db)
    row=db.execute(text("SELECT s.submission_id,s.assessment_id,s.answers,a.total_points FROM teacher_submission s JOIN teacher_assessment a ON a.assessment_id=s.assessment_id JOIN course c ON c.course_id=a.course_id WHERE s.submission_id=:id AND c.teacher_id=:tid AND s.status='submitted'"),{"id":submission_id,"tid":teacher["teacher_id"]}).mappings().first()
    if not row:raise HTTPException(404,"Submission not found")
    questions=db.execute(text("SELECT question_id,answer_type,correct_answer,points FROM teacher_assessment_question WHERE assessment_id=:id ORDER BY question_id"),{"id":row["assessment_id"]}).mappings().all()
    theoretical_raw=sum(float(q["points"]) for q in questions if q["answer_type"]=="short_answer")
    total_raw=sum(float(q["points"]) for q in questions)
    scale=float(row["total_points"])/total_raw if total_raw else 0
    theoretical_questions={q["question_id"]:q for q in questions if q["answer_type"]=="short_answer"}
    if set(data.question_scores)!=set(theoretical_questions):raise HTTPException(422,"Enter a score for every theoretical question")
    if any(score<0 or score>float(theoretical_questions[qid]["points"]) for qid,score in data.question_scores.items()):raise HTTPException(422,"A theoretical score is outside the question's point range")
    answers=json.loads(row["answers"] or "{}")
    auto_raw=sum(float(q["points"]) for q in questions if q["answer_type"]=="multiple_choice" and answers.get(str(q["question_id"]),"").strip().casefold()==q["correct_answer"].strip().casefold())
    theoretical_earned=sum(data.question_scores.values())
    final_points=round((auto_raw+theoretical_earned)*scale,2)
    db.execute(text("UPDATE teacher_submission SET points_earned=:points,status='graded',feedback=:feedback,graded_at=CURRENT_TIMESTAMP WHERE submission_id=:id"),{"points":final_points,"feedback":data.feedback,"id":submission_id});db.commit()
    return {"ok":True,"auto_points":round(auto_raw*scale,2),"theoretical_points":round(theoretical_earned*scale,2),"points_earned":final_points,"total_points":float(row["total_points"])}

@router.get("/api/teacher/gradebook")
def gradebook(request:Request,course_id:int|None=None,db:Session=Depends(get_db)):
    teacher=teacher_account(request,db);tid=teacher["teacher_id"]
    classes=db.execute(text("SELECT course_id,title FROM course WHERE teacher_id=:tid ORDER BY title"),{"tid":tid}).mappings().all()
    course_id=course_id or (classes[0]["course_id"] if classes else None)
    if course_id is None:return {"classes":[],"students":[],"weights":[],"entries":[]}
    owned_course(db,tid,course_id)
    students=db.execute(text("SELECT s.student_id,s.name,s.email,s.class FROM student s JOIN course_enrollment e ON e.student_id=s.student_id WHERE e.course_id=:course ORDER BY s.name"),{"course":course_id}).mappings().all()
    assessments=db.execute(text("""
      SELECT assessment_id,title,kind,total_points,is_published
      FROM teacher_assessment
      WHERE course_id=:course AND is_published=TRUE
      ORDER BY kind,title,assessment_id
    """),{"course":course_id}).mappings().all()
    weights=db.execute(text("SELECT category,weight_percent FROM gradebook_weight WHERE course_id=:course ORDER BY category"),{"course":course_id}).mappings().all()
    entries=db.execute(text("""
      SELECT entry_id,NULL::BIGINT AS assessment_id,student_id,category,item_name,score,max_score,updated_at,'graded'::VARCHAR AS status FROM gradebook_entry WHERE course_id=:course
      UNION ALL
      SELECT NULL::BIGINT AS entry_id,a.assessment_id,s.student_id,CASE WHEN a.kind='quiz' THEN 'Quizzes' ELSE 'Assignments' END AS category,
        a.title AS item_name,sub.points_earned AS score,a.total_points AS max_score,
        COALESCE(sub.graded_at,sub.submitted_at) AS updated_at,sub.status
      FROM teacher_submission sub JOIN teacher_assessment a ON a.assessment_id=sub.assessment_id JOIN student s ON s.student_id=sub.student_id
      WHERE a.course_id=:course
      ORDER BY category,item_name,student_id
    """),{"course":course_id}).mappings().all()
    return {"classes":[dict(r) for r in classes],"selected_course_id":course_id,"students":[dict(r) for r in students],"assessments":[dict(r) for r in assessments],"weights":[dict(r) for r in weights],"entries":[dict(r) for r in entries]}

@router.put("/api/teacher/gradebook/weights/{course_id}")
def save_weights(course_id:int,data:GradeWeightsInput,request:Request,db:Session=Depends(get_db)):
    teacher=teacher_account(request,db);owned_course(db,teacher["teacher_id"],course_id)
    db.execute(text("DELETE FROM gradebook_weight WHERE course_id=:course"),{"course":course_id})
    for item in data.weights: db.execute(text("INSERT INTO gradebook_weight(course_id,category,weight_percent) VALUES (:course,:category,:weight)"),{"course":course_id,"category":item.category,"weight":item.weight_percent})
    db.commit();return {"ok":True}

@router.put("/api/teacher/gradebook/entries/{course_id}/{student_id}")
def save_grade(course_id:int,student_id:int,data:GradeEntryInput,request:Request,db:Session=Depends(get_db)):
    teacher=teacher_account(request,db);owned_course(db,teacher["teacher_id"],course_id)
    if data.score>data.max_score:raise HTTPException(422,"Score cannot exceed the maximum score")
    enrolled=db.execute(text("SELECT 1 FROM course_enrollment WHERE course_id=:course AND student_id=:student"),{"course":course_id,"student":student_id}).first()
    if not enrolled:raise HTTPException(404,"Student is not enrolled in this class")
    db.execute(text("INSERT INTO gradebook_entry(course_id,student_id,category,item_name,score,max_score) VALUES (:course,:student,:category,:item,:score,:max) ON CONFLICT(course_id,student_id,category,item_name) DO UPDATE SET score=EXCLUDED.score,max_score=EXCLUDED.max_score,updated_at=CURRENT_TIMESTAMP"),{"course":course_id,"student":student_id,"category":data.category,"item":data.item_name,"score":data.score,"max":data.max_score});db.commit()
    return {"ok":True}

@router.get("/api/teacher/reports")
def teacher_reports(request:Request,course_id:int|None=None,db:Session=Depends(get_db)):
    teacher=teacher_account(request,db);tid=teacher["teacher_id"]
    classes=db.execute(text("SELECT course_id,title FROM course WHERE teacher_id=:tid ORDER BY title"),{"tid":tid}).mappings().all()
    if course_id:owned_course(db,tid,course_id)
    params={"tid":tid,"course":course_id}
    scores=db.execute(text("""
      WITH course_students AS (SELECT DISTINCT s.student_id FROM student s JOIN course_enrollment e ON e.student_id=s.student_id JOIN course c ON c.course_id=e.course_id WHERE c.teacher_id=:tid AND (CAST(:course AS BIGINT) IS NULL OR c.course_id=CAST(:course AS BIGINT))),
      all_scores AS (
       SELECT a.student_id,a.score,a.date::date AS score_date FROM assessment a JOIN course_students cs ON cs.student_id=a.student_id WHERE a.type<>'gemini_quiz'
       UNION ALL SELECT q.student_id,q.score,q.created_at::date FROM quiz_attempt q JOIN course_students cs ON cs.student_id=q.student_id
       UNION ALL SELECT s.student_id,100.0*sub.points_earned/NULLIF(a.total_points,0),sub.submitted_at::date FROM teacher_submission sub JOIN teacher_assessment a ON a.assessment_id=sub.assessment_id JOIN course c ON c.course_id=a.course_id JOIN course_students s ON s.student_id=sub.student_id WHERE sub.status='graded' AND (CAST(:course AS BIGINT) IS NULL OR c.course_id=CAST(:course AS BIGINT))
      )
      SELECT to_char(date_trunc('month',score_date),'YYYY-MM') AS month,ROUND(AVG(score),1) AS average_score,COUNT(*) AS attempts FROM all_scores GROUP BY date_trunc('month',score_date) ORDER BY date_trunc('month',score_date)
    """),params).mappings().all()
    at_risk=db.execute(text("""
      WITH course_students AS (SELECT DISTINCT s.student_id,s.name,s.email,s.class FROM student s JOIN course_enrollment e ON e.student_id=s.student_id JOIN course c ON c.course_id=e.course_id WHERE c.teacher_id=:tid AND (CAST(:course AS BIGINT) IS NULL OR c.course_id=CAST(:course AS BIGINT))),
      all_scores AS (
       SELECT a.student_id,a.score FROM assessment a JOIN course_students s ON s.student_id=a.student_id WHERE a.type<>'gemini_quiz'
       UNION ALL SELECT q.student_id,q.score FROM quiz_attempt q JOIN course_students s ON s.student_id=q.student_id
       UNION ALL SELECT sub.student_id,100.0*sub.points_earned/NULLIF(a.total_points,0) FROM teacher_submission sub JOIN teacher_assessment a ON a.assessment_id=sub.assessment_id JOIN course c ON c.course_id=a.course_id JOIN course_students s ON s.student_id=sub.student_id WHERE sub.status='graded' AND (CAST(:course AS BIGINT) IS NULL OR c.course_id=CAST(:course AS BIGINT))
      )
      SELECT s.student_id,s.name,s.email,s.class,ROUND(AVG(a.score),1) AS average_score,COUNT(a.score) AS scored_attempts FROM course_students s JOIN all_scores a ON a.student_id=s.student_id GROUP BY s.student_id,s.name,s.email,s.class HAVING AVG(a.score)<50 ORDER BY AVG(a.score)
    """),params).mappings().all()
    return {"classes":[dict(r) for r in classes],"trend":[dict(r) for r in scores],"at_risk":[dict(r) for r in at_risk]}

@router.get("/api/student/assessments")
def student_assessments(request:Request,course_id:int|None=None,db:Session=Depends(get_db)):
    student=current(request,db,"student");sid=student["student_id"]
    if course_id is not None and not db.execute(text("SELECT 1 FROM course_enrollment WHERE course_id=:course AND student_id=:sid"),{"course":course_id,"sid":sid}).first():raise HTTPException(404,"You are not enrolled in this course")
    query="SELECT a.assessment_id,a.title,a.description,a.kind,a.due_at,a.total_points,c.title AS class_title,s.status,s.points_earned FROM teacher_assessment a JOIN course c ON c.course_id=a.course_id JOIN course_enrollment e ON e.course_id=c.course_id AND e.student_id=:sid LEFT JOIN teacher_submission s ON s.assessment_id=a.assessment_id AND s.student_id=:sid WHERE a.is_published=TRUE"
    params={"sid":sid}
    if course_id is not None:
        query+=" AND c.course_id=:course"
        params["course"]=course_id
    query+=" ORDER BY a.due_at NULLS LAST"
    rows=db.execute(text(query),params).mappings().all()
    return {"assessments":[dict(r) for r in rows]}

@router.get("/api/student/assessments/{assessment_id}")
def get_student_assessment(assessment_id:int,request:Request,db:Session=Depends(get_db)):
    student=current(request,db,"student");sid=student["student_id"]
    allowed=db.execute(text("SELECT a.assessment_id,a.title,a.description,a.kind,a.due_at,a.total_points FROM teacher_assessment a JOIN course_enrollment e ON e.course_id=a.course_id WHERE a.assessment_id=:id AND e.student_id=:sid AND a.is_published=TRUE"),{"id":assessment_id,"sid":sid}).mappings().first()
    if not allowed:raise HTTPException(404,"Assessment not found")
    questions=db.execute(text("SELECT question_id,question_text,answer_type,choices,points FROM teacher_assessment_question WHERE assessment_id=:id ORDER BY question_id"),{"id":assessment_id}).mappings().all()
    return {"assessment":dict(allowed),"questions":[{**dict(q),"choices":json.loads(q["choices"]) if q["choices"] else []} for q in questions]}

@router.post("/api/student/assessments/{assessment_id}/submit",status_code=201)
def submit_student_assessment(assessment_id:int,data:StudentAssessmentSubmission,request:Request,db:Session=Depends(get_db)):
    student=current(request,db,"student");sid=student["student_id"]
    assessment=db.execute(text("SELECT a.assessment_id,a.kind,a.total_points,a.due_at FROM teacher_assessment a JOIN course_enrollment e ON e.course_id=a.course_id WHERE a.assessment_id=:id AND e.student_id=:sid AND a.is_published=TRUE"),{"id":assessment_id,"sid":sid}).mappings().first()
    if not assessment:raise HTTPException(404,"Assessment not found")
    if assessment["due_at"] and assessment["due_at"]<datetime.now(timezone.utc):raise HTTPException(409,"The due date has passed")
    if db.execute(text("SELECT 1 FROM teacher_submission WHERE assessment_id=:a AND student_id=:s"),{"a":assessment_id,"s":sid}).first():raise HTTPException(409,"You already submitted this assessment")
    questions=db.execute(text("SELECT question_id,answer_type,choices,correct_answer,points FROM teacher_assessment_question WHERE assessment_id=:id ORDER BY question_id"),{"id":assessment_id}).mappings().all()
    by_id={q["question_id"]:q for q in questions};answers={a.question_id:a.answer for a in data.answers}
    if set(answers)-set(by_id):raise HTTPException(422,"An answer refers to a question outside this assessment")
    if not questions or set(answers)!=set(by_id):raise HTTPException(422,"Answer every assessment prompt")
    if any(not answers[qid].strip() for qid in by_id):raise HTTPException(422,"Answers cannot be blank")
    raw_total=sum(float(q["points"]) for q in questions)
    scale=float(assessment["total_points"])/raw_total if raw_total else 0
    has_theoretical=any(q["answer_type"]=="short_answer" for q in questions)
    auto_raw=sum(float(q["points"]) for q in questions if q["answer_type"]=="multiple_choice" and answers[q["question_id"]].strip().casefold()==q["correct_answer"].strip().casefold())
    earned=None if has_theoretical else round(auto_raw*scale,2)
    status="submitted" if has_theoretical else "graded"
    submission_id=db.execute(text("INSERT INTO teacher_submission(assessment_id,student_id,answers,points_earned,status,graded_at) VALUES (:a,:s,:answers,:points,:status,:graded) RETURNING submission_id"),{"a":assessment_id,"s":sid,"answers":json.dumps(answers),"points":earned,"status":status,"graded":None if has_theoretical else datetime.now(timezone.utc)}).scalar_one();db.commit()
    return {"submission_id":submission_id,"points_earned":earned,"auto_points":round(auto_raw*scale,2),"total_points":float(assessment["total_points"]),"status":"graded" if not has_theoretical else "submitted"}
