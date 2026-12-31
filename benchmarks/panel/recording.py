"""Memoized fixed-input collection and deterministic, provider-free playback."""

from collections import Counter
from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns

from daymark.delegation import runner
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_text

from . import decisions
from .decisions import ARMS, LAYOUTS, LETTERS, Assistant, compact

VERSION = "delegation-panel-1"
PANELS = {"study": [200, 201, 202, 203], "layout": [200, 201]}
FORMAT = sha256(Path(decisions.__file__).read_text(encoding="utf-8").encode()).hexdigest()


def design(panel, arm, layout):
    ensure(panel in PANELS and arm in ARMS and layout in LAYOUTS, "unknown panel settings")
    ensure(arm == "ledger" if panel == "layout" else layout == "forward", "arm outside fixed plan")
    return {"panel": panel, "arm": arm, "layout": layout, "prompt_source_sha256": FORMAT}


def _check(row, key):
    ensure(
        type(row) is list
        and len(row) == 5
        and row[0] == key
        and row[1] in [*LETTERS, "invalid"]
        and all(type(n) is int and n >= 0 for n in row[2:])
        and row[2] > 0,
        "bad prompt, response or usage",
    )
    return row


class Recorder:
    def __init__(self, identity, *, choose=None, cache=None, responses=None):
        self.identity = identity
        self.choose = choose
        self.cache = cache
        self.responses = responses
        self.seen = {}
        self.vetoes = 0
        self.selections = Counter()
        self.resumed = 0

    def _get(self, key, system, user):
        if self.choose is None:
            index = len(self.seen)
            ensure(index < len(self.responses), "incomplete prompt map")
            return _check(self.responses[index], key)
        path = self.cache / f"{key}.json"
        if path.exists():
            checkpoint = read_json(path)
            ensure(checkpoint["sha256"] == digest(checkpoint["row"]), "checkpoint altered")
            self.resumed += 1
            return _check(checkpoint["row"], key)
        start = perf_counter_ns()
        letter, n, m = self.choose(system, user)
        row = _check([key, letter, n, m, (perf_counter_ns() - start) // 1_000_000], key)
        write_text(path, compact({"row": row, "sha256": digest(row)}) + "\n")
        if len(self.seen) % 25 == 0:
            print(
                f"Input {len(self.seen) + 1}, reused {self.resumed}, {n}+{m} tokens, {row[-1]}ms",
                flush=True,
            )
        return row

    def __call__(self, system, user):
        key = digest([self.identity, system, user])
        if key not in self.seen:
            self.seen[key] = self._get(key, system, user)
        letter = self.seen[key][1]
        self.selections[letter] += 1
        return letter


def _build(meta, settings, **kwargs):
    ensure(
        type(meta) is dict
        and type(meta.get("model")) is str
        and meta["model"].isprintable()
        and 0 < len(meta["model"]) < 130
        and "://" not in meta["model"],
        "expected public model identifier",
    )
    config = design(settings["panel"], settings["arm"], settings["layout"])
    ensure(config == settings, "different input renderer")
    identity = digest([VERSION, meta, config])
    resolve = Recorder(identity, **kwargs)
    label = meta["model"] + " " + config["arm"] + " " + config["layout"]
    report = runner.run(
        label,
        worlds=["pickup", "studio"],
        seeds=PANELS[config["panel"]],
        caps=[1],
        views=["own"],
        create=lambda: Assistant(config["arm"], config["layout"], resolve),
    )
    responses = list(resolve.seen.values())
    usage = {
        "unique_calls": len(responses),
        "decisions": sum(resolve.selections.values()),
        "input_tokens": sum(x[2] for x in responses),
        "output_tokens": sum(x[3] for x in responses),
        "elapsed_ms": sum(x[4] for x in responses),
        "choices": dict(resolve.selections),
        "vetoes": resolve.vetoes,
    }
    body = {
        "protocol": VERSION,
        "model": meta,
        "design": config,
        "usage": usage,
        "responses": responses,
        "run_sha256": report["sha256"],
        "summary": report["summary"],
    }
    return {**body, "sha256": digest(body)}, report


def collect(meta, settings, choose, cache):
    return _build(meta, settings, choose=choose, cache=Path(cache))


def replay(archive):
    """Recompute every prompt, action and outcome. Never import a recorded agent."""
    ensure(archive["protocol"] == VERSION and type(archive["responses"]) is list, "bad archive")
    regenerated, report = _build(
        archive["model"], archive["design"], responses=archive["responses"]
    )
    ensure(digest(archive) == digest(regenerated), "archive differs from playback")
    return report


def save(path, archive):
    import json

    # One compact row per input keeps archived decisions inspectable in a diff.
    head = {k: v for k, v in archive.items() if k != "responses"}
    text = json.dumps(head, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False)
    rows = ",\n".join("    " + compact(row) for row in archive["responses"])
    write_text(path, text[:-2] + ',\n  "responses": [\n' + rows + "\n  ]\n}\n")
