"""Synthetic checkpoint bytes, tokenizers and sessions. No weights or network required."""

import hashlib
import io
import json
import os
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from benchmarks.digest import cpu
from benchmarks.forks import small

_IDS = [21, 7, 15, 3, 42, 88]


def _response(data):
    response = io.BytesIO(data)
    response.geturl = lambda: "https://example.org/files"
    return response


def _encode(text, *, add_special_tokens):
    if add_special_tokens:
        raise AssertionError("unexpected special tokens")
    suffix = "<|im_start|>assistant\n"
    if text.startswith(suffix):
        letter = text[len(suffix) :]
        return SimpleNamespace(ids=[4, 8] + ([_IDS["ABCDEF".index(letter)]] if letter else []))
    return SimpleNamespace(ids=list(range(len(text))))


class DigestCPUTests(unittest.TestCase):
    def test_fixed_inventory(self):
        self.assertEqual(set(cpu.MODELS), {"smol135", "smol360", "qwen05", "qwen15"})
        self.assertEqual(cpu.MODELS["smol135"], (small.MODEL, small.REVISION, small.FILES))
        for name, revision, files in cpu.MODELS.values():
            self.assertTrue(name.startswith("onnx-community/"))
            self.assertRegex(revision, "^[a-f0-9]{40}$")
            self.assertEqual(set(files), set(small.FILES))
            for checksum in files.values():
                self.assertRegex(checksum, "^[a-f0-9]{64}$")

    def test_qwen15_pinned_checkpoint(self):
        name, revision, files = cpu.MODELS["qwen15"]
        self.assertEqual(name, "onnx-community/Qwen2.5-1.5B-Instruct")
        self.assertEqual(revision, "d54957e3af1be04546436e874a60fe386041b244")
        self.assertEqual(
            files,
            {
                "config.json": "215eb99c4955b0c42ea9f6e0980d922c228950c5dbc09bde6dc451fbba4d21f3",
                "tokenizer_config.json": "6a14243f0ae04884e597b3f032c05e15de9f417318fdcac24ab4e2680e691430",
                "tokenizer.json": "a8506e7111b80c6d8635951a02eab0f4e1a8e4e5772da83846579e97b16f61bf",
                "onnx/model_int8.onnx": "ee8364373c6fb35644c67fd8127cbee6c3d98ac889f8bb32ea4ac04a29650787",
            },
        )

    def _fixture(self, root, *, present=True, **extra):
        config = {
            "hidden_size": 384,
            "num_attention_heads": 6,
            "num_key_value_heads": 2,
            "num_hidden_layers": 3,
            "max_position_embeddings": 5,
            **extra,
        }
        data = {name: name.encode() for name in small.FILES}
        data["config.json"] = json.dumps(config).encode()
        if present:
            for name, content in data.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)
        files = {k: hashlib.sha256(v).hexdigest() for k, v in data.items()}
        checkpoint = ("onnx-community/mock", "a" * 40, files)
        return data, patch.dict(cpu.MODELS, smol135=checkpoint)

    def test_explicit_fetch_only_missing_and_ignore_unrelated_files(self):
        with (
            TemporaryDirectory() as tmp,
            redirect_stdout(io.StringIO()),
            redirect_stderr(io.StringIO()),
            patch.object(cpu, "urlopen") as request,
        ):
            root = Path(tmp)
            data, fixture = self._fixture(root, present=False)
            (root / "config.json").write_bytes(data["config.json"])
            (root / "unrelated").write_text("preserve", encoding="utf-8")
            args = ["--model", "smol135", "--model-dir", tmp]
            base = "https://huggingface.co/onnx-community/mock/resolve/" + "a" * 40 + "/"
            with fixture:
                with self.assertRaises(SystemExit):
                    cpu.main(args)
                request.assert_not_called()
                remaining = [name for name in data if name != "config.json"]
                request.side_effect = [_response(data[name]) for name in remaining]
                cpu.main([*args, "--fetch"])
                self.assertEqual(
                    [c.args[0] for c in request.call_args_list], [base + name for name in remaining]
                )
                request.reset_mock()
                cpu.main(args)
                cpu.main([*args, "--fetch"])
                request.assert_not_called()
                self.assertEqual((root / "unrelated").read_text(encoding="utf-8"), "preserve")
                for name, content in data.items():
                    self.assertEqual((root / name).read_bytes(), content)

    def test_bad_download_not_published_and_corrupt_cache_not_overwritten(self):
        with TemporaryDirectory() as tmp, patch.object(cpu, "urlopen") as request:
            root = Path(tmp)
            _, fixture = self._fixture(root, present=False)
            with fixture:
                request.return_value = _response(b"wrong")
                with self.assertRaisesRegex(ValueError, "SHA-256"):
                    cpu._prepare("smol135", root, fetch=True)
                self.assertEqual(list(root.iterdir()), [])
                request.reset_mock()
                path = root / "tokenizer.json"
                path.write_bytes(b"existing")
                with self.assertRaisesRegex(ValueError, "tokenizer.json"):
                    cpu._prepare("smol135", root, fetch=True)
                self.assertEqual(path.read_bytes(), b"existing")
                request.assert_not_called()

    def test_all_files_checked_before_loading_any_runtime(self):
        with (
            TemporaryDirectory() as tmp,
            patch.dict(sys.modules, {"onnxruntime": None, "tokenizers": None}),
            patch.object(cpu, "urlopen", side_effect=AssertionError("network")),
        ):
            root = Path(tmp)
            _, fixture = self._fixture(root)
            (root / "onnx/model_int8.onnx").write_bytes(b"tampered")
            with fixture, self.assertRaisesRegex(ValueError, "model_int8"):
                cpu.load("smol135", root)

    def test_answer_tokenization_checks_prefix_distinctness_and_length(self):
        self.assertEqual(cpu._letters(SimpleNamespace(encode=_encode)), _IDS)
        for tail in ([1, 2], [8], [4, 8, 9, 10], [4, 8, 9]):
            tokenizer = MagicMock()
            tokenizer.encode.side_effect = [SimpleNamespace(ids=[4, 8])] + [
                SimpleNamespace(ids=tail)
            ] * 6
            with self.subTest(tail=tail), self.assertRaises(ValueError):
                cpu._letters(tokenizer)

    def test_runtime_shapes_cpu_and_letter_order(self):
        for config, width, position in (({}, 64, False), ({"head_dim": 32}, 32, True)):
            modules = {
                n: MagicMock(__version__="mock") for n in ("numpy", "onnxruntime", "tokenizers")
            }
            ort = modules["onnxruntime"]
            session = ort.InferenceSession.return_value
            session.get_providers.return_value = ["CPUExecutionProvider"]
            session.get_inputs.return_value = (
                [SimpleNamespace(name="position_ids")] if position else []
            )
            logits = MagicMock()
            expected = [-2.5, 3.0, 0.0, -1.3, 5.0, 1.5]
            logits.__getitem__.return_value.tolist.return_value = expected
            session.run.return_value = [logits]
            modules["tokenizers"].Tokenizer.from_file.return_value.encode.side_effect = _encode
            with (
                self.subTest(width=width),
                TemporaryDirectory() as tmp,
                patch.dict(sys.modules, modules),
                patch.dict(os.environ, clear=True),
                patch.object(cpu, "urlopen", side_effect=AssertionError("network")),
            ):
                root = Path(tmp)
                _, fixture = self._fixture(root, **config)
                with fixture:
                    score, meta = cpu.load("smol135", tmp)
                self.assertEqual(meta["provider"], "CPUExecutionProvider")
                self.assertTrue(all(type(v) is str for v in meta.values()))
                self.assertNotIn(tmp, str(meta))
                self.assertEqual(meta["token_ids"], ",".join(map(str, _IDS)))
                settings = ort.SessionOptions.return_value
                self.assertEqual(settings.intra_op_num_threads, 2)
                self.assertEqual(settings.inter_op_num_threads, 1)
                self.assertEqual(settings.execution_mode, ort.ExecutionMode.ORT_SEQUENTIAL)
                self.assertEqual(
                    ort.InferenceSession.call_args.kwargs["providers"], ["CPUExecutionProvider"]
                )
                for prompt in ("", "beyond"):
                    with self.assertRaisesRegex(ValueError, "context"):
                        score(prompt)
                session.run.assert_not_called()
                self.assertEqual(score("abc"), (expected, 3))
                keys, feed = session.run.call_args.args
                self.assertEqual(keys, ["logits"])
                self.assertEqual("position_ids" in feed, position)
                self.assertEqual(len(feed), 8 + int(position))
                self.assertEqual(modules["numpy"].empty.call_args.args[0], (1, 2, 0, width))
                self.assertIn("past_key_values.2.value", feed)
                logits.__getitem__.assert_called_once_with((0, -1, _IDS))
                logits.__getitem__.return_value.tolist.return_value = [float("nan")] * 6
                with self.assertRaisesRegex(ValueError, "logits"):
                    score("bad")
