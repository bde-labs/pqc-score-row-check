"""Command line: python3 -B -m pqc_score_row_check [--json] FILE"""
import json
import sys
from typing import Callable, List, TextIO, Tuple

from .loader import MAX_BYTES, InputError, load
from .rules import Finding, check

USAGE = "usage: pqc-score-row-check [--json] FILE"
HELP = """\
usage: pqc-score-row-check [--json] FILE

Check one saved semantic-v1 score-row JSON object offline against the
pinned score_row schema rules. It does not run a scanner and does not
decide whether a scanner is right. It only checks the row shape.

  --json      print one JSON object instead of text
  -h, --help  show this help

Exit status: 0 valid, 1 invalid, 2 usage or input error.
"""
Reader = Callable[[str], bytes]


def _read(path: str) -> bytes:
    with open(path, "rb") as f:
        return f.read(MAX_BYTES + 1)


def _show(text: str) -> str:
    return json.dumps(text, ensure_ascii=True)


def _parse_args(argv: List[str]) -> Tuple[bool, bool, str]:
    as_json, files = False, []
    for i, a in enumerate(argv):
        if a in ("-h", "--help"):
            return False, True, ""
        if a == "--json":
            as_json = True
        elif a == "--":
            files.extend(argv[i + 1:])
            break
        elif a.startswith("-"):
            raise InputError("unknown option " + _show(a))
        else:
            files.append(a)
    if len(files) != 1:
        raise InputError("give exactly one FILE, got %d" % len(files))
    return as_json, False, files[0]


def _load(path: str, reader: Reader) -> bytes:
    try:
        return reader(path)
    except FileNotFoundError:
        raise InputError(_show(path) + ": no such file")
    except IsADirectoryError:
        raise InputError(_show(path) + ": is a directory")
    except OSError as e:
        raise InputError(_show(path) + ": cannot read (" + type(e).__name__ + ")")


def _text(findings: List[Finding]) -> str:
    if not findings:
        return "result: valid\n"
    lines = ["result: invalid", "findings: %d" % len(findings)]
    lines += ["%s at %s" % (f.code, _show(f.path)) for f in findings]
    return "\n".join(lines) + "\n"


def _json(findings: List[Finding]) -> str:
    out = {
        "findings": [{"code": f.code, "path": f.path} for f in findings],
        "valid": not findings,
    }
    return json.dumps(out, ensure_ascii=True, sort_keys=True) + "\n"


def main(argv: List[str], stdout: TextIO, stderr: TextIO, reader: Reader = _read) -> int:
    try:
        as_json, want_help, path = _parse_args(argv)
        if want_help:
            stdout.write(HELP)
            return 0
        doc = load(_load(path, reader))
    except InputError as e:
        stderr.write("error: " + str(e) + "\n" + USAGE + "\n")
        return 2
    findings = check(doc)
    stdout.write(_json(findings) if as_json else _text(findings))
    return 1 if findings else 0


def main_cli() -> int:
    """Console-script entry point: run main() on the process arguments."""
    return main(sys.argv[1:], sys.stdout, sys.stderr)
