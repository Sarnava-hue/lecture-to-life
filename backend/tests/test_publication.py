from pathlib import Path

from app.models.processing_job import ProcessingJob

ROOT = "/api/v1"
SAMPLE = Path(__file__).parents[2] / "examples" / "water-cycle"
NEW_TEXT = """Solar heat makes liquid water evaporate into the atmosphere.

When water vapour cools, condensation forms small droplets in clouds.

Gravity returns water to the ground as precipitation.

Surface water enters soil through infiltration."""


def upload(client, headers):
    response = client.post(
        ROOT + "/lectures/upload",
        headers=headers,
        files={"file": ("lecture.txt", next(SAMPLE.glob("03*")).read_bytes(), "text/plain")},
    )
    assert response.is_success, response.text
    return ROOT + "/lectures/" + response.json()["lecture_id"]


def test_recovery_preserves_private_draft(client, auth_headers, db_session_factory):
    from datetime import datetime, timedelta, timezone

    from app.models.document import Document
    from app.worker import recover_stalled_jobs

    upload(client, auth_headers)
    now = datetime.now(timezone.utc)
    with db_session_factory() as db:
        doc = db.query(Document).one()
        doc.status = "processing"
        db.add(
            ProcessingJob(
                document_id=doc.id,
                user_id=doc.user_id,
                job_type="reprocess",
                updated_at=now - timedelta(hours=3),
                status="processing",
                proposal={"transcript": NEW_TEXT},
                details={"reviewChanges": True, "localOnly": True, "targets": ["summary"]},
            )
        )
        db.commit()
    sent = []
    assert recover_stalled_jobs(db_session_factory, lambda args: sent.append(args), now=now) == 1
    with db_session_factory() as db:
        job = db.get(ProcessingJob, sent[0][1])
        assert job.proposal == {"transcript": NEW_TEXT}
        assert job.details["reviewChanges"] and job.details["localOnly"]
        assert job.details["targets"] == ["summary"]
        assert db.get(ProcessingJob, job.details["replaces"]).proposal is None


def test_review_then_publish_selected_items(
    client, auth_headers, second_user_headers, db_session_factory
):
    path = upload(client, auth_headers)
    proposal = path + "/proposal"

    def get(url):
        response = client.get(url, headers=auth_headers)
        assert response.is_success, response.text
        return response.json()

    before = get(path)
    cards = get(ROOT + "/flashcards")
    quizzes = get(ROOT + "/quizzes")
    notes = get(ROOT + "/notes")
    request = {"reviewChanges": True, "transcript": NEW_TEXT}
    assert client.post(path + "/reprocess", headers=auth_headers, json=request).status_code == 202
    assert get(path)["segments"] == before["segments"]
    assert get(path)["summary"] == before["summary"]
    assert NEW_TEXT.splitlines()[0] not in str(get(path)["latestJob"])
    assert get(ROOT + "/flashcards") == cards
    assert client.get(proposal, headers=second_user_headers).status_code == 404
    draft = get(proposal)
    assert draft["sourceChanged"] and draft["cards"] and draft["questions"]
    assert "embeddings" not in draft and "correct_index" not in str(draft)
    assert client.post(path + "/reprocess", headers=auth_headers, json=request).status_code == 409
    choice = {
        "jobId": draft["jobId"],
        "expectedUpdate": draft["expectedUpdate"],
        "summary": True,
        "cards": [0],
        "note": True,
        "quiz": True,
    }
    assert client.post(proposal, headers=second_user_headers, json=choice).status_code == 404
    assert (
        client.post(proposal, headers=auth_headers, json={**choice, "cards": [-1]}).status_code
        == 422
    )
    assert client.patch(path, headers=auth_headers, json={"title": "Renamed"}).is_success
    assert client.post(proposal, headers=auth_headers, json=choice).status_code == 409
    choice["expectedUpdate"] = get(proposal)["expectedUpdate"]
    assert client.post(proposal, headers=auth_headers, json=choice).status_code == 204
    assert client.post(proposal, headers=auth_headers, json=choice).status_code == 409
    saved = get(path)
    assert saved["title"] == "Renamed" and saved["summary"] == draft["summary"]
    assert saved["sourceRevision"] == before["sourceRevision"] + 1
    assert saved["conceptNodes"] == before["conceptNodes"]
    assert saved["segments"] == draft["segments"]
    for route, prior in [("flashcards", cards), ("quizzes", quizzes), ("notes", notes)]:
        current = get(ROOT + "/" + route)
        assert len(current) == len(prior) + 1
        assert {record["id"] for record in prior} < {record["id"] for record in current}
    with db_session_factory() as db:
        assert db.get(ProcessingJob, choice["jobId"]).proposal is None


def test_discard_and_failed_generation_preserve_published_content(
    client, auth_headers, monkeypatch
):
    path = upload(client, auth_headers)
    before = client.get(path, headers=auth_headers).json()
    request = {"reviewChanges": True, "transcript": NEW_TEXT}
    assert client.post(path + "/reprocess", headers=auth_headers, json=request).is_success
    draft = client.get(path + "/proposal", headers=auth_headers).json()
    assert client.post(
        path + "/proposal",
        headers=auth_headers,
        json={"jobId": draft["jobId"], "expectedUpdate": draft["expectedUpdate"], "discard": True},
    ).is_success

    def fail(**kwargs):
        raise ValueError("simulated generation failure")

    monkeypatch.setattr("app.services.lecture_processor.generate_study_bundle", fail)
    assert client.post(path + "/reprocess", headers=auth_headers, json=request).is_success
    after = client.get(path, headers=auth_headers).json()
    assert after["status"] == "ready" and after["latestJob"]["status"] == "failed"
    for field in ("summary", "segments", "sourceRevision", "hasTranscriptOverride", "conceptNodes"):
        assert after[field] == before[field]
