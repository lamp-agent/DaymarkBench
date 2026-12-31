"""Resolve trusted run-time agent selections. Replay never needs these constructors."""

from __future__ import annotations

import json
import os
import re
import secrets
import socket
import subprocess
from collections.abc import Callable
from contextlib import closing, suppress
from copy import deepcopy
from dataclasses import dataclass, field
from http.client import HTTPConnection, HTTPException
from importlib import import_module
from itertools import count
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Event, Thread, Timer
from time import monotonic, perf_counter_ns

from .live.bridge import _ENV, _bad_constant, _unique
from .live.catalog import ensure

PROTOCOL = "daymark-connect-1"
SUITES = ("personal", "proactive", "lifelong", "twin", "delegation", "holdout")
USAGE = ("requests", "input_tokens", "output_tokens", "elapsed_ms")
_MAX_CONFIG = 65536
_MAX_REPLY = 65536
_JSON = json.JSONDecoder(object_pairs_hook=_unique, parse_constant=_bad_constant)


@dataclass(frozen=True)
class Connection:
    """Public name, optional session factory and run-local provenance."""

    name: str | None
    create: Callable | None = field(repr=False)
    metadata: dict
    measurements: list[dict] = field(repr=False)


def _usage(record):
    if record is None:
        record = {}
    ensure(
        type(record) is dict
        and record.keys() <= set(USAGE)
        and all(v is None or (type(v) is int and v >= 0) for v in record.values()),
        "usage accepts only nonnegative integer counts or null for the four documented fields",
    )
    return {k: record.get(k) for k in USAGE}


class _Measured:
    def __init__(self, actor, suite, session, measurements):
        self.actor = actor
        self.session = session
        self.measurements = measurements
        self.turn = 0
        self.closed = False
        try:
            ensure(callable(getattr(actor, "act", None)), "expected act(observation)")
            if hasattr(actor, "set_suite"):
                actor.set_suite(suite)
        except BaseException:
            self._abort()
            raise

    def act(self, observation):
        if self.closed:
            raise RuntimeError("agent session is closed")
        try:
            previous = getattr(self.actor, "usage", [])
            ensure(type(previous) is list, "expected a per-step usage list")
            before = len(previous)
            start = perf_counter_ns()
            action = self.actor.act(deepcopy(observation))
            wall = (perf_counter_ns() - start) // 1_000_000
            usage = getattr(self.actor, "usage", [])
            ensure(
                type(usage) is list and len(usage) in (before, before + 1),
                "append at most one entry to the usage list per decision",
            )
            values = _usage(usage[-1] if len(usage) > before else None)
            self.measurements.append(
                {"session": self.session, "turn": self.turn, "wall_ms": wall, **values}
            )
            self.turn += 1
            return action
        except BaseException:
            self._abort()
            raise

    def _abort(self):
        # The caller is already propagating a setup or decision failure. Even a
        # cleanup hook that exits must not replace that original failure.
        with suppress(BaseException):
            self.close()

    def close(self):
        if not self.closed:
            self.closed = True
            close = getattr(self.actor, "close", None)
            if close is not None:
                close()


def _validate(suite, label):
    ensure(suite in (*SUITES, "journey"), "unknown SDK suite")
    ensure(
        label is None
        or (
            type(label) is str
            and label.strip() == label
            and re.fullmatch(r"[^\W_][\w .-]{0,79}", label)
        ),
        "expected a short public agent label",
    )


def _connection(create, suite, label, kind):
    measurements = []
    sessions = count()

    def start():
        return _Measured(create(), suite, next(sessions), measurements)

    return Connection(
        label,
        start if create is not None else None,
        {"kind": kind, "protocol": PROTOCOL},
        measurements,
    )


def attach(create, suite, *, label=None):
    """Wrap a trusted zero-argument Python factory without inspecting its name or metadata."""
    _validate(suite, label)
    ensure(callable(create), "expected a session factory")
    return _connection(create, suite, label or "python", "python")


def _yaml(text):
    # A single mapping. Only literal strings, numbers and JSON arrays are needed.
    settings = {}
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = re.fullmatch(r"([a-z_]+): +(\S.*)", line.rstrip())
        if not match or match[1] in settings:
            raise ValueError
        key, value = match.groups()
        if value[0] in '["':
            item, end = _JSON.raw_decode(value)
            if value[end:] and not re.fullmatch(r" +#.*", value[end:]):
                raise ValueError
        else:
            value = re.split(" +#", value, maxsplit=1)[0]
            if re.fullmatch(r"'(?:[^']|'')*'", value):
                item = value[1:-1].replace("''", "'")
            elif key == "timeout":
                item = _JSON.decode(value)
            elif re.fullmatch(r"[\w./:-]+", value):
                item = value
            else:
                raise ValueError
        settings[key] = item
    return settings


def _config(path):
    try:
        with path.open("rb") as stream:
            data = stream.read(_MAX_CONFIG + 1)
        ensure(len(data) <= _MAX_CONFIG, "large configuration")
        text = data.decode("utf-8-sig")
        settings = _JSON.decode(text) if path.suffix.lower() == ".json" else _yaml(text)
        ensure(type(settings) is dict, "expected a mapping")
        return settings
    except (OSError, ValueError, RecursionError):
        raise ValueError("expected a small, flat UTF-8 JSON or YAML agent config") from None


def _endpoint(url):
    match = type(url) is str and re.fullmatch(
        r"http://127\.0\.0\.1:([1-9][0-9]{0,4})(/[\w./~-]*)?", url, re.ASCII
    )
    ensure(match and int(match[1]) <= 65535, "expected http://127.0.0.1:PORT[/path]")
    path = match[2] or "/"
    ensure(
        "//" not in path and not {".", ".."}.intersection(path.split("/")),
        "expected a plain HTTP path",
    )
    return int(match[1]), path


def _command(argv):
    ensure(
        type(argv) is list
        and argv
        and all(type(a) is str and "\x00" not in a for a in argv)
        and argv[0].strip()
        and not argv[0].rstrip(" .").lower().endswith((".bat", ".cmd")),
        "command must be a JSON array with an executable and optional arguments",
    )
    return tuple(argv)


def _python(factory):
    ensure(type(factory) is str, "expected module:factory")
    module, _, name = factory.partition(":")
    ensure(
        name.isidentifier() and all(k.isidentifier() for k in module.split(".")),
        "expected module:factory",
    )
    try:
        return getattr(import_module(module), name)
    except (ImportError, AttributeError):
        raise ValueError("could not load Python agent factory") from None


def resolve(spec, suite, *, label=None):
    """Resolve only the caller's explicit run argument. Never pass a report as spec."""
    _validate(suite, label)
    if spec is None:
        ensure(label is None, "a default control cannot be renamed")
        return _connection(None, suite, None, "builtin")
    ensure(isinstance(spec, (str, Path)), "expected an agent name or config file")
    if isinstance(spec, str) and spec.startswith("http://"):
        config = {"type": "http", "url": spec}
    elif str(spec).lower().endswith((".yaml", ".yml", ".json")):
        config = _config(Path(spec))
    elif isinstance(spec, str) and ":" in spec:
        config = {"type": "python", "factory": spec}
    else:
        config = {"type": "builtin", "name": spec}

    kind = config.get("type")
    fields = {
        "builtin": {"name"},
        "python": {"factory"},
        "stdio": {"command", "timeout"},
        "http": {"url", "timeout"},
    }
    ensure(
        type(kind) is str and kind in fields and config.keys() <= fields[kind] | {"type", "label"},
        "expected a typed agent configuration with documented fields only",
    )
    _validate(suite, config.get("label"))
    label = label or config.get("label")
    if kind == "builtin":
        name = config.get("name")
        ensure(
            type(name) is str and re.fullmatch(r"[a-z][a-z0-9_-]{0,79}", name),
            "expected a built-in policy name",
        )
        ensure(label in (None, name), "a built-in control cannot be renamed")
        return _connection(None, suite, name, kind)
    if kind == "python":
        return attach(_python(config.get("factory")), suite, label=label)

    timeout = config.get("timeout", 120)
    ensure(
        type(timeout) in (float, int) and 0 < timeout <= 3600,
        "timeout must be in (0, 3600] seconds",
    )
    if kind == "http":
        port, path = _endpoint(config.get("url"))

        def create():
            return _Remote(suite, _Http(port, path, timeout))

    else:
        argv = _command(config.get("command"))

        def create():
            return _Remote(suite, _Process(argv, timeout))

    return _connection(create, suite, label or kind, kind)


def _encode(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()


class _Remote:
    """Stateful protocol over two serial transports. Never pass a run's session index."""

    def __init__(self, suite, transport):
        self.suite = suite
        self.transport = transport
        self.session = secrets.token_hex(16)
        self.turn = 0
        self.usage = []

    def _message(self, event, **extra):
        return _encode(
            {
                "event": event,
                "suite": self.suite,
                "session": self.session,
                "turn": self.turn,
                **extra,
            }
        )

    def act(self, observation):
        request = self._message("act", observation=observation)
        self.turn += 1
        raw = self.transport.ask(request)
        try:
            obj = _JSON.decode(raw.decode("utf-8"))
            _encode(obj)  # Reject float overflow and lone surrogates too.
            if type(obj) is not dict or set(obj) not in ({"action"}, {"action", "usage"}):
                raise ValueError
        except (ValueError, RecursionError):
            raise RuntimeError(
                "expected a UTF-8 JSON reply with action and optional usage"
            ) from None
        self.usage.append(obj.get("usage"))
        return obj["action"]

    def close(self):
        self.transport.finish(self._message("close"))


class _Http:
    def __init__(self, port, path, timeout):
        self.port, self.path, self.timeout = port, path, timeout
        self.active = False

    def _post(self, body, final):
        # A numeric host and origin-form path bypass proxy settings. No redirects or retries.
        limit = min(self.timeout, 1) if final else self.timeout
        deadline = monotonic() + limit
        client = HTTPConnection("127.0.0.1", self.port, timeout=limit)
        try:
            with closing(client):
                client.connect()
                sock = client.sock

                def expire():
                    # A socket timeout alone permits arbitrarily slow trickled replies.
                    with suppress(OSError):
                        sock.shutdown(socket.SHUT_RDWR)

                timer = Timer(max(0.0, deadline - monotonic()), expire)
                timer.daemon = True
                timer.start()
                try:
                    client.request(
                        "POST",
                        self.path,
                        body,
                        {"Content-Type": "application/json", "Connection": "close"},
                    )
                    # The endpoint may have opened the session even if its first
                    # response fails. Send one best-effort close on that error path.
                    if not final:
                        self.active = True
                    with client.getresponse() as response:
                        if response.status != 200 and not (final and response.status == 204):
                            raise RuntimeError(f"agent returned HTTP {response.status}")
                        if response.length and response.length > _MAX_REPLY:
                            raise RuntimeError("agent reply exceeds 64 KiB")
                        data = response.read(_MAX_REPLY + 1)
                        incomplete = bool(response.length)
                finally:
                    timer.cancel()
                if monotonic() >= deadline:
                    raise TimeoutError
                if incomplete:
                    raise RuntimeError("incomplete HTTP reply")
                if len(data) > _MAX_REPLY:
                    raise RuntimeError("agent reply exceeds 64 KiB")
                return data
        except (HTTPException, OSError, ValueError) as exc:
            if isinstance(exc, TimeoutError) or monotonic() >= deadline:
                raise RuntimeError("HTTP agent timed out") from None
            raise RuntimeError("HTTP agent connection failed") from None

    def ask(self, body):
        return self._post(body, False)

    def finish(self, body):
        if self.active:
            self.active = False
            self._post(body, True)


def _exchange(process, requests, replies, clean_eof):
    # Avoid blocking the run thread when either pipe stalls, even on a large observation.
    try:
        with process.stdin as writer, process.stdout as reader:
            while (item := requests.get()) is not None:
                message, final = item
                writer.write(message + b"\n")
                writer.flush()
                if final:
                    # The close event has no reply. Allow readers that wait for
                    # stdin EOF to exit, then reject any unmatched stdout bytes.
                    writer.close()
                    if not reader.read(1):
                        clean_eof.set()
                    return
                line = reader.readline(_MAX_REPLY + 1)
                replies.put(line)
                if not line or len(line) > _MAX_REPLY:
                    return
    except OSError:
        replies.put(b"")


class _Process:
    def __init__(self, command, timeout):
        self.command, self.timeout = command, timeout
        self.requests, self.replies = SimpleQueue(), SimpleQueue()
        self.child = self.worker = None
        self.clean_eof = Event()
        self.failed = False

    def _start(self):
        try:
            self.child = subprocess.Popen(
                self.command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                shell=False,
                close_fds=True,
                env={key: os.environ[key] for key in _ENV if key in os.environ},
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, ValueError, OverflowError):
            raise RuntimeError("could not start the agent command") from None
        self.worker = Thread(
            target=_exchange,
            args=(self.child, self.requests, self.replies, self.clean_eof),
            daemon=True,
        )
        try:
            self.worker.start()
        except BaseException:
            self.child.kill()
            self.child.wait()
            self.child.stdin.close()
            self.child.stdout.close()
            self.child = None
            raise

    def ask(self, body):
        if self.child is None:
            self._start()
        self.requests.put((body, False))
        self.failed = True
        try:
            line = self.replies.get(timeout=self.timeout)
        except Empty:
            raise RuntimeError("stdio agent timed out") from None
        if len(line) > _MAX_REPLY or not line.endswith(b"\n"):
            raise RuntimeError("expected one complete JSON line of at most 64 KiB")
        self.failed = False
        return line

    def finish(self, body):
        if self.child is None:
            return
        timed_out = False
        deadline = monotonic() + (0 if self.failed else min(self.timeout, 1))
        self.requests.put(None if self.failed else (body, True))
        try:
            self.child.wait(timeout=max(0, deadline - monotonic()))
        except subprocess.TimeoutExpired:
            timed_out = True
            self.child.kill()
            self.child.wait()
        finally:
            self.worker.join(
                timeout=1 if timed_out or self.failed else max(0, deadline - monotonic())
            )
        if self.failed:
            return
        if timed_out:
            raise RuntimeError("stdio agent close timed out")
        if self.child.returncode:
            raise RuntimeError(f"stdio agent exited with status {self.child.returncode}")
        if self.worker.is_alive() or not self.clean_eof.is_set():
            raise RuntimeError("stdio agent did not close cleanly")
