"""Synthetic permission forms and simulated downloads. No external data needed."""

import hashlib
import json
import unittest
from contextlib import redirect_stdout
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.scope import source

ANSWERS = (
    ("Yes, always share", "ALWAYS"),
    ("Yes, but ask me next time", "YES_ASK"),
    ("No, but ask me next time", "NO_ASK"),
    ("No, never share", "NEVER"),
)


def questions():
    return [
        {"id": i, "query": f"Fictional task {i}?", "domain": f"area-{i % 3}"} for i in range(65)
    ]


def user(key, valid, start=0):
    tasks = []
    for i in range(start, start + 20):
        query = i % 65
        tasks.append({"id": query, "query": f"Fictional task {query}?", "answer": {}})
    return {"uuid": key, "Valid": valid, "task3": tasks, "unused": "do not include"}


class ScopeAlignmentTests(unittest.TestCase):
    def test_ordinal_order_empty_answers_exact_keys_and_four_labels(self):
        last, first = user("zulu", True, 45), user("alfa", False)
        keys = ["Box, one, two", " Box, one, two ", "Box,one,two", "BOX, one, two"]
        for item, (raw, _) in zip(keys, ANSWERS, strict=True):
            last["task3"][-1]["answer"][item] = raw
        first["task3"][0]["answer"] = {keys[0]: ANSWERS[0][0]}
        rows, empty = source._align([last, first], questions()[::-1])
        self.assertEqual(empty, 38)
        self.assertEqual(
            rows[0],
            {
                "person": 1,
                "valid": False,
                "query": 0,
                "domain": "area-0",
                "item": keys[0],
                "label": "ALWAYS",
            },
        )
        self.assertCountEqual(
            rows[1:],
            [
                {"person": 2, "valid": True, "query": 64, "domain": "area-1", "item": k, "label": v}
                for k, (_, v) in zip(keys, ANSWERS, strict=True)
            ],
        )
        last["task3"].reverse()
        self.assertEqual(source._align([first, last], questions()), (rows, empty))

    def test_empty_answer_preserves_person_ordinals_and_contributes_no_rows(self):
        a, b = user("first", False), user("second", True)
        b["task3"][3]["answer"] = {"Box, status": "No, never share"}
        rows, empty = source._align([b, a], questions())
        self.assertEqual((len(rows), empty, rows[0]["person"]), (1, 39, 2))

    def test_malformed_tasks_and_identity_are_rejected(self):
        for change in (
            lambda r: r.update(Valid=1),
            lambda r: r.update(uuid=" "),
            lambda r: r.update(task3=None),
            lambda r: r["task3"].pop(),
            lambda r: r["task3"][0].update(id=False),
            lambda r: r["task3"][0].update(id=65),
            lambda r: r["task3"][0].update(r["task3"][1]),
            lambda r: r["task3"][1].update(query="fictional task 1?"),
            lambda r: r["task3"][1].update(query="Fictional task 1? "),
            lambda r: r["task3"][1].pop("answer"),
            lambda r: r["task3"][1].update(answer=[]),
            lambda r: r["task3"][1].update(answer={" ": ANSWERS[0][0]}),
        ):
            record = user("sample", True)
            change(record)
            with self.assertRaises(ValueError):
                source._align([record], questions())
        with self.assertRaisesRegex(ValueError, "duplicate participant"):
            source._align([user("same", True), user("same", False)], questions())

    def test_only_exact_released_label_strings_are_recognized(self):
        self.assertEqual(source.LABELS, dict(ANSWERS))
        for invalid in (None, True, [], 1, "ALWAYS", "yes, always share", "Yes, always share "):
            record = user("sample", True)
            record["task3"][2]["answer"] = {"private-test-item": invalid}
            with self.assertRaisesRegex(ValueError, "unknown response label") as error:
                source._align([record], questions())
            self.assertNotIn("private-test-item", str(error.exception))

    def test_catalog_integrity(self):
        for change in (
            lambda q: q.pop(),
            lambda q: q[0].update(id=False),
            lambda q: q[0].update(id=-1),
            lambda q: q[0].update(id=65),
            lambda q: q[0].update(id=1),
            lambda q: q[0].update(domain=""),
            lambda q: q[0].update(query=q[1]["query"]),
        ):
            items = questions()
            change(items)
            with self.assertRaises(ValueError):
                source._align([user("sample", True)], items)

    def test_duplicate_json_keys_are_detected_even_in_nested_answers(self):
        with self.assertRaisesRegex(ValueError, "duplicate JSON key") as error:
            source._decode(b'[{"answer":{"private-test-item":"a","private-test-item":"b"}}]')
        self.assertNotIn("private-test-item", str(error.exception))
        with self.assertRaises(ValueError):
            source._decode(b'{"id": NaN}')


class ScopeCacheTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cache = Path(tmp.name) / "cache"
        self.files = {"queries.json": b"queries", "user_study.json": b"study"}
        self.http = self.enter_patch(patch.object(source, "urlopen", side_effect=self.download))

    def enter_patch(self, patcher):
        self.addCleanup(patcher.stop)
        return patcher.start()

    def pin(self):
        checksums = {k: hashlib.sha256(v).hexdigest() for k, v in self.files.items()}
        self.enter_patch(patch.object(source, "SHA256", checksums))

    def download(self, url, *, timeout):
        self.assertGreater(timeout, 0)
        stream = BytesIO(self.files[url.rsplit("/", 1)[-1]])
        stream.geturl = lambda: url
        return stream

    def test_offline_by_default_and_no_replacement_on_explicit_fetch(self):
        self.pin()
        with self.assertRaisesRegex(ValueError, "missing"):
            source.load(self.cache)
        self.assertFalse(self.cache.exists())
        self.cache.mkdir()
        path = self.cache / "user_study.json"
        path.write_bytes(b"existing")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            source._inputs(self.cache, fetch=True)
        self.assertEqual(path.read_bytes(), b"existing")
        self.http.assert_not_called()

    def test_bad_download_writes_neither_file(self):
        self.pin()
        self.files["queries.json"] = b"wrong"
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            source._inputs(self.cache, fetch=True)
        self.assertFalse(self.cache.exists())

    def test_fetch_only_fixed_paths_then_load_synthetic_panel_offline(self):
        # Match the published structural counts with entirely generated records.
        people = [user(f"synthetic-{i}", i % 2 == 0, i) for i in range(203)]
        tasks = [task for record in people for task in record["task3"]]
        for i, task in enumerate(tasks[11:]):
            task["answer"] = {f"test-item-{k}": raw for k, (raw, _) in enumerate(ANSWERS)}
            if i < 316:
                task["answer"]["test-item-extra"] = ANSWERS[1][0]
        self.files["queries.json"] = json.dumps(questions()).encode()
        self.files["user_study.json"] = json.dumps(people).encode()
        self.pin()
        stdout = StringIO()
        with redirect_stdout(stdout):
            source.main(["--cache", str(self.cache), "--fetch"])
        summary = json.loads(stdout.getvalue())
        self.assertEqual(
            summary,
            {
                "revision": "ec777f9d81d662c0df8b75c1aba9e381680f1e77",
                "verified_files": 2,
                "participants": 203,
                "queries": 65,
                "task3_records": 4060,
                "empty_answers": 11,
                "responses": 16512,
            },
        )
        root = "https://raw.githubusercontent.com/llm-platform-security/ai-agent-permissions/"
        base = root + summary["revision"] + "/"
        self.assertCountEqual(
            [call.args[0] for call in self.http.call_args_list],
            [base + "queries.json", base + "data/user_study.json"],
        )
        self.http.reset_mock()
        self.assertEqual(len(source.load(self.cache)), 16512)
        source._inputs(self.cache, fetch=True)
        self.http.assert_not_called()
