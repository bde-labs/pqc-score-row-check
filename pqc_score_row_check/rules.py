"""The semantic-v1 score-row rules, pinned to one dataset commit. See README."""
from dataclasses import dataclass
from typing import Any, Dict, FrozenSet, List

SCHEMA_COMMIT = "f1af04bbf941294c227e2eeaf04104d5d2964043"

REQUIRED = ("scanner", "endpoint", "policy", "question", "truth", "answer", "status", "repetitions")
PROPERTIES = (
    "scanner", "endpoint", "policy", "question", "truth", "answer", "status", "stable",
    "answers_stable", "repetition_scores", "repetitions", "over_attestations",
    "under_attestations", "version",
)
POLICIES = frozenset(["strict", "lenient"])
QUESTIONS = (
    "hybrid_supported", "pq_pure_supported", "tls12_supported", "tls13_supported",
    "tls12_handshake_succeeds", "tls13_handshake_succeeds",
    "accepts_classical_from_hybrid_capable_client", "classical_forced_by_hrr",
    "browser_like_outcome", "retry_behaviour",
)
STATUSES = frozenset([
    "correct", "wrong", "abstained", "derived", "unlinked", "unstable", "descriptive_only",
    "excluded",
])
REPETITION_SCORES = STATUSES | frozenset(["not_scored"])
TOKENS = frozenset([
    "accepts_classical_share", "classical", "fail", "hybrid", "no", "not_applicable",
    "retries_to_hybrid", "unknown", "yes",
])
_YES_NO = frozenset(["yes", "no", "unknown"])
_YES_NO_NA = _YES_NO | frozenset(["not_applicable"])
ALLOWED: Dict[str, FrozenSet[str]] = {
    "hybrid_supported": _YES_NO,
    "pq_pure_supported": _YES_NO,
    "tls12_supported": _YES_NO,
    "tls13_supported": _YES_NO,
    "tls12_handshake_succeeds": _YES_NO,
    "tls13_handshake_succeeds": _YES_NO,
    "accepts_classical_from_hybrid_capable_client": _YES_NO_NA,
    "classical_forced_by_hrr": _YES_NO_NA,
    "browser_like_outcome": frozenset(["classical", "hybrid", "fail", "unknown"]),
    "retry_behaviour": frozenset([
        "accepts_classical_share", "retries_to_hybrid", "not_applicable", "unknown",
    ]),
}
CODES = (
    "not_object", "missing_property", "unknown_property", "wrong_type", "not_in_enum",
    "empty_array", "below_minimum", "not_allowed_for_question", "unstable_needs_array",
)
_STRINGS = ("scanner", "endpoint", "version")
_BOOLEANS = ("stable", "answers_stable")
_INTEGERS = ("over_attestations", "under_attestations")
_ENUMS: Dict[str, FrozenSet[str]] = {
    "policy": POLICIES,
    "question": frozenset(QUESTIONS),
    "status": STATUSES,
    "truth": TOKENS,
}


@dataclass(frozen=True)
class Finding:
    code: str
    path: str


def pointer(*parts: Any) -> str:
    """RFC 6901 JSON Pointer; the root is the empty string."""
    out = ""
    for part in parts:
        out += "/" + str(part).replace("~", "~0").replace("/", "~1")
    return out


def _in(value: Any, allowed: FrozenSet[str]) -> bool:
    return isinstance(value, str) and value in allowed


def _is_integer(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return True
    return isinstance(value, float) and value.is_integer()


def _property(name: str, value: Any) -> List[Finding]:
    here = pointer(name)
    if name in _STRINGS:
        return [] if isinstance(value, str) else [Finding("wrong_type", here)]
    if name in _BOOLEANS:
        return [] if isinstance(value, bool) else [Finding("wrong_type", here)]
    if name in _INTEGERS:
        if not _is_integer(value):
            return [Finding("wrong_type", here)]
        return [Finding("below_minimum", here)] if value < 0 else []
    if name in _ENUMS:
        return [] if _in(value, _ENUMS[name]) else [Finding("not_in_enum", here)]
    if name == "repetitions":
        return [] if isinstance(value, list) else [Finding("wrong_type", here)]
    if name == "repetition_scores":
        if not isinstance(value, list):
            return [Finding("wrong_type", here)]
        return [Finding("not_in_enum", pointer(name, i))
                for i, v in enumerate(value) if not _in(v, REPETITION_SCORES)]
    # name == "answer"
    if isinstance(value, str):
        return [] if value in TOKENS else [Finding("not_in_enum", here)]
    if not isinstance(value, list):
        return [Finding("wrong_type", here)]
    if not value:
        return [Finding("empty_array", here)]
    return [Finding("not_in_enum", pointer(name, i))
            for i, v in enumerate(value) if not _in(v, TOKENS)]


def _question_fit(row: Dict[str, Any], allowed: FrozenSet[str]) -> List[Finding]:
    out: List[Finding] = []
    truth = row.get("truth")
    if _in(truth, TOKENS) and truth not in allowed:
        out.append(Finding("not_allowed_for_question", pointer("truth")))
    answer = row.get("answer")
    if _in(answer, TOKENS) and answer not in allowed:
        out.append(Finding("not_allowed_for_question", pointer("answer")))
    if isinstance(answer, list):
        for i, v in enumerate(answer):
            if _in(v, TOKENS) and v not in allowed:
                out.append(Finding("not_allowed_for_question", pointer("answer", i)))
    repetitions = row.get("repetitions")
    if isinstance(repetitions, list):
        for i, item in enumerate(repetitions):
            inner = item.get("answer") if isinstance(item, dict) else None
            if isinstance(inner, dict) and "value" in inner and not _in(inner["value"], allowed):
                out.append(Finding("not_allowed_for_question",
                                   pointer("repetitions", i, "answer", "value")))
    return out


def check(doc: Any) -> List[Finding]:
    """Every finding for one JSON value, in rule order. Empty means valid."""
    if not isinstance(doc, dict):
        return [Finding("not_object", "")]
    out = [Finding("missing_property", pointer(n)) for n in REQUIRED if n not in doc]
    out += [Finding("unknown_property", pointer(n)) for n in sorted(doc) if n not in PROPERTIES]
    for name in PROPERTIES:
        if name in doc:
            out += _property(name, doc[name])
    question = doc.get("question")
    if _in(question, frozenset(QUESTIONS)):
        out += _question_fit(doc, ALLOWED[question])
    if doc.get("status") == "unstable" and "answer" in doc and not isinstance(doc["answer"], list):
        out.append(Finding("unstable_needs_array", pointer("answer")))
    return out
