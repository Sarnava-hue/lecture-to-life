# Database Schema

The PostgreSQL schema is managed with Alembic (`backend/alembic/versions/`).

## Entity Relationship Diagram

```mermaid
erDiagram
    users ||--o{ documents : owns
    users ||--o{ flashcards : owns
    users ||--o{ quizzes : owns
    users ||--o{ quiz_attempts : submits
    users ||--o{ tutor_messages : sends
    users ||--o{ study_activity_logs : logs
    users ||--o{ study_plan_tasks : schedules

    documents ||--o{ lecture_chunks : splits_into
    documents ||--o{ flashcards : generates
    documents ||--o{ quizzes : generates
    documents ||--o{ tutor_messages : scopes
    documents ||--o{ study_activity_logs : tracks
    documents ||--o{ processing_jobs : executes
    documents ||--o{ study_notes : builds
    documents ||--o{ study_plan_tasks : links

    quizzes ||--o{ quiz_questions : contains
    quizzes ||--o{ quiz_attempts : records
```

## Tables

| Table | Purpose | Key Columns |
| :--- | :--- | :--- |
| `users` | Registered accounts & study preferences | `id`, `name`, `email` (unique), `password_hash`, `is_active`, `field_of_study`, `bio`, `daily_cards_goal`, `daily_study_minutes_goal`, `preferred_quiz_difficulty`, `preferred_explanation_level`, `created_at`, `updated_at` |
| `user_sessions` | Active refresh & JTI-revocation sessions | `id`, `user_id`, `session_token_id`, `refresh_token_hash`, `user_agent`, `ip_address`, `expires_at`, `last_active_at`, `revoked_at`, `created_at` |
| `password_reset_tokens` | One-time hashed password reset tokens | `id`, `user_id`, `token_hash`, `expires_at`, `used_at`, `created_at` |
| `subjects` | Academic subjects | `id`, `user_id`, `name`, `color`, `description`, `created_at`, `updated_at` |
| `courses` | Courses linked to subjects | `id`, `user_id`, `subject_id`, `code`, `title`, `instructor`, `term`, `created_at`, `updated_at` |
| `folders` | Hierarchical material folders | `id`, `user_id`, `parent_id`, `subject_id`, `name`, `created_at` |
| `tags` & `document_tags` | User-scoped material tags | `id`, `user_id`, `name`, `color` + `document_id`, `tag_id` |
| `documents` | Uploaded lectures & generated summary/concept map | `id`, `user_id`, `subject_id`, `course_id`, `folder_id`, `title`, `subject`, `filename`, `content_type`, `source_type`, `duration`, `file_size`, `file_hash`, `is_archived`, `storage_path`, `status`, `progress`, `error_message`, `targets`, `extracted_text`, `summary`, `summary_variants` (`JSONB`), `key_takeaways` (`JSONB`), `segments` (`JSONB`), `concept_nodes` (`JSONB`), `concept_edges` (`JSONB`), `created_at`, `updated_at` |
| `study_notes` | Structured editable AI study notebooks & exports | `id`, `user_id`, `document_id`, `title`, `summary_mode`, `explanation_level`, `summary_text`, `sections`, `definitions`, `important_concepts`, `formulas`, `examples`, `comparisons`, `advantages_disadvantages`, `key_facts`, `exam_points`, `revision_points`, `source_references`, `highlights`, `annotations`, `custom_markdown` |
| `processing_jobs` | Background queue state, stages, retries & errors | `id`, `document_id`, `user_id`, `job_type`, `status`, `stage`, `progress`, `attempts`, `max_attempts`, `queue_backend`, `celery_task_id`, `error_message`, `details` (`JSONB`), `started_at`, `completed_at`, `created_at`, `updated_at` |
| `lecture_chunks` | RAG chunks & embedding vectors | `id`, `document_id`, `user_id`, `chunk_index`, `segment_id`, `label`, `reference`, `text`, `embedding` (`JSONB`) |
| `flashcards` | Active-recall cards, topic/difficulty metadata, flags & SM-2 state | `id`, `user_id`, `document_id`, `front`, `back`, `hint`, `topic`, `difficulty`, `source_ref`, `is_bookmarked`, `is_known`, `mastery`, `ease_factor`, `interval_days`, `repetitions`, `next_review_at`, `next_review_label` |
| `quizzes` | Generated practice quizzes & timed exams | `id`, `user_id`, `document_id`, `title`, `difficulty`, `topic`, `time_limit_seconds`, `quiz_mode`, `estimated_minutes` |
| `quiz_questions` | Multi-type quiz & exam questions | `id`, `quiz_id`, `question_index`, `question_type`, `topic`, `question`, `options` (`JSONB`), `correct_index`, `correct_answer`, `explanation`, `source_ref` |
| `quiz_attempts` | Submitted answers, grades, mode & weak topics | `id`, `user_id`, `quiz_id`, `answers` (`JSONB`), `correct_count`, `total_questions`, `score_percent`, `elapsed_seconds`, `mode`, `weak_topics` (`JSONB`), `question_results` (`JSONB`) |
| `tutor_messages` | Persisted AI Tutor history & mode state | `id`, `user_id`, `document_id` (nullable), `role`, `mode`, `response_style`, `content`, `citations` (`JSONB`) |
| `study_plan_tasks` | Persistent manual & auto-scheduled study tasks | `id`, `user_id`, `document_id` (nullable), `title`, `subject`, `task_type`, `scheduled_date`, `duration_minutes`, `priority`, `status`, `notes`, `completed_at`, `created_at`, `updated_at` |
| `study_activity_logs` | Daily study telemetry | `id`, `user_id`, `document_id` (nullable), `activity_type`, `duration_seconds`, `cards_count`, `created_at` |

## Migration Chain

1. `1d074ad79086` — Create `users` and `documents` tables
2. `f6c27b714e55` — Empty placeholder revision
3. `805211b865f1` — Update `documents` ownership & file metadata columns
4. `d1bafd458d05` — Empty placeholder revision
5. `541c20a9303c` — Add `storage_path` column to `documents`
6. `9c2e4f1a8b7d` — Align `documents` & `users` schema with v1 lecture contracts & add `ix_documents_user_id`
7. `4f8a9d2c1b0e` — Create `lecture_chunks`, `flashcards`, `quizzes`, `quiz_questions`, `quiz_attempts`, `tutor_messages`, and `study_activity_logs`
8. `7b3e1a9d4c2f` — Add `users` profile/preference columns plus `user_sessions` and `password_reset_tokens`
9. `a1f4c8d2e9b0` — Add `subjects`, `courses`, `folders`, `tags`, `document_tags`, and `documents` organization/dedup columns
10. `b2c3d4e5f6a1` — Add `processing_jobs` table and set `documents.status` server default to `"pending"`
11. `c3d4e5f6a7b2` — Add `study_notes` table, `documents.summary_variants`, and `tutor_messages.mode` / `response_style`
12. `d4e5f6a7b8c3` — Extend `flashcards`, `quizzes`, `quiz_questions`, `quiz_attempts` with rich Step 5 metadata and create `study_plan_tasks`
