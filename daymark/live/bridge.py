"""One trusted external policy per Live session, speaking UTF-8 JSON Lines."""

import hashlib
import json
import math
import os
import subprocess
from queue import Empty, SimpleQueue
from threading import Thread

from .environment import clean

MAX_LINE = 4096  # Bytes including the newline.
_ENV = (
    "PATH",
    "LANG",
    "LANGUAGE",
    "LC_ALL",
    "LC_CTYPE",
    "LC_MESSAGES",
    "SYSTEMROOT",
    "WINDIR",
    "PATHEXT",
    "TEMP",
    "TMP",
    "TMPDIR",
)


def _settings():
    try:
        argv = json.loads(os.getenv("DAYMARK_COMMAND", ""))
        if (
            not isinstance(argv, list)
            or not argv
            or not all(isinstance(arg, str) and "\x00" not in arg for arg in argv)
            or not argv[0].strip()
        ):
            raise ValueError
        if os.name == "nt" and argv[0].lower().endswith((".bat", ".cmd")):
            raise ValueError
    except (ValueError, RecursionError):
        raise ValueError(
            "DAYMARK_COMMAND must be a JSON array of executable and arguments"
        ) from None
    try:
        timeout = float(os.getenv("DAYMARK_BRIDGE_TIMEOUT", "120"))
        if not math.isfinite(timeout) or not 0 < timeout <= 3600:
            raise ValueError
    except ValueError:
        raise ValueError("DAYMARK_BRIDGE_TIMEOUT must be in (0, 3600] seconds") from None
    return argv, timeout


def _json_line(obj):
    return (json.dumps(obj, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")


def _observation(obs):
    # Keep the wire contract explicit even if the simulator later adds diagnostic fields.
    fields = ("day", "remaining", "brief", "message", "namespaces", "history")
    visible = {k: obs[k] for k in fields if k in obs}
    if "result" in obs:
        result = obs["result"]
        visible["result"] = {k: result[k] for k in ("ok", "error", "records") if k in result}
    return _json_line(visible)


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError
    return obj


def _bad_constant(_):
    raise ValueError


def _response(line):
    if len(line) > MAX_LINE:
        raise RuntimeError("Agent response exceeds 4096 bytes")
    if not line.endswith(b"\n"):
        raise RuntimeError("Agent pipe closed before a complete response")
    try:
        obj = json.loads(
            line.decode("utf-8"), object_pairs_hook=_unique, parse_constant=_bad_constant
        )
        if not isinstance(obj, dict):
            raise TypeError
    except (ValueError, TypeError, RecursionError):
        raise RuntimeError("Expected one UTF-8 JSON object from agent") from None
    return obj


def _action(line):
    return clean(_response(line))


def _exchange(process, requests, replies):
    # Keep both blocking operations off the caller thread. A child can stall on
    # either pipe, including before it has read the first observation.
    try:
        with process.stdin as writer, process.stdout as reader:
            while (request := requests.get()) is not None:
                writer.write(request)
                writer.flush()
                line = reader.readline(MAX_LINE + 1)
                replies.put(line)
                if not line or len(line) > MAX_LINE:
                    return
    except OSError:
        replies.put(b"")


class StdioAgent:
    """Serial, one request at a time. No process is spawned for a metadata lookup."""

    _protocol = "daymark-stdio-v1"
    _encode = staticmethod(_observation)
    _decode = staticmethod(_action)

    def __init__(self):
        self._argv, self._timeout = _settings()
        canonical = json.dumps(self._argv, separators=(",", ":")).encode("ascii")
        self.metadata = {
            "protocol": self._protocol,
            "command_sha256": hashlib.sha256(canonical).hexdigest(),
            "timeout_seconds": str(self._timeout),
        }
        self._requests = SimpleQueue()
        self._replies = SimpleQueue()
        self._process = self._worker = None
        self._closed = False

    def _start(self):
        try:
            self._process = subprocess.Popen(
                self._argv,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                shell=False,
                close_fds=True,
                env={key: os.environ[key] for key in _ENV if key in os.environ},
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, ValueError):
            raise RuntimeError("Could not start DAYMARK_COMMAND executable") from None
        worker = Thread(
            target=_exchange, args=(self._process, self._requests, self._replies), daemon=True
        )
        worker.start()
        self._worker = worker

    def act(self, obs: dict) -> dict:
        if self._closed:
            raise RuntimeError("Agent session is closed")
        try:
            if self._process is None:
                self._start()
            self._requests.put(self._encode(obs))
            try:
                line = self._replies.get(timeout=self._timeout)
            except Empty:
                raise RuntimeError("Agent response timed out") from None
            return self._decode(line)
        except BaseException:
            self.close()
            raise

    def close(self):
        """Signal EOF, allow a short grace period, then reap the direct child."""
        if self._closed:
            return
        self._closed = True
        if self._process is None:
            return
        if self._worker is not None:
            self._requests.put(None)
        else:
            self._process.stdin.close()
            self._process.stdout.close()
        try:
            self._process.wait(timeout=0.5)
        except subprocess.TimeoutExpired:
            self._process.kill()
            self._process.wait()
        if self._worker is not None:
            self._worker.join(timeout=0.5)


def create() -> StdioAgent:
    return StdioAgent()
