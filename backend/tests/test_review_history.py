from datetime import datetime, timedelta, timezone

ROOT = "/api/v1/flashcards"


def create_cards(client, headers):
    upload = client.post(
        "/api/v1/lectures/upload",
        headers=headers,
        files={"file": ("basin.txt", b"Water enters soil through infiltration.", "text/plain")},
    )
    pair = {
        "lectureId": upload.json()["lecture_id"],
        "front": "Water enters soil by ...",
        "back": "Infiltration",
        "sourceRef": "Section 1",
    }
    return [
        client.post(ROOT, headers=headers, json={**pair, "deck": name}).json()
        for name in ("First", "Second")
    ]


def test_offline_chain_interrupted_by_another_device(client, auth_headers, second_user_headers):
    card, _ = create_cards(client, auth_headers)
    path = ROOT + "/" + card["id"] + "/review"
    first = {
        "rating": "good",
        "eventId": "first-offline",
        "expectedUpdate": card["updatedAt"],
        "reviewedAt": (datetime.now(timezone.utc) - timedelta(hours=25)).isoformat(),
    }
    second = {**first, "eventId": "second-offline", "previousEvent": "first-offline"}
    assert client.post(path, headers=auth_headers, json=second).status_code == 409
    result = client.post(path, headers=auth_headers, json=first)
    assert result.is_success and result.json()["isDue"], result.text
    repeated = client.post(path, headers=auth_headers, json=second)
    assert repeated.json()["repetitions"] == 2
    assert client.post(path, headers=auth_headers, json=second).json() == repeated.json()
    assert (
        client.post(path, headers=auth_headers, json={**second, "rating": "again"}).status_code
        == 409
    )
    other = client.post(path, headers=auth_headers, json={"rating": "hard"}).json()
    third = {**second, "eventId": "third-offline", "previousEvent": "second-offline"}
    assert client.post(path, headers=auth_headers, json=third).status_code == 409
    for _ in range(2):
        assert (
            client.post(path, headers=auth_headers, json={**third, "historyOnly": True}).json()
            == other
        )
    history = ROOT + "/reviews/history"
    assert client.get(history, headers=second_user_headers).json()["items"] == []
    latest = client.get(history + "?limit=2", headers=auth_headers).json()
    assert latest["items"][0]["intervalDays"] is None
    assert [r["rating"] for r in latest["items"]] == ["good", "hard"]
    older = client.get(history + f"?before={latest['before']}", headers=auth_headers).json()
    assert [r["intervalDays"] for r in older["items"]] == [4, 1]
    assert older["before"] is None


def test_only_exact_owned_copies_merge_and_event_history_survives(
    client, auth_headers, second_user_headers
):
    first, second = create_cards(client, auth_headers)
    event = {"eventId": "second-deck-rating", "rating": "easy"}
    path = ROOT + "/" + second["id"]
    second = client.post(path + "/review", headers=auth_headers, json=event).json()
    first = client.post(
        ROOT + "/" + first["id"] + "/review", headers=auth_headers, json={"rating": "good"}
    ).json()
    versions = {card["id"]: card["updatedAt"] for card in (first, second)}
    merge = ROOT + "/decks/merge"
    body = {"versions": versions, "keep": first["id"]}
    assert client.post(merge, headers=second_user_headers, json=body).status_code == 404
    edited = client.patch(path, headers=auth_headers, json={"back": "Different"}).json()
    assert client.post(merge, headers=auth_headers, json=body).status_code == 409
    versions[second["id"]] = edited["updatedAt"]
    assert client.post(merge, headers=auth_headers, json=body).status_code == 409
    edited = client.patch(
        path, headers=auth_headers, json={"back": first["back"], "isBookmarked": True}
    ).json()
    versions[second["id"]] = edited["updatedAt"]
    result = client.post(merge, headers=auth_headers, json=body)
    assert result.is_success, result.text
    saved = result.json()
    assert saved["isBookmarked"] and saved["id"] == first["id"] and saved["deck"] == "First"
    assert saved["nextReviewAt"] == first["nextReviewAt"]
    assert client.post(path + "/review", headers=auth_headers, json=event).json() == saved
    history = client.get(ROOT + "/reviews/history", headers=auth_headers).json()["items"]
    assert len(history) == 2 and {r["cardId"] for r in history} == {first["id"]}
    assert [r["merged"] for r in history] == [False, True]
