# pqc-score-row-check

Validate post-quantum TLS scanner score rows (hybrid and ML-KEM key exchange answers) before they enter a comparison table.

[![Checks](https://github.com/bde-labs/pqc-score-row-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/pqc-score-row-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing
uvx --from git+https://github.com/bde-labs/pqc-score-row-check pqc-score-row-check row.json

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/pqc-score-row-check
pqc-score-row-check row.json

# Or clone the repository and run the module on the bundled synthetic samples
git clone https://github.com/bde-labs/pqc-score-row-check.git && cd pqc-score-row-check
python3 -B -m pqc_score_row_check samples/valid-row.json
python3 -B -m pqc_score_row_check samples/bad-row.json
bash check
```

Output of `python3 -B -m pqc_score_row_check samples/bad-row.json` (exit code 1):

```text
result: invalid
findings: 3
unknown_property at "/notes"
not_allowed_for_question at "/truth"
unstable_needs_array at "/answer"
```

Check one saved semantic-v1 score-row JSON object offline. A score row
records how one TLS scanner answered one question about hybrid or ML-KEM
key exchange on one lab endpoint. A row with the wrong token, or with an
answer the question does not allow, is not comparable to the rest of the
table.

This tool does not run a scanner. It does not decide whether a scanner is
right. It only checks the row shape. It needs Python 3.9 or newer and the
standard library. It uses no network and writes no files.

## Source

The rules come from `schemas/semantic-v1/score_row.schema.json` in
https://github.com/securagenai/pqc-tls-benchmark-dataset at commit
`f1af04bbf941294c227e2eeaf04104d5d2964043` (JSON Schema draft 2020-12).
The schema file is in that project's Apache-2.0 code tree. No schema file
and no lab data is copied here. Every sample and test row is invented.

A row is valid exactly when a draft 2020-12 validator accepts it against
that schema, with `repetition.schema.json` (the item schema inside
`repetitions`) replaced by `{}`. This tool does not apply the item schema.

## Run

```
python3 -B -m pqc_score_row_check samples/valid-row.json
python3 -B -m pqc_score_row_check --json samples/bad-row.json
```

## Output

Text:

```
result: invalid
findings: 3
unknown_property at "/notes"
not_allowed_for_question at "/truth"
unstable_needs_array at "/answer"
```

`--json` prints one line:
`{"findings": [{"code": ..., "path": ...}], "valid": ...}`.
Each path is a JSON Pointer (RFC 6901); the root is `""`. Paths are always
printed as ASCII JSON strings.

Exit status: 0 valid, 1 invalid, 2 usage or input error. An input error
prints `error: ...` and the usage line on stderr, and nothing on stdout.

## Input errors (exit 2)

First a file larger than 1,048,576 bytes, then bytes that are not UTF-8,
then `[` or `{` nesting deeper than 64. Then the parser rejects, at the
first place it meets one: text that is not JSON (including a byte order
mark or trailing data), `NaN` or `Infinity`, a float that is not finite
(such as `1e999`), a duplicate key in any object, and an integer with
more than 100 digits. Last, a lone surrogate in any string or key.

## Rules, in order

1. `not_object`: the value is not a JSON object. No other rule runs.
2. `missing_property`: each absent required name, in this order:
   `scanner`, `endpoint`, `policy`, `question`, `truth`, `answer`,
   `status`, `repetitions`.
3. `unknown_property`: each name that is not one of the 14 schema names,
   sorted by code point. The 6 optional names are `stable`,
   `answers_stable`, `repetition_scores`, `over_attestations`,
   `under_attestations` and `version`.
4. Each present name, in schema order:
   - `wrong_type`: `scanner`, `endpoint` or `version` is not a string;
     `stable` or `answers_stable` is not `true` or `false`; `repetitions`
     or `repetition_scores` is not an array; `over_attestations` or
     `under_attestations` is not an integer (`3.0` is an integer, `true`
     is not); `answer` is neither a string nor an array.
   - `not_in_enum`: `policy` is not `strict` or `lenient`; `question` is
     not one of the ten names below; `status` is not one of `correct`,
     `wrong`, `abstained`, `derived`, `unlinked`, `unstable`,
     `descriptive_only`, `excluded`; `truth`, a string `answer`, or an
     `answer` item is not one of the nine tokens; a `repetition_scores`
     item is not a status or `not_scored`.
   - `empty_array`: `answer` is `[]`.
   - `below_minimum`: an attestation count is below 0.
5. `not_allowed_for_question`, only when `question` is valid: `truth`, a
   string `answer`, or an `answer` item is a valid token that the question
   does not allow; or `repetitions[i].answer.value` is not allowed, when
   item `i` is an object whose `answer` is an object with a `value` key.
6. `unstable_needs_array`: `status` is `unstable` and `answer` is present
   but is not an array.

The nine tokens are `accepts_classical_share`, `classical`, `fail`,
`hybrid`, `no`, `not_applicable`, `retries_to_hybrid`, `unknown`, `yes`.

| Question | Allowed `truth` and `answer` tokens |
|---|---|
| `hybrid_supported`, `pq_pure_supported`, `tls12_supported`, `tls13_supported`, `tls12_handshake_succeeds`, `tls13_handshake_succeeds` | `yes`, `no`, `unknown` |
| `accepts_classical_from_hybrid_capable_client`, `classical_forced_by_hrr` | `yes`, `no`, `unknown`, `not_applicable` |
| `browser_like_outcome` | `classical`, `hybrid`, `fail`, `unknown` |
| `retry_behaviour` | `accepts_classical_share`, `retries_to_hybrid`, `not_applicable`, `unknown` |

The schema's `if`/`then` blocks pass when `question` or `status` is
missing, which would apply every question rule at once. This tool runs
rules 5 and 6 only when `question` is valid and `status` is `unstable`.
The verdict is the same, because a missing name is already a finding.

## Samples and check

- `samples/valid-row.json`: valid.
- `samples/unstable-row.json`: valid, with an array `answer`.
- `samples/bad-row.json`: invalid, with the three findings shown above.

`bash check` runs the unit tests and the CLI on these samples. It needs
no network and creates no file.

## Contributing

Bug reports and new synthetic score rows (new questions, answer shapes, edge cases) are welcome. Open an issue at https://github.com/bde-labs/pqc-score-row-check/issues or start a conversation at https://github.com/bde-labs/pqc-score-row-check/discussions. Run `bash check` before you send a pull request.
