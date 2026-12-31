"""One restricted OpenClaw Agent Core process per Delegation month."""

import json
import re
import subprocess
import tempfile
from copy import deepcopy
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Thread

from benchmarks.systems import openclaw as runtime
from daymark.delegation.engine import DAYS, clean
from daymark.live.catalog import ensure
from examples.delegation_local import _visible

_WORKER = Path(__file__).with_name("worker.mjs").resolve()
_DAYS = tuple(day for period in DAYS for day in period)
_NAME = re.compile(r"[a-z][a-z0-9_-]{0,47}")


def _prepare(directory, node, package):
    # Use the same empty profile as the tool-free adapter. Allow this worker alone.
    _, env = runtime._prepare(directory, node, package)
    ensure("*" not in str(_WORKER), "use a literal worker path")
    return [
        str(node),
        "--permission",
        f"--allow-fs-read={package.parent.parent}",
        f"--allow-fs-read={_WORKER}",
        str(_WORKER),
        str(package),
    ], env


def dependencies():
    node, package = runtime._settings()
    with tempfile.TemporaryDirectory(prefix="daymark-version-") as temp:
        _, env = _prepare(Path(temp), node, package)
        version = (
            subprocess.run(
                [str(node), "--version"],
                cwd=temp,
                env=env,
                capture_output=True,
                check=True,
                timeout=15,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            .stdout.decode("ascii")
            .strip()
        )
    ensure(re.fullmatch(r"v26\.\d+\.\d+", version), "OpenClaw requires Node.js 26")
    return {"openclaw": runtime.VERSION, "node": version[1:]}


class OpenClawWorkflow:
    """The SDK stores all conversational state. Python only mediates one model choice."""

    def __init__(self, choose):
        self.events = []
        self._choose = choose
        self._closed = False
        self._node, self._package = runtime._settings()
        self._process = self._directory = self._thread = None
        self._requests, self._replies = SimpleQueue(), SimpleQueue()

    def _start(self):
        self._directory = tempfile.TemporaryDirectory(prefix="daymark-workflow-")
        directory = Path(self._directory.name).resolve()
        args, env = _prepare(directory, self._node, self._package)
        self._process = subprocess.Popen(
            args,
            cwd=directory,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            shell=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self._thread = Thread(
            target=runtime._exchange,
            args=(self._process, self._requests, self._replies),
            daemon=True,
        )
        self._thread.start()

    def _call(self, data, keys):
        self._requests.put((json.dumps(data, allow_nan=False) + "\n").encode("ascii"))
        try:
            response = runtime._decode(self._replies.get(timeout=runtime._TIMEOUT))
        except Empty:
            raise RuntimeError("OpenClaw timed out") from None
        if set(response) != keys:
            raise RuntimeError("Unexpected OpenClaw workflow step")
        return response

    def act(self, obs):
        index = len(self.events)
        if self._closed or index >= len(_DAYS) or obs["day"] != _DAYS[index]:
            raise RuntimeError("Expected a fresh OpenClaw process per month")
        try:
            if self._process is None:
                self._start()
            public = _visible(obs)
            task = self._call({"observation": public}, {"instructions", "context", "actions"})
            actions = task["actions"]
            ensure(
                type(actions) is list
                and 1 <= len(actions) <= 13
                and all(clean(a, public) == a and a["op"] != "invalid" for a in actions),
                "bad OpenClaw candidates",
            )
            selected = self._choose(task["instructions"], task["context"], deepcopy(actions))
            # Never send arbitrary model text or unknown identifiers to the worker.
            selection = actions.index(selected) if selected in actions else -1
            result = self._call({"selection": selection}, {"action", "tools", "review"})
            action = clean(result["action"], public)
            tools, review = result["tools"], result["review"]
            ensure(
                action in actions
                and type(tools) is list
                and tools
                and all(type(x) is str and _NAME.fullmatch(x) for x in [*tools, review]),
                "bad OpenClaw result",
            )
            self.events.append({"tools": tools, "review": review})
            return action
        except BaseException:
            self.close()
            raise

    def close(self):
        if not self._closed:
            self._closed = True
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


def create(choose):
    return OpenClawWorkflow(choose)
