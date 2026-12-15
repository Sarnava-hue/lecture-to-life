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
        if not left or not right or left[2] != right[2]:
            return False
        a, b = float(left[1]), float(right[1])
        return math.isfinite(a) and math.isfinite(b) and math.isclose(a, b, rel_tol=1e-6)
    return bool(normalize(expected)) and normalize(submitted) == normalize(expected)


def validate_items(questions: list[dict], references: set[str]) -> list[dict]:
    valid = []
    seen = set()
    for item in questions:
        stem = normalize(item.get("question") or "")
        kind = item.get("question_type", "mcq")
        key = item.get("correct_answer")
        options = item.get("options") or []
        if kind not in {"mcq", "true_false", "numerical", "fill_blank", "short_answer", "long_answer", "conceptual"}:
            continue
        if not stem or stem in seen or (references and item.get("source_ref") not in references):
            continue
        if options:
            idx = item.get("correct_index")
            if type(idx) is not int or len(options) > 6:
                continue
            labels = {normalize(label) for label in options}
            if (not 0 <= idx < len(options) or len(labels) != len(options)
                    or "" in labels or len(options) < 2
                    or kind not in {"mcq", "true_false", "numerical"}):
                continue
            if key and normalize(key) != normalize(options[idx]):
                continue
            if kind == "true_false" and labels != {"true", "false"}:
                continue
            key = options[idx]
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
