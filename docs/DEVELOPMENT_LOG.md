# Development Log

## Backend & AI/ML Milestones (Member 1 — `main`)

1. **Initial Backend Foundation (`1dcd0eb` – `3ac97e9`)**
   - FastAPI scaffolding, PostgreSQL connection, initial `User` and `Document` models, JWT authentication, and initial Alembic setup.
2. **Point 1 — Frontend Contract Alignment & Security Hardening (`80cd839`)**
   - Fixed UTF-16LE `requirements.txt` encoding and `bcrypt==4.0.1` / `passlib` compatibility.
   - Added CORS middleware, DB-verified `/health`, `/api/v1/auth/*` JSON login/register returning `AuthResponse`, and `/api/v1/lectures/*` endpoints matching `member2-frontend`.
   - Added streaming chunked file uploads with magic-byte verification, user isolation, and Backend CI (`.github/workflows/backend-ci.yml`).
3. **Point 2 — AI/ML Pipeline & Complete Study APIs (`5bcdf22`)**
   - Added `lecture_chunks`, `flashcards`, `quizzes`, `quiz_questions`, `quiz_attempts`, `tutor_messages`, and `study_activity_logs` tables (`4f8a9d2c1b0e`).
   - Built multi-format extraction (`pypdf`, `python-docx`, TXT, Gemini audio/video transcription), overlapping chunking, Gemini structured study-bundle generation with deterministic offline fallback, hybrid semantic + lexical RAG tutor, SM-2 flashcard scheduler, quiz grading, and progress analytics.
4. **Point 3 — OCR, Rate Limiting, Docker, OpenAPI & Docs**
   - Added scanned-PDF OCR fallback (`pytesseract` + `Pillow` or Gemini Vision), sliding-window auth rate limiting, `/lectures/{id}/download`, `/lectures/{id}/reprocess`, `backend/Dockerfile`, `docker-compose.yml`, `scripts/export_openapi.py`, and full project docs.

## Merging `member2-frontend` with `main`

`member2-frontend` branched from `4397547` before later backend commits on `main`. When merging `main` into `member2-frontend` (or opening the integration PR):
- Keep **`main`'s** `backend/` directory, `.github/workflows/backend-ci.yml`, `requirements.txt`, `docker-compose.yml`, and `docs/`.
- Keep **`member2-frontend`'s** `frontend/` directory and `.github/workflows/frontend-ci.yml`.
- Merge `.gitignore` cleanly to retain both Python/storage and Next.js ignore rules.
- Set `NEXT_PUBLIC_USE_MOCK_DATA=false` in `frontend/.env.local` to connect the live UI to `http://localhost:8000`.

## Phase 2 — Frontend Foundation, Navigation & Live Dashboard

- Added `backend/app/services/analytics_service.py` and `GET /api/v1/dashboard` (`backend/app/api/dashboard.py`) computing real database-backed KPIs, streak days, due flashcards, recently studied topics, continue-learning state, upcoming revisions, and personalized recommendations.
- Fixed `GET /api/v1/progress` so `totalLectures` reports the true user lecture count instead of capping at 5 (`recentLectures`).
- Hardened `frontend/lib/api-client.ts` (`isMockModeEnabled()` only enabled automatically under Vitest or explicit `"true"`, plus `auth:unauthorized` redirect handling and authenticated `downloadLectureFile` / `reprocessLecture` helpers).
- Built the commercial SaaS landing page (`/`), updated `Sidebar` and `Navbar` across all 11 workspace routes (`/dashboard`, `/lectures`, `/materials`, `/notes`, `/flashcards`, `/quizzes`, `/tutor`, `/mind-maps`, `/planner`, `/progress`, `/settings`), upgraded dark-mode rendering on `ConceptMap`, and built the live DB-backed Dashboard.

## Phase 3 — Complete Authentication, Session Management & Real Settings

- Added `user_sessions` (JTI + hashed refresh token rotation and immediate revocation) and `password_reset_tokens` tables plus profile/study-preference columns on `users` via Alembic revision `7b3e1a9d4c2f`.
- Implemented `/api/v1/auth/refresh`, `/logout`, `/logout-all`, `/sessions`, `/sessions/{id}`, `PATCH /profile`, `/change-password`, `/forgot-password`, and `/reset-password` with strict user isolation and auth rate limiting.
- Wired transparent single-flight token refresh in `frontend/lib/api-client.ts`, built `/forgot-password` and `/reset-password` pages, and upgraded `SettingsPanel.tsx` to persist profile & study preferences, password updates, and active session management.

## Phase 4 — Multimodal Material Upload, Organization & Preview

- Added `subjects`, `courses`, `folders`, `tags`, `document_tags`, and `documents.file_hash` / `is_archived` via Alembic revision `a1f4c8d2e9b0`.
- Expanded magic-byte upload validation and extraction across all 14 formats (`PDF`, `DOCX`, `TXT`, `PPTX`, `PPT`, `PNG`, `JPG`, `JPEG`, `MP3`, `WAV`, `M4A`, `MP4`, `MOV`, `WEBM`), added SHA-256 per-user duplicate detection (`409` with override option), `PATCH /api/v1/lectures/{id}`, `/preview` inline stream, and CRUD APIs for `/subjects`, `/courses`, `/folders`, and `/tags`.
- Upgraded `LectureUploader.tsx` to a multi-file queue with per-file progress and duplicate resolution, built `MaterialPreviewDialog.tsx`, and upgraded `/materials` and `/lectures` with organization controls and filters.

## Step 2 — Exam Security, UI Stability & User Preference Wiring

- Redacted pre-submit quiz answers (`correctIndex`, `explanation`) from `GET /api/v1/quizzes`, added `POST /api/v1/quizzes/{id}/check` for practice checks, returned per-question graded `results` from `POST /api/v1/quizzes/{id}/attempt`, and added Practice vs. Exam Mode + error handling in `QuizStudio.tsx`.
- Added rollback + alert error handling in `FlashcardStudio.tsx`, history error banners in `TutorWorkspace.tsx`, and unique list keys in `LectureDetailTabs.tsx` / `QuizStudio.tsx`.
- Wired `User` preferences (`preferred_explanation_level`, `preferred_quiz_difficulty`, `daily_cards_goal`, `daily_study_minutes_goal`) into lecture generation, RAG tutor prompts, and live `Daily Study Goals` tracking on `/dashboard`.
- Synced `README.md` and added PostgreSQL Alembic migration verification (`alembic upgrade head && alembic check`) to `.github/workflows/backend-ci.yml`.

## Step 3 (Phase 5) — Reliable Multimodal Extraction Engine & Background Queue

- Added `processing_jobs` table (`b2c3d4e5f6a1`) tracking `pending`, `processing`, `ready`, and `failed` states, pipeline stages (`queued`, `extracting`, `chunking`, `generating`, `completed`, `retrying`, `failed`), attempt counts, queue backend (`celery` vs. `background`), and errors.
- Implemented `backend/app/worker.py` (`celery_app`, `process_lecture_task`, `dispatch_lecture_job`) with Redis broker health detection, exponential retry/backoff, and automatic FastAPI `BackgroundTasks` fallback.
- Added `GET /api/v1/lectures/{id}/jobs` and expanded `GET /api/v1/lectures/{id}/status` and `LectureResponse` with `latestJob`, `processingStage`, and `processingAttempts`.
- Upgraded `extraction_service.py` with `PyMuPDF` table extraction + full-page raster OCR fallback, `python-docx` table extraction, LibreOffice/`.ppt` UTF-16LE handling, and `ffmpeg` audio track extraction + keyframe OCR + Whisper CLI hook alongside Gemini transcription fallback.
- Updated `docker-compose.yml` (`pgvector/pgvector:pg16`, `redis:7-alpine`, `worker` service) and frontend status/retry UI across `LectureUploader.tsx`, `LectureLibrary.tsx`, `Navbar.tsx`, `/materials`, and `/lectures/[id]`.

## Step 4 — Multi-Mode Summarization, Structured Study Notes & Hybrid pgvector RAG

- Added `study_notes` table, `documents.summary_variants`, and `tutor_messages.mode` / `response_style` via Alembic revision `c3d4e5f6a7b2`.
- Added `POST /api/v1/lectures/{id}/summarize` generating and caching 6 summary modes (`quick`, `detailed`, `topic`, `chapter`, `exam`, `revision`) across 4 explanation depths (`Beginner`, `Intermediate`, `Advanced`, `University`).
- Built `/api/v1/notes` CRUD + search + `/generate` + binary `/export?format=pdf|docx` powered by `PyMuPDF` and `python-docx`, with editable sections, definitions, formulas, examples, comparisons, pros/cons, exam points, highlights, and personal annotations.
- Upgraded `rag_service.py` with PostgreSQL `pgvector` cosine `<=>` acceleration (with automatic Python hybrid fallback), lexical + bigram reranking, out-of-scope guardrails, and `lecture` vs. `general` mode + `responseStyle` framing across `/api/v1/tutor`, `LectureDetailTabs.tsx`, `/notes`, and `TutorWorkspace.tsx`.

## Step 5 — Interactive Flashcards, Multi-Type Quiz/Exam Engine, Mind Maps, Weak Areas & Study Planner

- Added Alembic revision `d4e5f6a7b8c3` extending `flashcards` (`topic`, `difficulty`, `source_ref`, `is_bookmarked`, `is_known`), `quizzes` / `quiz_questions` / `quiz_attempts` (`question_type`, `correct_answer`, `time_limit_seconds`, `quiz_mode`, `weak_topics`, `question_results`), and creating the persistent `study_plan_tasks` table.
- Added targeted flashcard generation (`POST /api/v1/flashcards/generate`), bookmark/known updates (`PATCH /api/v1/flashcards/{id}`), and `due_only` / `bookmarked_only` / `difficulty` / `topic` filters alongside Previous/Next/Shuffle controls in `FlashcardStudio.tsx`.
- Built custom multi-type Quiz & Exam builder (`POST /api/v1/quizzes/generate` supporting `mcq`, `true_false`, `fill_blank`, `short_answer`, `long_answer`, `conceptual`, `numerical`), countdown auto-submit exam timer, attempt history (`GET /api/v1/quizzes/attempts`), and server-tracked `weakTopics`.
- Added mind map regeneration (`POST /api/v1/lectures/{id}/mind-map`) + JSON export on `/mind-maps`, weak-area detection across `analytics_service.py` and `ProgressDashboard.tsx`, and persistent `/api/v1/planner` task CRUD + smart auto-scheduling on `/planner`.
