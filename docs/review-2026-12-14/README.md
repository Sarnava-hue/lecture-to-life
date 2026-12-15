# Lecture to Life · Project review

14 December 2026  ·  `e4af00e`  ·  [Interactive report](index.html)  ·  [CSV backlog](backlog.csv)

**91 improvements** across the product, frontend, backend and delivery pipeline. Seven release blockers were reproduced. All 59 existing tests passed.

## Protect the student's work first

I would keep Lecture to Life in a controlled pilot until the first seven issues are fixed. The app already supports the whole sequence from uploading a lecture to revising it. The weakest points are the transitions. Refreshing a page can interrupt study, regeneration can erase work, and a grade can turn into a misleading recommendation.

Keep the current FastAPI, Next.js, PostgreSQL and worker structure. The project already has ownership checks, tracked sessions, an upload pipeline, structured AI outputs, source references, server-side scheduling, tests and an API contract. The current runtime schema matches the checked-in OpenAPI export across all 52 paths. The fastest improvement is to make those pieces agree about the same student, source, attempt and result.

Immediate containment for a live pilot would be to back up the database and files, restrict destructive reprocessing, pin note edits to one ID and suspend automatic credit for unvalidated written answers. Repair old preference values and review previously affected records before trusting accumulated analytics. Historical data recovery depends on available backups. The local experiments do not establish that any real student lost work.

## Seven release blockers

These are the checks I would require before inviting more students. The backlog gives code locations and a regression test for each one.

### LTL-001 · Make a clean install possible

Alembic stopped at the missing documents_owner_id_fkey on fresh PostgreSQL 18. Compose runs migrations before starting the API. Resolve the actual legacy FK name. Backfill ownership, storage and file metadata before enforcing required fields. Preserve existing rows and test the reverse path if supported.

**Verify** — Upgrade an empty DB and a seeded legacy DB to head. Check all owners and file paths, then run alembic check.

[backend/alembic/versions/805211b865f1_add_document_ownership_fields.py · 24-41](../../backend/alembic/versions/805211b865f1_add_document_ownership_fields.py#L24)

### LTL-002 · Preserve work on reprocess

A reprocess replaced all four cards with three defaults, removed a custom quiz and attempt, and replaced edited title and summary. Temporarily restrict destructive refresh. Tag generated artifacts by revision and origin. Generate a draft, show changes and publish atomically. Keep manual work, prior attempts, edited fields and schedules.

**Verify** — Reprocess twice, including a failed run. Original card IDs, bookmarks, reviews, edits and attempt history remain accessible.

[backend/app/services/lecture_processor.py · 189-236,282-306](../../backend/app/services/lecture_processor.py#L189)

### LTL-003 · Bind the editor to its original note

Filtering out note A while editing selected B but kept A's draft. Save wrote A into B. Persist an editingNoteId with the draft. Keep the editor pinned when search results change. Ask before discarding unsaved changes.

**Verify** — Search, clear, switch and delete during editing. A draft can only update its own ID.

[frontend/app/(workspace)/notes/page.tsx · 158-171,195-210](../../frontend/app/(workspace)/notes/page.tsx#L158)

### LTL-004 · Keep authenticated pages open on reload

A signed-in dashboard reload routed to login while profile and dashboard returned 200. A deep link lost lectureId. Use an explicit session-loading state. Redirect only after the browser session is resolved. Preserve safe path, query and fragment through login.

**Verify** — Direct entry, refresh, new tab and expired-session recovery return to the chosen lecture with no redirect flash.

[frontend/components/layout/WorkspaceShell.tsx · 31-43](../../frontend/components/layout/WorkspaceShell.tsx#L31)

### LTL-005 · Unify explanation levels and repair old data

University Exam saves in settings. After an upload, notes and default detailed summary returned 500 because study schemas require University. Choose a stable enum separate from the display label. Normalize old profiles, note rows and cached variants. Generate matching client types.

**Verify** — Round-trip every setting through upload, note list, export and summary, including previously stored values.

[backend/app/schemas/auth.py · 10-15](../../backend/app/schemas/auth.py#L10)

### LTL-006 · Stop giving credit for fragments

Three one-letter responses received 100 percent on a three-question short-answer exam. Substring and token overlap rules also miss negation. Use accepted variants for blanks, normalized units and tolerances for numbers, and concept rubrics with self-review for uncertain free text. Remove suspect results from mastery calculations.

**Verify** — A single letter, negation and unrelated word salad fail. Equivalent correct answers pass or receive review status with an explanation.

[backend/app/api/quizzes.py · 52-86](../../backend/app/api/quizzes.py#L52)

### LTL-007 · Keep diagnostics out of study material

Without transcription, a WAV was marked ready and generated a flashcard about setting up transcription. Image and legacy PPT fallbacks also return setup text. Model stored, partial, needs transcription, unsupported and ready separately. Keep diagnostics outside segments. Allow replacement transcripts and retry only the missing stage.

**Verify** — Silent audio and blank scans produce zero synthetic study items, zero searchable instructions and a specific recovery action.

[backend/app/services/extraction_service.py · 395-409,437-450,730-753](../../backend/app/services/extraction_service.py#L395)

![The editor shows the audio note with an osmosis draft](evidence/edit.png)

*During editing, filtering the list changed the save destination to the audio note. The title, summary and personal draft still belonged to the osmosis note.*

## What an excellent study session would feel like

Imagine uploading a water-cycle lecture before a test. The first screen says what was actually read, offers a short explanation and asks a question. The student confuses evaporation with condensation. The app opens the two sentences that distinguish them, gives a hint and asks a different question about droplets on a cold glass. Tomorrow it checks the same idea in a new setting. That improvement, along with the original evidence, becomes the progress report.

Make that sequence the main product. Today shows one next action, its reason and expected duration. Library combines file management and study sessions. A lecture keeps its place across source, notes, practice and tutor. A mistake notebook holds unresolved concepts. Progress explains what changed and why. Tools can remain accessible individually, with a shared lecture and source selection.

For a first-time student, replace eight zero metrics with a two-minute sample and an upload action. For returning students, prioritize due work and the next assessment. The most valuable new feature would be the mistake notebook with exact sources and delayed retesting. I would postpone broad sharing, additional AI output formats, gamification and a stack rewrite.

## A practical order of work

01   Stabilize the release. Start with LTL-001–007 and add LTL-052–053 alongside them. Use a temporary database and production browser build. Take a backup before migrating old data. Do not remove the reprocessing restriction until its preservation test passes.

02   Make feedback reliable. Fix LTL-008–012, 018, 022–024 and 029. Use one authoritative result for due status, grading, completion and analytics. Treat unassessed, uncertain and incorrect as different states. Recovery, data retention and production configuration in LTL-042–051 are parallel prerequisites for a public rollout.

03   Earn trust in study material. Tackle LTL-014–017, 019, 030–038 and 054. Store a stable source ID, revision, position and quote with each claim. Have an educator score the same source packs across providers and fallbacks. Do not call an artifact grounded unless its evidence resolves.

04   Make the app work for a semester. Address LTL-013, 020–021, 025–028, 039–041, 055–056 and 077–078. Measure list size and job recovery before adding more infrastructure. Use a learner's time zone and actual study budget.

05   Test the experience with students. Prototype LTL-069, 071–074 and 084 before expanding optional features. Observe five students importing a real course, checking an answer and returning the next day. Record where they hesitate and which wrong answers they can correct without help. Five is a proposed usability round, not a statistical claim.

## The changes that connect the fixes

Give each lecture a published revision. A processing job writes a candidate revision containing ordered segments, search chunks and suggested study material. Only a validated candidate becomes current. Keep manual notes, bookmarks and card histories independent of generated drafts. An attempt references the quiz version the learner actually saw.

Connect each question, flashcard and note section to a source segment and a concept. Save immutable answer and review events with a unique action ID. Derive current mastery and recommendations from those events. Maintain a separate processing log. A re-run of a worker should never create a learning event.

Use one time budget across provider attempts, retrieval and the client. Record why generation fell back. Do not hold a database transaction open during long provider calls. Keep evidence, attempts and personal edits durable even if the optional AI service is unavailable.

## How to tell if the product teaches better

Primary learning measure — Of concepts first answered incorrectly and retested on a different question 2–7 days later, what share are correct on the first try? Report the number eligible, retest participation and question difficulty alongside it. Repeating a memorized question does not establish transfer.

Product measures — Time to first sourced practice answer, share of first sessions reaching that answer, successful return to a due review, proportion of cited answers a student can verify, and corrections per 100 generated items. Separate fallback and model-generated results.

Engineering measures — Lost or misdirected edits, false ready states, duplicate study events, failed installs, job age and terminal outcome, latency by file type and duration, response bytes, cost per completed study pack and per helpful tutor reply. Start with a measured baseline. Zero lost edits and zero false completions are proposed release gates.

AI evaluation — Start with six packs covering clean notes, a scanned handout, a reordered slide deck, a lecture recording, multilingual content and a quantitative derivation. Label ten questions per pack with evidence, including absent facts and plausible distractors. Score retrieval separately from answer correctness, exact citation support, refusals, grading and section coverage. Compare versions blindly and track disagreements.

## How this was verified

Reviewed the local main branch at e4af00e on 14 December 2026. The repository had 187 tracked files at the start. I examined the main implementation paths, schemas, migrations, tests, documentation, workflows and deployment definitions. The review is a snapshot, not a claim that all possible runtime states were tested.

Passed locally — Ruff, 37 pytest tests with one Starlette/AnyIO deprecation warning, frontend lint, type generation and TypeScript, 22 Vitest tests in 10 files, and production Next.js builds. The schema from the running API equaled docs/openapi.json. The final build used the project's normal frontend environment.

Failed locally — A fresh PostgreSQL 18 migration stopped at 805211b865f1 line 33. In a temporary copy only, using fk_documents_owner_id_users instead of documents_owner_id_fkey allowed upgrade to head and alembic check to pass. This experiment proves a clean-install path, not a safe migration for populated legacy databases. Lines 24–41 still require care. CI uses PostgreSQL 16, which I did not run.

Browser and API — Used separate disposable PostgreSQL tables created from current ORM metadata after the clean migration failed. Tested a production Next.js build, real FastAPI, Chrome, synthetic accounts, registration, login and reload, upload, lecture detail, note editing, due cards, scoring, planning, retrieval, PDF export and reprocessing. Browser layouts included 1366 × 850 and 375 × 812. Mobile checks used browser emulation. An accelerated test returned processing for all 45 polls. A direct worker invocation covered a missing file.

Scale — A synthetic account had 55 ready documents, each with 100 roughly 1,000-character segments, and 5,500 chunks without embeddings. The default list returned 50 entries and 5,367,096 body bytes. Dashboard returned 538,192 bytes and 100 percent progress without study activity. Server search found an omitted item. These are local response sizes, not production latency benchmarks.

Limits — No student files or live model calls were needed. No provider accuracy, cost, live SMTP delivery, real Celery broker, pgvector query plan, Docker stack, cloud deployment, production traffic, remote CI results or populated legacy migration was verified. The PostgreSQL instance lacked pgvector and Docker was unavailable. Automated accessibility flags need manual confirmation. This review changed no application code, migrations or configuration.

## Working through the backlog

Tested means I observed the behavior locally. Simulated means I controlled an input to exercise a specific state. Code means I identified the behavior or risk from source inspection. Proposal means the value should be validated with learners or the team. A source location is the main starting point, including for proposals. P0 blocks wider release. P1 addresses reliability and readiness. P2 improves the experience or maintainability. P3 is an experiment. S, M and L are relative engineering sizes for a localized change, a coordinated change and a larger design or migration. They are not time estimates.

The [CSV](backlog.csv) includes the full finding, change and acceptance test for each item. The [interactive report](index.html) lets you filter by priority, effort, evidence and area, and inspect eight screenshots from the synthetic accounts.

### P0

| ID | Improvement | Area | Evidence | Size |
|---|---|---|---|---|
| [LTL-001](index.html#LTL-001) | Make a clean install possible | Database | Tested | M |
| [LTL-002](index.html#LTL-002) | Preserve work on reprocess | Processing | Tested | L |
| [LTL-003](index.html#LTL-003) | Bind the editor to its original note | Notes | Tested | S |
| [LTL-004](index.html#LTL-004) | Keep authenticated pages open on reload | Session | Tested | M |
| [LTL-005](index.html#LTL-005) | Unify explanation levels and repair old data | Settings | Tested | S |
| [LTL-006](index.html#LTL-006) | Stop giving credit for fragments | Assessment | Tested | M |
| [LTL-007](index.html#LTL-007) | Keep diagnostics out of study material | Processing | Tested | M |

### P1

| ID | Improvement | Area | Evidence | Size |
|---|---|---|---|---|
| [LTL-008](index.html#LTL-008) | Review every card in the selected queue | Flashcards | Tested | M |
| [LTL-009](index.html#LTL-009) | Use one definition of known and due | Flashcards | Tested | S |
| [LTL-010](index.html#LTL-010) | Measure active study independently of processing | Progress | Tested | M |
| [LTL-011](index.html#LTL-011) | Make completion reversible | Planner | Tested | S |
| [LTL-012](index.html#LTL-012) | Retire stale weak topics | Progress | Tested | M |
| [LTL-013](index.html#LTL-013) | Find lectures beyond the first 50 | Library | Tested | M |
| [LTL-014](index.html#LTL-014) | Handle duplicate titles in every script | Library | Tested | S |
| [LTL-015](index.html#LTL-015) | Preserve mathematical and multilingual text | Exports | Tested | M |
| [LTL-016](index.html#LTL-016) | Index the end of every lecture | Tutor | Tested | M |
| [LTL-017](index.html#LTL-017) | Cite supporting passages only | Tutor | Tested | M |
| [LTL-018](index.html#LTL-018) | Report success only on ready | Processing | Simulated | S |
| [LTL-019](index.html#LTL-019) | Respect the requested explanation level | Summaries | Tested | S |
| [LTL-020](index.html#LTL-020) | Slim down lists and the dashboard | Performance | Tested | M |
| [LTL-021](index.html#LTL-021) | Fetch shared data once | Performance | Tested | M |
| [LTL-022](index.html#LTL-022) | Give timed attempts a reliable lifecycle | Assessment | Code | L |
| [LTL-023](index.html#LTL-023) | Make fallback practice worth doing | Assessment | Code | M |
| [LTL-024](index.html#LTL-024) | Validate generated quiz semantics | Assessment | Code | M |
| [LTL-025](index.html#LTL-025) | Separate transfer from processing and retries | Processing | Code | M |
| [LTL-026](index.html#LTL-026) | Keep job status current everywhere | Processing | Code | M |
| [LTL-027](index.html#LTL-027) | Make redelivery and parallel requests safe | Processing | Code | L |
| [LTL-028](index.html#LTL-028) | Recover stranded work | Processing | Code | M |
| [LTL-029](index.html#LTL-029) | Report the actual worker outcome | Processing | Tested | S |
| [LTL-030](index.html#LTL-030) | Match supported uploads to available tools | Processing | Code | M |
| [LTL-031](index.html#LTL-031) | Cover more than the opening pages | Generation | Code | L |
| [LTL-032](index.html#LTL-032) | Label how every artifact was made | Generation | Code | M |
| [LTL-033](index.html#LTL-033) | Control response time and cost | Generation | Code | M |
| [LTL-034](index.html#LTL-034) | Apply readiness and target rules consistently | Generation | Code | S |
| [LTL-035](index.html#LTL-035) | Open the exact source | Tutor | Code | M |
| [LTL-036](index.html#LTL-036) | Make New Chat and follow-ups work together | Tutor | Code | M |
| [LTL-037](index.html#LTL-037) | Remove demo assumptions about lecture IDs | Tutor | Code | S |
| [LTL-038](index.html#LTL-038) | Support short, multilingual and overview questions | Tutor | Code | M |
| [LTL-039](index.html#LTL-039) | Bound retrieval before ranking | Performance | Code | L |
| [LTL-040](index.html#LTL-040) | Make vector fallback transaction-safe | Database | Code | M |
| [LTL-041](index.html#LTL-041) | Reduce analytics queries and memory | Performance | Code | M |
| [LTL-042](index.html#LTL-042) | Keep persistent sessions out of browser storage | Session | Code | M |
| [LTL-043](index.html#LTL-043) | Make account changes consistent under concurrency | Session | Code | M |
| [LTL-044](index.html#LTL-044) | Ensure recovery mail is actually delivered | Session | Code | M |
| [LTL-045](index.html#LTL-045) | Separate local and production settings | Operations | Code | S |
| [LTL-046](index.html#LTL-046) | Budget expensive work | Operations | Code | M |
| [LTL-047](index.html#LTL-047) | Limit upload processing resources | Operations | Code | M |
| [LTL-048](index.html#LTL-048) | Make external processing and deletion transparent | Privacy | Code | M |
| [LTL-049](index.html#LTL-049) | Define deletion, recovery and portability | Privacy | Code | L |
| [LTL-050](index.html#LTL-050) | Make errors useful without exposing internals | Operations | Code | M |
| [LTL-051](index.html#LTL-051) | Prove backup and recovery | Operations | Proposal | M |
| [LTL-052](index.html#LTL-052) | Test the deployed stack in CI | Quality | Code | M |
| [LTL-053](index.html#LTL-053) | Promote real browser journeys to release checks | Quality | Code | M |
| [LTL-054](index.html#LTL-054) | Evaluate learning quality on fixed source packs | Quality | Proposal | M |
| [LTL-055](index.html#LTL-055) | Name progress and correct contrast | Accessibility | Tested | S |

### P2

| ID | Improvement | Area | Evidence | Size |
|---|---|---|---|---|
| [LTL-056](index.html#LTL-056) | Make the whole study session keyboard usable | Accessibility | Code | M |
| [LTL-057](index.html#LTL-057) | Preserve reading order and visual content | Extraction | Code | M |
| [LTL-058](index.html#LTL-058) | Sample the whole recording | Extraction | Code | L |
| [LTL-059](index.html#LTL-059) | Keep organization labels consistent | Library | Code | M |
| [LTL-060](index.html#LTL-060) | Make concurrent uploads predictable | Library | Code | M |
| [LTL-061](index.html#LTL-061) | Make notes editable and recoverable throughout | Notes | Code | M |
| [LTL-062](index.html#LTL-062) | Make screen, copy and export agree | Notes | Code | S |
| [LTL-063](index.html#LTL-063) | Support real coursework notation | Notes | Proposal | M |
| [LTL-064](index.html#LTL-064) | Align quiz choices, saved best and history | Assessment | Code | S |
| [LTL-065](index.html#LTL-065) | Make student decks manageable | Flashcards | Code | M |
| [LTL-066](index.html#LTL-066) | Respect actual availability and local dates | Planner | Code | M |
| [LTL-067](index.html#LTL-067) | Connect planning to actual practice | Planner | Code | M |
| [LTL-068](index.html#LTL-068) | Explain each metric and make trends comparable | Progress | Code | M |
| [LTL-069](index.html#LTL-069) | Give the first visit a useful outcome | Onboarding | Proposal | M |
| [LTL-070](index.html#LTL-070) | Show the product working on the landing page | Onboarding | Proposal | S |
| [LTL-071](index.html#LTL-071) | Unify lectures and materials | Navigation | Proposal | M |
| [LTL-072](index.html#LTL-072) | Lead with today's work | Navigation | Proposal | M |
| [LTL-073](index.html#LTL-073) | Keep the active lecture and place across tools | Navigation | Proposal | M |
| [LTL-074](index.html#LTL-074) | Put reading and answering before controls | Mobile | Tested | M |
| [LTL-075](index.html#LTL-075) | Polish labels and visual hierarchy | Mobile | Tested | S |
| [LTL-076](index.html#LTL-076) | Make maps an actual study tool | Maps | Code | M |
| [LTL-077](index.html#LTL-077) | Stream large previews | Library | Code | M |
| [LTL-078](index.html#LTL-078) | Paginate other collections too | Performance | Code | M |
| [LTL-079](index.html#LTL-079) | Reduce duplication between frontend and API | Engineering | Code | M |
| [LTL-080](index.html#LTL-080) | Split the largest modules around stable responsibilities | Engineering | Code | M |
| [LTL-081](index.html#LTL-081) | Use one set of defaults and limits | Engineering | Code | S |
| [LTL-082](index.html#LTL-082) | Document a reproducible environment | Engineering | Code | S |
| [LTL-083](index.html#LTL-083) | Check performance in representative conditions | Engineering | Proposal | M |
| [LTL-084](index.html#LTL-084) | Connect mistakes to a second attempt | Learning | Proposal | L |
| [LTL-085](index.html#LTL-085) | Let students correct generated material | Learning | Proposal | M |
| [LTL-086](index.html#LTL-086) | Offer hint-first tutoring | Learning | Proposal | M |
| [LTL-087](index.html#LTL-087) | Measure whether students actually improve | Learning | Proposal | M |

### P3

| ID | Improvement | Area | Evidence | Size |
|---|---|---|---|---|
| [LTL-088](index.html#LTL-088) | Pilot exam preparation across a course | Learning | Proposal | L |
| [LTL-089](index.html#LTL-089) | Add offline practice and study-tool exports | Portability | Proposal | L |
| [LTL-090](index.html#LTL-090) | Pilot visual recall for diagrams | Learning | Proposal | M |
| [LTL-091](index.html#LTL-091) | Only add sharing with a proven need | Sharing | Proposal | L |

## Reference guidance

The local findings come from the repository and experiments. The recommendations on session handling, recovery, uploads and accessibility draw on [OWASP · Session storage and rotation](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html), [OWASP · Password recovery](https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html), [OWASP · Upload and processing limits](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html), [W3C · Accessibility checks](https://www.w3.org/WAI/WCAG22/quickref/).
