from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import docx
import pymupdf
import pytest
from PIL import Image

from app.utils.file_utils import ALLOWED_FORMATS

IMAGE = Path(__file__).resolve().parents[2] / "examples" / "water-cycle" / "basin.png"


def pack(extension):
    buffer = BytesIO()
    if extension == ".pdf":
        with pymupdf.open() as pdf:
            for title in (
                "Test your recall of water above the surface.",
                "Explore the path below ground.",
            ):
                page = pdf.new_page()
                page.insert_text((50, 50), title)
                page.insert_image(pymupdf.Rect(50, 100, 530, 400), filename=str(IMAGE))
            return pdf.tobytes()
    if extension == ".docx":
        document = docx.Document()
        document.add_paragraph("An aquifer stores water beneath the ground.")
        document.add_picture(str(IMAGE))
        document.save(buffer)
    else:
        with ZipFile(buffer, "w") as slides:
            slides.writestr(
                "ppt/slides/slide1.xml", '<a:t xmlns:a="urn:a">Water moves underground.</a:t>'
            )
            slides.writestr(
                "ppt/slides/_rels/slide1.xml.rels",
                """
                <Relationships>
                <Relationship Id="r1" Type="urn:link/image" Target="../media/figure.png"/>
                <Relationship Id="r2" Type="urn:link/image" Target="https://example.invalid/" TargetMode="External"/>
                </Relationships>""",
            )
            slides.writestr("ppt/media/figure.png", IMAGE.read_bytes())
    return buffer.getvalue()


@pytest.mark.parametrize("extension", [".pdf", ".pptx", ".docx"])
def test_document_figure_masks_and_isolation(extension, client, auth_headers, second_user_headers):
    file = (
        "course" + extension,
        pack(extension),
        sorted(ALLOWED_FORMATS[extension].content_types)[-1],
    )
    result = client.post("/api/v1/lectures/upload", headers=auth_headers, files={"file": file})
    assert result.is_success, result.text
    lid = result.json()["lecture_id"]
    root = "/api/v1/lectures/" + lid + "/diagram"
    panels = root + "/panels"
    assert client.get(panels, headers=second_user_headers).status_code == 404
    assert client.get(panels + "/1", headers=second_user_headers).status_code == 404
    listing = client.get(panels, headers=auth_headers).json()
    assert len(listing) == (2 if extension == ".pdf" else 1)
    assert all(not item["masks"] for item in listing)
    assert client.get(panels + "/99", headers=auth_headers).status_code == 404
    first = client.get(panels + "/1", headers=auth_headers)
    assert (
        first.headers["content-type"] == "image/png"
        and "no-store" in first.headers["cache-control"]
    )
    with Image.open(BytesIO(first.content)) as img:
        assert max(img.size) <= 1600
    mask = {
        "left": 74,
        "top": 60,
        "width": 18,
        "height": 10,
        "prompt": "Water enters soil",
        "answer": "Infiltration",
    }
    body = {"previous": [], "masks": [mask]}
    path = root + "?panel=1"
    assert client.put(path, json=body, headers=second_user_headers).status_code == 404
    assert client.put(path, json=body, headers=auth_headers).json() == [mask]
    assert client.put(path, json=body, headers=auth_headers).status_code == 409
    if extension == ".pdf":
        next_mask = {**mask, "answer": "Another answer"}
        assert client.put(
            root + "?panel=2", json={**body, "masks": [next_mask]}, headers=auth_headers
        ).is_success
    assert client.get(panels, headers=auth_headers).json()[0]["masks"] == [mask]
    answer = {
        "kind": "diagram",
        "prompt": mask["prompt"],
        "index": 0,
        "answer": "Infiltration",
        "panel": 1,
    }
    recall = "/api/v1/recall/" + lid
    assert client.post(recall, json=answer, headers=auth_headers).json()["correct"]
    if extension == ".pdf":
        assert not client.post(recall, json={**answer, "panel": 2}, headers=auth_headers).json()[
            "correct"
        ]
    assert client.post(recall, json={**answer, "panel": 0}, headers=auth_headers).status_code == 409
    assert (
        client.get("/api/v1/lectures/" + lid + "/download", headers=auth_headers).content == file[1]
    )
