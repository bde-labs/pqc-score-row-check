"""Tests for pqc_score_row_check. Every row here is invented."""
import io
import json
import os
import unittest
from typing import Any, Dict, List, Tuple

from pqc_score_row_check.cli import main
from pqc_score_row_check.loader import InputError, load
from pqc_score_row_check.rules import ALLOWED, QUESTIONS, TOKENS, check

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLES = os.path.join(os.path.dirname(HERE), "samples")


def row(**changes: Any) -> Dict[str, Any]:
    base: Dict[str, Any] = {
        "scanner": "example-scanner",
        "endpoint": "endpoint-a",
        "policy": "strict",
        "question": "hybrid_supported",
        "truth": "yes",
        "answer": "no",
        "status": "wrong",
        "repetitions": [],
    }
    base.update(changes)
    return base


def codes(doc: Any) -> List[Tuple[str, str]]:
    return [(f.code, f.path) for f in check(doc)]


def run(argv: List[str], reader: Any = None) -> Tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    if reader is None:
        code = main(argv, out, err)
    else:
        code = main(argv, out, err, reader)
    return code, out.getvalue(), err.getvalue()


class LoaderTests(unittest.TestCase):
    def bad(self, data: bytes, message: str) -> None:
        with self.assertRaises(InputError) as ctx:
            load(data)
        self.assertEqual(str(ctx.exception), message)

    def test_size_and_utf8(self) -> None:
        self.bad(b" " * 1048577, "file is larger than 1048576 bytes")
        self.assertEqual(load(b" " * 1048574 + b"{}"), {})
        self.bad(b'{"scanner": "\xff"}', "file is not UTF-8")
        self.bad(b'\xef\xbb\xbf{}', "file is not valid JSON")

    def test_invalid_json_and_constants(self) -> None:
        for data in (b"", b"{", b"{} {}", b"{'a': 1}", b'{"a": "\x01"}', b"[1,]"):
            self.bad(data, "file is not valid JSON")
        for data in (b"NaN", b"[Infinity]", b'{"a": -Infinity}'):
            self.bad(data, "NaN and Infinity are not JSON")
        self.bad(b"[1e999]", "a number is out of range")
        self.assertEqual(load(b"[1e308, -0, -0.0]"), [1e308, 0, -0.0])

    def test_duplicate_key_depth_and_long_int(self) -> None:
        self.bad(b'{"a": 1, "b": {"c": 1, "c": 2}}', "duplicate key in a JSON object")
        self.assertEqual(load(b"[" * 64 + b"]" * 64), load(b"[" * 64 + b"]" * 64))
        self.bad(b"[" * 65 + b"]" * 65, "JSON is nested deeper than 64 levels")
        self.assertEqual(len(load(b"[" + b"[]," * 70 + b"[]]")), 71)
        self.assertEqual(load(b'["[[[[\\"", {}]'), ['[[[["', {}])
        self.assertEqual(load(b'["\\"' + b"[" * 70 + b'"]'), ['"' + "[" * 70])
        self.assertEqual(load(b"-" + b"9" * 100), -int("9" * 100))
        self.bad(b"1" * 101, "an integer has more than 100 digits")

    def test_lone_surrogate(self) -> None:
        self.bad(b'{"a": "\\ud800"}', "a JSON string holds a lone surrogate")
        self.bad(b'{"\\udfff": 1}', "a JSON string holds a lone surrogate")
        self.bad(b'[1, ["\\ud800"]]', "a JSON string holds a lone surrogate")
        self.assertEqual(load(b'"\\ud83d\\ude00"'), "\U0001F600")


class ShapeTests(unittest.TestCase):
    def test_not_object(self) -> None:
        for doc in ([], [row()], "row", 1, None, True):
            self.assertEqual(codes(doc), [("not_object", "")])

    def test_missing_properties_in_schema_order(self) -> None:
        self.assertEqual(codes({}), [
            ("missing_property", "/scanner"), ("missing_property", "/endpoint"),
            ("missing_property", "/policy"), ("missing_property", "/question"),
            ("missing_property", "/truth"), ("missing_property", "/answer"),
            ("missing_property", "/status"), ("missing_property", "/repetitions"),
        ])
        doc = row(truth="hybrid", answer=["classical"], status="unstable")
        del doc["question"]
        self.assertEqual(codes(doc), [("missing_property", "/question")])
        doc = row(truth="hybrid")
        del doc["status"]
        self.assertEqual(codes(doc), [
            ("missing_property", "/status"), ("not_allowed_for_question", "/truth"),
        ])

    def test_unknown_properties_sorted_and_optional_allowed(self) -> None:
        self.assertEqual(codes(row(stable=True, answers_stable=False, repetition_scores=[],
                                   over_attestations=0, under_attestations=2,
                                   version="")), [])
        doc = row(**{"notes": 1, "Answer": "yes", "a/b~c": None, "\u00e9": 0})
        self.assertEqual(codes(doc), [
            ("unknown_property", "/Answer"), ("unknown_property", "/a~1b~0c"),
            ("unknown_property", "/notes"), ("unknown_property", "/\u00e9"),
        ])

    def test_property_types(self) -> None:
        self.assertEqual(codes(row(scanner=1, endpoint=None, version=[])), [
            ("wrong_type", "/scanner"), ("wrong_type", "/endpoint"), ("wrong_type", "/version"),
        ])
        self.assertEqual(codes(row(scanner="", endpoint="")), [])
        self.assertEqual(codes(row(stable=0, answers_stable="true")), [
            ("wrong_type", "/stable"), ("wrong_type", "/answers_stable"),
        ])
        self.assertEqual(codes(row(repetitions={}, repetition_scores="correct")), [
            ("wrong_type", "/repetition_scores"), ("wrong_type", "/repetitions"),
        ])
        for good in (0, 7, 3.0, -0.0, 10 ** 40):
            self.assertEqual(codes(row(over_attestations=good, under_attestations=good)), [])
        for bad in (True, 1.5, "1", None, [1]):
            self.assertEqual(codes(row(over_attestations=bad)),
                             [("wrong_type", "/over_attestations")])


class EnumTests(unittest.TestCase):
    def test_enums(self) -> None:
        self.assertEqual(codes(row(policy="Strict", question="hybrid", status="ok",
                                   truth="maybe")), [
            ("not_in_enum", "/policy"), ("not_in_enum", "/question"),
            ("not_in_enum", "/truth"), ("not_in_enum", "/status"),
        ])
        self.assertEqual(codes(row(policy=None, question=1, status=["wrong"], truth=True)), [
            ("not_in_enum", "/policy"), ("not_in_enum", "/question"),
            ("not_in_enum", "/truth"), ("not_in_enum", "/status"),
        ])
        for policy in ("strict", "lenient"):
            self.assertEqual(codes(row(policy=policy)), [])
        for status in ("correct", "wrong", "abstained", "derived", "unlinked",
                       "descriptive_only", "excluded"):
            self.assertEqual(codes(row(status=status)), [])

    def test_answer_forms(self) -> None:
        self.assertEqual(codes(row(answer="maybe")), [("not_in_enum", "/answer")])
        self.assertEqual(codes(row(answer=[])), [("empty_array", "/answer")])
        self.assertEqual(codes(row(answer=["yes", "maybe", 1, "no", "yes"])), [
            ("not_in_enum", "/answer/1"), ("not_in_enum", "/answer/2"),
        ])
        for bad in (None, 1, True, {"value": "yes"}):
            self.assertEqual(codes(row(answer=bad)), [("wrong_type", "/answer")])

    def test_repetition_scores_and_minimum(self) -> None:
        self.assertEqual(codes(row(repetition_scores=["not_scored", "correct", "skip", None])), [
            ("not_in_enum", "/repetition_scores/2"), ("not_in_enum", "/repetition_scores/3"),
        ])
        self.assertEqual(codes(row(over_attestations=-1, under_attestations=-2.0)), [
            ("below_minimum", "/over_attestations"), ("below_minimum", "/under_attestations"),
        ])


class QuestionTests(unittest.TestCase):
    def test_allowed_sets_for_all_ten_questions(self) -> None:
        self.assertEqual(len(QUESTIONS), 10)
        expected = {
            "hybrid_supported": "no unknown yes",
            "pq_pure_supported": "no unknown yes",
            "tls12_supported": "no unknown yes",
            "tls13_supported": "no unknown yes",
            "tls12_handshake_succeeds": "no unknown yes",
            "tls13_handshake_succeeds": "no unknown yes",
            "accepts_classical_from_hybrid_capable_client": "no not_applicable unknown yes",
            "classical_forced_by_hrr": "no not_applicable unknown yes",
            "browser_like_outcome": "classical fail hybrid unknown",
            "retry_behaviour": "accepts_classical_share not_applicable retries_to_hybrid unknown",
        }
        for question in QUESTIONS:
            self.assertEqual(" ".join(sorted(ALLOWED[question])), expected[question])
            for token in sorted(TOKENS):
                found = codes(row(question=question, truth=token, answer=[token]))
                if token in ALLOWED[question]:
                    self.assertEqual(found, [])
                else:
                    self.assertEqual(found, [("not_allowed_for_question", "/truth"),
                                             ("not_allowed_for_question", "/answer/0")])

    def test_question_fit_needs_valid_question(self) -> None:
        self.assertEqual(codes(row(question="browser_like_outcome", answer="yes")), [
            ("not_allowed_for_question", "/truth"), ("not_allowed_for_question", "/answer"),
        ])
        self.assertEqual(codes(row(question="browser_like_outcome", truth="maybe",
                                   answer=["hybrid", "maybe", "no"])), [
            ("not_in_enum", "/truth"), ("not_in_enum", "/answer/1"),
            ("not_allowed_for_question", "/answer/2"),
        ])
        self.assertEqual(codes(row(question="Hybrid_supported", truth="classical")), [
            ("not_in_enum", "/question"),
        ])

    def test_repetition_answer_value(self) -> None:
        reps = [
            {"answer": {"value": "yes"}},
            {"answer": {"value": "hybrid"}},
            {"answer": {"value": None}},
            {"answer": {"value": ["yes"]}},
            {"answer": {"other": "hybrid"}},
            {"answer": "hybrid"},
            "not an object",
            {"rep": 1},
            {"answer": {"value": "no"}, "anything": [1, 2]},
        ]
        self.assertEqual(codes(row(repetitions=reps)), [
            ("not_allowed_for_question", "/repetitions/1/answer/value"),
            ("not_allowed_for_question", "/repetitions/2/answer/value"),
            ("not_allowed_for_question", "/repetitions/3/answer/value"),
        ])
        self.assertEqual(codes(row(question="nope", repetitions=reps)), [
            ("not_in_enum", "/question"),
        ])

    def test_unstable_needs_array(self) -> None:
        self.assertEqual(codes(row(status="unstable", answer="yes")),
                         [("unstable_needs_array", "/answer")])
        self.assertEqual(codes(row(status="unstable", answer=["yes"])), [])
        self.assertEqual(codes(row(status="unstable", answer="hybrid")), [
            ("not_allowed_for_question", "/answer"), ("unstable_needs_array", "/answer"),
        ])
        self.assertEqual(codes(row(status="unstable", answer=None)), [
            ("wrong_type", "/answer"), ("unstable_needs_array", "/answer"),
        ])
        doc = row(status="unstable")
        del doc["answer"]
        self.assertEqual(codes(doc), [("missing_property", "/answer")])


class CliTests(unittest.TestCase):
    def test_samples_text_output(self) -> None:
        for name in ("valid-row.json", "unstable-row.json"):
            self.assertEqual(run([os.path.join(SAMPLES, name)]), (0, "result: valid\n", ""))
        self.assertEqual(run([os.path.join(SAMPLES, "bad-row.json")]), (1, (
            "result: invalid\n"
            "findings: 3\n"
            'unknown_property at "/notes"\n'
            'not_allowed_for_question at "/truth"\n'
            'unstable_needs_array at "/answer"\n'
        ), ""))

    def test_json_output(self) -> None:
        code, out, err = run(["--json", os.path.join(SAMPLES, "bad-row.json")])
        self.assertEqual((code, err), (1, ""))
        self.assertEqual(out, (
            '{"findings": [{"code": "unknown_property", "path": "/notes"}, '
            '{"code": "not_allowed_for_question", "path": "/truth"}, '
            '{"code": "unstable_needs_array", "path": "/answer"}], "valid": false}\n'
        ))
        code, out, err = run([os.path.join(SAMPLES, "valid-row.json"), "--json"])
        self.assertEqual((code, out, err), (0, '{"findings": [], "valid": true}\n', ""))

    def test_usage_errors_exit_2(self) -> None:
        usage = "usage: pqc-score-row-check [--json] FILE\n"
        self.assertEqual(run([]), (2, "", "error: give exactly one FILE, got 0\n" + usage))
        self.assertEqual(run(["a", "b"]), (2, "", "error: give exactly one FILE, got 2\n" + usage))
        self.assertEqual(run(["-x", "a"]), (2, "", 'error: unknown option "-x"\n' + usage))
        missing = os.path.join(SAMPLES, "missing.json")
        self.assertEqual(run([missing]), (2, "", "error: " + json.dumps(missing) +
                                          ": no such file\n" + usage))
        self.assertEqual(run([SAMPLES]), (2, "", "error: " + json.dumps(SAMPLES) +
                                          ": is a directory\n" + usage))

        def reader(path: str) -> bytes:
            if path == "locked":
                raise PermissionError(13, "denied")
            return {"nan": b"[NaN]", "dup": b'{"a":1,"a":1}', "bin": b"\xff"}[path]

        self.assertEqual(run(["nan"], reader)[0], 2)
        self.assertEqual(run(["dup"], reader), (2, "", "error: duplicate key in a JSON object\n"
                                                + usage))
        self.assertEqual(run(["--", "bin"], reader), (2, "", "error: file is not UTF-8\n" + usage))
        self.assertEqual(run(["locked"], reader), (2, "", 'error: "locked": cannot read '
                                                   "(PermissionError)\n" + usage))
        code, out, err = run(["\udcff.json"])
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(err, 'error: "\\udcff.json": no such file\n' + usage)

    def test_help_exit_0(self) -> None:
        code, out, err = run(["--help"])
        self.assertEqual((code, err), (0, ""))
        self.assertTrue(out.startswith("usage: pqc-score-row-check [--json] FILE\n"))
        self.assertIn("Exit status: 0 valid, 1 invalid, 2 usage or input error.", out)
        self.assertEqual(run(["x", "-h"])[0:2], (0, out))

    def test_pointer_escaping_ascii(self) -> None:
        def reader(path: str) -> bytes:
            return json.dumps(row(**{"\u00e9/\n": 1, "~": 2}), ensure_ascii=False).encode()

        code, out, err = run(["f"], reader)
        self.assertEqual((code, err), (1, ""))
        self.assertEqual(out, (
            "result: invalid\nfindings: 2\n"
            'unknown_property at "/~0"\n'
            'unknown_property at "/\\u00e9~1\\n"\n'
        ))
        code, out, err = run(["--json", "f"], reader)
        self.assertEqual(json.loads(out)["findings"][1], {"code": "unknown_property",
                                                         "path": "/\u00e9~1\n"})
        self.assertTrue(out.isascii())


if __name__ == "__main__":
    unittest.main()
