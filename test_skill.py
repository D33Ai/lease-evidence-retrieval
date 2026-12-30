"""Exercise the standalone distribution through its public CLI."""

from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from fixtures import SCHEMA


ROOT = Path(__file__).resolve().parent
BUNDLE = ROOT / "skills" / "lease-evidence-retrieval"


class SkillTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.cwd = Path(temp.name)
        cls.bundle = cls.cwd / "standalone"
        shutil.copytree(BUNDLE, cls.bundle, ignore=shutil.ignore_patterns("__pycache__"))

    def setUp(self):
        self.request = json.loads((self.bundle / "assets/example.json").read_text())

    def cli(self, raw=None, path=None):
        if path is not None:
            args = ["--input", path]
        elif raw is not None:
            args = ["--input", "-"]
        else:
            args = ["--demo"]
        return subprocess.run(
            [sys.executable, "-B", "standalone/scripts/search.py", *args],
            input=raw, cwd=self.cwd, capture_output=True, timeout=10,
        )

    def results(self):
        run = self.cli(json.dumps(self.request).encode())
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertFalse(run.stderr)
        return json.loads(run.stdout)["results"]

    def reject(self, raw):
        run = self.cli(raw)
        self.assertEqual(run.returncode, 2)
        self.assertFalse(run.stdout)
        self.assertTrue(run.stderr)
        self.assertNotIn(b"private-marker", run.stderr)
        self.assertNotIn(b"Traceback", run.stderr)

    def test_packaged_ranker_and_schema_match_benchmark(self):
        scripts = self.bundle / "scripts"
        self.assertEqual((scripts / "retrieval.py").read_bytes(), (ROOT / "retrieval.py").read_bytes())
        self.assertEqual((scripts / "schema.sql").read_text().strip(), SCHEMA.strip())

    def test_demo_verbatim_partial_and_abstention(self):
        run = self.cli()
        self.assertEqual(run.returncode, 0, run.stderr)
        results = json.loads(run.stdout)["results"]
        self.assertEqual(results, self.results())
        self.assertEqual(results[0]["citations"], [{
            "source": "O4", "clause": "rent", "effective": "2025-01-01",
            "quote": self.request["clauses"][0]["body"], "unmatched_terms": [],
        }])
        self.assertEqual(results[1]["citations"][0]["unmatched_terms"], ["inspection"])
        self.assertEqual(results[2], {"question_number": 3, "status": "abstain", "citations": []})
        for marker in (b"4%", b"O7", b"O8", b"O6", b"sam"):
            self.assertNotIn(marker, run.stdout)

    def test_file_input_and_sanitized_path_errors(self):
        run = self.cli(path="standalone/assets/example.json")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout)["results"], self.results())
        path = self.cwd / "private-marker.json"
        for content in (None, b'{"private-marker":'):
            if content is not None:
                path.write_bytes(content)
            run = self.cli(path=str(path))
            self.assertEqual(run.returncode, 2)
            self.assertTrue(run.stderr)
            self.assertFalse(run.stdout)
            self.assertNotIn(b"private-marker", run.stderr)
            self.assertNotIn(b"Traceback", run.stderr)

    def test_newer_restricted_clause_suppresses_previous_version(self):
        self.request["scope"]["as_of"] = "2026-04-30"
        self.assertEqual(self.results()[2]["citations"][0]["source"], "O6")
        self.request["scope"]["as_of"] = "2026-05-01"
        self.assertEqual(self.results()[2]["status"], "abstain")
        self.request["scope"]["reader"] = "lee"
        self.assertEqual(self.results()[2]["citations"][0]["source"], "O7")

    def test_wrong_scope_and_no_match_have_same_shape(self):
        self.request["questions"] = ["parking"]
        empty = self.results()
        self.request["questions"] = ["base rent"]
        for key, value in (("asset", "B"), ("reader", "unknown"), ("workspace", "other")):
            self.request["scope"][key] = value
            self.assertEqual(self.results(), empty)
            self.request["scope"][key] = self.request["memberships"][0][key]
        self.request["memberships"] = []
        self.assertEqual(self.results(), empty)

    def test_wider_search_stays_scoped(self):
        self.request["questions"] = ["base rent increases roof repairs security deposit"]
        self.request["k"] = 10
        copy = dict(self.request["clauses"][0], workspace="other", source="foreign",
                    body=self.request["questions"][0])
        self.request["clauses"].append(copy)
        self.assertEqual([c["source"] for c in self.results()[0]["citations"]], ["O4", "O5"])

    def test_ambiguous_or_malformed_records_fail_the_whole_batch(self):
        for field, bad in (("scope", {"role": "reviewer"}), ("scope", {"as_of": "20260201"}),
                           ("memberships", {"role": "other"}), ("clauses", {"audience": "all"}),
                           ("clauses", {"effective": "2026-02-29"}), ("clauses", {"body": ""}),
                           ("clauses", {"asset": ["A"]})):
            with self.subTest(field=field, bad=bad):
                request = deepcopy(self.request)
                row = request[field] if field == "scope" else request[field][-1]
                row.update(bad)
                self.reject(json.dumps(request).encode())
        for key in ("memberships", "clauses"):
            request = deepcopy(self.request)
            item = dict(request[key][0])
            if key == "clauses":
                item["source"] = "private-marker"
            request[key].append(item)
            self.reject(json.dumps(request).encode())

    def test_invalid_input_never_prints_payload_or_partial_results(self):
        for raw in (b'{"private-marker":', b'{"private-marker":1,"private-marker":2}',
                    b'\xff', b"[" * 2000, b" " * (4 * 1024 * 1024 + 1)):
            self.reject(raw)
        for field, value in (("k", True), ("k", 11), ("questions", ["x"] * 26),
                             ("questions", ["valid", ""]), ("private-marker", 1)):
            self.reject(json.dumps({**self.request, field: value}).encode())


if __name__ == "__main__":
    unittest.main()
