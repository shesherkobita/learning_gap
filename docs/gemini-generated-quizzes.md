# Gemini generated quizzes

The student quiz API can generate and save a topic-specific MCQ quiz using Google's Gemini API. Every quiz is validated before it is saved. Questions, four options, the correct answer, and its explanation are committed together in PostgreSQL. The quiz retrieval response excludes the answer key and explanation; these are returned only after an authenticated quiz submission.

## Configuration and database

Add these values to the backend `.env` file (keep that file private):

```env
GEMINI_API_KEY=your-gemini-api-key
GEMINI_MODEL=gemini-3.5-flash-lite
```

Install dependencies and apply the new Alembic migration using the same Python environment and PostgreSQL database as the application:

```powershell
python -m pip install -r requirements.txt
alembic upgrade head
```

The model name can be changed with `GEMINI_MODEL`. The default above is a currently documented stable Gemini model. A missing key returns a configuration error; provider credentials are never sent to browser code.

## Student API

All endpoints require the existing signed-in student session cookie. Quiz IDs refer to generated student quizzes (`assessment.assessment_id`); attempt IDs refer to saved student attempts.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `POST` | `/api/student/quizzes/generate` | Generate and persist a quiz. JSON: `{"topic_id":1,"difficulty":"Easy","question_count":5}`. Count is 5, 10, or 15. |
| `GET` | `/api/student/quizzes/generated` | List the signed-in student's previously generated quizzes. Does not call Gemini. |
| `GET` | `/api/student/quizzes/generated/{quiz_id}` | Get quiz metadata, question IDs/text, and A–D options; no answers or explanations. |
| `POST` | `/api/student/quizzes/generated/{quiz_id}/submit` | Submit one option per question: `{"answers":[{"question_id":123,"option_id":"A"}]}`. |
| `GET` | `/api/student/quizzes/generated/attempts/{attempt_id}` | Get score, selected and correct options, and explanations after submission. |

Generated quiz answers are stored in the existing `quiz_answer` table and linked to their topic through `quiz_attempt` and `assessment`; Learning Gaps uses those records without duplicating them in `student_response`.

Run the focused mocked-service tests with:

```powershell
python -m unittest discover -s tests -v
```
