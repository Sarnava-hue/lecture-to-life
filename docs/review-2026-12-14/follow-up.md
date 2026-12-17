# Follow-up to the 91-item review

The [first implementation report](implementation.md) records the baseline at `42c4361`. Use its [acceptance criteria](backlog.csv) alongside the evidence below. A passing automated check covers a particular scenario. It does not certify every environment or establish educational outcomes.

## Start here

1. Back up the database and original uploads together before upgrading an existing installation. Run `python -m alembic upgrade head` then `python -m alembic check` from `backend` using the project's Python environment. The latest migration, `f20261217a05`, adds private drafts and review history after the sharing, recall and practice migrations. Restart API and worker together. Downgrading drops the new fields and tables.
2. For a separate local test installation use the [Windows Docker walkthrough](../windows-docker.md). The [original course](../../examples/water-cycle/README.md) includes three lectures, syllabus, labeled diagram, an optional OCR transcript and expected results.
3. For privacy, use local-only processing and review every passage before sharing. Anyone who has a live link can copy its contents.

## Changes verified on 17 December

- **LTL-002, 032 and 085.** Reprocessing a ready lecture in the app creates a private draft. Compare transcripts, choose a summary and map, optionally create a separate notebook or quiz, and select individual cards. Publishing replaces the transcript and search index in the same transaction. Discarding keeps the published version. The server checks ownership, job identity and lecture version. Existing cards, notes, bookmarks and quiz attempts remain available. The [publication tests](../../backend/tests/test_publication.py) cover stale choices, failure and recovery. API integrations must send `reviewChanges: true` to request review on an existing lecture.
- **LTL-065 and 089.** In Organize cards, select identical copies and choose which schedule to keep. Merging combines recorded reviews and bookmarks and permanently removes the extra copies. Different lectures, source revisions, references or card content block the merge. The [history tests](../../backend/tests/test_review_history.py) check conflicts and duplicate deliveries. Existing receipts without a recorded rating remain labeled as earlier reviews. Review history follows the card, including archive visibility and permanent deletion.
- **LTL-042 and 089.** Opt into offline ratings on a private device. Reconnect in Flashcards to upload the pending events in sequence. A conflicting review can be kept as history only or discarded. A second signed-in browser can refresh history after sync. Signing out clears pending ratings. The page must already be loaded for offline practice. A downloaded HTML deck stays independent.
- **LTL-027 through 029, 050 and 052.** Compose waits for a response from the specific Celery worker. The [worker check](../../scripts/verify_worker.py) simulates an expired lease with an unpublished local-only transcript. It delivers the replacement four times and sends the original late through Redis. The PostgreSQL run retained the published text and produced one completed replacement with the expected draft. Run this only against a disposable test stack.
- **LTL-051.** In an isolated PostgreSQL 16 restore from a synthetic course snapshot, the counts matched for four users, six documents, three edited notes, six review events and three attempts. All six restored originals matched their SHA-256 database hashes. Database creation, restore, file copy and verification took 3.13 seconds locally. This small exercise excludes backup time.

## Previously deferred features

**LTL-088, course exams.** Select up to 20 owned ready lectures and enter up to 30 syllabus terms. The coverage view links exact matches to the source and identifies gaps. The builder draws fresh completion questions from matching passages, checks recent prompts, interleaves topics and saves a timed exam. Coverage reflects matching text. It cannot determine whether the lecture fully teaches an objective. A short source can yield fewer questions than requested. Mixed exams are hidden while any contributing source is archived. Permanent deletion of a source deletes its dependent exams, attempts and drafts.

**LTL-091, sharing.** Sharing is opt-in per lecture. Select the summary and/or up to 12 passages, review the snapshot and choose 1, 7 or 30 days. The server checks the preview digest before creating the link. A random secret is in the URL fragment and sent in a POST body. The database stores a digest of the secret. The public reader receives only title, selected text, passage references and revision. Original files, account details, notes, chats, scores and other passages stay outside the response. The selected text itself can contain personal information. Revocation or archiving prevents another fetch. Existing downloads, browser history, screenshots and open copies may persist. Expired links are denied on read and expired records are cleaned up when the owner creates a new link. This exercise tests permission boundaries. It does not measure demand.

## Study workflow changes

| Items | Behavior and evidence |
| --- | --- |
| 1–5, 19, 32, 60, 85 | A legacy upgrade drill checks two owners and two original paths. A repeated upload key returns the accepted job for the same bytes. A changed transcript advances its revision. New notes, cards and questions retain source versions and show stale warnings. Compare earlier versions one at a time, then copy a section into the draft for review. Old items without known versions remain unclassified. |
| 6, 12, 22–24, 64, 84–85 | Runs snapshot the answer key. A missed item can launch a fresh practice question or create a five-minute block linked to the new quiz. History links to saved feedback. Grading supports compatible metric units. A nonmatching written response can be self-reviewed. A disputed question can be corrected between runs. Affected earlier attempts remain readable and are excluded from automatic mastery. |
| 8–9, 42, 65, 89 | Filter by named deck, pause and resume cards, switch shortcuts off and refresh due time. An open study page can queue ratings offline with consent. Event receipts handle redelivery. Version conflicts require review. Sign-out clears the queue. Standalone HTML downloads remain independent copies. |
| 16–17, 35–40, 86 | Tutor chats support rename, archive, restore and deletion within a lecture. Hint and reveal actions and card creation support follow-up. Retrieval recognizes short scientific terms, distributes the 512-section embedding allowance across the source and checks vector model compatibility. Exact source links and supporting text still need reader verification. |
| 43–50, 91 | API responses carry support IDs. Uploads reject oversized declared bodies early. Production checks reject placeholder database passwords, wildcard or insecure origins and disabled rate limits. Celery deployments use Redis budgets for study and authentication. Private export options and expiring passage links keep sharing explicit. |
| 51–54, 79, 82–83 | CI includes the clean upgrade, populated upgrade, API drift and production-browser journey. The latter starts PostgreSQL, Redis, API and Celery on main and pull requests. The sample course doubles as an API fixture. |
| 61–62 | An unsaved draft is scoped to the note and browser tab. Return to Edit to recover it. Note trash supports restore. Preview, clipboard, PDF and DOCX use the same ordered content blocks. The interface excludes personal notes, highlights and annotations by default. Text edited directly into the lecture sections stays in exports. |
| 66–68, 72, 87 | The planner uses local weekdays, zero-minute days off and a pre-exam cutoff. Review a proposed plan before committing. A linked quiz submission or final card review closes the matching pending task. Progress reports paired before/after counts, waiting items and missing repeats separately. |
| 73, 76 | Map positions are scoped to the session, lecture and revision. The outline offers transcript links for exact label matches. JSON and SVG exports include saved positions and source links. |
| 87–90 | Delayed recall compares the first check with the first eligible repeat after 24 hours. Quiz pairs require distinct prompts on the same lecture topic. Visual and text-only label checks are separate, with a hashed item key and correctness stored instead of the typed response. |

### Working with documents, recordings and decks

- **LTL-030 and 058.** Attach an SRT, VTT or plain TXT file to a recording at upload time. This permits audio study when speech recognition is unavailable. The attachment is limited to 8 MB and the configured text limit. It supplies the transcript in place of automatic speech and slide extraction. The lecture retains the original recording and editable text. Generating study materials from that text still follows the account's processing preferences.
- **LTL-049, 059 and 071.** Library has Study and Organize views. Existing links to `/lectures` and `/materials` remain usable. The views share search terms and offer explicit tab storage. Organize shows folder paths, supports nested creation and renaming, and permits deletion only for empty folders without children. Select up to 200 visible materials to move, archive or restore. The server rejects stale selections and checks ownership before changing any item. Batch archive permanently revokes existing reading links even after restoration.
- **LTL-035, 058 and 077.** Import UTF-8 SRT or WebVTT in the transcript editor. A corrected caption retains its start and end when reopened. Select a timestamp in Transcript & Notes to position the private player. The student chooses when to start playback. FFmpeg samples up to 24 frames, combining periodic samples, changes of scene and a closing frame when FFprobe knows the duration. Recognized slide text uses the frame's presentation timestamp and appears in order with speech. The [recording tests](../../backend/tests/test_recording_timeline.py) include a one-hour, one-frame-per-second video with a distinct last slide. The test checks for the image at 59:59. With missing duration information, sampling can run out before the end. Sampling cannot capture every short slide.
- **LTL-057 and 090.** In Preview choose Practice diagrams for PDF pages and embedded PNG or JPEG figures in Word and PowerPoint. Full slide layouts, charts and vector artwork require PDF export. Labels and recall checks are scoped to a single page or figure. [Format tests](../../backend/tests/test_document_practice.py) check ownership, stale writes, answer checks and bounded rendering. The original file stays unchanged.
- **LTL-065.** Organize cards shows the current lecture and deck, including suspended cards. Select up to 500 to move into a new or existing deck, suspend or resume. Repeated prompts are grouped for manual comparison. Extra copies can be suspended without deleting their individual schedules. The operation rejects stale versions and unavailable cards before saving any changes. Sync pending reviews before moving cards.
- **LTL-068.** In Progress filter the last 20 counted scores by quiz difficulty or first counted attempt. A first attempt outside that window still makes the next one a retry. The filter changes the chart and its readable values together. The overall statistics remain unchanged.

### Uploads, summaries and API compatibility

- LTL-018, 025 and 026 release transfer slots after the server accepts each upload. The workspace checks unfinished jobs after navigation or reload using only lecture IDs and timestamps in tab storage. Closing the tab ends these notifications. The library retains server status.
- LTL-005, 019, 032 and 079 generate TypeScript enums from OpenAPI, check agreement between note and summary preferences, tag output with the generation version and source revision, and merge concurrent summary changes under a row lock. CI checks both generated files.
- LTL-039, 040 and 052 test PostgreSQL with and without the vector extension. The [vector check](../../scripts/verify_vector.py) also tries a retired model, incompatible dimensions and an invalid historical vector, then writes a tutor response and rolls back the synthetic data.

### Subject changes

In Library → Organize, open Subjects, Courses & Folders. Select a subject to rename it or merge it into another subject. A merge moves courses, folders and linked lectures, including archived ones. The destination retains its name, color and description. The old subject is removed after confirmation. If either name has changed since selection, the operation stops. Removing a subject via the API detaches its courses and folders and assigns linked files to General. The [organization tests](../../backend/tests/test_organization_and_materials.py) cover stale names, ownership and preservation of those links.

## Reproducible evidence

On 17 December the Windows run passed 89 backend tests and 34 frontend tests, Ruff, ESLint, TypeScript and a production build. The backend emitted one Starlette test-client deprecation warning. Both a production build with automated accessibility scans and the development client completed the Chrome study journey using Docker Desktop, PostgreSQL, Redis and Celery. Two offline ratings on distinct cards appeared once each alongside the online rating in another authenticated session. The demo database upgraded from `f20261215a04` to `f20261217a05` with no schema drift.

The [mobile dashboard check](../../scripts/study-performance.cjs) runs three signed-in loads with a fresh account, disabled HTTP cache, 375 × 812 viewport, 3× CPU slowdown, 80 ms latency and 10 Mbps download. The table shows local medians on 17 December. CI allows extra time for shared runners. The menu time includes automation overhead. Layout shift sums shifts without recent input until the network settles.

| LTL-083 metric | Local median | CI ceiling |
| --- | ---: | ---: |
| Navigation to visible sample action | 1,565 ms | 6,000 ms |
| Open mobile menu | 202 ms | 1,000 ms |
| Transferred bytes through network idle | 526,116 | 1,100,000 |
| Sum of unexpected layout shifts | 0.079 | 0.20 |

One unthrottled upload per synthetic fixture took 2.57 s for text, 2.49 s for PDF and 2.43 s for captioned WAV to display the study link. An unreadable PNG displayed Retry after 2.47 s. These times include UI polling. The browser check logs each result and allows up to 60 seconds for each fixture. These are individual local observations and cannot predict throughput on a campus network.

On 16 December the local run passed 84 backend tests, 32 frontend tests, Ruff, ESLint, TypeScript, the production build and the Alembic schema check. The backend run emitted a Starlette test-client deprecation warning. The Chrome journey checked a synthetic account, keyboard interactions, 375-pixel layout and automated accessibility rules on six routes in both light and dark themes. It also tested scoped diagram labels, deck moves, nested folders, archiving, restoration and caption-based seeking. Local Chrome used the background worker. See [GitHub Actions](https://github.com/Sarnava-hue/lecture-to-life/actions) for the separate Docker and Celery runs.

The [four-format test](../../backend/tests/test_course_formats.py) uses the same three facts in a text file, a three-page PDF, an interleaved Word table and a minimal slide package with reordered slides. For each format, the test checked all three source terms in order, matched all three tutor quotes to the extracted segments, confirmed abstention on one missing term and checked distinct question stems, option uniqueness, answer-key alignment and scoring of the first option. This is a deterministic local check with synthetic material. It does not establish the quality of a live provider.


- From `backend`, run `python -m pytest -q`. The [course tests](../../backend/tests/test_course_workflows.py) cover ownership, privacy, removal, duplicate reviews, changed grades, mixed exams, task capacity, thread lifecycle and timed follow-up. The SMTP test uses a loopback inbox.
- From `frontend`, run `npm run typecheck`, `npm run lint`, `npm test` and `npm run build`. The [browser script](../../scripts/study-smoke.cjs) uses a disposable account. Run only on an isolated local installation. The [workflow](../../.github/workflows/study-journey.yml) supplies the tools.
- With `DATABASE_URL` set to an empty disposable PostgreSQL database whose name ends in `_legacy_ci`, run `python ../scripts/verify_legacy.py` from `backend`. It refuses a populated database. The local PostgreSQL 18.6 run preserved both owners, paths, titles and text and found no schema drift.

| Chunks | Exact top hits | Unrelated hits | p95 latency | Peak Python allocations during queries |
| ---: | ---: | ---: | ---: | ---: |
| 100 | 20/20 | 0 | 8.0 ms | 350 KiB |
| 1,000 | 20/20 | 0 | 11.2 ms | 235 KiB |
| 10,000 | 20/20 | 0 | 36.1 ms | 233 KiB |

The benchmark uses distinct synthetic identifiers and one absent term at each size, local lexical search, no cloud provider, and no competing students. It does not measure database memory, semantic retrieval quality or production capacity.

## Limits of verification

The original report remains the record for items outside this change set. A real classroom study, assistive technology and physical-device checks, cloud-model quality, provider deletion, real mail deliverability, converter isolation, abrupt termination across multiple worker hosts and production load remain unverified. A real deployment still needs operator decisions on credentials, backup retention, alerts and access. These synthetic results cannot establish that all 91 acceptance criteria passed.
