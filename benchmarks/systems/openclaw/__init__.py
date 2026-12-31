"""Run the pinned OpenClaw runtime for one synthetic month per process."""

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Thread

from benchmarks.systems.frameworks.common import SYSTEM, Session
from daymark.live.catalog import ensure
from examples.delegation_local import _reject, _unique

VERSION = "2026.12.20"
_WORKER = Path(__file__).with_name("worker.mjs").resolve()
_MAX_LINE = 1024 * 1024
_TIMEOUT = 180


def _settings():
    location = os.getenv("DAYMARK_OPENCLAW", "")
    node = shutil.which("node")
    ensure(node, "Node.js 26 is required for OpenClaw")
    entry = Path(location).resolve()
    ensure(
        Path(location).is_absolute() and entry.name == "openclaw.mjs" and entry.is_file(),
        "set DAYMARK_OPENCLAW to openclaw.mjs",
    )
    package = entry.parent / "package.json"
    meta = json.loads(package.read_text(encoding="utf-8"))
    ensure(
        meta.get("name") == "openclaw"
        and meta.get("version") == VERSION
        and entry.parent.name == "openclaw"
        and entry.parent.parent.name == "node_modules"
        and "*" not in str(entry.parent.parent)
        and "*" not in str(_WORKER),
        f"install openclaw@{VERSION} locally with npm",
    )
    return Path(node).resolve(), package


def _prepare(directory, node, package):
    # No inherited Node options, provider credentials, profiles or proxy settings.
    env = {k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR", "LANG", "LC_ALL") if k in os.environ}
    for name in (
        "HOME",
        "USERPROFILE",
        "OPENCLAW_HOME",
        "LOCALAPPDATA",
        "APPDATA",
        "TMP",
        "TEMP",
        "TMPDIR",
    ):
        env[name] = str(directory)
    env["NODE_DISABLE_COMPILE_CACHE"] = "1"
    command = [
        str(node),
        "--permission",
        f"--allow-fs-read={package.parent.parent}",
        f"--allow-fs-read={_WORKER}",
        str(_WORKER),
        str(package),
    ]
    return command, env


def _exchange(process, requests, replies):
    try:
        with process.stdin as writer, process.stdout as reader:
            while (line := requests.get()) is not None:
                writer.write(line)
                writer.flush()
                data = reader.readline(_MAX_LINE + 1)
                replies.put(data)
                if not data or len(data) > _MAX_LINE:
                    break
    except OSError:
        replies.put(b"")


def _decode(line):
    if not line or len(line) > _MAX_LINE or not line.endswith(b"\n"):
        raise RuntimeError("OpenClaw worker did not return a complete message")
    try:
        obj = json.loads(line.decode("utf-8"), object_pairs_hook=_unique, parse_constant=_reject)
        if type(obj) is not dict:
            raise ValueError
    except (ValueError, RecursionError):
        raise RuntimeError("OpenClaw worker returned an invalid message") from None
    return obj


class OpenClaw(Session):
    """A single trusted runtime with an isolated state store and one local request per step."""

    def __init__(self):
        super().__init__()
        self._node, self._package = _settings()
        self._process = self._thread = self._directory = None
        self._requests, self._replies = SimpleQueue(), SimpleQueue()

    def _start(self):
        self._directory = tempfile.TemporaryDirectory(prefix="daymark-openclaw-")
        directory = Path(self._directory.name).resolve()
        args, env = _prepare(directory, self._node, self._package)
        self._process = subprocess.Popen(
            args,
            env=env,
            cwd=directory,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            shell=False,
            close_fds=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self._thread = Thread(
            target=_exchange, args=(self._process, self._requests, self._replies), daemon=True
        )
        self._thread.start()

    def _call(self, obj, key):
        self._requests.put(
            (json.dumps(obj, ensure_ascii=True, allow_nan=False) + "\n").encode("ascii")
        )
        try:
            data = _decode(self._replies.get(timeout=_TIMEOUT))
        except Empty:
            raise RuntimeError("OpenClaw worker timed out") from None
        if set(data) != {key}:
            raise RuntimeError("OpenClaw runtime failed or attempted an extra action")
        return data[key]

    def decide(self, prompt):
        try:
            if self._process is None:
                self._start()
            messages = self._call({"system": SYSTEM, "turn": prompt}, "messages")
            if not isinstance(messages, list) or any(
                type(item) is not dict
                or set(item) != {"role", "content"}
                or item["role"] not in ("system", "user", "assistant")
                or type(item["content"]) is not str
                for item in messages
            ):
                raise RuntimeError("Invalid OpenClaw model context")
            # Use the same prompt, transcript check and transport as the other frameworks.
            answer = self.complete([(m["role"], m["content"]) for m in messages])
            counts = self.usage[-1]
            result = self._call(
                {
                    "answer": answer,
                    "input": counts["input_tokens"],
                    "output": counts["output_tokens"],
                },
                "result",
            )
            if result != answer:
                raise RuntimeError("OpenClaw changed the model action")
            return result
        except BaseException:
            self.close()
            raise

    def close(self):
        if self._closed:
            return
        super().close()
        self._requests.put(None)
        if self._process is not None:
            try:
                self._process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self._process.kill()
                self._process.wait()
        if self._thread is not None:
            self._thread.join(timeout=2)
        if self._directory is not None:
            self._directory.cleanup()


def create():
    return OpenClaw()
