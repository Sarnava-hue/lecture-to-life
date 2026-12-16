"""Parse plain SRT and WebVTT cue text without interpreting markup as HTML."""

import re

STAMP = r"(?:(?:[0-9]{2,4}):)?[0-5][0-9]:[0-5][0-9][.,][0-9]{3}"
TIMING = re.compile(rf"^({STAMP})[ \t]+-->[ \t]+({STAMP})(?:[ \t].*)?$")
START = re.compile(r"^(?:([0-9]{1,4}):)?([0-5][0-9]):([0-5][0-9](?:[.,][0-9]+)?)")


def start_time(reference: str) -> float | None:
    match = START.match(reference)
    if not match:
        return None
    hours, minutes, seconds = match.groups()
    return int(hours or 0) * 3600 + int(minutes) * 60 + float(seconds.replace(",", "."))


def caption_segments(text: str, lecture_id: int) -> list[dict[str, str]] | None:
    text = text.lstrip("\ufeff").replace("\r\n", "\n").strip()
    if not (
        re.match(r"^WEBVTT(?:\s|$)", text)
        or re.search(r"(?m)^[ \t]*\d{1,4}:\d{2}[:.,][0-9.,]+[ \t]+-->", text)
    ):
        return None
    result = []
    for block in re.split(r"\n[ \t]*\n+", text):
        lines = block.strip().splitlines()
        if not lines or lines[0].split()[0] in {"WEBVTT", "NOTE", "STYLE", "REGION"}:
            continue
        index = 0 if "-->" in lines[0] else 1
        match = TIMING.fullmatch(lines[index].strip()) if index < len(lines) else None
        content = "\n".join(lines[index + 1 :]).strip()
        if not match or not content or "-->" in content:
            raise ValueError("Check caption timing, cue text and blank lines between cues.")
        begin, end = (part.replace(",", ".") for part in match.groups())
        if start_time(end) <= start_time(begin):
            raise ValueError("Each caption must end after it starts.")
        if len(result) >= 10000:
            raise ValueError("Split subtitles longer than 10,000 cues into smaller lectures.")
        number = len(result) + 1
        result.append(
            {
                "id": f"{lecture_id}-c{number}",
                "label": f"Caption {number}",
                "reference": f"{begin}–{end}",
                "text": content,
            }
        )
    if not result:
        raise ValueError("No subtitle cues found. Check the SRT or WebVTT file.")
    result.sort(key=lambda segment: start_time(segment["reference"]))
    return result
