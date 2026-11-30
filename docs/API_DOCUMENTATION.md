# API Documentation

Base URL (local development): `http://localhost:8000`
Interactive OpenAPI docs: `/docs` (Swagger UI) and `/redoc`.
Static schema export: `docs/openapi.json` (generated via `python scripts/export_openapi.py`).

All `/api/v1/*` routes except `/api/v1/auth/register`, `/api/v1/auth/login`, and `/api/v1/auth/token` require `Authorization: Bearer <access_token>`.

## Health

- `GET /` — API welcome & running status
- `GET /health` — Verifies database connectivity (`200 {"status":"healthy"}` or `503 {"status":"unhealthy"}`)

## Authentication (`/api/v1/auth`)

| Method | Path | Body | Response | Notes |
| :--- | :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/auth/register` | `{ name, email, password }` | `201 AuthResponse` | Creates `UserSession`, returns JWT + refresh token + `user` |
| `POST` | `/api/v1/auth/login` | `{ email, password }` | `200 AuthResponse` | JSON login creating tracked session |
| `POST` | `/api/v1/auth/token` | OAuth2 form (`username`, `password`) | `200 AuthResponse` | Used by Swagger UI Authorize |
| `POST` | `/api/v1/auth/refresh` | `{ refresh_token }` | `200 AuthResponse` | Rotates refresh token & session JTI |
| `POST` | `/api/v1/auth/logout` | Optional `{ refresh_token? }` | `200 MessageResponse` | Immediately revokes current session |
| `POST` | `/api/v1/auth/logout-all` | `{ keepCurrent }` | `200 MessageResponse` | Revokes all active user sessions |
| `GET` | `/api/v1/auth/sessions` | — | `200 UserSessionResponse[]` | Lists user's active sessions |
| `DELETE` | `/api/v1/auth/sessions/{id}` | — | `204 No Content` | Revokes an owned session |
| `GET` | `/api/v1/auth/profile` | — | `200 UserResponse` | Current user profile & study preferences |
| `PATCH` | `/api/v1/auth/profile` | `{ name?, email?, fieldOfStudy?, bio?, dailyCardsGoal?, dailyStudyMinutesGoal?, preferredQuizDifficulty?, preferredExplanationLevel? }` | `200 UserResponse` | Updates persisted profile & study settings |
| `POST` | `/api/v1/auth/change-password` | `{ currentPassword, newPassword }` | `200 MessageResponse` | Verifies current password & revokes other sessions |
| `POST` | `/api/v1/auth/forgot-password` | `{ email }` | `200 MessageResponse` | Sends one-time reset link (non-enumerating) |
| `POST` | `/api/v1/auth/reset-password` | `{ token, newPassword }` | `200 MessageResponse` | Resets password & revokes all active sessions |

Auth endpoints enforce sliding-window rate limiting (`429 Too Many Requests`).

## Lectures (`/api/v1/lectures`)

| Method | Path | Input | Response | Notes |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/lectures` | `?limit=50&offset=0&subject_id=&course_id=&folder_id=&tag=&source_type=&status=&q=` | `200 Lecture[]` | Filtered user-isolated lecture list |
| `POST` | `/api/v1/lectures/upload` | `multipart/form-data`: `file`, `title`, `subject`, `targets`, `subject_id?`, `course_id?`, `folder_id?`, `tags?`, `allow_duplicate?` | `201 UploadLectureResponse` | Streams & checks magic bytes across 14 formats + SHA-256 duplicate detection (`409`) |
| `GET` | `/api/v1/lectures/{id}` | — | `200 Lecture` | Includes `segments`, `summary`, `keyTakeaways`, `conceptNodes`, `conceptEdges`, organization & counts |
| `PATCH` | `/api/v1/lectures/{id}` | `{ title?, subject?, subjectId?, courseId?, folderId?, tags?, isArchived? }` | `200 Lecture` | Updates material organization & tags |
| `GET` | `/api/v1/lectures/{id}/status` | — | `200 LectureStatusResponse` | `{ lecture_id, status, progress, error, job_id, stage, attempts, max_attempts, queue_backend }` |
| `GET` | `/api/v1/lectures/{id}/jobs` | `?limit=20` | `200 ProcessingJobResponse[]` | Lists persistent background extraction & reprocess jobs |
| `GET` | `/api/v1/lectures/{id}/download` | — | `200 FileResponse` | Downloads original uploaded file |
| `GET` | `/api/v1/lectures/{id}/preview` | — | `200 FileResponse` | Inline authenticated preview stream (`nosniff`) |
| `POST` | `/api/v1/lectures/{id}/reprocess` | Optional `{ targets? }` | `202 UploadLectureResponse` | Re-runs extraction, chunking & AI generation |
| `POST` | `/api/v1/lectures/{id}/summarize` | `{ mode, explanationLevel?, regenerate? }` | `200 LectureSummaryVariant` | Multi-mode grounded summary (`quick`, `detailed`, `topic`, `chapter`, `exam`, `revision`) |
| `POST` | `/api/v1/lectures/{id}/mind-map` | — | `200 Lecture` | Regenerates concept map nodes and edges for a ready lecture |
| `DELETE` | `/api/v1/lectures/{id}` | — | `204 No Content` | Deletes DB record & stored file |

## Study Notes (`/api/v1/notes`)

| Method | Path | Input | Response | Notes |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/notes` | `?lecture_id=&q=` | `200 StudyNote[]` | Search & list structured user notebooks |
| `POST` | `/api/v1/notes/generate` | `{ lectureId, summaryMode?, explanationLevel?, title? }` | `201 StudyNote` | Generates structured definitions, formulas, examples, comparisons & exam points |
| `GET` | `/api/v1/notes/{id}` | — | `200 StudyNote` | Fetch owned notebook |
| `PATCH` | `/api/v1/notes/{id}` | `{ title?, summaryText?, highlights?, annotations?, customMarkdown?, ... }` | `200 StudyNote` | Edit structured notes, highlights & annotations |
| `DELETE` | `/api/v1/notes/{id}` | — | `204 No Content` | Delete owned notebook |
| `GET` | `/api/v1/notes/{id}/export` | `?format=pdf\|docx` | `200 Binary File` | Exports formatted PDF (`PyMuPDF`) or DOCX (`python-docx`) |

## Organization (`/api/v1/subjects`, `/api/v1/courses`, `/api/v1/folders`, `/api/v1/tags`)

| Method | Path | Input | Response |
| :--- | :--- | :--- | :--- |
| `GET/POST/PATCH/DELETE` | `/api/v1/subjects` | `{ name, color?, description? }` | `SubjectResponse[]` / `201` / `200` / `204` |
| `GET/POST/PATCH/DELETE` | `/api/v1/courses` | `{ title, code?, instructor?, term?, subjectId? }` | `CourseResponse[]` / `201` / `200` / `204` |
| `GET/POST/PATCH/DELETE` | `/api/v1/folders` | `{ name, parentId?, subjectId? }` | `FolderResponse[]` / `201` / `200` / `204` |
| `GET/POST/DELETE` | `/api/v1/tags` | `{ name, color? }` | `TagResponse[]` / `201` / `204` |

## Flashcards (`/api/v1/flashcards`)

| Method | Path | Input | Response |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/flashcards` | Optional `?lecture_id=&due_only=&bookmarked_only=&difficulty=&topic=` | `200 Flashcard[]` |
| `POST` | `/api/v1/flashcards` | `{ lectureId, front, back, hint?, topic?, difficulty?, sourceRef? }` | `201 Flashcard` |
| `POST` | `/api/v1/flashcards/generate` | `{ lectureId, topic?, difficulty?, count? }` | `201 Flashcard[]` |
| `PATCH` | `/api/v1/flashcards/{id}` | `{ front?, back?, hint?, topic?, difficulty?, isBookmarked?, isKnown? }` | `200 Flashcard` |
| `POST` | `/api/v1/flashcards/{id}/review` | `{ rating: "again" \| "hard" \| "good" \| "easy", ... }` | `200 Flashcard` (SM-2 updated) |
| `DELETE` | `/api/v1/flashcards/{id}` | — | `204 No Content` |

## Quizzes (`/api/v1/quizzes`)

| Method | Path | Input | Response |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/quizzes` | Optional `?lecture_id=` | `200 Quiz[]` (answers redacted before attempt; includes `attemptCount` & `bestScore`) |
| `GET` | `/api/v1/quizzes/attempts` | Optional `?quiz_id=&limit=` | `200 QuizAttemptHistoryItem[]` |
| `POST` | `/api/v1/quizzes/generate` | `{ lectureId, topic?, difficulty?, questionCount?, questionTypes?, timeLimitMinutes?, mode? }` | `201 Quiz` |
| `POST` | `/api/v1/quizzes/{id}/check` | `{ questionId, selectedIndex?, answerText? }` | `200 QuizQuestionResult` |
| `POST` | `/api/v1/quizzes/{id}/attempt` | `{ answers: Record<string, int>, textAnswers?, elapsedSeconds, mode? }` | `200 SubmitQuizResponse` (includes `attemptId`, `weakTopics`, `results`) |

## AI Tutor, Analytics & Study Planner (`/api/v1/tutor`, `/api/v1/progress`, `/api/v1/dashboard`, `/api/v1/planner`)

| Method | Path | Input | Response | Notes |
| :--- | :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/tutor/ask` | `{ question, lectureId?, mode?: "lecture" \| "general", responseStyle? }` | `200 { answer, citations, mode, responseStyle }` | Hybrid vector/lexical RAG in Lecture or General Knowledge mode |
| `GET` | `/api/v1/tutor/history` | Optional `?lecture_id=` | `200 TutorHistoryMessage[]` | Persisted chat messages |
| `GET` | `/api/v1/progress` | — | `200 ProgressAnalyticsResponse` | Weekly study, quiz trend, subject mastery, totals & `weakAreas` |
| `GET` | `/api/v1/dashboard` | — | `200 DashboardSummaryResponse` | Personalized KPIs, continue-learning, due revisions, `weakAreas` & recommendations |
| `GET` | `/api/v1/planner/tasks` | Optional `?status=pending\|completed\|skipped` | `200 StudyPlanTask[]` | Persistent scheduled study tasks ordered by date |
| `POST` | `/api/v1/planner/tasks` | `{ title, subject?, lectureId?, taskType?, scheduledDate?, durationMinutes?, priority?, notes? }` | `201 StudyPlanTask` | Create a custom scheduled task |
| `POST` | `/api/v1/planner/auto-schedule` | — | `201 StudyPlanTask[]` | Auto-schedule revision tasks from weak areas & due SM-2 queues |
| `PATCH` | `/api/v1/planner/tasks/{id}` | `{ title?, subject?, taskType?, scheduledDate?, durationMinutes?, priority?, status?, notes? }` | `200 StudyPlanTask` | Update or complete task (logs study minutes) |
| `DELETE` | `/api/v1/planner/tasks/{id}` | — | `204 No Content` | Delete owned task |
