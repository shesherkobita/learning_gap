from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import bindparam, text
from sqlalchemy.orm import Session
import re
from app.db.session import get_db
from app.routers.dashboard import current
from app.schemas.generated_quiz import GenerateQuizRequest, GeneratedQuizSubmission
from app.services.gemini_quiz import QuizGenerationError, TopicPrompt, generate_quiz

router = APIRouter(prefix="/api/student", tags=["personal learning"])

class SubmittedAnswer(BaseModel):
    question_id: int = Field(ge=1)
    answer: str = Field(max_length=1000)

class QuizSubmission(BaseModel):
    topic_id: int | None = Field(default=None, ge=1)
    answers: list[SubmittedAnswer] = Field(min_length=1, max_length=20)

def normalized(value: str) -> str:
    return " ".join(value.strip().lower().split()).rstrip(".!?")


def student_topic_scope(db: Session, student_id: int):
    row = db.execute(text('''
        SELECT s.class AS class_name,d.student_group,
               d.religion_subject_id,d.main_subject_id,d.fourth_subject_id
        FROM student s LEFT JOIN student_curriculum_declaration d ON d.student_id=s.student_id
        WHERE s.student_id=:sid
    '''), {"sid": student_id}).mappings().first()
    if not row:
        raise HTTPException(404, "Student profile not found")
    match = re.search(r"\d+", row["class_name"] or "")
    grade = int(match.group()) if match else None
    group = row["student_group"]
    if group == "Business Studies":
        group = "Commerce"
    elif group == "Humanities":
        group = "Arts"
    if grade is not None and grade <= 8:
        group = "General"
    selected_ids = [row[key] for key in ("religion_subject_id", "main_subject_id", "fourth_subject_id") if row[key] is not None]
    selected_names = set()
    if selected_ids:
        selected_names = set(db.execute(text("""
            SELECT subject_name FROM curriculum_subject_catalog WHERE subject_id IN :ids
        """).bindparams(bindparam("ids", expanding=True)), {"ids": selected_ids}).scalars().all())
    return grade, group, selected_names

def topic_summary(db: Session, student_id: int):
    rows = db.execute(text("""
        WITH all_answers AS (
          SELECT topic_id,question_id,answer,is_correct FROM student_response WHERE student_id=:sid
          UNION ALL
          SELECT COALESCE(a.topic_id,qt.topic_id) AS topic_id,qa.question_id,qa.answer,qa.is_correct
          FROM quiz_answer qa JOIN quiz_attempt a ON a.attempt_id=qa.attempt_id
          JOIN question q ON q.question_id=qa.question_id
          LEFT JOIN LATERAL (SELECT MIN(r.topic_id) AS topic_id FROM student_response r WHERE r.question_id=qa.question_id) qt ON TRUE
          WHERE a.student_id=:sid
        )
        SELECT t.topic_id,t.topic_name,COUNT(*) AS attempts,
               COUNT(*) FILTER (WHERE NOT a.is_correct) AS incorrect,
               ROUND(100.0*COUNT(*) FILTER (WHERE a.is_correct)/NULLIF(COUNT(*),0),0) AS accuracy
        FROM all_answers a JOIN topic t ON t.topic_id=a.topic_id
        GROUP BY t.topic_id,t.topic_name ORDER BY accuracy ASC,t.topic_name
    """), {"sid": student_id}).mappings().all()
    result=[]
    for row in rows:
        accuracy=int(row["accuracy"] or 0)
        severity="critical" if accuracy<50 else "needs improvement" if accuracy<70 else "moderate" if accuracy<85 else "strong"
        result.append({**dict(row),"attempts":int(row["attempts"]),"incorrect":int(row["incorrect"]),"accuracy":accuracy,"severity":severity})
    return result

@router.get("/learning-gaps")
def learning_gaps(request: Request, db: Session = Depends(get_db)):
    account=current(request,db,"student"); sid=account["student_id"]
    topics=topic_summary(db,sid)
    mistakes=db.execute(text("""
      WITH all_answers AS (
        SELECT r.topic_id,r.question_id,r.answer,r.is_correct,r.misconception_id,NULL::timestamp AS answered_at
        FROM student_response r WHERE r.student_id=:sid
        UNION ALL
        SELECT COALESCE(a.assessment_topic_id,qt.topic_id) AS topic_id,qa.question_id,qa.answer,qa.is_correct,
               (SELECT sr.misconception_id FROM student_response sr WHERE sr.question_id=qa.question_id AND NOT sr.is_correct AND sr.misconception_id IS NOT NULL AND lower(trim(sr.answer))=lower(trim(qa.answer)) LIMIT 1),qa.created_at
        FROM quiz_answer qa JOIN (SELECT a.*,ass.topic_id AS assessment_topic_id FROM quiz_attempt a LEFT JOIN assessment ass ON ass.assessment_id=a.assessment_id) a ON a.attempt_id=qa.attempt_id
        JOIN question q ON q.question_id=qa.question_id
        LEFT JOIN LATERAL (SELECT MIN(r.topic_id) AS topic_id FROM student_response r WHERE r.question_id=qa.question_id) qt ON TRUE
        WHERE a.student_id=:sid
      )
      SELECT x.topic_id,q.question_text,x.answer,q.correct_answer,x.is_correct,m.name AS pattern,m.description AS pattern_description
      FROM all_answers x JOIN question q ON q.question_id=x.question_id
      LEFT JOIN misconception m ON m.misconception_id=x.misconception_id
      WHERE x.is_correct=FALSE ORDER BY x.answered_at DESC NULLS LAST LIMIT 30
    """), {"sid":sid}).mappings().all()
    by_topic={}
    for row in mistakes:
        by_topic.setdefault(row["topic_id"],[]).append({k:row[k] for k in ("question_text","answer","correct_answer","pattern","pattern_description")})
    for topic in topics: topic["mistakes"]=by_topic.get(topic["topic_id"],[])[:4]
    return {"topics":topics,"summary":{"identified":sum(t["severity"]!="strong" for t in topics),"critical":sum(t["severity"]=="critical" for t in topics),"strong":sum(t["severity"]=="strong" for t in topics),"answers_reviewed":sum(t["attempts"] for t in topics)}}

@router.get("/learning-plan")
def learning_plan(request: Request, db: Session = Depends(get_db)):
    account=current(request,db,"student"); sid=account["student_id"]
    topics=topic_summary(db,sid)
    if not topics: return {"modules":[],"completed":0,"lesson_count":0}
    lessons=db.execute(text("""
       SELECT l.lesson_id,l.topic_id,t.topic_name,l.title,l.objective,l.lesson_text,l.sort_order,
              (p.completed_at IS NOT NULL) AS completed,p.completed_at
       FROM lesson l JOIN topic t ON t.topic_id=l.topic_id
       LEFT JOIN student_lesson_progress p ON p.lesson_id=l.lesson_id AND p.student_id=:sid
       ORDER BY l.sort_order
    """), {"sid":sid}).mappings().all()
    perf={t["topic_id"]:t for t in topics}
    modules=[]
    for topic_id,performance in perf.items():
        topic_lessons=[{k:r[k] for k in ("lesson_id","title","objective","lesson_text","sort_order","completed","completed_at")} for r in lessons if r["topic_id"]==topic_id]
        if topic_lessons and performance["severity"]!="strong":
            modules.append({"topic_id":topic_id,"topic_name":performance["topic_name"],"accuracy":performance["accuracy"],"severity":performance["severity"],"lessons":topic_lessons})
    return {"modules":modules,"completed":sum(l["completed"] for m in modules for l in m["lessons"]),"lesson_count":sum(len(m["lessons"]) for m in modules)}

@router.post("/learning-plan/lessons/{lesson_id}/complete")
def complete_lesson(lesson_id:int,request:Request,db:Session=Depends(get_db)):
    account=current(request,db,"student");sid=account["student_id"]
    exists=db.execute(text("SELECT 1 FROM lesson WHERE lesson_id=:id"),{"id":lesson_id}).first()
    if not exists: raise HTTPException(404,"Lesson not found")
    db.execute(text("INSERT INTO student_lesson_progress(student_id,lesson_id) VALUES (:sid,:lesson) ON CONFLICT(student_id,lesson_id) DO NOTHING"),{"sid":sid,"lesson":lesson_id});db.commit()
    return {"ok":True,"message":"Lesson marked complete"}

@router.get("/quizzes/questions")
def quiz_questions(request:Request,topic_id:int|None=None,db:Session=Depends(get_db)):
    account=current(request,db,"student")
    grade,group,selected_names=student_topic_scope(db,account["student_id"])
    topics=db.execute(text("""
      SELECT t.topic_id,t.topic_name,t.subject_name,t.grade,t.student_group
      FROM topic t
      WHERE t.grade IS NULL OR (t.grade=:grade AND (t.student_group='General' OR t.student_group=:group))
      ORDER BY t.subject_name NULLS LAST,t.topic_name
    """),{"grade":grade,"group":group}).mappings().all()
    topics=[dict(t) for t in topics if t["subject_name"] not in {"Biology","Higher Mathematics"} or t["subject_name"] in selected_names]
    topic_ids=[t["topic_id"] for t in topics]
    rows=db.execute(text("""
      SELECT MIN(q.question_id) AS question_id,q.question_text,q.difficulty,t.topic_id,t.topic_name
      FROM question q JOIN (SELECT question_id,MIN(topic_id) AS topic_id FROM student_response GROUP BY question_id) qt ON qt.question_id=q.question_id
      JOIN topic t ON t.topic_id=qt.topic_id
      WHERE t.topic_id IN :topic_ids
        AND (CAST(:topic_id AS BIGINT) IS NULL OR t.topic_id=CAST(:topic_id AS BIGINT))
      GROUP BY q.question_text,q.difficulty,t.topic_id,t.topic_name
      ORDER BY t.topic_name,MIN(q.question_id)
    """).bindparams(bindparam("topic_ids",expanding=True)),{"topic_ids":topic_ids,"topic_id":topic_id}).mappings().all()
    options=db.execute(text("SELECT question_id,option_text FROM question_option WHERE question_id IN :ids ORDER BY question_id,sort_order").bindparams(bindparam("ids",expanding=True)),{"ids":[r["question_id"] for r in rows]}).mappings().all() if rows else []
    options_by_question={}
    for option in options: options_by_question.setdefault(option["question_id"],[]).append(option["option_text"])
    performance={t["topic_id"]:t for t in topic_summary(db,account["student_id"])}
    practice_ids={r["topic_id"] for r in rows}
    enriched=[{**t,"accuracy":performance.get(t["topic_id"],{}).get("accuracy"),"severity":performance.get(t["topic_id"],{}).get("severity","not assessed"),"has_practice_questions":t["topic_id"] in practice_ids} for t in topics]
    questions=[{**dict(r),"options":options_by_question.get(r["question_id"],[])} for r in rows]
    return {"questions":questions,"topics":enriched}

@router.post("/quizzes/submit",status_code=201)
def submit_quiz(data:QuizSubmission,request:Request,db:Session=Depends(get_db)):
    account=current(request,db,"student");sid=account["student_id"]
    ids=[a.question_id for a in data.answers]
    if len(ids)!=len(set(ids)):raise HTTPException(422,"Each question can only be answered once per quiz")
    bank=db.execute(text("""
      SELECT q.question_id,q.question_text,q.correct_answer,t.topic_id,t.topic_name,m.description AS misconception
      FROM question q JOIN (SELECT question_id,MIN(topic_id) AS topic_id FROM student_response GROUP BY question_id) qt ON qt.question_id=q.question_id
      JOIN topic t ON t.topic_id=qt.topic_id
      LEFT JOIN LATERAL (SELECT mm.description FROM student_response sr JOIN misconception mm ON mm.misconception_id=sr.misconception_id WHERE sr.question_id=q.question_id AND sr.misconception_id IS NOT NULL LIMIT 1) m ON TRUE
      WHERE q.question_id IN :ids
    """).bindparams(bindparam("ids",expanding=True)),{"ids":ids}).mappings().all()
    by_id={r["question_id"]:r for r in bank}
    if len(by_id)!=len(ids):raise HTTPException(422,"One or more quiz questions are invalid")
    if data.topic_id and any(by_id[i]["topic_id"]!=data.topic_id for i in ids):raise HTTPException(422,"Questions do not match the selected topic")
    options=db.execute(text("SELECT question_id,option_text FROM question_option WHERE question_id IN :ids").bindparams(bindparam("ids",expanding=True)),{"ids":ids}).mappings().all()
    options_by_question={}
    for option in options: options_by_question.setdefault(option["question_id"],set()).add(option["option_text"])
    if any(a.question_id in options_by_question and a.answer not in options_by_question[a.question_id] for a in data.answers):
        raise HTTPException(422,"Choose one of the available answer options")
    correct=sum(normalized(a.answer)==normalized(by_id[a.question_id]["correct_answer"]) for a in data.answers)
    topic_id=data.topic_id or (bank[0]["topic_id"] if len({r["topic_id"] for r in bank})==1 else None)
    score=round(100*correct/len(ids),2)
    attempt_id=db.execute(text("INSERT INTO quiz_attempt(student_id,topic_id,score,correct_count,question_count) VALUES (:sid,:topic,:score,:correct,:total) RETURNING attempt_id"),{"sid":sid,"topic":topic_id,"score":score,"correct":correct,"total":len(ids)}).scalar_one()
    feedback=[]
    for answer in data.answers:
        q=by_id[answer.question_id];is_correct=normalized(answer.answer)==normalized(q["correct_answer"])
        db.execute(text("INSERT INTO quiz_answer(attempt_id,question_id,answer,is_correct) VALUES (:attempt,:question,:answer,:correct)"),{"attempt":attempt_id,"question":answer.question_id,"answer":answer.answer,"correct":is_correct})
        feedback.append({"question_id":answer.question_id,"question_text":q["question_text"],"your_answer":answer.answer,"correct_answer":q["correct_answer"],"is_correct":is_correct,"topic_name":q["topic_name"],"explanation":None if is_correct else (q["misconception"] or "Review the worked example and compare each step with your answer.")})
    db.commit()
    return {"attempt_id":attempt_id,"score":score,"correct_count":correct,"question_count":len(ids),"answers":feedback}


def _owned_generated_quiz(db: Session, student_id: int, quiz_id: int):
    row = db.execute(text("""
        SELECT a.assessment_id,a.title,a.topic_id,t.topic_name,a.difficulty,a.generated_at,
               COUNT(q.question_id) AS question_count
        FROM assessment a JOIN topic t ON t.topic_id=a.topic_id
        LEFT JOIN question q ON q.assessment_id=a.assessment_id
        WHERE a.assessment_id=:quiz AND a.student_id=:sid AND a.type='gemini_quiz'
        GROUP BY a.assessment_id,t.topic_name
    """), {"quiz": quiz_id, "sid": student_id}).mappings().first()
    if not row:
        raise HTTPException(404, "Generated quiz not found")
    return dict(row)


@router.post("/quizzes/generate", status_code=201)
def generate_student_quiz(data: GenerateQuizRequest, request: Request, db: Session = Depends(get_db)):
    account = current(request, db, "student")
    sid = account["student_id"]
    grade,group,selected_names=student_topic_scope(db,sid)
    topic = db.execute(text("""
        SELECT topic_id,topic_name,description,subject_name FROM topic
        WHERE topic_id=:id AND (grade IS NULL OR (grade=:grade AND (student_group='General' OR student_group=:group)))
    """), {"id": data.topic_id,"grade":grade,"group":group}).mappings().first()
    if topic and topic["subject_name"] in {"Biology","Higher Mathematics"} and topic["subject_name"] not in selected_names:
        topic = None
    if not topic:
        raise HTTPException(404, "This chapter is not available for your class or group")
    try:
        generated = generate_quiz(TopicPrompt(topic["topic_name"], topic["description"]), data.difficulty, data.question_count)
    except QuizGenerationError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc

    quiz_title = f"{topic['subject_name'] + ' - ' if topic['subject_name'] else ''}{topic['topic_name']} - {data.difficulty} practice"[:160]
    try:
        saved_quiz = db.execute(text("""
            INSERT INTO assessment(student_id,type,date,score,title,topic_id,difficulty,generated_at)
            VALUES (:sid,'gemini_quiz',CURRENT_DATE,NULL,:title,:topic,:difficulty,CURRENT_TIMESTAMP)
            RETURNING assessment_id,generated_at
        """), {"sid": sid, "title": quiz_title, "topic": data.topic_id, "difficulty": data.difficulty}).mappings().one()
        quiz_id = saved_quiz["assessment_id"]
        for generated_question in generated.questions:
            correct_text = next(option.text for option in generated_question.options if option.id == generated_question.correct_answer)
            question_id = db.execute(text("""
                INSERT INTO question(assessment_id,question_text,difficulty,correct_answer,explanation)
                VALUES (:assessment,:question,:difficulty,:answer,:explanation) RETURNING question_id
            """), {
                "assessment": quiz_id,
                "question": generated_question.question,
                "difficulty": {"Easy": 1, "Medium": 2, "Hard": 3}[data.difficulty],
                "answer": correct_text,
                "explanation": generated_question.explanation,
            }).scalar_one()
            for order, option in enumerate(generated_question.options, start=1):
                db.execute(text("""
                    INSERT INTO question_option(question_id,option_text,is_correct,sort_order)
                    VALUES (:question,:option,:correct,:order)
                """), {"question": question_id, "option": option.text, "correct": option.id == generated_question.correct_answer, "order": order})
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"quiz_id": quiz_id, "title": quiz_title, "topic_id": data.topic_id, "topic_name": topic["topic_name"], "subject_name": topic["subject_name"], "difficulty": data.difficulty, "question_count": len(generated.questions), "generated_at": saved_quiz["generated_at"]}


@router.get("/quizzes/generated")
def list_generated_quizzes(request: Request, db: Session = Depends(get_db)):
    account = current(request, db, "student")
    rows = db.execute(text("""
        SELECT a.assessment_id AS quiz_id,a.title,a.topic_id,t.topic_name,a.difficulty,a.generated_at,
               COUNT(q.question_id) AS question_count,
               (SELECT COUNT(*) FROM quiz_attempt qa WHERE qa.assessment_id=a.assessment_id AND qa.student_id=a.student_id) AS attempts
        FROM assessment a JOIN topic t ON t.topic_id=a.topic_id
        LEFT JOIN question q ON q.assessment_id=a.assessment_id
        WHERE a.student_id=:sid AND a.type='gemini_quiz'
        GROUP BY a.assessment_id,t.topic_name ORDER BY a.generated_at DESC,a.assessment_id DESC
    """), {"sid": account["student_id"]}).mappings().all()
    return {"quizzes": [dict(row) for row in rows]}


@router.get("/quizzes/generated/{quiz_id}")
def get_generated_quiz(quiz_id: int, request: Request, db: Session = Depends(get_db)):
    account = current(request, db, "student")
    quiz = _owned_generated_quiz(db, account["student_id"], quiz_id)
    questions = db.execute(text("""
        SELECT q.question_id,q.question_text FROM question q
        WHERE q.assessment_id=:quiz ORDER BY q.question_id
    """), {"quiz": quiz_id}).mappings().all()
    ids = [question["question_id"] for question in questions]
    options = db.execute(text("""
        SELECT question_id,option_text,sort_order FROM question_option
        WHERE question_id IN :ids ORDER BY question_id,sort_order
    """).bindparams(bindparam("ids", expanding=True)), {"ids": ids}).mappings().all() if ids else []
    options_by_question: dict[int, list[dict]] = {}
    for option in options:
        options_by_question.setdefault(option["question_id"], []).append({"id": "ABCD"[option["sort_order"] - 1], "text": option["option_text"]})
    return {"quiz": quiz, "questions": [{"question_id": q["question_id"], "question": q["question_text"], "options": options_by_question.get(q["question_id"], [])} for q in questions]}


@router.post("/quizzes/generated/{quiz_id}/submit", status_code=201)
def submit_generated_quiz(quiz_id: int, data: GeneratedQuizSubmission, request: Request, db: Session = Depends(get_db)):
    account = current(request, db, "student")
    sid = account["student_id"]
    _owned_generated_quiz(db, sid, quiz_id)
    question_rows = db.execute(text("""
        SELECT q.question_id,q.question_text,q.correct_answer,q.explanation,t.topic_name,
               correct.sort_order AS correct_order
        FROM question q JOIN assessment a ON a.assessment_id=q.assessment_id
        JOIN topic t ON t.topic_id=a.topic_id
        JOIN question_option correct ON correct.question_id=q.question_id AND correct.is_correct=TRUE
        WHERE q.assessment_id=:quiz ORDER BY q.question_id
    """), {"quiz": quiz_id}).mappings().all()
    question_ids = {row["question_id"] for row in question_rows}
    answer_ids = [answer.question_id for answer in data.answers]
    if len(answer_ids) != len(set(answer_ids)):
        raise HTTPException(422, "Each question can only be answered once")
    if set(answer_ids) != question_ids:
        raise HTTPException(422, "Submit one answer for every question in this quiz")
    order_by_letter = {letter: i for i, letter in enumerate("ABCD", start=1)}
    submitted = {answer.question_id: answer.option_id for answer in data.answers}
    choices = db.execute(text("""
        SELECT question_id,option_text,sort_order FROM question_option
        WHERE question_id IN :ids ORDER BY question_id,sort_order
    """).bindparams(bindparam("ids", expanding=True)), {"ids": list(question_ids)}).mappings().all()
    choice_by_key = {(row["question_id"], "ABCD"[row["sort_order"] - 1]): row["option_text"] for row in choices}
    if any((qid, letter) not in choice_by_key for qid, letter in submitted.items()):
        raise HTTPException(422, "One or more selected options are invalid")
    correct_count = sum(order_by_letter[submitted[row["question_id"]]] == row["correct_order"] for row in question_rows)
    count = len(question_rows)
    score = round(100 * correct_count / count, 2)
    try:
        attempt_id = db.execute(text("""
            INSERT INTO quiz_attempt(student_id,topic_id,assessment_id,score,correct_count,question_count)
            SELECT :sid,a.topic_id,a.assessment_id,:score,:correct,:count FROM assessment a
            WHERE a.assessment_id=:quiz AND a.student_id=:sid AND a.type='gemini_quiz'
            RETURNING attempt_id
        """), {"sid": sid, "quiz": quiz_id, "score": score, "correct": correct_count, "count": count}).scalar_one()
        for row in question_rows:
            qid = row["question_id"]
            letter = submitted[qid]
            is_correct = order_by_letter[letter] == row["correct_order"]
            db.execute(text("""
                INSERT INTO quiz_answer(attempt_id,question_id,answer,is_correct)
                VALUES (:attempt,:question,:answer,:correct)
            """), {"attempt": attempt_id, "question": qid, "answer": letter, "correct": is_correct})
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"attempt_id": attempt_id, "quiz_id": quiz_id, "score": score, "correct_count": correct_count, "question_count": count}


@router.get("/quizzes/generated/attempts/{attempt_id}")
def generated_quiz_result(attempt_id: int, request: Request, db: Session = Depends(get_db)):
    account = current(request, db, "student")
    sid = account["student_id"]
    attempt = db.execute(text("""
        SELECT a.attempt_id,a.assessment_id AS quiz_id,a.score,a.correct_count,a.question_count,a.created_at,
               g.title,g.difficulty,t.topic_name
        FROM quiz_attempt a JOIN assessment g ON g.assessment_id=a.assessment_id
        JOIN topic t ON t.topic_id=g.topic_id
        WHERE a.attempt_id=:attempt AND a.student_id=:sid AND g.student_id=:sid AND g.type='gemini_quiz'
    """), {"attempt": attempt_id, "sid": sid}).mappings().first()
    if not attempt:
        raise HTTPException(404, "Quiz result not found")
    answers = db.execute(text("""
        SELECT q.question_id,q.question_text,q.explanation,qa.answer AS selected_id,qa.is_correct,
               selected.option_text AS selected_text,correct.option_text AS correct_text,
               correct.sort_order AS correct_order
        FROM quiz_answer qa JOIN question q ON q.question_id=qa.question_id
        JOIN question_option selected ON selected.question_id=q.question_id AND selected.sort_order=CASE qa.answer WHEN 'A' THEN 1 WHEN 'B' THEN 2 WHEN 'C' THEN 3 ELSE 4 END
        JOIN question_option correct ON correct.question_id=q.question_id AND correct.is_correct=TRUE
        WHERE qa.attempt_id=:attempt ORDER BY q.question_id
    """), {"attempt": attempt_id}).mappings().all()
    result_answers = []
    for row in answers:
        result_answers.append({
            "question_id": row["question_id"], "question": row["question_text"],
            "selected_option": {"id": row["selected_id"], "text": row["selected_text"]},
            "correct_option": {"id": "ABCD"[row["correct_order"] - 1], "text": row["correct_text"]},
            "is_correct": row["is_correct"], "explanation": row["explanation"],
        })
    return {"attempt": dict(attempt), "answers": result_answers}
