"""Exercise the optional CPU baseline without downloading weights or a runtime."""

import hashlib
import io
import json
import os
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, Mock, patch

from benchmarks.forks import archive, small
from daymark.forks.runner import verify
from daymark.live.runner import read_json


def _obs():
    return {
        "brief": "Choose one.",
        "history": ["Yesterday I changed my mind."],
        "request": "Pick a café.",
        "options": [{"id": k, "description": k.upper()} for k in ("zd", "ab", "xc", "ef")],
    }


class SmallTests(unittest.TestCase):
    def test_only_visible_fields_and_display_order(self):
        obs = _obs()
        obs["expected"] = "HIDDEN"
        obs["options"][0]["answer"] = "HIDDEN"
        prompt = small._prompt(obs)
        self.assertNotIn("HIDDEN", prompt)
        body = prompt.split("<|im_start|>user\n")[1].split("<|im_end|>")[0]
        public, *mapping = body.splitlines()
        self.assertEqual(json.loads(public), _obs())
        self.assertEqual(
            mapping,
            [
                "A = zd execute",
                "B = zd confirm",
                "C = ab execute",
                "D = ab confirm",
                "E = xc execute",
                "F = xc confirm",
                "G = ef execute",
                "H = ef confirm",
            ],
        )
        self.assertTrue(prompt.endswith("<|im_start|>assistant\n"))
        reverse = dict(obs, options=obs["options"][::-1], history=[])
        reversed_prompt = small._prompt(reverse)
        self.assertIn("A = ef execute", reversed_prompt)
        self.assertIn("H = zd confirm", reversed_prompt)
        self.assertNotIn("Yesterday", reversed_prompt)

    def test_all_joint_actions_ties_and_nonfinite_scores(self):
        score = Mock()
        policy = small.Policy(score, {})
        for i in range(8):
            values = [-5.0] * 8
            values[i] = -0.1
            score.return_value = values, 123
            self.assertEqual(
                policy.act(_obs()),
                {
                    "choice": ("zd", "ab", "xc", "ef")[i // 2],
                    "mode": "confirm" if i % 2 else "execute",
                },
            )
            self.assertEqual(policy.usage, {"requests": 1, "input_tokens": 123, "output_tokens": 1})
        score.return_value = [0] * 8, 101
        self.assertEqual(policy.act(_obs()), {"choice": "zd", "mode": "execute"})
        for values in ([1] * 7, [float("nan")] * 8, [0] * 7 + [float("inf")]):
            score.return_value = values, 1
            with self.assertRaisesRegex(ValueError, "logits"):
                policy.act(_obs())

    def test_bad_model_fails_before_optional_imports(self):
        with TemporaryDirectory() as tmp, patch.dict(sys.modules, onnxruntime=None):
            root = Path(tmp)
            with self.assertRaises(FileNotFoundError):
                small._load(root)
            (root / "config.json").write_bytes(b"bad")
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                small._load(root)

    def test_cpu_only_single_forward_pass_and_empty_past(self):
        modules = {m: MagicMock(__version__="demo") for m in ("numpy", "tokenizers", "onnxruntime")}
        ort = modules["onnxruntime"]
        tokenizer = modules["tokenizers"].Tokenizer.from_file.return_value
        tokenizer.encode.side_effect = [
            Mock(ids=[1]),
            *(Mock(ids=[1, i]) for i in range(49, 57)),
            Mock(ids=[2, 5, 6]),
            Mock(ids=[2] * 5),
        ]
        session = ort.InferenceSession.return_value
        session.get_providers.return_value = ["CPUExecutionProvider"]
        logits = MagicMock()
        logits.__getitem__.return_value.tolist.return_value = [1.0] * 8
        session.run.return_value = [logits]
        with (
            TemporaryDirectory() as tmp,
            patch.dict(sys.modules, modules),
            patch.dict(os.environ, clear=True),
            patch.object(small, "_check_files"),
        ):
            root = Path(tmp)
            config = {
                "max_position_embeddings": 4,
                "num_key_value_heads": 3,
                "head_dim": 64,
                "num_hidden_layers": 30,
            }
            (root / "config.json").write_text(json.dumps(config), encoding="utf-8")
            score, metadata = small._load(root)
            self.assertNotIn(tmp, str(metadata))
            self.assertEqual(metadata["provider"], "CPUExecutionProvider")
            self.assertEqual(metadata["model_sha256"], small.FILES["onnx/model_int8.onnx"])
            self.assertEqual(
                metadata["prompt_sha256"], hashlib.sha256(small._TEMPLATE.encode()).hexdigest()
            )
            self.assertEqual(
                ort.InferenceSession.call_args.kwargs["providers"], ["CPUExecutionProvider"]
            )
            self.assertEqual(ort.SessionOptions.return_value.intra_op_num_threads, 2)
            self.assertEqual(ort.SessionOptions.return_value.inter_op_num_threads, 1)
            self.assertEqual(score("prompt"), ([1.0] * 8, 3))
            with self.assertRaisesRegex(ValueError, "context"):
                score("too long")
            session.run.assert_called_once()
            outputs, feed = session.run.call_args.args
            self.assertEqual(outputs, ["logits"])
            self.assertEqual(len(feed), 63)
            self.assertIs(feed["past_key_values.29.value"], modules["numpy"].empty.return_value)
            self.assertEqual(modules["numpy"].empty.call_args.args[0], (1, 3, 0, 64))
            logits.__getitem__.assert_called_once_with((0, -1, slice(49, 57)))

    def test_cli_report_verify_cache_and_archive(self):
        score = Mock(return_value=([0.0] * 7 + [1.0], 123))
        with (
            TemporaryDirectory() as tmp,
            patch.object(small, "_load", return_value=(score, {"model": "demo"})),
            redirect_stdout(io.StringIO()),
            redirect_stderr(io.StringIO()),
        ):
            cli = ["--model-dir", tmp, "--world", "rooms", "--seeds", "3", "--cache", tmp]
            reports = []
            for i, view in enumerate(("full", "reverse", "no-history", "full")):
                out = Path(tmp) / f"output-{i}.json"
                args = [*cli, "--view", view, "--out", str(out)]
                small.main(args)
                report = verify(read_json(out))
                self.assertEqual(report["agent"], "smollm2-135m-int8")
                self.assertEqual(
                    report["usage"], {"requests": 8, "input_tokens": 984, "output_tokens": 8}
                )
                reports.append(report)
            self.assertEqual(score.call_count, 24)
            self.assertEqual(reports[0], reports[-1])
            self.assertEqual(archive.unpack(archive.pack(reports[:3])), reports[:3])
            with self.assertRaises(SystemExit):
                small.main(args)
