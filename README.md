# Lecture-to-Life

Start with the [Windows Docker walkthrough](docs/windows-docker.md), try the [sample course](examples/water-cycle/README.md), or read the [follow-up report and migration notes](docs/review-2026-12-14/follow-up.md).

Lecture-to-Life is an AI-powered learning companion that transforms lecture documents, slides, images, and audio/video recordings into structured study material: summaries, key takeaways, interactive concept maps, spaced-repetition flashcards, quizzes, a citation-backed RAG AI tutor, and learning progress analytics.

## Features Implemented

- **JWT Authentication, Sessions & Preferences (`/api/v1/auth`)**: Registration, JSON & OAuth2 login, refresh-token rotation + JTI session revocation (`/refresh`, `/logout`, `/logout-all`, `/sessions`), persisted student profile/study preferences, password reset flow (`/forgot-password`, `/reset-password`), bcrypt hashing, and sliding-window auth rate limiting.
- **Hardened Multimodal Upload & Organization (`/api/v1/lectures`, `/api/v1/subjects`, `/courses`, `/folders`, `/tags`)**: Multi-file queue uploads up to 100 MB with magic-byte validation across 14 formats (`.pdf`, `.docx`, `.pptx`, `.ppt`, `.txt`, `.png`, `.jpg`, `.jpeg`, `.mp3`, `.wav`, `.m4a`, `.mp4`, `.mov`, `.webm`), SHA-256 duplicate detection, inline `/preview`, `/download`, `/reprocess`, `/jobs` job history, and organization filters.
- **PDF reading and study materials** support selectable text, tables, [local handwriting recognition](docs/windows-docker.md#reading-handwritten-pdfs), confidence checks on printed OCR, and summaries in page order. Unreadable pages are flagged for review.
- **Multimodal extraction** uses `python-docx` for paragraphs and tables, LibreOffice for legacy slides, and FFmpeg for audio and video frames. Celery and Redis track processing jobs with FastAPI background tasks as a fallback.
- **Multi-Mode AI Summarization & Structured Study Notes (`/api/v1/lectures/{id}/summarize`, `/api/v1/notes`)**: Generates quick, detailed, topic-wise, chapter-wise, exam-oriented, and revision summaries at user-selected difficulty; manages editable `StudyNote` notebooks with definitions, formulas, examples, comparisons, pros/cons, exam/revision points, highlights, personal annotations, search, and binary PDF/DOCX exports.
- **Hybrid RAG AI Tutor (`/api/v1/tutor`)**: Overlapping lecture chunking, Gemini embeddings, PostgreSQL `pgvector` cosine search + lexical bigram reranking (with Python hybrid fallback), and selectable Lecture-Based (strictly cited) vs. General Knowledge modes with pedagogical answer styles.
- **Interactive Flashcards, Multi-Type Quizzes & Exam Mode (`/api/v1/flashcards`, `/api/v1/quizzes`)**: Targeted flashcard deck generation, topic/difficulty/bookmark/known flags, Previous/Next/Shuffle controls, and server-side SM-2 scheduling alongside customizable multi-type quizzes (`mcq`, `true_false`, `fill_blank`, `short_answer`, `long_answer`, `conceptual`, `numerical`), timed Exam mode with auto-submit, performance history, and weak-topic identification.
- **Mind Maps, Weak-Area Analytics & Study Planner (`/api/v1/lectures/{id}/mind-map`, `/api/v1/planner`, `/api/v1/dashboard`, `/api/v1/progress`)**: React Flow concept map regeneration and JSON export, detected weak areas from quiz misses and low-ease SM-2 cards, persistent study task CRUD + smart auto-scheduling, personalized dashboard KPIs, and 7-day progress charts.

## Project Structure

- `backend/` — FastAPI app, SQLAlchemy 2.0 models, Alembic migrations, AI/RAG services, `Dockerfile`, and `pytest` suite
- `frontend/` — Next.js App Router SaaS workspace (landing page, auth pages, dashboard, lectures, materials library, AI notes, flashcards, quizzes, AI tutor, mind maps, planner, progress analytics, settings)
- `docs/` — Architecture, database schema, API docs, development log, and exported `openapi.json`
- `scripts/` — OpenAPI export utility (`export_openapi.py`)
- `docker-compose.yml` — Local PostgreSQL (`pgvector`), Redis, FastAPI, and Celery worker stack

## Quick Start

See the [implementation and verification report](docs/review-2026-12-14/implementation.md) for the 91 review items, migration precautions, recovery drill and browser checks. The original review describes the project before these changes.

Use the same hostname for the frontend and API, for example `localhost` on both ports. Browser sessions use an HttpOnly refresh cookie. Set `NEXT_PUBLIC_API_URL` before building the frontend. The backend reads `backend/.env`, with process variables taking precedence. Compose reads its own environment from the shell and root `.env`.

### Backend
```bash
cd backend
cp .env.example .env
# Edit backend/.env with your PostgreSQL DATABASE_URL, SECRET_KEY, and optional GEMINI_API_KEY

python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

alembic upgrade head
uvicorn app.main:app --reload
```

### Frontend
```bash
cd frontend
cp .env.local.example .env.local
npm ci
npm run dev
```

Alternatively start PostgreSQL, Redis, FastAPI and the worker from the project root. Start the frontend separately.

```bash
docker compose up --build
```

## Verification Commands

```bash
cd backend
ruff check app tests alembic/env.py ../scripts/export_openapi.py
pytest -v
```

```bash
cd frontend
npm run lint
npm run typecheck
npm test
npm run build
```

Export OpenAPI schema:

```bash
python scripts/export_openapi.py
```

## Documentation

- [Project Overview](docs/PROJECT_OVERVIEW.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Database Schema](docs/DATABASE_SCHEMA.md)
- [API Documentation](docs/API_DOCUMENTATION.md)
- [Development Log](docs/DEVELOPMENT_LOG.md)
