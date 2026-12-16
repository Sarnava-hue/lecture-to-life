import io
from html import escape
from typing import Any

import docx
import pymupdf

from app.models.study_note import StudyNote
from app.services.pdf_runtime import pdf_operation


def _collect_note_lines(
    note: StudyNote,
    lecture_title: str,
    subject: str,
    include_personal: bool = True,
) -> list[tuple[str, str]]:
    """Build ordered (kind, text) blocks shared cleanly by PDF & DOCX exporters."""
    blocks: list[tuple[str, str]] = [
        ("h1", note.title or lecture_title or "Study Notes"),
        (
            "meta",
            f"Lecture: {lecture_title} | Subject: {subject} | "
            f"Mode: {note.summary_mode} | Level: {note.explanation_level}",
        ),
    ]

    if note.summary_text:
        blocks.append(("h2", "Summary"))
        blocks.append(("p", note.summary_text))

    if note.important_concepts:
        blocks.append(("h2", "Important Concepts"))
        for concept in note.important_concepts:
            blocks.append(("bullet", str(concept)))

    if note.definitions:
        blocks.append(("h2", "Definitions"))
        for item in note.definitions:
            term = str(item.get("term") or "").strip()
            definition = str(item.get("definition") or "").strip()
            ref = str(item.get("sourceRef") or item.get("source_ref") or "").strip()
            suffix = f" ({ref})" if ref else ""
            if term and definition:
                blocks.append(("bullet", f"{term}: {definition}{suffix}"))

    if note.formulas:
        blocks.append(("h2", "Formulas"))
        for f in note.formulas:
            name = str(f.get("name") or "Formula")
            expr = str(f.get("expression") or "")
            expl = str(f.get("explanation") or "")
            blocks.append(("bullet", f"{name}: {expr}" + (f" — {expl}" if expl else "")))

    if note.examples:
        blocks.append(("h2", "Examples"))
        for ex in note.examples:
            blocks.append(("h3", str(ex.get("title") or "Example")))
            blocks.append(("p", str(ex.get("content") or "")))

    if note.comparisons:
        blocks.append(("h2", "Comparisons"))
        for comp in note.comparisons:
            blocks.append(("h3", str(comp.get("title") or "Comparison")))
            left_lbl = str(comp.get("leftLabel") or comp.get("left_label") or "Option A")
            right_lbl = str(comp.get("rightLabel") or comp.get("right_label") or "Option B")
            left_pts = "; ".join(str(p) for p in (comp.get("leftPoints") or comp.get("left_points") or []))
            right_pts = "; ".join(str(p) for p in (comp.get("rightPoints") or comp.get("right_points") or []))
            blocks.append(("bullet", f"{left_lbl}: {left_pts}"))
            blocks.append(("bullet", f"{right_lbl}: {right_pts}"))

    if note.advantages_disadvantages:
        blocks.append(("h2", "Advantages & Disadvantages"))
        for pc in note.advantages_disadvantages:
            blocks.append(("h3", str(pc.get("topic") or "Topic")))
            for adv in pc.get("advantages") or []:
                blocks.append(("bullet", f"Advantage: {adv}"))
            for dis in pc.get("disadvantages") or []:
                blocks.append(("bullet", f"Disadvantage: {dis}"))

    if note.sections:
        blocks.append(("h2", "Detailed Sections"))
        for sec in note.sections:
            heading = str(sec.get("heading") or "Section")
            sub = str(sec.get("subheading") or "").strip()
            ref = str(sec.get("sourceRef") or sec.get("source_ref") or "").strip()
            label = heading + (f" — {sub}" if sub else "") + (f" [{ref}]" if ref else "")
            blocks.append(("h3", label))
            blocks.append(("p", str(sec.get("explanation") or "")))

    if note.key_facts:
        blocks.append(("h2", "Key Facts"))
        for fact in note.key_facts:
            blocks.append(("bullet", str(fact)))

    if note.exam_points:
        blocks.append(("h2", "Exam-Oriented Points"))
        for pt in note.exam_points:
            blocks.append(("bullet", str(pt)))

    if note.revision_points:
        blocks.append(("h2", "Quick Revision Checklist"))
        for pt in note.revision_points:
            blocks.append(("bullet", str(pt)))

    if include_personal and note.highlights:
        blocks.append(("h2", "Saved Highlights"))
        for hl in note.highlights:
            note_txt = f" — {hl.get('note')}" if hl.get("note") else ""
            blocks.append(("bullet", f"\"{hl.get('text', '')}\"{note_txt}"))

    if include_personal and note.annotations:
        blocks.append(("h2", "Personal Annotations"))
        for ann in note.annotations:
            target = f"[{ann.get('target')}] " if ann.get("target") else ""
            blocks.append(("bullet", f"{target}{ann.get('content', '')}"))

    if include_personal and note.custom_markdown.strip():
        blocks.append(("h2", "Personal Notes"))
        blocks.append(("p", note.custom_markdown.strip()))

    if note.source_references:
        blocks.append(("h2", "Source References"))
        blocks.append(("p", ", ".join(str(r) for r in note.source_references)))

    return blocks


def note_markdown(note: StudyNote, include_personal: bool) -> str:
    doc = note.document
    blocks = _collect_note_lines(note, (doc.title or doc.filename) if doc else note.title,
                                 doc.subject if doc else "General", include_personal)
    prefixes = {"h1": "# ", "h2": "## ", "h3": "### ", "bullet": "- "}
    return "\n\n".join(prefixes.get(kind, "") + text for kind, text in blocks)


@pdf_operation()
def export_note_to_pdf_bytes(
    note: StudyNote,
    lecture_title: str,
    subject: str,
    include_personal: bool = True,
) -> bytes:
    """Render a structured StudyNote into a cleanly paginated PDF via PyMuPDF."""
    blocks = _collect_note_lines(note, lecture_title, subject, include_personal)

    tags = {"h1", "h2", "h3"}
    parts = []
    for kind, raw_text in blocks:
        tag = kind if kind in tags else "p"
        prefix = "• " if kind == "bullet" else ""
        body = "<br>".join(escape(line) for line in raw_text.strip().splitlines())
        parts.append(f'<{tag} class="{kind}">{prefix}{body}</{tag}>')
    story = pymupdf.Story(
        html="".join(parts),
        user_css="""body { font: 11pt sans-serif; color: #202438; }
            h2 { font-size: 14pt; color: #304889; }
            .meta { font-size: 10pt; color: #4d5668; }
            .bullet { margin-left: 12pt; }""",
    )
    page = pymupdf.paper_rect("a4")
    frame = pymupdf.Rect(48, 50, page.width - 48, page.height - 50)
    with story.write_with_links(lambda number, filled: (page, frame, None)) as doc:
        return doc.tobytes(garbage=4, deflate=True)


def export_note_to_docx_bytes(
    note: StudyNote,
    lecture_title: str,
    subject: str,
    include_personal: bool = True,
) -> bytes:
    """Render a structured StudyNote into a formatted Word (.docx) document."""
    doc = docx.Document()
    blocks = _collect_note_lines(note, lecture_title, subject, include_personal)

    for kind, raw_text in blocks:
        text = raw_text.strip()
        if not text:
            continue
        if kind == "h1":
            doc.add_heading(text, level=1)
        elif kind == "meta":
            p = doc.add_paragraph(text)
            if p.runs:
                p.runs[0].italic = True
        elif kind == "h2":
            doc.add_heading(text, level=2)
        elif kind == "h3":
            doc.add_heading(text, level=3)
        elif kind == "bullet":
            doc.add_paragraph(text, style="List Bullet")
        else:
            doc.add_paragraph(text)

    if note.comparisons:
        for comp in note.comparisons:
            table = doc.add_table(rows=1, cols=2)
            hdr = table.rows[0].cells
            hdr[0].text = str(comp.get("leftLabel") or comp.get("left_label") or "Item A")
            hdr[1].text = str(comp.get("rightLabel") or comp.get("right_label") or "Item B")
            left_pts: list[Any] = list(comp.get("leftPoints") or comp.get("left_points") or [])
            right_pts: list[Any] = list(comp.get("rightPoints") or comp.get("right_points") or [])
            row_count = max(len(left_pts), len(right_pts))
            for i in range(row_count):
                row_cells = table.add_row().cells
                row_cells[0].text = str(left_pts[i]) if i < len(left_pts) else ""
                row_cells[1].text = str(right_pts[i]) if i < len(right_pts) else ""

    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()
