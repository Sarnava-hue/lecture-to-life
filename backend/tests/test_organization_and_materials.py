import io
import zipfile
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient
from PIL import Image

from app.main import app


def _build_sample_pptx() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            "ppt/slides/slide1.xml",
            (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
                'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
                "<p:cSld><p:spTree><p:sp><p:txBody><a:p><a:r>"
                "<a:t>Transformers Architecture</a:t>"
                "</a:r></a:p><a:p><a:r>"
                "<a:t>Self-attention relates all tokens in a sequence.</a:t>"
                "</a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld></p:sld>"
            ),
        )
    return buf.getvalue()


def _build_sample_png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (80, 40), "white").save(buf, format="PNG")
    return buf.getvalue()


def test_organization_crud_filters_and_user_isolation(
    client: TestClient,
    auth_headers: dict[str, str],
    second_user_headers: dict[str, str],
) -> None:
    subj_res = client.post(
        "/api/v1/subjects",
        headers=auth_headers,
        json={"name": "Artificial Intelligence", "color": "#4f46e5"},
    )
    assert subj_res.status_code == 201
    subject_id = subj_res.json()["id"]

    course_res = client.post(
        "/api/v1/courses",
        headers=auth_headers,
        json={
            "title": "Deep Learning",
            "code": "CS-401",
            "subjectId": int(subject_id),
        },
    )
    assert course_res.status_code == 201
    course_id = course_res.json()["id"]

    folder_res = client.post(
        "/api/v1/folders",
        headers=auth_headers,
        json={"name": "Week 1", "subjectId": int(subject_id)},
    )
    assert folder_res.status_code == 201
    folder_id = folder_res.json()["id"]

    # User 2 cannot attach User 1's subject/course/folder.
    forbidden_upload = client.post(
        "/api/v1/lectures/upload",
        headers=second_user_headers,
        files={"file": ("notes.txt", b"Test content", "text/plain")},
        data={"subject_id": subject_id},
    )
    assert forbidden_upload.status_code == 404

    upload_res = client.post(
        "/api/v1/lectures/upload",
        headers=auth_headers,
        files={"file": ("attention.txt", b"Self attention weights.", "text/plain")},
        data={
            "title": "Attention Mechanisms",
            "subject_id": subject_id,
            "course_id": course_id,
            "folder_id": folder_id,
            "tags": '["midterm","transformers"]',
        },
    )
    assert upload_res.status_code == 201
    lecture_id = upload_res.json()["lecture_id"]

    lecture = client.get(
        f"/api/v1/lectures/{lecture_id}", headers=auth_headers
    ).json()
    assert lecture["subjectId"] == subject_id
    assert lecture["courseId"] == course_id
    assert lecture["courseTitle"] == "Deep Learning"
    assert lecture["folderId"] == folder_id
    assert lecture["folderName"] == "Week 1"
    assert set(lecture["tags"]) == {"midterm", "transformers"}

    # Filtered listing returns only matching materials.
    by_tag = client.get(
        "/api/v1/lectures",
        headers=auth_headers,
        params={"tag": "midterm", "course_id": course_id},
    )
    assert by_tag.status_code == 200
    assert len(by_tag.json()) == 1

    miss_tag = client.get(
        "/api/v1/lectures",
        headers=auth_headers,
        params={"tag": "nonexistent"},
    )
    assert miss_tag.status_code == 200
    assert miss_tag.json() == []

    # PATCH updates tags, title, and keeps linked Subject canonical while allowing null resets.
    second_subj = client.post(
        "/api/v1/subjects",
        headers=auth_headers,
        json={"name": "Neural Networks"},
    ).json()
    patch_res = client.patch(
        f"/api/v1/lectures/{lecture_id}",
        headers=auth_headers,
        json={
            "title": "Attention Updated",
            "subject": "Stale Name",
            "subjectId": int(second_subj["id"]),
            "tags": ["finals"],
        },
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["title"] == "Attention Updated"
    assert patch_res.json()["subjectId"] == second_subj["id"]
    assert patch_res.json()["courseId"] is None
    assert patch_res.json()["folderId"] is None
    conflicting = client.patch(
        f"/api/v1/lectures/{lecture_id}", headers=auth_headers,
        json={"courseId": int(course_id)},
    )
    assert conflicting.status_code == 400
    assert patch_res.json()["subject"] == "Neural Networks"
    assert patch_res.json()["tags"] == ["finals"]

    # Course & folder updates reject circular nesting and allow clearing nullable parent/subject links.
    sub_folder = client.post(
        "/api/v1/folders",
        headers=auth_headers,
        json={"name": "Sub Week 1", "parentId": int(folder_id)},
    )
    assert sub_folder.status_code == 201
    sub_folder_id = sub_folder.json()["id"]

    circular = client.patch(
        f"/api/v1/folders/{folder_id}",
        headers=auth_headers,
        json={"parentId": int(sub_folder_id)},
    )
    assert circular.status_code == 400

    cleared_folder = client.patch(
        f"/api/v1/folders/{sub_folder_id}",
        headers=auth_headers,
        json={"parentId": None, "subjectId": None},
    )
    assert cleared_folder.status_code == 200
    assert cleared_folder.json()["parentId"] is None
    assert cleared_folder.json()["subjectId"] is None

    cleared_course = client.patch(
        f"/api/v1/courses/{course_id}",
        headers=auth_headers,
        json={"subjectId": None},
    )
    assert cleared_course.status_code == 200
    assert cleared_course.json()["subjectId"] is None


def test_subject_merge_and_detach_keep_courses_folders_and_study_items(client, auth_headers, second_user_headers):
    api = "/api/v1"

    def create(route, **data):
        response = client.post(api + route, headers=auth_headers, json=data)
        assert response.status_code == 201, response.text
        return response.json()["id"]

    source = create("/subjects", name="Water")
    target = create("/subjects", name="Earth")
    course = create("/courses", title="Hydrology", subjectId=source)
    folder = create("/folders", name="Week 1", subjectId=source)
    uploaded = client.post(api + "/lectures/upload", headers=auth_headers, files={
        "file": ("notes.txt", b"Water moves through soil by infiltration.", "text/plain"),
    }, data={"subject_id": source, "course_id": course, "folder_id": folder})
    lecture = api + "/lectures/" + uploaded.json()["lecture_id"]
    assert client.patch(lecture, headers=auth_headers, json={"isArchived": True}).is_success
    path = api + "/subjects/" + source
    body = {"destination": target, "sourceName": "Water", "destinationName": "Earth"}
    assert client.post(path + "/merge", headers=second_user_headers, json=body).status_code == 404
    assert client.patch(path, headers=auth_headers, json={"name": "Rain"}).is_success
    assert client.post(path + "/merge", headers=auth_headers, json=body).status_code == 409
    body["sourceName"] = "Rain"
    assert client.post(path + "/merge", headers=auth_headers, json=body).status_code == 204
    for name, expected in [("Earth", target), ("General", None)]:
        if not expected:
            assert client.delete(api + "/subjects/" + target, headers=auth_headers).is_success
        doc = client.get(lecture, headers=auth_headers).json()
        assert doc["isArchived"] and doc["subjectId"] == expected and doc["subject"] == name
        assert doc["courseId"] == course and doc["folderId"] == folder
        for route in ("/courses", "/folders"):
            rows = client.get(api + route, headers=auth_headers).json()
            assert len(rows) == 1 and rows[0]["subjectId"] == expected


def test_duplicate_detection_multimodal_formats_and_preview(
    client: TestClient,
    auth_headers: dict[str, str],
    second_user_headers: dict[str, str],
    upload_dir: Path,
) -> None:
    # Fake Gemini client for image OCR & video transcription verification.
    class _MediaModels:
        def generate_content(self, *, contents, config=None, **_kwargs):
            if getattr(config, "response_schema", None) is not None:
                return SimpleNamespace(
                    text='{"summary":"Lecture summary","key_takeaways":["Point 1"],"concept_nodes":[],"concept_edges":[],"flashcards":[],"quiz":null}'
                )
            return SimpleNamespace(text="Whiteboard equation E = mc^2.")

    app.state.gemini_client = SimpleNamespace(
        files=SimpleNamespace(upload=lambda **_kw: SimpleNamespace(uri="files/v")),
        models=_MediaModels(),
    )

    pptx_bytes = _build_sample_pptx()
    first = client.post(
        "/api/v1/lectures/upload",
        headers=auth_headers,
        files={
            "file": (
                "slides.pptx",
                pptx_bytes,
                "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            )
        },
        data={"title": "Transformers Deck", "targets": '["summary"]'},
    )
    assert first.status_code == 201
    first_id = first.json()["lecture_id"]

    first_detail = client.get(
        f"/api/v1/lectures/{first_id}", headers=auth_headers
    ).json()
    assert first_detail["sourceType"] == "pptx"
    assert first_detail["duration"] == "1 slide"
    assert "Self-attention" in first_detail["segments"][0]["text"]
    assert first_detail["fileHash"]

    # Re-uploading identical bytes for same user triggers 409 without keeping orphan file.
    before_count = len(list(upload_dir.iterdir()))
    dup = client.post(
        "/api/v1/lectures/upload",
        headers=auth_headers,
        files={
            "file": (
                "slides_copy.pptx",
                pptx_bytes,
                "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            )
        },
        data={"title": "Duplicate Deck"},
    )
    assert dup.status_code == 409
    assert dup.headers.get("x-duplicate-lecture-id") == first_id
    assert len(list(upload_dir.iterdir())) == before_count

    # Different user CAN upload identical bytes (privacy: no cross-user dedup leakage).
    other_user_upload = client.post(
        "/api/v1/lectures/upload",
        headers=second_user_headers,
        files={
            "file": (
                "slides.pptx",
                pptx_bytes,
                "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            )
        },
        data={"targets": '["summary"]'},
    )
    assert other_user_upload.status_code == 201

    # Same user with allow_duplicate=true succeeds.
    forced = client.post(
        "/api/v1/lectures/upload",
        headers=auth_headers,
        files={
            "file": (
                "slides_copy.pptx",
                pptx_bytes,
                "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            )
        },
        data={"allow_duplicate": "true", "targets": '["summary"]'},
    )
    assert forced.status_code == 201

    # Image upload + inline preview endpoint + nosniff header.
    png_bytes = _build_sample_png()
    img_res = client.post(
        "/api/v1/lectures/upload",
        headers=auth_headers,
        files={"file": ("board.png", png_bytes, "image/png")},
        data={"title": "Board Photo", "targets": '["summary"]'},
    )
    assert img_res.status_code == 201
    img_id = img_res.json()["lecture_id"]

    img_detail = client.get(
        f"/api/v1/lectures/{img_id}", headers=auth_headers
    ).json()
    assert img_detail["sourceType"] == "image"

    preview_res = client.get(
        f"/api/v1/lectures/{img_id}/preview", headers=auth_headers
    )
    assert preview_res.status_code == 200
    assert preview_res.headers.get("x-content-type-options") == "nosniff"
    assert preview_res.content == png_bytes

    assert (
        client.get(
            f"/api/v1/lectures/{img_id}/preview", headers=second_user_headers
        ).status_code
        == 404
    )

    # Video (.mov) validation & sourceType mapping.
    mov_res = client.post(
        "/api/v1/lectures/upload",
        headers=auth_headers,
        files={"file": ("clip.mov", b"\x00\x00\x00\x14ftypqt  \x00\x00\x02\x00", "video/quicktime")},
        data={"title": "Lab Video", "targets": '["summary"]'},
    )
    assert mov_res.status_code == 201
    mov_detail = client.get(
        f"/api/v1/lectures/{mov_res.json()['lecture_id']}", headers=auth_headers
    ).json()
    assert mov_detail["sourceType"] == "video"
