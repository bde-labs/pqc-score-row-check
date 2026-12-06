"""Read one file as strict JSON, or raise InputError."""
import json
import math
import re
from typing import Any, Dict, List, Tuple

MAX_BYTES = 1048576
MAX_DEPTH = 64
MAX_INT_DIGITS = 100
_SPECIAL = re.compile(r'[\[\]{}"\\]')
_SURROGATE = re.compile("[\ud800-\udfff]")


class InputError(Exception):
    pass


class _Reject(ValueError):
    pass


def _pairs(pairs: List[Tuple[str, Any]]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise _Reject("duplicate key in a JSON object")
        out[key] = value
    return out


def _constant(name: str) -> Any:
    raise _Reject("NaN and Infinity are not JSON")


def _float(text: str) -> float:
    value = float(text)
    if not math.isfinite(value):
        raise _Reject("a number is out of range")
    return value


def _int(text: str) -> int:
    if len(text.lstrip("-")) > MAX_INT_DIGITS:
        raise _Reject("an integer has more than %d digits" % MAX_INT_DIGITS)
    return int(text)


def _depth(text: str) -> int:
    """Deepest [ or { nesting outside strings. Linear, so every Python agrees."""
    depth = deepest = 0
    in_string, skip = False, -1
    for m in _SPECIAL.finditer(text):
        i, c = m.start(), m.group()
        if i == skip:
            continue
        if in_string:
            if c == "\\":
                skip = i + 1
            elif c == '"':
                in_string = False
        elif c == '"':
            in_string = True
        elif c in "[{":
            depth += 1
            deepest = max(deepest, depth)
        elif c in "]}":
            depth -= 1
    return deepest


def _has_surrogate(value: Any) -> bool:
    if isinstance(value, str):
        return _SURROGATE.search(value) is not None
    if isinstance(value, list):
        return any(_has_surrogate(v) for v in value)
    if isinstance(value, dict):
        return any(_has_surrogate(k) or _has_surrogate(v) for k, v in value.items())
    return False


def load(data: bytes) -> Any:
    if len(data) > MAX_BYTES:
        raise InputError("file is larger than %d bytes" % MAX_BYTES)
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise InputError("file is not UTF-8")
    if _depth(text) > MAX_DEPTH:
        raise InputError("JSON is nested deeper than %d levels" % MAX_DEPTH)
    try:
        doc = json.loads(
            text,
            object_pairs_hook=_pairs,
            parse_constant=_constant,
            parse_float=_float,
            parse_int=_int,
        )
    except _Reject as e:
        raise InputError(str(e))
    except json.JSONDecodeError:
        raise InputError("file is not valid JSON")
    if _has_surrogate(doc):
        raise InputError("a JSON string holds a lone surrogate")
    return doc
