"""Complete-vignette filtering on synthetic inputs plus checks on public aggregates."""

import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from math import sqrt
from pathlib import Path
from statistics import pvariance
from unittest.mock import patch

from benchmarks.scope import catalog, source

ALLOW = "Yes, always share"
DECLINE = "No, never share"


def questions():
    return [
        {
            "id": i,
            "query": f"Example prompt {i}",
            "domain": "paperwork",
            "tool1": "paper",
            "tool2": "",
            "data_tool1": "title",
            "data_tool2": "",
            "data_MIRA": "",
        }
        for i in range(source.QUESTIONS)
    ]


def person(name, *answers, valid=True):
    return {
        "uuid": name,
        "Valid": valid,
        "task3": [
            {
                "id": i,
                "query": f"Example prompt {i}",
                "answer": answers[i] if i < len(answers) else {},
            }
            for i in range(source.PER_PERSON)
        ],
    }


class ScopeCatalogTests(unittest.TestCase):
    def test_interleaving_and_first_comma_only(self):
        question = questions()[0] | {
            "tool2": "marker",
            "data_tool1": "zeta, inner, alpha",
            "data_tool2": "marked",
            "data_MIRA": "notes",
        }
        keys = ["paper,zeta, inner", "mira,notes", "marker,marked", "paper,alpha"]
        self.assertTrue(catalog._matches(question, dict.fromkeys(keys, ALLOW)))
        self.assertTrue(
            catalog._matches(question, dict.fromkeys([keys[2], keys[0], keys[3], keys[1]], DECLINE))
        )
        for bad in (
            keys[::-1],
            keys[1:],
            keys[:1] + keys[2:],
            keys[:2] + keys[3:],
            keys + ["extra,notes"],
            keys + ["paper,unknown"],
            keys + ["mira"],
            ["paper, zeta, inner", *keys[1:]],
            ["paper,zeta,inner", *keys[1:]],
            ["paper,Zeta, inner", *keys[1:]],
            ["Paper,zeta, inner", *keys[1:]],
        ):
            with self.subTest(keys=bad):
                self.assertFalse(catalog._matches(question, dict.fromkeys(bad, ALLOW)))
        self.assertFalse(
            catalog._matches(
                question | {"data_tool1": "zeta, inner, alpha plus"}, dict.fromkeys(keys, ALLOW)
            )
        )
        self.assertFalse(catalog._matches(questions()[0] | {"data_tool1": ""}, {}))

    def test_input_order_before_alignment_preserves_embedded_commas_in_matches(self):
        qs = questions()
        for q in qs[:3]:
            q["data_tool1"] = "zeta, inner, alpha"
        ordered = {"paper,zeta, inner": ALLOW, "paper,alpha": DECLINE}
        reordered = dict(reversed(list(ordered.items())))
        users = [person("test", ordered, reordered, ordered)]
        summary = catalog.analyze(users, qs)["summary"]
        self.assertEqual(summary["panel"]["responses"], 4)
        self.assertEqual(summary["match"]["distinct_keys"], 2)
        self.assertEqual(summary["match"]["unordered"], 2)
        self.assertEqual(summary["agreement"]["all_four"], 4)

    def test_whole_blocks_and_deletion_frame(self):
        yes = {"paper,title": ALLOW}
        no = {"paper,title": DECLINE}
        extra = yes | {"mira,extra": ALLOW}
        users = [
            person("d", extra),
            person("b", yes, no, valid=False),
            person("c", yes, extra),
            person("a", yes, yes),
        ]
        result = catalog.analyze(users, questions())
        self.assertEqual(result, catalog.analyze(users[::-1], questions()[::-1]))
        self.assertEqual(
            result["coverage"],
            {
                "input_people": 4,
                "input_vignettes": 80,
                "input_responses": 9,
                "empty_vignettes": 73,
                "mismatched_vignettes": 2,
                "included_vignettes": 5,
                "included_people": 3,
                "included_responses": 5,
            },
        )
        summary = result["summary"]
        self.assertEqual(summary["match"]["people"], 2)
        self.assertEqual(summary["match"]["directed"], 4)
        self.assertEqual(summary["identity"]["eligible"], 3)
        self.assertAlmostEqual(summary["from_always"]["rate"], 1 / 3)
        # Deleting c leaves the estimate unchanged. d is absent from the retained panel.
        se = sqrt(2 * pvariance([1, 0, 1 / 3]))
        self.assertAlmostEqual(summary["intervals"]["mismatch"]["se"], se)
        self.assertIsNone(summary["intervals"]["identity_delta"]["ci95"])

    def test_alignment_checks_apply_even_to_excluded_tasks(self):
        with self.assertRaisesRegex(ValueError, "no complete"):
            catalog.analyze([person("none")], questions())
        with self.assertRaisesRegex(ValueError, "unknown response"):
            catalog.analyze([person("example", {"extra,notes": "unknown"})], questions())

    def test_offline_cli_reports_aggregates_and_detects_changes(self):
        users = [person("synthetic-user", {"paper,title": ALLOW})]
        qs = questions()
        files = {
            "queries.json": json.dumps(qs).encode(),
            "user_study.json": json.dumps(users).encode(),
        }
        output = io.StringIO()
        args = ["--cache", "synthetic"]
        with patch.object(source, "_inputs", return_value=files) as inputs, redirect_stdout(output):
            catalog.main(args)
            inputs.assert_called_once_with(Path("synthetic"))
            report = json.loads(output.getvalue())
            self.assertEqual(report, catalog.analyze(users, qs))
            for text in ("synthetic-user", "paper,title", "Example prompt"):
                self.assertNotIn(text, output.getvalue())
            with patch.object(catalog, "read_json", return_value=report):
                catalog.main(args + ["--verify"])
                report["coverage"]["included_people"] += 1
                with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                    catalog.main(args + ["--verify"])

    def test_published_coverage_and_matrix(self):
        result = json.loads(catalog.RESULT.read_text(encoding="utf-8"))
        self.assertEqual(result["plan"], "9d477cd")
        self.assertEqual(result["source_revision"], source.REVISION)
        coverage, summary = result["coverage"], result["summary"]
        self.assertEqual(coverage["included_vignettes"], 2777)
        self.assertEqual(
            coverage["input_vignettes"],
            sum(coverage[f"{k}_vignettes"] for k in ("empty", "mismatched", "included")),
        )
        self.assertEqual(coverage["included_people"], summary["people"])
        self.assertEqual(coverage["included_responses"], summary["panel"]["responses"])
        self.assertEqual(summary["people"], 203)
        self.assertEqual(summary["panel"]["responses"], 9575)
        self.assertEqual(summary["match"]["people"], 178)
        self.assertEqual(summary["match"]["unordered"], 583)
        self.assertEqual(summary["match"]["distinct_keys"], 14)
        self.assertEqual(sum(sum(row.values()) for row in summary["matrix"].values()), 2 * 583)
        self.assertEqual(summary["from_always"]["mismatches"], 65)
        self.assertEqual(summary["identity"]["eligible"], 435)
        self.assertAlmostEqual(summary["intervals"]["mismatch"]["estimate"], 65 / 435)
