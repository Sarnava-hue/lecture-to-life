# Lecture to Life implementation report

> This is the historical report for `42c4361`. See the [follow-up report](follow-up.md) for the next migration, course exams, private sharing, safety checks and remaining limitations.

15 December 2026 • local working tree • baseline `e4af00e`

The [original review](index.html) and [acceptance criteria](backlog.csv) describe the baseline. This report tracks the implementation separately. **16 items have their main fix in place, 73 have partial implementations and 2 are deferred.** “Fixed” means the main failure was addressed in code. It does not certify every device, provider, concurrency case or pilot. The table identifies the remaining work per item.

## What a student can try

1. Open the sample lesson. In Settings select local-only processing before importing private coursework. This stops new Gemini calls through the application. Existing provider copies and previously generated material are unaffected. Local processing still sends data to your configured server.
2. Upload a text file. Clear the generation choices to index only the source, or select Summary for an automatic notebook. If a recording or scan fails, open the lecture and supply plain text. Blank lines create sections. Reprocessing keeps the original file, saved notes, cards, schedules and quizzes. Check earlier study items for stale references after a transcript correction.
3. Edit a note, try Markdown tables or math, save and undo the last edit. Undo is held in the current page session. The tutor can point back to a supporting transcript segment. Check the excerpt before relying on a generated answer.
4. Review cards or download CSV or a private offline HTML copy. The copy contains answers. It does not sync. In an image preview, position a practice label and enter a prompt and answer.
5. Resume a timed quiz after reloading. Only the last saved draft counts after the deadline. Written answers use conservative matching. Use the expected answer for self-review. Retake the same quiz at least a day later to see the comparison on Progress. Familiarity with questions can raise scores.
6. Download the private record archive in Settings under Security & Sessions. It contains JSON and JSON Lines, including personal study data. Download original files separately. Archive hides a lecture until it is restored or deleted. Permanent deletion removes linked study data and requests local file removal. Previously exported copies and independent backups have their own lifetime.

## Local setup and updates

The canonical Python pins live in `backend/requirements.txt`. The root file delegates to them. The browser uses the lockfile in `frontend/`. Development on this computer used Windows, Python 3.14.4, PostgreSQL 18.6, Node 24.19.0 and Chrome. CI targets Python 3.12 and Node 22. The backend reads `backend/.env` with shell variables taking precedence. Compose reads shell variables and root `.env`. Never commit credentials.

Before upgrading an existing installation, stop writes and workers, save a verified database and file snapshot, and rehearse the upgrade against a copy. The new schema head is `f20261215a02`. This work used isolated databases and left the application database untouched. For a fresh install, create an empty PostgreSQL database and use a dedicated database role. In PowerShell from the repository root, use the following setup. Copy example files only when absent.

```powershell
Set-Location backend
if (!(Test-Path .env)) { Copy-Item .env.example .env }
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
# Configure DATABASE_URL and a random SECRET_KEY in backend/.env before migrating.
.venv/Scripts/python.exe -m alembic upgrade head
.venv/Scripts/python.exe -m alembic check
.venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Use a second terminal at the root for the frontend. Keep the same browser hostname on both ports. The example uses `localhost`. Set `NEXT_PUBLIC_API_URL` before a production build and include the frontend origin in `CORS_ORIGINS`. Use `NEXT_PUBLIC_USE_MOCK_DATA=false` for API-backed testing. Older browser sessions may require a new sign-in.

```powershell
Set-Location frontend
if (!(Test-Path .env.local)) { Copy-Item .env.local.example .env.local }
npm.cmd ci
npm.cmd run dev
```

A single-process development API can run with `CELERY_ENABLED=false`. For the container path, run `docker compose up --build --wait` at the root. The backend service migrates before serving. Compose uses PostgreSQL on 5432, Redis on 6379 and the API on 8000. Start Next separately on 3000. Ensure the non-root container user can write the mounted storage directory. Use dedicated credentials, HTTPS, same-site origins, an explicit public frontend URL, authorized provider settings and a real SMTP sender for production. Keep database and broker ports private.

If running processes separately, enable Celery, point both processes at the same database, Redis and original-file directory, and run these from the backend virtual environment in separate terminals on a supported worker host. Use one scheduler. Compose includes the scheduler in its single worker.

```sh
celery -A app.worker.celery_app worker --loglevel=info --concurrency=2
celery -A app.worker.celery_app beat --loglevel=info
```

The default stale threshold is 45 minutes since the most recent stage change. Set it above the longest expected stage. The scanner runs every five minutes. Jobs can repeat provider work after a timeout. Users can also retry a stalled job in its lecture. Local background mode has no periodic scheduler. The API host reports available tools. Match the worker environment to it. Tesseract and its language packs affect scans, FFmpeg affects media, Whisper or a permitted provider affects speech and LibreOffice affects legacy presentations. The Docker image adds Tesseract and FFmpeg. The vector extension is optional and must be provisioned by a database administrator if desired.

## Backup and recovery

Use PostgreSQL client tools on PATH with the appropriate PGHOST, PGPORT, PGUSER and password file. Stop uploads, API writes and jobs before copying. Keep snapshots outside the repository and protect them like the original account data. Restore only trusted snapshots into a new database name and a new directory. The example names are placeholders.

```powershell
backend/.venv/Scripts/python.exe scripts/recovery.py backup lecture_to_life backend/storage/lectures ../ltl-snapshot
backend/.venv/Scripts/python.exe scripts/recovery.py restore lecture_restore ../ltl-recovered ../ltl-snapshot
```

Point an isolated application at the restored database and upload directory. Check representative downloads, notes, schedules and attempts before considering a cutover. Use the matching application version when recovering an older snapshot. If a migration fails, keep the source intact and diagnose against a copy. Avoid stamping past unapplied migrations.

## Verification

- The backend suite passed 56 tests. Starlette emits one AnyIO deprecation warning. Ruff passed. The OpenAPI export covers 63 paths.
- The frontend suite passed 24 tests in 11 files. TypeScript, ESLint and the Next production build passed.
- Empty PostgreSQL migration and upgrade of a previously migrated database reached head with no schema drift. A seeded legacy upgrade was also exercised during development.
- A backup and separate restore preserved checksums and recorded counts of 3 documents, 2 notes, 8 cards and 1 attempt. The restored database passed Alembic inspection.
- A 101-lecture regression test checks the oldest item, search, a 100-row response below 140,000 bytes and a dashboard below 25,000 bytes.
- The Chrome journey uses synthetic content and a disposable API. It creates accounts and deletes test material. Use only an isolated database and storage directory. Two consecutive Chrome runs passed with separate accounts. The local API used background tasks. The CI workflow also checks that a real worker serviced the job.
- SMTP testing used a loopback inbox that cannot relay messages. No student data, live Gemini requests, public deployment, external mail delivery or classroom research were used. The Docker stack was not run on this computer.

Run the following checks from the root after configuring an isolated environment. For the browser script, run a production frontend and API on loopback, set `STUDY_TEST_URL` to the frontend origin, and make Playwright Core and Chrome available as shown in [the CI workflow](../../.github/workflows/study-journey.yml).

```powershell
Set-Location backend
.venv/Scripts/python.exe -m ruff check app tests alembic/env.py ../scripts/export_openapi.py ../scripts/recovery.py
.venv/Scripts/python.exe -m pytest -q
.venv/Scripts/python.exe ../scripts/export_openapi.py
Set-Location ../frontend
npm.cmd run typecheck
npm.cmd run lint
npm.cmd test -- --maxWorkers=3 --minWorkers=1
npm.cmd run build
Set-Location ..
node scripts/study-smoke.cjs
```

## Review tracker

| ID | Improvement | Status | Implementation and remaining work |
| --- | --- | --- | --- |
| LTL-001 | Make a clean install possible | Fixed | Alembic now resolves legacy ownership, storage and file fields. Tested empty and seeded upgrades. Use a snapshot for rollback. |
| LTL-002 | Preserve work on reprocess | Partial | Publishing is transactional and saves prior extracted content. Reprocessing preserves all existing notebooks, cards and quizzes. A draft comparison and per-artifact merge are still missing. |
| LTL-003 | Bind the editor to its original note | Fixed | The draft keeps its original note ID during search. Switching notes asks before discarding edits. Save checks the ID and update time. |
| LTL-004 | Keep authenticated pages open on reload | Partial | The workspace waits for session recovery. Chrome passed reload and deep links. Full return-path coverage through expiry remains. |
| LTL-005 | Unify explanation levels and repair old data | Partial | Migrated legacy levels and normalized API values. Generated client enums remain outstanding. |
| LTL-006 | Stop giving credit for fragments | Partial | Exact normalized text and numerical tolerance replace fragment matching. Students can compare written responses with the source. Equivalent paraphrases can still lose credit. |
| LTL-007 | Keep diagnostics out of study material | Fixed | An empty source produces a failed job with recovery guidance and zero invented material. Supply a transcript to reprocess the stored original. |
| LTL-008 | Review every card in the selected queue | Fixed | The review queue keeps the selected order and handles a failed review separately. |
| LTL-009 | Use one definition of known and due | Partial | Server interval previews and known-state handling improved. Check date rollover, undo and long-lived open tabs. |
| LTL-010 | Measure active study independently of processing | Fixed | Focused study intervals are deduplicated. Processing no longer earns study time. Activity can be undercounted during connection loss. |
| LTL-011 | Make completion reversible | Fixed | Changing planner completion no longer adds planned minutes to actual study time. |
| LTL-012 | Retire stale weak topics | Partial | Latest quiz evidence replaces stale scores. Cross-quiz concept recovery needs a stable concept identity. |
| LTL-013 | Find lectures beyond the first 50 | Fixed | The client fetches successive pages and deduplicates IDs. The 101-lecture fixture covers search and pagination. Selectors still load all compact pages. |
| LTL-014 | Handle duplicate titles in every script | Fixed | Duplicate responses carry the title and existing ID in JSON. Bengali title regression covered. |
| LTL-015 | Preserve mathematical and multilingual text | Partial | Unicode PDF layout and browser math rendering work on fixtures. The full Indic shaping and long-equation matrix needs visual review. |
| LTL-016 | Index the end of every lecture | Fixed | TXT segmentation covers all paragraphs. Generation uses bounded samples and can omit details. |
| LTL-017 | Cite supporting passages only | Partial | Tutor references use numbered evidence and checked quotes. Ambiguous section names are excluded. This does not prove every model claim. |
| LTL-018 | Report success only on ready | Partial | Only ready jobs show success. Jobs that outlast polling link to persistent status. There is no background completion notification after leaving. |
| LTL-019 | Respect the requested explanation level | Partial | Summary cache keys include mode and level. Reprocessing replaces the current variants. Prompt-version invalidation is pending. |
| LTL-020 | Slim down lists and the dashboard | Fixed | Compact lecture and dashboard reads defer large fields. A synthetic response-size budget covers 101 lectures. |
| LTL-021 | Fetch shared data once | Partial | Concurrent reads share a request and review events update counts. A full user-scoped invalidation cache is pending. |
| LTL-022 | Give timed attempts a reliable lifecycle | Partial | Timed self-tests use server deadlines, versioned drafts, resume and idempotent submission. Immutable quiz snapshots and exhaustive two-tab tests remain. |
| LTL-023 | Make fallback practice worth doing | Partial | Local practice uses source cloze questions, shuffled choices and explicit numeric evidence. Distractor quality needs human assessment. |
| LTL-024 | Validate generated quiz semantics | Partial | Checks reject duplicate choices, missing keys, invalid indices, unsupported types and invalid sources. Requested count and difficulty quality can still vary. |
| LTL-025 | Separate transfer from processing and retries | Partial | Three consumers bound the upload queue and retries reuse the accepted lecture. Long watchers can still occupy a slot. |
| LTL-026 | Keep job status current everywhere | Partial | Detail views poll status and reload when processing finishes. A global job store with hidden-tab backoff is pending. |
| LTL-027 | Make redelivery and parallel requests safe | Partial | Locked claims and job ownership checks prevent duplicate publishing. Stress testing across multiple real workers remains. |
| LTL-028 | Recover stranded work | Partial | The scheduled worker scans stalled jobs every five minutes, replaces expired leases and bounds retries. Recovery logic passed locally. Live broker testing remains. |
| LTL-029 | Report the actual worker outcome | Partial | Workers report the persisted result, including a failed or deleted job. Full telemetry for superseded deliveries remains. |
| LTL-030 | Match supported uploads to available tools | Partial | Upload displays server limits and tool availability. Actual support depends on worker software, OCR languages and providers. |
| LTL-031 | Cover more than the opening pages | Partial | Generation samples across the source and prioritizes topic matches. No exhaustive section coverage guarantee. |
| LTL-032 | Label how every artifact was made | Partial | Job details record generation method, local processing, embedding count and transcript origin. Individual artifacts still need model and prompt version history. |
| LTL-033 | Control response time and cost | Partial | Provider and embedding calls have attempt and time limits. Usage accounting and fully asynchronous regeneration remain. |
| LTL-034 | Apply readiness and target rules consistently | Partial | An empty selection indexes text without automatically making study material. Summary creates a notebook. Some tool-specific readiness messaging remains. |
| LTL-035 | Open the exact source | Partial | Tutor quotes link to transcript segments. PDF page navigation, source revisions and synchronized seeking remain. |
| LTL-036 | Make New Chat and follow-ups work together | Partial | Thread IDs isolate saved histories and follow-ups include prior context. Rename, archive and deletion controls remain. |
| LTL-037 | Remove demo assumptions about lecture IDs | Partial | Lecture-scoped tutor and practice links use real identifiers. Broader personalized suggestions remain. |
| LTL-038 | Support short, multilingual and overview questions | Partial | Retrieval handles short words, combining marks, overview intent and evidence thresholds. Formula-aware and multi-document ranking still need evaluation. |
| LTL-039 | Bound retrieval before ranking | Partial | Database candidates are bounded before ranking. Matching still scans source text and optional vectors are stored as JSON. |
| LTL-040 | Make vector fallback transaction-safe | Partial | Optional vector SQL uses a savepoint, checks dimensions and leaves extension installation to deployment. Model-version backfill remains. |
| LTL-041 | Reduce analytics queries and memory | Partial | Latest quiz rows, grouped activity dates and deferred reading reduce work. The dashboard still processes the full current card and lecture collections. |
| LTL-042 | Keep persistent sessions out of browser storage | Partial | Browser refresh credentials use a scoped HttpOnly cookie. Access tokens stay in memory. Other API clients retain bearer support. Valid refreshes have independent per-session limits on shared networks. Multi-origin browser coverage remains. |
| LTL-043 | Make account changes consistent under concurrency | Fixed | Email change checks the current password, verifies the new address, revokes other sessions and attempts to notify the old address. Conflict and replay tests cover the main cases. |
| LTL-044 | Ensure recovery mail is actually delivered | Partial | Recovery requires production mail settings. A local SMTP inbox verified reset and change messages. External deliverability and monitored retries remain. |
| LTL-045 | Separate local and production settings | Partial | Production startup checks secrets, HTTPS and sender settings. Compose binds services to loopback. Review the deployment environment and credentials before public use. |
| LTL-046 | Budget expensive work | Partial | Per-account study throttling uses Redis when configured with a local fallback. Counters expire. Distributed concurrency limits and allowance displays remain. |
| LTL-047 | Limit upload processing resources | Partial | Upload, library, expanded archive, document and extraction limits are enforced. Converter isolation and malware scanning remain deployment work. |
| LTL-048 | Make external processing and deletion transparent | Partial | Students can disable Gemini before upload. Workers preserve the choice and request provider file deletion. Provider-side removal cannot be independently guaranteed. |
| LTL-049 | Define deletion, recovery and portability | Partial | Archived lectures persist until deletion. Owned study records export to ZIP. Deleting a lecture clears linked all-library answers. Backup expiry and purge monitoring remain operational choices. |
| LTL-050 | Make errors useful without exposing internals | Partial | Safer job errors include recovery instructions or job IDs. Full metrics, alerts and request correlation remain. |
| LTL-051 | Prove backup and recovery | Fixed | Backup and restore scripts check digests and counts. A disposable PostgreSQL restore succeeded. Production backup cadence and retention still require an operator. |
| LTL-052 | Test the deployed stack in CI | Partial | Added a Compose-based browser workflow and API contract check. Docker, Redis, Celery and pgvector together still need an actual CI run. |
| LTL-053 | Promote real browser journeys to release checks | Fixed | The checked-in Chrome journey covers registration, reload, upload, edit, review, timed recovery, source navigation, reprocessing, download, deletion, failed extraction and diagram practice. |
| LTL-054 | Evaluate learning quality on fixed source packs | Partial | Synthetic course material covers formulae, Unicode, missing evidence and failed extraction. Teacher-reviewed packs and live-model comparisons are pending. |
| LTL-055 | Name progress and correct contrast | Partial | Named progress indicators, contrast changes and focus styles are in place. Complete a two-theme assistive technology audit. |
| LTL-056 | Make the whole study session keyboard usable | Partial | Skip navigation, mobile focus handling and save announcements improved. Audit keyboard-only flows and shortcut preferences. |
| LTL-057 | Preserve reading order and visual content | Partial | DOCX paragraphs and tables follow document order, and PPTX uses slide relationships. OCR region review remains. |
| LTL-058 | Sample the whole recording | Partial | Video frame sampling spans the recording and plain transcripts are editable. Scene detection and timestamped subtitle import remain. |
| LTL-059 | Keep organization labels consistent | Partial | Fixed subject renaming and course consistency on moves. Full tree editing, merge and bulk operations remain. |
| LTL-060 | Make concurrent uploads predictable | Partial | Uploads serialize duplicate checks by owner and normalize tag spelling. Automatic upload idempotency keys and abandoned file cleanup remain. |
| LTL-061 | Make notes editable and recoverable throughout | Partial | Notes support structured edits, a one-step undo during the session and stale-update detection. Durable drafts, anchored highlights and a note trash folder remain. |
| LTL-062 | Make screen, copy and export agree | Partial | Copy and exports include more notebook content. They still use separate renderers and lack an annotation toggle. |
| LTL-063 | Support real coursework notation | Fixed | Study text supports safe Markdown, math, code and scrollable tables. Images in Markdown are suppressed. Source remains editable. |
| LTL-064 | Align quiz choices, saved best and history | Partial | Quiz history, best scores and written answers are surfaced. Deep links to every historic result and rubric grading remain. |
| LTL-065 | Make student decks manageable | Partial | Deck search, editing, deletion, filtering and CSV or HTML export are available. Merge, suspend and restore are pending. |
| LTL-066 | Respect actual availability and local dates | Partial | User time zones and planning capacity are applied. Per-weekday availability and exam date constraints remain. |
| LTL-067 | Connect planning to actual practice | Partial | Practice links, rescheduling, skipping and reopening are available. Smart-plan previews and manual ordering remain. |
| LTL-068 | Explain each metric and make trends comparable | Partial | Progress shows observation counts, unassessed subjects, retry comparisons and chart values. Difficulty filters remain. |
| LTL-069 | Give the first visit a useful outcome | Fixed | A sample lesson gives new users a passage and a recall task before importing their own material. |
| LTL-070 | Show the product working on the landing page | Partial | The landing page demonstrates study from a sample. Deployment-specific limits are shown in the uploader. |
| LTL-071 | Unify lectures and materials | Partial | Materials can archive and restore lectures. Separate Lectures and Materials pages remain. |
| LTL-072 | Lead with today's work | Partial | Dashboard surfaces study actions and recent work. A single consolidated daily plan is pending. |
| LTL-073 | Keep the active lecture and place across tools | Partial | Several cross-tool links carry lecture, quiz and source IDs. Full restoration of tool state on navigation remains. |
| LTL-074 | Put reading and answering before controls | Partial | Chrome checks document width on six mobile routes. Physical keyboard and small-screen interaction testing remain. |
| LTL-075 | Polish labels and visual hierarchy | Partial | Study labels and visual hierarchy improved in selected screens. A complete language and touch-target review remains. |
| LTL-076 | Make maps an actual study tool | Partial | The diagram view supports node movement and a text outline. Saving map edits and image export remain. |
| LTL-077 | Stream large previews | Partial | Authenticated audio and video use range requests. Full synchronization and thumbnail reuse remain. |
| LTL-078 | Paginate other collections too | Partial | Collections support paged requests. The client still assembles multiple pages and some endpoints include full records. |
| LTL-079 | Reduce duplication between frontend and API | Partial | The checked-in OpenAPI contract has a drift check. Client transport types are maintained manually. |
| LTL-080 | Split the largest modules around stable responsibilities | Partial | Separated grading, archive creation, study timing, Markdown, email changes and diagram practice. Larger studios and provider code can be split further. |
| LTL-081 | Use one set of defaults and limits | Partial | Upload capabilities and profile preferences drive more defaults. A single shared schema for every limit is pending. |
| LTL-082 | Document a reproducible environment | Fixed | The root requirements file delegates to the canonical backend pins. Setup, environment precedence, worker and recovery steps are documented. |
| LTL-083 | Check performance in representative conditions | Partial | Synthetic payload budgets and mobile browser checks run locally. Latency percentiles and throttled device benchmarks remain. |
| LTL-084 | Connect mistakes to a second attempt | Partial | Attempt history preserves missed answers and expected answers with another practice path. Delayed transfer questions remain. |
| LTL-085 | Let students correct generated material | Partial | Students can correct the source transcript, notes and cards. A question dispute process with score exclusion remains. |
| LTL-086 | Offer hint-first tutoring | Partial | Hint mode is available with source links. A full guided prediction and follow-up sequence remains. |
| LTL-087 | Measure whether students actually improve | Partial | Students can see a delayed retry comparison using existing scores. No classroom outcome study or additional tracking was introduced. |
| LTL-088 | Pilot exam preparation across a course | Deferred | Course-wide syllabus coverage and mixed exams still need implementation and a representative course for evaluation. |
| LTL-089 | Add offline practice and study-tool exports | Partial | CSV, standalone offline HTML practice and printable note exports are available. Offline reviews do not sync. |
| LTL-090 | Pilot visual recall for diagrams | Partial | Private labels can be positioned, saved and revealed on uploaded images. A saved text prompt accompanies each answer. Embedded PDF and slide masking remain. |
| LTL-091 | Only add sharing with a proven need | Deferred | No sharing was enabled. The review explicitly conditions it on verified demand and a safe sharing scope. |
