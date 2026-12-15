from fastapi.testclient import TestClient


def _upload_normalization_lecture(
    client: TestClient,
    headers: dict[str, str],
) -> str:
    content = (
        "Relational Database Normalization Overview.\n\n"
        "First Normal Form requires atomic column values with zero repeating groups across 10 tables.\n\n"
        "Second Normal Form removes partial functional dependencies from composite candidate keys.\n\n"
        "Third Normal Form eliminates transitive dependencies so non-key columns depend only on the primary key."
    ).encode("utf-8")
    res = client.post(
        "/api/v1/lectures/upload",
        headers=headers,
        files={"file": ("normalization.txt", content, "text/plain")},
        data={
            "title": "Database Normalization",
            "subject": "Databases",
            "targets": '["summary","flashcards","quiz","conceptMap"]',
        },
    )
    assert res.status_code == 201
    return res.json()["lecture_id"]


def test_step5_flashcards_generate_filter_bookmark_and_sm2_due_filter(
    client: TestClient,
    auth_headers: dict[str, str],
    second_user_headers: dict[str, str],
) -> None:
    lecture_id = _upload_normalization_lecture(client, auth_headers)

    # Second user cannot generate flashcards against User 1's lecture.
    forbidden = client.post(
        "/api/v1/flashcards/generate",
        headers=second_user_headers,
        json={
            "lectureId": lecture_id,
            "topic": "Normalization",
            "difficulty": "Hard",
            "count": 2,
        },
    )
    assert forbidden.status_code == 404

    gen_res = client.post(
        "/api/v1/flashcards/generate",
        headers=auth_headers,
        json={
            "lectureId": lecture_id,
            "topic": "Third Normal Form",
            "difficulty": "Hard",
            "count": 2,
        },
    )
    assert gen_res.status_code == 201
    created = gen_res.json()
    assert len(created) == 2
    first_card = created[0]
    assert first_card["topic"] == "Third Normal Form"
    assert first_card["difficulty"] == "Hard"
    assert first_card["sourceRef"]
    assert first_card["isBookmarked"] is False
    assert first_card["isKnown"] is False
    assert first_card["isDue"] is True

    # Toggle bookmark and known status on card 1; ensure User 2 cannot patch it.
    patch_forbidden = client.patch(
        f"/api/v1/flashcards/{first_card['id']}",
        headers=second_user_headers,
        json={"isBookmarked": True},
    )
    assert patch_forbidden.status_code == 404

    patch_res = client.patch(
        f"/api/v1/flashcards/{first_card['id']}",
        headers=auth_headers,
        json={"isBookmarked": True, "isKnown": True},
    )
    assert patch_res.status_code == 200
    updated = patch_res.json()
    assert updated["isBookmarked"] is True
    assert updated["isKnown"] is True
    assert updated["mastery"] == "mastered"

    # Filter bookmarked + Hard cards.
    bookmarked = client.get(
        "/api/v1/flashcards",
        headers=auth_headers,
        params={
            "lecture_id": lecture_id,
            "bookmarked_only": "true",
            "difficulty": "Hard",
        },
    )
    assert bookmarked.status_code == 200
    assert [c["id"] for c in bookmarked.json()] == [first_card["id"]]

    # Reviewing card 1 as "good" schedules it in the future, excluding it from due_only=true.
    rev_res = client.post(
        f"/api/v1/flashcards/{first_card['id']}/review",
        headers=auth_headers,
        json={"rating": "good"},
    )
    assert rev_res.status_code == 200
    assert rev_res.json()["isDue"] is False

    due_cards = client.get(
        "/api/v1/flashcards",
        headers=auth_headers,
        params={"lecture_id": lecture_id, "due_only": "true"},
    )
    assert due_cards.status_code == 200
    assert all(c["id"] != first_card["id"] for c in due_cards.json())


def test_step5_custom_multi_type_quiz_exam_weak_topics_and_attempts(
    client: TestClient,
    auth_headers: dict[str, str],
    second_user_headers: dict[str, str],
) -> None:
    lecture_id = _upload_normalization_lecture(client, auth_headers)

    gen_res = client.post(
        "/api/v1/quizzes/generate",
        headers=auth_headers,
        json={
            "lectureId": lecture_id,
            "topic": "Normal Form",
            "difficulty": "Hard",
            "questionCount": 4,
            "questionTypes": ["mcq", "true_false", "fill_blank", "short_answer"],
            "timeLimitMinutes": 15,
            "mode": "exam",
        },
    )
    assert gen_res.status_code == 201
    quiz = gen_res.json()
    assert quiz["quizMode"] == "exam"
    assert quiz["timeLimitSeconds"] == 900
    assert quiz["topic"] == "Normal Form"
    assert quiz["attemptCount"] == 0
    assert quiz["bestScore"] is None
    assert len(quiz["questions"]) == 4
    assert [q["questionType"] for q in quiz["questions"]] == [
        "mcq",
        "true_false",
        "fill_blank",
        "short_answer",
    ]
    # Answers/explanations remain redacted before grading.
    for question in quiz["questions"]:
        assert question["correctIndex"] is None
        assert question["explanation"] is None

    # Second user cannot check or submit User 1's quiz.
    tf_q = quiz["questions"][1]
    assert (
        client.post(
            f"/api/v1/quizzes/{quiz['id']}/check",
            headers=second_user_headers,
            json={"questionId": tf_q["id"], "selectedIndex": 0},
        ).status_code
        == 404
    )

    # Check True/False practice item (index 0 == "True" in fallback generator).
    check_res = client.post(
        f"/api/v1/quizzes/{quiz['id']}/check",
        headers=auth_headers,
        json={"questionId": tf_q["id"], "selectedIndex": 0},
    )
    assert check_res.status_code == 200
    assert check_res.json()["isCorrect"] is True
    assert check_res.json()["correctAnswer"] == "True"

    # Submit mixed attempt: deliberately miss Q0 & leave Q2 blank so weakTopics trigger.
    mcq_q, tf_q, fill_q, short_q = quiz["questions"]
    start_url = f"/api/v1/quizzes/{quiz['id']}/runs?mode=exam"
    run = client.post(start_url, headers=auth_headers).json()
    assert client.post(start_url, headers=second_user_headers).status_code == 404
    assert client.post(start_url, headers=auth_headers).json()["runId"] == run["runId"]
    submit_res = client.post(
        f"/api/v1/quizzes/{quiz['id']}/attempt",
        headers=auth_headers,
        json={
            "quizId": quiz["id"],
            "mode": "exam",
            "runId": run["runId"],
            "elapsedSeconds": 180,
            "answers": {mcq_q["id"]: 3, tf_q["id"]: 0},
            "textAnswers": {
                fill_q["id"]: "completely wrong unrelated phrase",
                short_q["id"]: "Normal Form requires atomic column values eliminating partial and transitive dependencies",
            },
        },
    )
    assert submit_res.status_code == 200
    graded = submit_res.json()
    assert graded["attemptId"]
    repeated = client.post(f"/api/v1/quizzes/{quiz['id']}/attempt", headers=auth_headers, json={"runId": run["runId"]})
    assert repeated.json() == graded
    assert graded["totalQuestions"] == 4
    assert graded["scorePercent"] < 100
    assert len(graded["weakTopics"]) >= 1
    assert len(graded["results"]) == 4

    # Attempt history includes mode and missed weakTopics, isolated per user.
    attempts_res = client.get(
        "/api/v1/quizzes/attempts",
        headers=auth_headers,
        params={"quiz_id": quiz["id"]},
    )
    assert attempts_res.status_code == 200
    attempts = attempts_res.json()
    assert len(attempts) == 1
    assert attempts[0]["mode"] == "exam"
    assert attempts[0]["elapsedSeconds"] < 180  # actual server time
    assert len(attempts[0]["weakTopics"]) >= 1

    user2_attempts = client.get("/api/v1/quizzes/attempts", headers=second_user_headers)
    assert user2_attempts.status_code == 200
    assert user2_attempts.json() == []


def test_step5_mind_map_weak_areas_and_study_planner_flow(
    client: TestClient,
    auth_headers: dict[str, str],
    second_user_headers: dict[str, str],
) -> None:
    lecture_id = _upload_normalization_lecture(client, auth_headers)

    # Regenerate mind map.
    assert (
        client.post(
            f"/api/v1/lectures/{lecture_id}/mind-map",
            headers=second_user_headers,
        ).status_code
        == 404
    )
    mm_res = client.post(
        f"/api/v1/lectures/{lecture_id}/mind-map",
        headers=auth_headers,
    )
    assert mm_res.status_code == 200
    lecture = mm_res.json()
    assert len(lecture["conceptNodes"]) >= 2
    assert len(lecture["conceptEdges"]) >= 1

    # Progress and dashboard both expose real weakAreas (e.g., from due flashcards / unattempted quiz / missed attempts).
    progress_res = client.get("/api/v1/progress", headers=auth_headers)
    assert progress_res.status_code == 200
    assert "weakAreas" in progress_res.json()

    dashboard_res = client.get("/api/v1/dashboard", headers=auth_headers)
    assert dashboard_res.status_code == 200
    assert isinstance(dashboard_res.json()["weakAreas"], list)

    # Auto-schedule creates persistent tasks derived from analytics.
    auto_res = client.post("/api/v1/planner/auto-schedule", headers=auth_headers)
    assert auto_res.status_code == 201
    auto_tasks = auto_res.json()
    assert len(auto_tasks) >= 1

    # Create, update (complete), list, and delete manual planner task with ownership isolation.
    create_res = client.post(
        "/api/v1/planner/tasks",
        headers=auth_headers,
        json={
            "lectureId": lecture_id,
            "title": "Drill BCNF examples",
            "subject": "Databases",
            "taskType": "revision",
            "durationMinutes": 35,
            "priority": "high",
            "notes": "Focus on determinant keys.",
        },
    )
    assert create_res.status_code == 201
    task = create_res.json()
    assert task["status"] == "pending"
    assert task["completedAt"] is None

    # User 2 cannot patch or delete User 1's planner task.
    assert (
        client.patch(
            f"/api/v1/planner/tasks/{task['id']}",
            headers=second_user_headers,
            json={"status": "completed"},
        ).status_code
        == 404
    )

    patch_res = client.patch(
        f"/api/v1/planner/tasks/{task['id']}",
        headers=auth_headers,
        json={"status": "completed"},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["status"] == "completed"
    assert patch_res.json()["completedAt"] is not None

    list_completed = client.get(
        "/api/v1/planner/tasks",
        headers=auth_headers,
        params={"status": "completed"},
    )
    assert list_completed.status_code == 200
    assert any(t["id"] == task["id"] for t in list_completed.json())

    del_res = client.delete(
        f"/api/v1/planner/tasks/{task['id']}",
        headers=auth_headers,
    )
    assert del_res.status_code == 204

    remaining = client.get("/api/v1/planner/tasks", headers=auth_headers)
    assert remaining.status_code == 200
    assert all(t["id"] != task["id"] for t in remaining.json())
