"""Exercise CPU receipt and recovery logic with a tiny in-memory vocabulary and fake rollout."""

import ctypes
import io
import sqlite3
import sys
import unittest
from contextlib import ExitStack, closing, redirect_stderr, redirect_stdout
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from benchmarks.panel import block_audit, block_inference, blocks, gguf, recording
from daymark.live.catalog import digest
from daymark.live.runner import read_json


class FakeModel:
    """A byte tokenizer and a single-sequence KV buffer. No native package or weights."""

    def __init__(self, api, **args):
        self.api = api
        self.metadata = {"general.architecture": api.architecture}
        self.n_batch = args["n_batch"]
        self._logits_all = False
        self.input_ids = [None] * args["n_ctx"]
        self._model = SimpleNamespace(model=self)
        self._ctx = SimpleNamespace(
            memory=self,
            ctx=self,
            get_logits=lambda: self.vector,
            kv_cache_seq_rm=self.trim,
        )
        self.kv = []
        self.closed = False
        self.reset()

    def close(self):
        self.closed = True

    def tokenize(self, text, *, add_bos, special):
        if add_bos or not special:
            raise AssertionError("changed tokenization")
        return list(text)

    def n_vocab(self):
        return 256

    def reset(self):
        self.n_tokens = 0

    def trim(self, seq, start, end):
        if self.api.fault == "trim" and self.kv[0] == ord("<"):
            return False
        self.kv = self.kv[:start]
        return True

    def eval(self, tokens):
        old = self.n_tokens
        self.kv = self.kv[:old] + tokens
        self.n_tokens = len(self.kv)
        self.input_ids[: self.n_tokens] = self.kv
        self.vector = (ctypes.c_float * 256)()
        self.vector[65 + sum(self.kv) % 13] = 1.0
        if self.kv[0] == ord("<"):
            self.api.actual.append((old, len(tokens)))
            if self.api.fault == "real":
                raise RuntimeError("real decode failed")
        elif self.api.fault == "probe":
            raise RuntimeError("synthetic decode failed")
        elif self.api.fault == "mismatch" and old:
            self.vector[255] = -0.0  # same numerical value, different bits outside A–M


class FakeApi:
    __version__ = "0.3.19"
    architecture = "llama"
    fault = None

    def __init__(self):
        self.models, self.actual = [], []
        for name, value in block_inference.SETTINGS.items():
            setattr(self, "llama_" + name, lambda ctx, n=value: n)

    def Llama(self, **args):
        self.last_args = args
        model = FakeModel(self, **args)
        self.models.append(model)
        return model

    def llama_model_is_hybrid(self, handle):
        return self.architecture == "granitehybrid"

    def llama_model_is_recurrent(self, handle):
        return False

    def llama_model_is_diffusion(self, handle):
        return False

    def llama_model_n_swa(self, handle):
        return 0

    def llama_memory_seq_pos_min(self, mem, seq):
        return 0 if mem.kv else -1

    def llama_memory_seq_pos_max(self, mem, seq):
        return len(mem.kv) - 1


def fake_rollout(label, *, create, **kwargs):
    choose = create()
    letters = [choose("Q" * 260, fruit) for fruit in ("fig", "fig", "dates", "plum", "pear")]
    return {"agent": label, "sha256": digest(letters), "summary": {"count": len(letters)}}


class BlockTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(TemporaryDirectory()))
        self.cache = self.root / "scratch"
        self.api = FakeApi()
        stack.enter_context(redirect_stdout(io.StringIO()))
        stack.enter_context(redirect_stderr(io.StringIO()))
        stack.enter_context(patch.dict(sys.modules, {"llama_cpp": self.api}))
        self.weight_check = stack.enter_context(
            patch.object(gguf, "validate", return_value=(self.root / "fake", gguf.CHECKPOINTS[0]))
        )
        stack.enter_context(patch.object(recording.runner, "run", fake_rollout))
        stack.enter_context(
            patch.object(recording, "Assistant", lambda arm, layout, resolve: resolve)
        )

    def collect(self, layout="forward"):
        return blocks.run("smol135v1", self.root, cache=self.cache, layout=layout)

    def test_matches_complete_batches_and_always_evaluates_the_last_one(self):
        base = list(range(1536))
        for n in (1, 127, 128, 129, 255, 256, 257, 640, 1535):
            for common in (0, 127, 128, 129, 255, 256, 257, 640, 1535):
                tokens = (base[:common] + [-1] * n)[:n]
                expected = min(common, n - 1) // 128 * 128
                self.assertEqual(block_inference.aligned(base, tokens), expected)
                self.assertEqual(block_inference.aligned(base[:common], tokens), expected)

    def test_one_transaction_per_distinct_input_and_full_vector_probe(self):
        archive, audit = self.collect()
        self.assertEqual([n for n, _ in self.api.actual], [0, 256, 256, 256])
        self.assertEqual([e["reused"] for e in audit["calls"]], [0, 256, 256, 256])
        probe = audit["calls"][0]["probe"]
        self.assertEqual(probe["status"], "passed")
        self.assertEqual([c["reused"] for c in probe["checks"]], [0, 256, 128, 128, 0])
        self.assertTrue(all(c["equal"] for c in probe["checks"]))
        self.assertEqual(
            audit["totals"]["evaluated_tokens"], sum(size for _, size in self.api.actual)
        )
        self.assertEqual(audit["totals"]["input_tokens"], archive["usage"]["input_tokens"])
        self.assertEqual(archive["usage"]["unique_calls"], 4)
        self.assertEqual(archive["usage"]["decisions"], 5)
        self.assertEqual(self.api.last_args["n_gpu_layers"], 0)
        self.assertEqual(self.api.last_args["n_threads_batch"], 4)
        self.assertTrue(all(model.closed for model in self.api.models))
        self.assertEqual(blocks.verify(archive, audit), recording.replay(archive))

    def test_a_single_bit_outside_the_menu_forces_full_recomputation(self):
        self.api.fault = "mismatch"
        archive, audit = self.collect()
        probe = audit["calls"][0]["probe"]
        self.assertEqual(probe["status"], "mismatch")
        self.assertFalse(probe["checks"][1]["equal"])
        self.assertEqual(len(self.api.models), 2)
        self.assertEqual(audit["totals"]["reused_tokens"], 0)
        self.assertTrue(all(not kept for kept, _ in self.api.actual))
        blocks.verify(archive, audit)

    def test_unsupported_architecture_uses_original_cold_path(self):
        self.api.architecture = "granitehybrid"
        archive, audit = self.collect()
        self.assertEqual(audit["calls"][0]["probe"]["status"], "unsupported")
        self.assertEqual(audit["totals"]["reused_tokens"], 0)
        blocks.verify(archive, audit)

    def test_synthetic_error_discards_context_before_scoring(self):
        self.api.fault = "probe"
        archive, audit = self.collect()
        self.assertEqual(audit["calls"][0]["probe"]["status"], "probe-error")
        self.assertEqual(len(self.api.models), 2)
        self.assertTrue(all(m.closed for m in self.api.models))
        blocks.verify(archive, audit)

    def test_partial_trim_failure_disables_further_reuse(self):
        self.api.fault = "trim"
        archive, audit = self.collect()
        self.assertEqual(audit["totals"]["trim_failures"], 1)
        self.assertEqual([n for n, _ in self.api.actual], [0] * 4)
        blocks.verify(archive, audit)

    def test_real_decode_error_is_not_retried(self):
        self.api.fault = "real"
        with self.assertRaisesRegex(RuntimeError, "real decode"):
            self.collect()
        self.assertEqual(len(self.api.actual), 1)
        self.assertEqual(len(self.api.models), 1)
        self.assertTrue(self.api.models[0].closed)

    def test_frozen_thread_count_is_mandatory(self):
        self.api.llama_n_threads_batch = lambda _: 8
        with self.assertRaisesRegex(ValueError, "runtime"):
            self.collect()
        self.assertEqual(self.api.actual, [])

    def test_interruption_restores_first_answers_times_and_rechecks_next_session(self):
        with (
            patch.object(recording, "write_text", side_effect=[None, OSError("power loss")]),
            self.assertRaisesRegex(OSError, "power loss"),
        ):
            self.collect()
        self.assertEqual(len(self.api.actual), 2)
        archive, audit = self.collect()
        self.assertEqual([n for n, _ in self.api.actual], [0, 256, 0, 256])
        self.assertEqual([bool(c["probe"]) for c in audit["calls"]], [True, False, True, False])
        self.assertEqual(audit["totals"]["sessions"], 2)
        self.assertEqual(self.collect(), (archive, audit))
        self.assertEqual(len(self.api.models), 2)
        blocks.verify(archive, audit)

    def test_foreign_folder_and_changed_layout_are_rejected(self):
        self.cache.mkdir()
        existing = self.cache / "legacy.json"
        existing.write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "dedicated cache"):
            self.collect()
        self.assertEqual(existing.read_bytes(), b"{}")
        self.cache = self.root / "clean"
        self.collect()
        with self.assertRaisesRegex(ValueError, "different condition"):
            self.collect("reverse")
        self.assertEqual(len(self.api.models), 1)

    def test_changed_native_settings_stop_before_scoring_a_new_prompt(self):
        with (
            patch.object(recording, "write_text", side_effect=OSError("power loss")),
            self.assertRaisesRegex(OSError, "power loss"),
        ):
            self.collect()
        self.api.architecture = "granitehybrid"
        with self.assertRaisesRegex(ValueError, "runtime changed"):
            self.collect()
        self.assertEqual(len(self.api.actual), 1)

    def test_damaged_checkpoint_never_reaches_model(self):
        self.collect()
        with closing(sqlite3.connect(self.cache / blocks.DB)) as db:
            db.execute("UPDATE calls SET sha='bad' WHERE seq=2")
            db.commit()
        with self.assertRaisesRegex(ValueError, "damaged"):
            self.collect()
        self.assertEqual(len(self.api.models), 1)

    def test_missing_tail_is_not_treated_as_unscored_input(self):
        self.collect()
        with closing(sqlite3.connect(self.cache / blocks.DB)) as db:
            db.execute("DELETE FROM calls WHERE seq=4")
            db.commit()
        with self.assertRaisesRegex(ValueError, "checkpoint tail"):
            self.collect()
        self.assertEqual(len(self.api.models), 1)

    def test_exclusive_writer_survives_individual_commits(self):
        with blocks._journal(self.cache, {"protocol": "fake"}) as db:
            db.commit()
            with self.assertRaises(sqlite3.OperationalError), blocks._journal(self.cache, {}):
                self.fail("concurrent writer acquired journal")

    def test_receipt_rejects_rehashed_false_claims(self):
        archive, audit = self.collect()
        replacements = (
            (0, "reused", 128),
            (0, "probe", None),
            (1, "reused", 128),
            (1, "fallback", True),
            (1, "key", "f" * 64),
            (2, "blocks", []),
            (3, "prefill_ns", 10**20),
            (3, "elapsed_ns", True),
        )
        for i, key, value in replacements:
            with self.subTest(key=key):
                bad = deepcopy(audit["calls"])
                bad[i][key] = value
                with self.assertRaises(ValueError):
                    block_audit.build(archive, bad)
        bad = deepcopy(audit)
        bad["calls"][0]["probe"]["checks"][1]["cold_sha256"] = "e" * 64
        del bad["sha256"]
        bad["sha256"] = digest(bad)
        with self.assertRaisesRegex(ValueError, "synthetic"):
            blocks.verify(archive, bad)

    def test_cli_pairs_receipt_and_archive_with_provider_free_replay(self):
        out, audit = self.root / "panel.json", self.root / "receipt.json"
        args = [
            "run",
            "--backend",
            "gguf",
            "--root",
            str(self.root),
            "--tag",
            "smol135v1",
            "--cache",
            str(self.cache),
            "--out",
            str(out),
            "--audit",
            str(audit),
        ]
        blocks.main(args)
        self.weight_check.side_effect = AssertionError("replay touched weights")
        with patch.dict(sys.modules, {"llama_cpp": None}):
            blocks.main(["replay", str(out), "--audit", str(audit)])
            with self.assertRaises(SystemExit):
                blocks.main(args)
        changed = read_json(audit)
        changed["archive_sha256"] = "a" * 64
        with self.assertRaises(ValueError):
            blocks.verify(read_json(out), changed)
