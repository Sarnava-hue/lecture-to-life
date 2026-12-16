from pathlib import Path

PACK = Path(__file__).resolve().parents[2] / "examples" / "water-cycle"
API = "/api/v1"


def upload(client, headers, name="01", key=""):
    source = next(PACK.glob(name + "*"))
    result = client.post(
        API + "/lectures/upload",
        headers=headers,
        data={"upload_key": key or "test-key-" + name},
        files={
            "file": (
                source.name,
                source.read_bytes(),
                "image/png" if name == "basin.png" else "text/plain",
            )
        },
    )
    assert result.is_success, result.text
    return result.json()["lecture_id"]


def test_course_coverage_fresh_questions_and_scope(client, auth_headers, second_user_headers):
    ids = [upload(client, auth_headers, prefix) for prefix in ("01", "02", "03")]
    assert upload(client, auth_headers) == ids[0]
    plan = {
        "lectureIds": ids,
        "objectives": (PACK / "syllabus.txt").read_text().splitlines(),
        "count": 6,
    }
    url = API + "/course-exams"
    assert client.post(url, json=plan, headers=second_user_headers).status_code == 404
    coverage = client.post(url + "/coverage", json=plan, headers=auth_headers).json()
    assert all(c["passages"] for c in coverage[:-1])
    assert coverage[-1] == {"objective": "glaciers", "passages": []}
    exams = [
        client.post(url, json=plan, headers=auth_headers).json()["questions"] for _ in range(2)
    ]
    assert len(exams[0]) == 6
    assert {q["sourceDocumentId"] for q in exams[0]} == set(ids)
    assert {q["question"] for q in exams[0]}.isdisjoint(q["question"] for q in exams[1])

    def mixed():
        return [
            q
            for q in client.get(API + "/quizzes", headers=auth_headers).json()
            if q["title"] == "Course mock exam"
        ]

    assert len(mixed()) == 2
    path = API + "/lectures/" + ids[-1]
    assert client.patch(path, headers=auth_headers, json={"isArchived": True}).is_success
    assert not mixed()
    assert client.patch(path, headers=auth_headers, json={"isArchived": False}).is_success
    assert len(mixed()) == 2
    assert client.delete(path, headers=auth_headers).is_success
    assert not mixed()


def test_share_preview_binding_revocation_and_scope(client, auth_headers, second_user_headers):
    selection = {"lectureId": upload(client, auth_headers), "summary": True}
    url = API + "/shares"
    assert (
        client.post(url + "/preview", json=selection, headers=second_user_headers).status_code
        == 404
    )
    preview = client.post(url + "/preview", json=selection, headers=auth_headers).json()
    assert (
        client.post(
            url, json=dict(selection, previewHash="a" * 64), headers=auth_headers
        ).status_code
        == 409
    )
    share = client.post(
        url, json=dict(selection, previewHash=preview["previewHash"]), headers=auth_headers
    ).json()
    assert share["token"] not in client.get(url, headers=auth_headers).text
    access = {"token": share["token"]}
    response = client.post(url + "/view", json=access)
    assert response.headers["Cache-Control"] == "no-store"
    assert response.json() == preview["content"]
    assert set(response.json()) == {"summary", "title", "passages", "revision"}
    link = f"{url}/{share['id']}"
    assert client.delete(link, headers=second_user_headers).status_code == 404
    assert client.delete(link, headers=auth_headers).status_code == 204
    assert client.post(url + "/view", json=access).status_code == 404


def test_library_changes_are_atomic_and_archive_revokes_shares(client, auth_headers, second_user_headers):
    ids = [upload(client, auth_headers, name) for name in ["01", "02"]]
    library = API + "/lectures"
    batch = library + "/library/batch"
    folders = API + "/folders"
    parent = client.post(folders, headers=auth_headers, json={"name": "Science"}).json()["id"]
    child = client.post(folders, headers=auth_headers, json={
        "name": "Water", "parentId": parent,
    }).json()["id"]
    assert client.delete(folders + "/" + parent, headers=auth_headers).status_code == 409

    def versions():
        rows = client.get(library + "?include_archived=true", headers=auth_headers).json()
        return {row["id"]: row["updatedAt"] for row in rows}

    initial = versions()
    move = {"action": "move", "versions": initial, "folderId": child}
    assert client.post(batch, headers=second_user_headers, json=move).status_code == 404
    wrong = {**move, "versions": {**initial, ids[0]: "old"}}
    assert client.post(batch, headers=auth_headers, json=wrong).status_code == 409
    assert initial == versions()
    assert client.post(batch, headers=auth_headers, json=move).status_code == 204
    assert client.delete(folders + "/" + child, headers=auth_headers).status_code == 409
    assert all(row["folderId"] == child for row in client.get(library, headers=auth_headers).json())
    shares = API + "/shares"
    chosen = {"lectureId": ids[0], "summary": True}
    digest = client.post(shares + "/preview", headers=auth_headers, json=chosen).json()["previewHash"]
    token = client.post(shares, headers=auth_headers, json={**chosen, "previewHash": digest}).json()["token"]
    for action, count in [("archive", 0), ("restore", 2)]:
        request = {"action": action, "versions": versions()}
        assert client.post(batch, headers=auth_headers, json=request).status_code == 204
        assert len(client.get(library, headers=auth_headers).json()) == count
        assert client.post(shares + "/view", json={"token": token}).status_code == 404
    release = {**move, "folderId": None, "versions": versions()}
    assert client.post(batch, headers=auth_headers, json=release).status_code == 204
    assert client.delete(folders + "/" + child, headers=auth_headers).status_code == 204


def test_reviews_and_note_trash(client, auth_headers, second_user_headers):
    lid = upload(client, auth_headers)
    cards = API + "/flashcards"
    url = cards + "/" + client.get(cards, headers=auth_headers).json()[0]["id"]
    event = {"rating": "good", "eventId": "my-unique-event"}
    patch = client.patch(url, headers=auth_headers, json={"deck": "Geography", "suspended": True})
    assert patch.json()["deck"] == "Geography"
    assert client.post(url + "/review", json=event, headers=auth_headers).status_code == 409
    version = client.patch(url, headers=auth_headers, json={"suspended": False}).json()["updatedAt"]
    event["expectedUpdate"] = version
    first = client.post(url + "/review", json=event, headers=auth_headers)
    assert first.is_success, first.text
    assert client.post(url + "/review", json=event, headers=auth_headers).json() == first.json()
    assert client.post(url + "/review", json=event, headers=second_user_headers).status_code == 404
    notes = API + "/notes"
    note = client.post(notes + "/generate", headers=auth_headers, json={"lectureId": lid}).json()
    path = notes + "/" + note["id"]
    assert client.patch(
        path, headers=auth_headers, json={"customMarkdown": "private memo"}
    ).is_success
    assert "private memo" not in client.get(path + "/markdown", headers=auth_headers).text
    assert (
        "private memo"
        in client.get(path + "/markdown?include_personal=true", headers=auth_headers).text
    )
    assert client.delete(path, headers=auth_headers).status_code == 204
    assert client.get(path, headers=auth_headers).status_code == 404
    assert client.get(notes + "/trash/list", headers=second_user_headers).json() == []
    assert client.post(path + "/restore", headers=second_user_headers).status_code == 404
    assert client.post(path + "/restore", headers=auth_headers).json()["title"] == note["title"]


def test_organize_cards_is_atomic_and_preserves_history(client, auth_headers, second_user_headers):
    upload(client, auth_headers)
    root = API + "/flashcards"
    first, second = client.get(root, headers=auth_headers).json()[:2]
    one, two = root + "/" + first["id"], root + "/" + second["id"]
    reviewed = client.post(one + "/review", headers=auth_headers, json={"rating": "good"}).json()
    paused = client.patch(two, headers=auth_headers, json={"suspended": True}).json()
    url = root + "/decks/organize"
    versions = {c["id"]: c["updatedAt"] for c in [reviewed, second]}
    move = {"action": "move", "destination": "  Revision  ", "versions": versions}
    assert client.post(url, json=move, headers=second_user_headers).status_code == 404
    assert client.post(url, json=move, headers=auth_headers).status_code == 409
    assert client.get(root, headers=auth_headers).json()[0] == reviewed
    versions[second["id"]] = paused["updatedAt"]
    assert client.post(url, headers=auth_headers, json={**move, "destination": " "}).status_code == 422
    result = client.post(url, headers=auth_headers, json=move)
    assert result.is_success, result.text
    moved = client.get(root, headers=auth_headers).json()[:2]
    for card, original in zip(moved, [reviewed, paused], strict=True):
        assert card == {**original, "updatedAt": result.json()[card["id"]], "deck": "Revision"}
    stale = {"deck": "Old", "expectedUpdate": reviewed["updatedAt"]}
    assert client.patch(one, headers=auth_headers, json=stale).status_code == 409
    for action in ["suspend", "resume"]:
        body = {"versions": result.json(), "action": action}
        result = client.post(url, headers=auth_headers, json=body)
        assert result.is_success
        for card in client.get(root, headers=auth_headers).json()[:2]:
            assert card["suspended"] == (action == "suspend")


def test_tutor_thread_management(client, auth_headers, second_user_headers):
    url = API + "/tutor"
    ask = {
        "threadId": "my-thread",
        "lectureId": upload(client, auth_headers),
        "question": "What is evaporation?",
    }
    result = client.post(url + "/ask", headers=auth_headers, json=ask)
    assert result.is_success, result.text
    threads = url + "/threads?lecture_id=" + ask["lectureId"]
    thread = url + "/threads/my-thread?lecture_id=" + ask["lectureId"]
    assert client.delete(thread, headers=second_user_headers).status_code == 404
    assert client.patch(
        thread, json={"title": "Water", "archived": True}, headers=auth_headers
    ).is_success
    assert not client.get(threads, headers=auth_headers).json()
    assert (
        client.get(threads + "&archived=true", headers=auth_headers).json()[0]["title"] == "Water"
    )
    assert client.delete(thread, headers=auth_headers).is_success
    assert not client.get(threads + "&archived=true", headers=auth_headers).json()


def test_diagram_recall_is_private_and_delayed(
    client, auth_headers, second_user_headers, db_session_factory
):
    from datetime import datetime, timedelta, timezone

    from app.models.practice import RecallObservation

    lid = upload(client, auth_headers, "basin.png")
    label = dict(
        prompt="Water enters soil", answer="Infiltration", left=74, top=60, width=18, height=10
    )
    result = client.put(
        f"{API}/lectures/{lid}/diagram",
        headers=auth_headers,
        json={"previous": [], "masks": [label]},
    )
    assert result.is_success, result.text
    path = API + "/recall"
    item = path + "/" + lid
    guess = dict(index=0, prompt=label["prompt"], answer="filtration", kind="diagram")
    assert client.post(item, json=guess, headers=second_user_headers).status_code == 404
    assert client.post(item, json=guess, headers=auth_headers).json() == {"correct": False}
    assert client.get(path, headers=auth_headers).json()["diagram"]["waiting"] == 1
    with db_session_factory() as db:
        baseline = db.query(RecallObservation).one()
        baseline.created_at = datetime.now(timezone.utc) - timedelta(hours=25)
        db.commit()
    assert client.post(item, json=dict(guess, answer="infiltration"), headers=auth_headers).json()[
        "correct"
    ]
    assert client.get(path, headers=auth_headers).json()["diagram"] == {
        "waiting": 0,
        "paired": 1,
        "eligible": 1,
        "before": 0,
        "after": 1,
    }
    assert client.get(path, headers=second_user_headers).json()["diagram"]["paired"] == 0


def test_capacity_preview_and_linked_practice(client, auth_headers):
    from datetime import date

    lid = upload(client, auth_headers)
    url = API + "/planner"
    availability = url + "/availability"
    auto = url + "/auto-schedule?preview=true"
    config = {"minutes": [10] * 7, "examDate": date(2001, 1, 1).isoformat()}
    assert (
        client.put(availability, headers=auth_headers, json={"minutes": [-1] * 7}).status_code
        == 422
    )
    assert client.put(availability, headers=auth_headers, json=config).is_success
    assert client.post(auto, headers=auth_headers).json() == []
    assert client.put(availability, headers=auth_headers, json={"minutes": [10] * 7}).is_success
    plan = client.post(auto, headers=auth_headers).json()
    assert plan and all(t["durationMinutes"] <= 10 for t in plan)
    assert client.get(url + "/tasks", headers=auth_headers).json() == []
    saved = client.post(url + "/auto-schedule", headers=auth_headers).json()
    block = next(t for t in saved if t["taskType"] == "flashcards")
    assert block["lectureId"] == lid
    cards = API + "/flashcards"
    card = client.get(cards, headers=auth_headers).json()[0]
    payload = dict(eventId="planned-review", rating="good", taskId=block["id"])
    for _ in range(2):
        assert client.post(
            cards + "/" + card["id"] + "/review", json=payload, headers=auth_headers
        ).is_success
    tasks = client.get(url + "/tasks", headers=auth_headers).json()
    assert [t["id"] for t in tasks if t["status"] == "completed"] == [block["id"]]


def test_request_context_and_private_response(client, auth_headers):
    response = client.get(API + "/lectures", headers=auth_headers)
    assert "no-store" in response.headers["Cache-Control"]
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert len(response.headers["X-Request-ID"]) == 32
    error = client.get(API + "/lectures/999999", headers=auth_headers)
    assert response.headers["X-Request-ID"] != error.headers["X-Request-ID"]


def test_production_defaults_and_untrusted_provider_data():
    import pytest

    from app.core.config import Settings
    from app.services.assessment import matches_answer, validate_items
    from app.services.gemini_service import _cloze

    settings = dict(
        ENVIRONMENT="production",
        SECRET_KEY="x" * 48,
        FRONTEND_URL="https://study.example.org",
        CORS_ORIGINS=["https://study.example.org"],
        SMTP_HOST="mail.example.org",
        SMTP_FROM_EMAIL="noreply@example.org",
        DATABASE_URL="postgresql://postgres:postgres@db/study",
    )
    with pytest.raises(ValueError, match="development database"):
        Settings(_env_file=None, **settings)
    settings["DATABASE_URL"] = "postgresql://study:demo-account@db/study"
    assert Settings(_env_file=None, **settings).ENVIRONMENT == "production"
    with pytest.raises(ValueError, match="HTTPS"):
        Settings(_env_file=None, **dict(settings, CORS_ORIGINS=["https://*"]))
    assert not validate_items(
        [
            None,
            {"question": 123},
            {"question": "Q", "options": [1, 2], "correct_index": 1},
            {"question": "Q", "options": ["No", "Yes"], "correct_index": 1, "correct_answer": "No"},
        ],
        set(),
    )
    assert matches_answer("numerical", "2 km", "2000 m")
    assert not matches_answer("numerical", "2 km", "2000 s")
    stem, choices = _cloze(
        "Evaporation follows evaporation.", "condensation precipitation infiltration", 0
    )
    assert stem == "_____ follows _____." and choices[0] == "Evaporation"
    assert _cloze("বাষ্পীভবন হলে জল কমে", "জল নদী বৃষ্টি", 0)[1][0] == "বাষ্পীভবন"


def test_correction_preserves_history_without_mastery_credit(
    client, auth_headers, second_user_headers
):
    upload(client, auth_headers)
    root = API + "/quizzes"
    quiz = client.get(root, headers=auth_headers).json()[0]
    item = quiz["questions"][0]
    url = root + "/" + quiz["id"]
    correction = url + "/questions/" + item["id"]
    data = {"reason": "Rechecked the source", "answer": item["options"][0]}
    run = client.post(url + "/runs?mode=exam", headers=auth_headers).json()
    assert client.patch(correction, headers=auth_headers, json=data).status_code == 409
    assert client.patch(correction, headers=second_user_headers, json=data).status_code == 404
    payload = {"runId": run["runId"], "answers": {item["id"]: 1}}
    result = client.post(url + "/attempt", headers=auth_headers, json=payload).json()
    assert result["counted"]
    assert client.patch(correction, headers=auth_headers, json=data).is_success
    view = client.get(root + "/attempts/" + result["attemptId"], headers=auth_headers).json()
    assert view["results"] == result["results"] and not view["counted"]


def test_long_lectures_sample_tail_and_align_embeddings(client, auth_headers, db_session_factory):
    from types import SimpleNamespace

    from app.models.document import Document
    from app.models.lecture_chunk import LectureChunk
    from app.services.gemini_service import embed_texts
    from app.services.rag_service import retrieve_relevant_chunks

    def embed(model, contents):
        return SimpleNamespace(embeddings=[SimpleNamespace(values=[float(n)]) for n in contents])

    fake = SimpleNamespace(models=SimpleNamespace(embed_content=embed))
    vectors = embed_texts([str(i) for i in range(2000)], client=fake)
    assert len(vectors) == 2000 and vectors[0] == [0.0] and vectors[-1] == [1999.0]
    assert sum(v is not None for v in vectors) == 512
    assert all(not vector or vector == [float(i)] for i, vector in enumerate(vectors))
    lid = int(upload(client, auth_headers))
    with db_session_factory() as db:
        owner = db.get(Document, lid).user_id
        for i in range(150):
            db.add(
                LectureChunk(
                    user_id=owner,
                    document_id=lid,
                    chunk_index=i + 100,
                    segment_id=str(i),
                    text=f"River observation {i}",
                )
            )
        db.flush()
        hits = retrieve_relevant_chunks(
            db, owner, "Give a course overview", lid, gemini_client=False
        )
        assert len(hits) == 5 and hits[-1]["segmentId"] == "149"


def test_summary_cache_rejects_old_generation(client, auth_headers, db_session_factory):
    from app.models.document import Document
    from app.services.gemini_service import SUMMARY_VERSION

    lid = upload(client, auth_headers)
    with db_session_factory() as db:
        doc = db.get(Document, int(lid))
        doc.summary_variants = {"quick:Advanced": {"summary": "obsolete", "generationVersion": -1}}
        db.commit()
    url = API + "/lectures/" + lid + "/summarize"
    request = {"mode": "quick", "explanationLevel": "Advanced"}
    result = client.post(url, headers=auth_headers, json=request).json()
    assert result["summary"] and result["summary"] != "obsolete"
    assert result["generationVersion"] == SUMMARY_VERSION and result["sourceRevision"] == 1
    assert result["method"] == "Source excerpts"
    assert client.post(url, headers=auth_headers, json=request).json() == result


def test_fresh_delayed_question_uses_exact_planned_quiz(
    client, auth_headers, second_user_headers, db_session_factory
):
    from datetime import datetime, timedelta, timezone

    from app.models.quiz import QuizAttempt

    upload(client, auth_headers)
    quizzes = API + "/quizzes"
    quiz = client.get(quizzes, headers=auth_headers).json()[0]
    url = quizzes + "/" + quiz["id"]
    run = client.post(url + "/runs?mode=practice", headers=auth_headers).json()
    attempt = client.post(
        url + "/attempt", headers=auth_headers, json={"runId": run["runId"]}
    ).json()
    q = attempt["results"][0]
    with db_session_factory() as db:
        original = db.get(QuizAttempt, int(attempt["attemptId"]))
        original.created_at = datetime.now(timezone.utc) - timedelta(hours=26)
        db.commit()
    path = f"{API}/course-exams/practice/{attempt['attemptId']}/{q['questionId']}?later=true"
    assert client.post(path, headers=second_user_headers).status_code == 404
    followup = client.post(path, headers=auth_headers)
    assert followup.status_code == 201, followup.text
    fresh = followup.json()
    assert fresh["quizMode"] == "practice" and fresh["questions"][0]["topic"] == q["topic"]
    assert fresh["questions"][0]["question"] != q["prompt"]
    tasks = API + "/planner/tasks"
    block = client.get(tasks, headers=auth_headers).json()[0]
    assert block["quizId"] == fresh["id"]
    practice = quizzes + "/" + fresh["id"]
    run = client.post(practice + "/runs?mode=practice", headers=auth_headers).json()
    payload = {
        "runId": run["runId"],
        "taskId": block["id"],
        "answers": {fresh["questions"][0]["id"]: 0},
    }
    assert client.post(practice + "/attempt", headers=auth_headers, json=payload).is_success
    assert client.get(tasks, headers=auth_headers).json()[0]["status"] == "completed"
    assert client.get(API + "/recall", headers=auth_headers).json()["quiz"]["paired"] == 1
