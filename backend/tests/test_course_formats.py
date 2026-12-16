"""Repeatable extraction, citation, abstention and grading checks across four formats."""

from io import BytesIO
from zipfile import ZipFile

import docx
import pymupdf
import pytest

from app.utils.file_utils import ALLOWED_FORMATS

LINES = [
    "Evaporation moves liquid water into the air as vapour.",
    "Infiltration carries rain from the surface into soil.",
    "Groundwater fills cracks below the water table.",
]


def material(ext):
    output = BytesIO()
    if ext == ".pdf":
        with pymupdf.open() as doc:
            for line in LINES:
                doc.new_page().insert_text((44, 80), line)
            return doc.tobytes()
    if ext == ".docx":
        doc = docx.Document()
        doc.add_paragraph(LINES[0])
        doc.add_table(rows=1, cols=1).cell(0, 0).text = LINES[1]
        doc.add_paragraph(LINES[2])
        doc.save(output)
    elif ext == ".pptx":
        # A minimal package in which filename order disagrees with presentation order.
        with ZipFile(output, "w") as archive:
            archive.writestr(
                "ppt/presentation.xml",
                '<p:pres xmlns:p="urn:p" xmlns:r="urn:r">'
                + "".join(f'<p:sldId r:id="id{i}"/>' for i in [3, 1, 2])
                + "</p:pres>",
            )
            archive.writestr(
                "ppt/_rels/presentation.xml.rels",
                "<rels>"
                + "".join(f'<rel Id="id{i}" Target="slides/slide{i}.xml"/>' for i in [1, 2, 3])
                + "</rels>",
            )
            for i, line in zip([3, 1, 2], LINES):
                archive.writestr(f"ppt/slides/slide{i}.xml", f'<a:t xmlns:a="urn:a">{line}</a:t>')
    else:
        return "\n\n".join(LINES).encode()
    return output.getvalue()


@pytest.mark.parametrize("extension", [".txt", ".pdf", ".docx", ".pptx"])
def test_course_pack_across_formats(extension, client, auth_headers):
    api = "/api/v1"
    mime = sorted(ALLOWED_FORMATS[extension].content_types)[-1]
    upload = client.post(
        api + "/lectures/upload",
        headers=auth_headers,
        files={"file": ("Rivers" + extension, material(extension), mime)},
    )
    assert upload.is_success, upload.text
    lid = upload.json()["lecture_id"]
    doc = client.get(api + "/lectures/" + lid, headers=auth_headers).json()
    assert doc["status"] == "ready", doc.get("error")
    passages = {s["id"]: s["text"] for s in doc["segments"]}
    text = " ".join(passages.values())
    offsets = [text.index(line.split()[0]) for line in LINES]
    assert offsets == sorted(offsets)
    for line in LINES:
        term = line.split()[0]
        answer = client.post(
            api + "/tutor/ask",
            headers=auth_headers,
            json={"lectureId": lid, "question": term, "threadId": term},
        ).json()
        evidence = answer["citations"][0]
        assert term in evidence["quote"] and evidence["quote"] in passages[evidence["segmentId"]]
    missing = client.post(
        api + "/tutor/ask",
        headers=auth_headers,
        json={"lectureId": lid, "question": "Glaciers", "threadId": "absent"},
    ).json()
    assert not missing["citations"] and "do not appear" in missing["answer"]
    quiz = client.get(api + "/quizzes", headers=auth_headers).json()[0]
    assert len({q["question"] for q in quiz["questions"]}) == len(quiz["questions"])
    path = api + "/quizzes/" + quiz["id"] + "/check"
    for q in quiz["questions"]:
        assert len(q["options"]) == len(set(q["options"])) >= 2
        result = client.post(
            path, headers=auth_headers, json={"questionId": q["id"], "selectedIndex": 0}
        ).json()
        key = q["options"][result["correctIndex"]]
        assert key == result["correctAnswer"] and key in text
        assert result["isCorrect"] == (result["correctIndex"] == 0)
