"""Release checks using synthetic lecture material and the isolated test database."""
from datetime import datetime, timedelta, timezone

import pymupdf

from app.models.document import LectureRevision
from app.models.quiz import QuizRun
from app.services.assessment import matches_answer, validate_items
from app.services.gemini_service import source_context


def upload(client, headers):
    content = ("AI uses training examples to infer patterns from data.\n\n"
               "Water boils at 100 degrees Celsius under standard atmospheric pressure.\n\n"
               "A sphere has surface area 4πr².").encode()
    result = client.post("/api/v1/lectures/upload", headers=headers,
        files={"file": ("science.txt", content, "text/plain")},
        data={"title": "বিজ্ঞান", "subject": "Science", "targets": '["summary","flashcards","quiz"]'})
    assert result.status_code == 201
    return result.json()["lecture_id"]


def test_grading_and_source_coverage():
    assert not matches_answer("short_answer", "a", "area")
    assert not matches_answer("short_answer", "does not decrease", "decrease")
    assert matches_answer("numerical", "2.00 m", "2 m")
    assert not matches_answer("numerical", "2 mm", "2 m")
    assert not validate_items([dict(question="Q", options=["Yes", "yes"], correct_index=1)], set())
    assert not validate_items([dict(question="Q", options=["Yes", "No"])], set())
    assert not validate_items([dict(question="Q", question_type="numerical", correct_answer="words")], set())
    assert not validate_items([dict(question="Q", options=["A", "B"], correct_index=2)], set())
    excerpts = source_context([{"text": f"unit {i} " + "x" * 2000} for i in range(100)], "")
    assert len(excerpts) <= 24000 and "unit 99 " in excerpts and "unit 0 " in excerpts


def test_cookie_rotation_and_local_day(client):
    headers = {"X-LTL-Client": "web"}
    res = client.post("/api/v1/auth/register", headers=headers,
        json={"name": "Cookie Test", "email": "browser@example.com", "password": "TestAccount123!"})
    assert res.status_code == 201 and res.json()["refresh_token"] is None
    assert "httponly" in res.headers["set-cookie"].lower()
    cookie = client.cookies.get("ltl_refresh")
    renewed = client.post("/api/v1/auth/refresh", headers=headers, json={})
    assert renewed.status_code == 200 and cookie != client.cookies.get("ltl_refresh")
    headers["Authorization"] = "Bearer " + renewed.json()["access_token"]
    profile = client.patch("/api/v1/auth/profile", headers=headers,
        json={"timezoneName": "Asia/Kolkata", "preferredExplanationLevel": "University Exam"})
    assert profile.json()["timezoneName"] == "Asia/Kolkata"
    assert client.post("/api/v1/auth/logout", headers=headers).is_success
    assert client.post("/api/v1/auth/refresh", headers=headers, json={}).status_code == 401


def test_reprocess_keeps_student_work_and_unicode(client, auth_headers, db_session_factory):
    lid = upload(client, auth_headers)
    api = "/api/v1/"
    def get(path):
        res = client.get(api + path, headers=auth_headers)
        assert res.is_success
        return res.json()
    note_id = get("notes")[0]["id"]
    note_path = f"notes/{note_id}"
    before = [get(path) for path in ["flashcards", "quizzes"]]
    assert all(before)
    assert client.patch(api + note_path, headers=auth_headers,
        json={"customMarkdown": "My own notes 4πr² < 5πr²"}).is_success
    duplicate = client.post(api + "lectures/upload", headers=auth_headers,
        files={"file": ("science.txt", ("AI uses training examples to infer patterns from data.\n\n"
        "Water boils at 100 degrees Celsius under standard atmospheric pressure.\n\n"
        "A sphere has surface area 4πr².").encode(), "text/plain")}, data={"title": "Science"})
    assert duplicate.status_code == 409 and duplicate.json()["detail"]["title"] == "বিজ্ঞান"
    assert client.post(api + f"lectures/{lid}/reprocess", headers=auth_headers).status_code == 202
    assert get(f"lectures/{lid}/status")["status"] == "ready"
    assert get(note_path)["customMarkdown"].startswith("My own notes")
    assert before == [get(path) for path in ["flashcards", "quizzes"]]
    with db_session_factory() as db:
        assert db.query(LectureRevision).count() == 1
    exported = client.get(api + note_path + "/export?format=pdf", headers=auth_headers)
    with pymupdf.open(stream=exported.content, filetype="pdf") as pdf:
        lines = "".join(page.get_text() for page in pdf)
        assert "π" in lines and "²" in lines and "My own notes" in lines


def test_thread_isolation_and_evidence(client, auth_headers):
    lid = upload(client, auth_headers)
    api = "/api/v1/tutor"
    reply = client.post(api + "/ask", headers=auth_headers, json={
        "question": "What is AI?", "lectureId": lid, "threadId": "alpha"}).json()
    assert reply["citations"] and all(c["segmentId"] and "training" in c["quote"] for c in reply["citations"])
    for thread, count in [("alpha", 2), ("beta", 0)]:
        history = client.get(api + "/history", headers=auth_headers,
            params={"thread_id": thread, "lecture_id": lid}).json()
        assert len(history) == count


def test_expiry_uses_last_saved_draft(client, auth_headers, db_session_factory):
    upload(client, auth_headers)
    quiz = client.get("/api/v1/quizzes", headers=auth_headers).json()[0]
    url = "/api/v1/quizzes/" + quiz["id"]
    qid = quiz["questions"][0]["id"]
    run_id = client.post(url + "/runs?mode=exam", headers=auth_headers).json()["runId"]
    saved = client.patch(url + "/runs/" + run_id, headers=auth_headers, json={"answers": {qid: 1}})
    assert saved.json()["version"] == 1
    assert client.patch(url + "/runs/" + run_id, headers=auth_headers, json={}).status_code == 409
    with db_session_factory() as db:
        db.get(QuizRun, run_id).deadline = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()
    result = client.post(url + "/attempt", headers=auth_headers,
                         json={"runId": run_id, "answers": {qid: 0}})
    assert result.json()["results"][0]["selectedIndex"] == 1


def test_local_override_and_note_concurrency(client, auth_headers, monkeypatch):
    from app.core.config import settings
    from app.services import gemini_service

    attempts = []
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "placeholder-only")
    monkeypatch.setattr(gemini_service.genai, "Client", lambda **kw: attempts.append(True))
    assert client.patch("/api/v1/auth/profile", headers=auth_headers, json={"localOnly": True}).is_success
    lid = upload(client, auth_headers)
    note = client.get("/api/v1/notes", headers=auth_headers).json()[0]
    path = "/api/v1/notes/" + note["id"]
    changes = {"expectedUpdate": note["updatedAt"], "summaryText": "My revision"}
    assert client.patch(path, headers=auth_headers, json=changes).is_success
    assert client.patch(path, headers=auth_headers, json=changes).status_code == 409
    assert client.post("/api/v1/tutor/ask", headers=auth_headers,
                       json={"question": "What is AI?", "lectureId": lid}).is_success
    assert attempts == []


def test_unreadable_audio_and_scoped_stream(client, auth_headers, second_user_headers, monkeypatch):
    from app.services import extraction_service

    monkeypatch.setattr(extraction_service, "_resolve_binary", lambda *args, **kw: None)
    data = b"RIFF" + b"\x00" * 4 + b"WAVE" + b"\x00" * 64
    res = client.post("/api/v1/lectures/upload", headers=auth_headers,
                      files={"file": ("silence.wav", data, "audio/wav")})
    lid = res.json()["lecture_id"]
    path = "/api/v1/lectures/" + lid
    assert client.get(path + "/status", headers=auth_headers).json()["status"] == "failed"
    assert not client.get("/api/v1/notes", headers=auth_headers).json()
    assert client.post(path + "/media-session", headers=second_user_headers).status_code == 404
    assert client.post(path + "/media-session", headers=auth_headers).is_success
    partial = client.get(path + "/preview", headers={"Range": "bytes=0-3"})
    assert partial.status_code == 206 and partial.content == b"RIFF"
    assert client.get(path + "/download").status_code == 401
    assert client.get(path + "/download", headers={
        "Authorization": "Bearer " + client.cookies.get("ltl_media")}).status_code == 401
    replacement = "The lecture describes the difference between speed and velocity."
    assert client.post(path + "/reprocess", headers=auth_headers,
                       json={"transcript": replacement}).is_success
    source = client.get(path, headers=auth_headers).json()
    assert source["status"] == "ready" and source["hasTranscriptOverride"]
    assert source["segments"][0]["text"] == replacement
    assert client.get(path + "/download", headers=auth_headers).content == data


def test_study_timer_rejects_overlap_and_processing_credit(client, auth_headers):
    upload(client, auth_headers)
    dashboard = client.get("/api/v1/dashboard", headers=auth_headers).json()
    assert dashboard["studyMinutesToday"] == dashboard["streakDays"] == 0
    path = "/api/v1/progress/activity"
    first = client.post(path, headers=auth_headers, json={"seconds": 20})
    replay = client.post(path, headers=auth_headers, json={"seconds": 20})
    assert first.json()["creditedSeconds"] == 20
    assert replay.json()["creditedSeconds"] < 2
    assert client.post(path, headers=auth_headers, json={"seconds": 9000}).status_code == 422
    assert client.get("/api/v1/dashboard", headers=auth_headers).json()["streakDays"] == 1


def test_archive_restore_and_paging(client, auth_headers):
    lid = upload(client, auth_headers)
    path = "/api/v1/lectures/" + lid
    cards = client.get("/api/v1/flashcards", headers=auth_headers).json()
    assert len(cards) >= 2
    assert client.get("/api/v1/flashcards?offset=1&limit=1", headers=auth_headers).json() == cards[1:2]
    for archived in [True, False]:
        assert client.patch(path, headers=auth_headers, json={"isArchived": archived}).is_success
        for resource in ("lectures", "notes", "flashcards", "quizzes"):
            result = client.get("/api/v1/" + resource, headers=auth_headers)
            assert result.is_success and bool(result.json()) != archived


def test_sign_in_address_requires_mail_and_password(client, auth_headers, monkeypatch):
    messages = []
    path = "/api/v1/auth/"
    def post(endpoint, **data):
        return client.post(path + "email/" + endpoint, headers=auth_headers, json=data)
    address = "verified@example.com"
    assert client.patch(path + "profile", headers=auth_headers, json={"email": address}).status_code == 400
    assert post("request", email=address, password="wrong").status_code == 400
    def offline(*args):
        raise OSError
    monkeypatch.setattr("app.api.auth.send_account_message", offline)
    assert post("request", email=address, password="StrongPassword123").status_code == 503
    monkeypatch.setattr("app.api.auth.send_account_message", lambda email, code=None: messages.append((email, code)))
    assert post("request", email=address, password="StrongPassword123").is_success
    assert post("confirm", code="incorrect").status_code == 400
    assert client.get(path + "profile", headers=auth_headers).json()["email"] == "member1@example.com"
    assert post("confirm", code=messages[0][1]).json()["email"] == address
    assert messages[1] == ("member1@example.com", None)
    assert post("confirm", code=messages[0][1]).status_code == 400


def test_extract_only(client, auth_headers):
    root = "/api/v1/"
    res = client.post(root + "lectures/upload", headers=auth_headers,
        files={"file": ("sample.txt", b"A source should be searchable without generating notes.", "text/plain")},
        data={"title": "Reading", "targets": "[]"})
    lid = res.json()["lecture_id"]
    source = client.get(root + "lectures/" + lid, headers=auth_headers).json()
    assert source["status"] == "ready" and not source["summary"]
    for path in ("notes", "flashcards", "quizzes"):
        assert client.get(root + path, headers=auth_headers).json() == []
    reply = client.post(root + "tutor/ask", headers=auth_headers,
                        json={"question": "searchable", "lectureId": lid}).json()
    assert "searchable" in reply["citations"][0]["quote"]


def test_only_unambiguous_references_are_cited(monkeypatch):
    from app.services import rag_service as rag
    chunks = [
        dict(lectureId=str(i), lectureTitle="Test", segmentId=str(i), reference=ref, text="source")
        for i, ref in enumerate(("Section 1", "Section 10", "Section 1"))
    ]
    monkeypatch.setattr(rag, "retrieve_relevant_chunks", lambda **kw: chunks)
    for answer, expected in (("Section 10", ["1"]), ("Section 1", []), ("Section 1 [Source 3]", ["2"])):
        monkeypatch.setattr(rag, "answer_grounded_question", lambda **kw: answer)
        _, refs = rag.ask_tutor_with_rag(None, 1, "test")
        assert [r["lectureId"] for r in refs] == expected
    assert "বিজ্ঞান" in rag._tokenize("বিজ্ঞান")
    assert "science" in rag._passage("Introduction. " * 60 + "science", ["science"])[:240]


def test_private_archive_and_tutor_cleanup(client, auth_headers, second_user_headers):
    import io
    import json
    from zipfile import ZipFile

    lid = upload(client, auth_headers)
    root = "/api/v1/"
    response = client.post(root + "tutor/ask", headers=auth_headers, json={"question": "training"})
    assert response.json()["citations"]
    def export(headers):
        res = client.get(root + "auth/export", headers=headers)
        assert res.is_success and "no-store" in res.headers["Cache-Control"]
        with ZipFile(io.BytesIO(res.content)) as archive:
            return {name: archive.read(name).decode() for name in archive.namelist()}
    records = export(auth_headers)
    assert str(json.loads(records["documents.jsonl"])["id"]) == lid
    assert "storage_path" not in records["documents.jsonl"]
    assert "password" not in records["profile.json"] and "token" not in records["profile.json"]
    assert "training" in records["tutor_messages.jsonl"] and "বিজ্ঞান" in records["documents.jsonl"]
    assert export(second_user_headers)["documents.jsonl"] == ""
    assert client.delete(root + "lectures/" + lid, headers=auth_headers).is_success
    after = export(auth_headers)
    assert not after["documents.jsonl"] and "training examples" not in after["tutor_messages.jsonl"]


def test_diagram_edits_are_private_and_checked(client, auth_headers, second_user_headers, db_session_factory):
    from app.models.document import Document
    lid = upload(client, auth_headers)
    path = "/api/v1/lectures/" + lid
    with db_session_factory() as db:
        doc = db.get(Document, int(lid))
        doc.source_type = "image"
        db.commit()
    edit = {"previous": [], "masks": [dict(left=12, top=23, width=40, height=8,
                                           prompt="Which organ pumps blood?", answer="Heart")]}
    def save(headers):
        return client.put(path + "/diagram", headers=headers, json=edit)
    assert save(second_user_headers).status_code == 404
    assert save(auth_headers).is_success
    assert client.get(path, headers=auth_headers).json()["diagramMasks"] == edit["masks"]
    assert save(auth_headers).status_code == 409
    edit["previous"] = edit["masks"]
    edit["masks"] = [{**edit["masks"][0], "left": 95}]
    assert save(auth_headers).status_code == 422


def test_delayed_recall_uses_one_pair_per_quiz(client, auth_headers, db_session_factory):
    from app.models.quiz import Quiz, QuizAttempt
    upload(client, auth_headers)
    with db_session_factory() as db:
        quiz = db.query(Quiz).one()
        start = datetime.now(timezone.utc) - timedelta(days=5)
        for hours, score in [(0, 25), (1, 100), (25, 75), (70, 100)]:
            db.add(QuizAttempt(user_id=quiz.user_id, quiz_id=quiz.id, score_percent=score,
                               answers={}, correct_count=score // 25, total_questions=4,
                               created_at=start + timedelta(hours=hours)))
        db.commit()
    result = client.get("/api/v1/progress", headers=auth_headers).json()
    assert result["delayedRecall"] == {"quizzes": 1, "first": 25, "later": 75}
    assert result["totalQuizAttempts"] == 4
    assert [item["firstAttempt"] for item in result["quizTrend"]] == [True, False, False, False]
    assert result["subjectMastery"][0]["observations"] == 1
    assert result["subjectMastery"][0]["mastery"] == 100
    assert not result["weakAreas"]


def test_large_library_search_and_response_budget(client, auth_headers, db_session_factory):
    from app.models.document import Document
    from app.models.user import User
    with db_session_factory() as db:
        uid = db.query(User).one().id
        for number in range(101):
            db.add(Document(user_id=uid, filename="unit.txt", title=f"Unit {number:03}",
                            content_type="text/plain", source_type="txt", storage_path=f"{number}.txt",
                            file_size=30000, status="ready", summary="Text " * 800,
                            extracted_text="source" * 5000, segments=[{"text": "source" * 5000}]))
        db.commit()
    root = "/api/v1/lectures?"
    page = client.get(root + "limit=100", headers=auth_headers)
    assert len(page.json()) == 100 and len(page.content) < 140_000
    tail = client.get(root + "limit=100&offset=100", headers=auth_headers).json()
    assert len(tail) == 1 and tail[0]["title"] == "Unit 000"
    assert client.get(root + "q=Unit%20000", headers=auth_headers).json() == tail
    dashboard = client.get("/api/v1/dashboard", headers=auth_headers)
    assert dashboard.json()["totalLectures"] == 101 and len(dashboard.content) < 25000


def test_stalled_job_recovery_is_bounded(client, auth_headers, db_session_factory, monkeypatch):
    from app.core.config import settings
    from app.models.document import Document
    from app.models.processing_job import ProcessingJob
    from app.worker import recover_stalled_jobs
    monkeypatch.setattr(settings, "CELERY_TASK_MAX_RETRIES", 1)
    lid = int(upload(client, auth_headers))
    now = datetime.now(timezone.utc)
    with db_session_factory() as db:
        doc = db.get(Document, lid)
        job = db.query(ProcessingJob).one()
        doc.status = job.status = "processing"
        job.updated_at = now - timedelta(hours=3)
        job.details = {"localOnly": True}
        db.commit()
    sent = []
    def recover(at):
        return recover_stalled_jobs(db_session_factory, lambda args: sent.append(args), now=at)
    assert recover(now) == 1 and recover(now) == 0
    assert len(sent) == 1 and sent[0][0] == lid
    with db_session_factory() as db:
        assert db.get(ProcessingJob, sent[0][1]).details["localOnly"]
    assert recover(now + timedelta(hours=3)) == 0
    with db_session_factory() as db:
        assert db.get(Document, lid).status == "failed"
        assert db.query(ProcessingJob).count() == 2


def test_independent_refresh_limits_on_one_network(client, monkeypatch):
    from app.main import app
    tokens = []
    for i in range(2):
        account = client.post("/api/v1/auth/register", json={
            "name": "Test User", "email": f"member{i}@example.com", "password": "StrongPassword123"})
        tokens.append(account.json()["refresh_token"])
    monkeypatch.setattr(app.state, "auth_rate_limit_requests", 1, raising=False)
    monkeypatch.setattr(app.state, "rate_limit_enabled", True, raising=False)
    def refresh(token):
        return client.post("/api/v1/auth/refresh", json={"refresh_token": token})
    first = refresh(tokens[0])
    assert first.is_success and refresh(tokens[1]).is_success
    assert refresh(first.json()["refresh_token"]).status_code == 429
    assert refresh(tokens[0]).status_code == 401
    assert refresh(tokens[0]).status_code == 429
