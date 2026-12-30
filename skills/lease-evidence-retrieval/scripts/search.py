"""Return scoped candidate quotes for a trusted local batch of lease questions."""

from contextlib import closing
from dataclasses import asdict
from datetime import date
import json
from pathlib import Path
import re
import sqlite3
import sys

from retrieval import rank, terms, visible_clauses


HERE = Path(__file__).resolve().parent
MAX_BYTES = 4 * 1024 * 1024
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}")
MEMBER = ("reader", "workspace", "asset", "role")
CLAUSE = ("source", "workspace", "asset", "clause", "effective", "audience", "body")
USAGE = "Usage: python3 scripts/search.py (--demo | --input FILE | --input -)"


class InvalidRequest(ValueError):
    """Only fixed error messages and numeric row indexes may reach stderr."""


def unique_object(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            raise InvalidRequest("Duplicate JSON key.")
        data[key] = value
    return data


def fields(row, expected, label):
    if not isinstance(row, dict) or set(row) != set(expected):
        raise InvalidRequest(f"Unexpected or missing fields in {label}.")
    for key, value in row.items():
        if not isinstance(value, str) or not value.strip() or "\x00" in value:
            raise InvalidRequest(f"Expected nonempty text for {label}.{key}.")
        if key == "body":
            if len(value) > 20000:
                raise InvalidRequest(f"Oversized body in {label}.")
        elif key in ("as_of", "effective"):
            if date.fromisoformat(value).isoformat() != value:
                raise InvalidRequest(f"Use YYYY-MM-DD for {label}.{key}.")
        elif not ID.fullmatch(value):
            raise InvalidRequest(f"Invalid ID in {label}.{key}.")
    return tuple(row[key] for key in expected)


def records(data, key, columns):
    rows = data[key]
    if not isinstance(rows, list) or len(rows) > 5000:
        raise InvalidRequest(f"Expected up to 5000 records in {key}.")
    for i, row in enumerate(rows, 1):
        yield fields(row, columns, f"{key} row {i}")


def search(raw: bytes) -> dict:
    if len(raw) > MAX_BYTES:
        raise InvalidRequest("Request exceeds 4 MiB.")
    data = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)
    required = {"scope", "memberships", "clauses", "questions"}
    if not isinstance(data, dict) or set(data) not in (required, required | {"k"}):
        raise InvalidRequest("Expected scope, memberships, clauses, questions and optional k.")
    reader, workspace, asset, as_of = fields(
        data["scope"], ("reader", "workspace", "asset", "as_of"), "scope"
    )
    k = data.get("k", 1)
    if type(k) is not int or not 1 <= k <= 10:
        raise InvalidRequest("Expected an integer k from 1 to 10.")
    questions = data["questions"]
    if not isinstance(questions, list) or not 1 <= len(questions) <= 25:
        raise InvalidRequest("Expected 1 to 25 questions.")
    for question in questions:
        if (not isinstance(question, str) or not question.strip()
                or len(question) > 500 or "\x00" in question):
            raise InvalidRequest("Each question must contain 1 to 500 characters.")
        question.encode("utf-8")  # Reject unpaired Unicode surrogates.

    # Snapshot the authorized evidence once per request. The schema rejects
    # unknown roles and audiences, conflicting memberships and revision ties.
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("PRAGMA temp_store = MEMORY")
        db.executescript((HERE / "schema.sql").read_text(encoding="utf-8"))
        db.executemany("INSERT INTO membership VALUES (?, ?, ?, ?)",
                       records(data, "memberships", MEMBER))
        db.executemany("INSERT INTO clauses VALUES (?, ?, ?, ?, ?, ?, ?)",
                       records(data, "clauses", CLAUSE))
        visible = visible_clauses(db, reader=reader, workspace=workspace,
                                  asset=asset, as_of=date.fromisoformat(as_of))

    results = []
    for i, question in enumerate(questions, 1):
        hits = rank(question, visible, k)
        citations = [
            {**asdict(hit), "unmatched_terms": sorted(terms(question) - terms(hit.quote))}
            for hit in hits
        ]
        results.append({"question_number": i, "status": "candidates" if hits else "abstain",
                        "citations": citations})
    return {"as_of": as_of, "results": results}


def main() -> int:
    args = sys.argv[1:]
    try:
        if args == ["--demo"]:
            raw = (HERE.parent / "assets" / "example.json").read_bytes()
        elif args == ["--input", "-"]:
            raw = sys.stdin.buffer.read(MAX_BYTES + 1)
        elif len(args) == 2 and args[0] == "--input":
            path = Path(args[1])
            if not path.is_file():
                raise InvalidRequest("Expected a readable request file.")
            with path.open("rb") as source:
                raw = source.read(MAX_BYTES + 1)
        elif args in (["--help"], ["-h"]):
            print(USAGE)
            return 0
        else:
            raise InvalidRequest(USAGE)
        result = search(raw)
    except InvalidRequest as error:
        print(error, file=sys.stderr)
        return 2
    except sqlite3.IntegrityError:
        print("Check roles, audiences, memberships, source IDs and revision conflicts.", file=sys.stderr)
        return 2
    except (OSError, sqlite3.Error, ValueError, RecursionError, OverflowError):
        print("Cannot process request. Check UTF-8 JSON, dates and local files.", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
