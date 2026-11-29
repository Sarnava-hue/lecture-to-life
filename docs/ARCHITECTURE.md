# System Architecture

## High-Level Backend & AI Pipeline

```mermaid
flowchart LR
    UI["Next.js Frontend"] -->|HTTPS + Bearer JWT| API["FastAPI /api/v1 Routers"]
    API -->|Upload + Stream| Storage["Local Storage (storage/lectures)"]
    API -->|Celery / Redis or BackgroundTasks| Extract["Extraction Service (PyMuPDF / OCR / DOCX / ffmpeg + Whisper / Gemini)"]
    Extract --> Chunk["Chunking Service (~220 words, 40 overlap)"]
    Chunk --> Embed["Gemini Embeddings (gemini-embedding-001)"]
    Chunk --> Bundle["Gemini Structured Output (gemini-3.5-flash-lite / fallbacks) / Extractive Fallback"]
    Embed --> DB["PostgreSQL + pgvector (SQLAlchemy 2.0 + Alembic)"]
    Bundle --> DB
    API -->|Ask Tutor| RAG["Hybrid RAG Service (Cosine + Lexical)"]
    RAG --> DB
    RAG --> GeminiAns["Gemini Grounded Answer + Citations"]
```

## Module Layout (`backend/app/`)

- **`core/`**:
  - `config.py` — Pydantic `Settings` loading `backend/.env`, validating production `SECRET_KEY`, configuring Celery/Redis/Whisper/FFmpeg options, upload limits, and CORS origins.
  - `security.py` — `bcrypt` password hashing (with 72-byte guard) and HS256 JWT issuance/verification.
  - `dependencies.py` — `OAuth2PasswordBearer` (`get_current_user`) enforcing active user checks.
  - `rate_limit.py` — Thread-safe sliding-window rate limiter protecting auth endpoints.
- **`worker.py`**:
  - Celery application (`celery_app`) configured against Redis broker/backend with `lectures.process_lecture` retry/backoff task and `dispatch_lecture_job()` falling back cleanly to FastAPI `BackgroundTasks` when Redis/Celery is unavailable or disabled.
- **`db/` & `models/`**:
  - Synchronous SQLAlchemy 2.0 session factory with `pool_pre_ping=True` and deterministic constraint naming (`NAMING_CONVENTION`).
  - ORM models: `User`, `UserSession`, `PasswordResetToken`, `Subject`, `Course`, `Folder`, `Tag`, `Document`, `ProcessingJob`, `LectureChunk`, `Flashcard`, `Quiz`, `QuizQuestion`, `QuizAttempt`, `TutorMessage`, `StudyActivityLog`.
- **`services/`**:
  - `extraction_service.py` — Page-level `PyMuPDF` extraction + table parsing + full-page raster OCR fallback (`pytesseract` + `Pillow` or Gemini Vision), `pypdf` secondary fallback, `python-docx` paragraph & table parsing, `.pptx` XML & LibreOffice/`.ppt` extraction, and `ffmpeg` audio demux / keyframe OCR + Whisper CLI / Gemini audio transcription.
  - `chunking_service.py` — Overlapping word-bounded RAG chunking preserving segment references.
  - `gemini_service.py` — Structured JSON generation via `google-genai` (`GeneratedStudyBundle`, `GeneratedTranscript`), batch embeddings, image OCR, and extractive offline fallback when `GEMINI_API_KEY` is unset.
  - `rag_service.py` — Multi-tenant (`user_id`-isolated) hybrid semantic + lexical retrieval returning source citations.
  - `spaced_repetition.py` — Server-side SM-2 interval and mastery scheduler.
  - `lecture_processor.py` — Stage-aware background pipeline updating `ProcessingJob` (`queued` -> `extracting` -> `chunking` -> `generating` -> `completed` / `retrying` / `failed`), retries, chunk indexing, and study artifact persistence.
- **`api/`**:
  - `auth.py`, `lectures.py`, `organization.py`, `flashcards.py`, `quizzes.py`, `tutor.py`, `progress.py`, `dashboard.py`.
