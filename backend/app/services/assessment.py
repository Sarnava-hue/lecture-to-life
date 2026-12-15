"""Conservative, deterministic grading and validation for generated questions."""

import math
import re
import secrets
import unicodedata


def normalize(value: str) -> str:
    text = unicodedata.normalize("NFC", value).strip().rstrip(".!?").casefold()
    return " ".join(text.split())


def matches_answer(kind: str, submitted: str, expected: str) -> bool:
    """Never infer correctness from a substring or bag of words."""
    if not submitted.strip() or not expected.strip():
        return False
    if kind == "numerical":
        pattern = r"([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)\s*(.*)"
        left, right = (re.fullmatch(pattern, s.strip()) for s in (submitted, expected))
        units = {
            "m": ("distance", 1),
            "cm": ("distance", 0.01),
            "km": ("distance", 1000),
            "mm": ("distance", 0.001),
            "s": ("time", 1),
            "min": ("time", 60),
            "h": ("time", 3600),
            "kg": ("mass", 1000),
            "g": ("mass", 1),
            "mg": ("mass", 0.001),
        }
        if not left or not right:
            return False
        first, scale = units.get(left[2], (left[2], 1))
        second, factor = units.get(right[2], (right[2], 1))
        if first != second:
            return False
        a, b = float(left[1]) * scale, float(right[1]) * factor
        return math.isfinite(a) and math.isfinite(b) and math.isclose(a, b, rel_tol=1e-6)
    return bool(normalize(expected)) and normalize(submitted) == normalize(expected)


def validate_items(questions: list[dict], references: set[str]) -> list[dict]:
    valid = []
    seen = set()
    for item in questions:
        if not isinstance(item, dict) or not isinstance(item.get("question"), str):
            continue
        if not isinstance(item.get("question_type", "mcq"), str) or not isinstance(
            item.get("source_ref", ""), str
        ):
            continue
        if item.get("correct_answer") is not None and not isinstance(item["correct_answer"], str):
            continue
        if item.get("options") is not None and (
            not isinstance(item["options"], list)
            or any(not isinstance(v, str) for v in item["options"])
        ):
            continue
        item = dict(item)
        stem = normalize(item.get("question") or "")
        kind = item.get("question_type", "mcq")
        key = item.get("correct_answer")
        options = list(item.get("options") or [])
        item["options"] = options
        if kind not in {
            "mcq",
            "true_false",
            "numerical",
            "fill_blank",
            "short_answer",
            "long_answer",
            "conceptual",
        }:
            continue
        if not stem or stem in seen or (references and item.get("source_ref") not in references):
            continue
        if options:
            idx = item.get("correct_index")
            if type(idx) is not int or len(options) > 6:
                continue
            labels = {normalize(label) for label in options}
            if (
                not 0 <= idx < len(options)
                or len(labels) != len(options)
                or "" in labels
                or len(options) < 2
                or kind not in {"mcq", "true_false", "numerical"}
            ):
                continue
            if key and normalize(key) != normalize(options[idx]):
                continue
            if kind == "true_false" and labels != {"true", "false"}:
                continue
            key = options[idx]
            if kind == "numerical" and not matches_answer(kind, key, key):
                continue
            if kind != "true_false":
                secrets.SystemRandom().shuffle(options)
            item.update(correct_answer=key, correct_index=options.index(key))
        elif kind in {"mcq", "true_false"} or not normalize(key or ""):
            continue
        elif kind == "numerical" and not matches_answer(kind, key, key):
            continue
        seen.add(stem)
        valid.append(item)
    return valid
