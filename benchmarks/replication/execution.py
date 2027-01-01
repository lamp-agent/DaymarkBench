"""Optional file-bound registration and redacted records for the portable L3 exchange."""

import os
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from importlib.abc import InspectLoader
from importlib.util import decode_source, module_from_spec, spec_from_loader
from pathlib import Path
from re import fullmatch

from daymark.holdout import blind
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

PREFIX = "daymark-file-v1:"
FORMAT = "holdout-execution-1"


class RegistrationError(ValueError):
    """A recorded or local file differs from the respondent's plan."""


class _Adapter(InspectLoader):
    """Load only the trusted Python source bytes already checked against the plan."""

    def __init__(self, source):
        self.source = source

    def get_source(self, fullname):
        return decode_source(self.source)


def bound(plan):
    revision = plan.get("agent_revision")
    if not isinstance(revision, str) or not revision.startswith(PREFIX):
        return False
    if not fullmatch("[0-9a-f]{64}", revision.removeprefix(PREFIX)):
        raise RegistrationError("malformed adapter digest")
    return True


def plan(adapter, prompt, *, agent, model_revision, source_revision, view):
    """Commit to the exact input bytes without extending the original six-field plan."""
    ensure(adapter and prompt, "empty adapter or prompt")
    fields = {
        "agent": agent,
        "agent_revision": PREFIX + sha256(adapter).hexdigest(),
        "prompt_sha256": sha256(prompt).hexdigest(),
        "model_revision": model_revision,
        "source_revision": source_revision,
        "view": view,
    }
    # Apply the same field checks as the author before sending any files.
    blind._registration(fields, 8, False)
    return fields


def practice_inputs(view):
    """Use the bundled rule and fixed prompt for both public exercises."""
    source = Path(__file__).with_name("example_adapter.py").read_bytes()
    prompt = b"Break ties by the lowest plan ID.\n"
    frozen = plan(
        source,
        prompt,
        agent="example",
        model_revision="rule",
        source_revision="practice-1",
        view=view,
    )
    return source, prompt, frozen


def example(directory, view):
    """Set up a public practice draw with the example adapter outside the kit."""
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    source, prompt, frozen = practice_inputs(view)
    (directory / "adapter.py").write_bytes(source)
    (directory / "prompt.txt").write_bytes(prompt)
    write_new(directory / "plan.json", frozen)
    public = blind.prepare(directory / "vault", frozen)
    request = blind.question(directory / "vault", public["commitment"], 1)
    write_new(directory / "request-1.json", request)
    return public["commitment"]


def _manifest(registration, submission, previous):
    frozen = registration["plan"]
    return {
        "format": FORMAT,
        "origin": registration["origin"],
        "view": frozen["view"],
        "commitment": registration["commitment"],
        "round": submission["round"],
        "previous_receipt": previous,
        "plan_sha256": digest(frozen),
        "adapter_sha256": frozen["agent_revision"].removeprefix(PREFIX),
        "prompt_sha256": frozen["prompt_sha256"],
        "request_sha256": submission["request_sha256"],
        "submission_sha256": digest(submission),
        "expected_receipt": blind.expected_receipt(submission, previous),
        "questions": len(submission["answers"]),
        "null_answers": sum(row["action"] is None for row in submission["answers"]),
    }


def respond(request, commitment, previous, frozen, adapter, prompt, out):
    """Run only the explicitly supplied respondent code after validating the public packet."""
    registration = request["registration"]
    if (
        digest(frozen) != digest(registration["plan"])
        or frozen["agent_revision"] != PREFIX + sha256(adapter).hexdigest()
        or frozen["prompt_sha256"] != sha256(prompt).hexdigest()
    ):
        raise RegistrationError("local files differ from registration")
    number = request["round"]
    ensure(type(number) is int and 1 <= number <= 3, "unknown round")
    manifest = out.with_name(f"execution-{number}.json")
    if out.resolve() == manifest.resolve() or out.exists() or manifest.exists():
        raise FileExistsError
    loader = _Adapter(adapter)
    spec = spec_from_loader("respondent_adapter", loader, is_package=False)

    def answer(past, observation):
        # blind.respond checks every question and commitment before the first call.
        # Use the exact bytes already hashed. The author and reviewer never import them.
        try:
            module = module_from_spec(spec)
            loader.exec_module(module)
            return module.answer(past, observation, prompt)
        except (Exception, SystemExit) as exc:
            raise RuntimeError("adapter failed") from exc

    with (
        open(os.devnull, "w", encoding="utf-8") as sink,
        redirect_stdout(sink),
        redirect_stderr(sink),
    ):
        submission = blind.respond(request, commitment, answer, previous)
    record = _manifest(registration, submission, previous)
    write_new(out, submission)
    write_new(manifest, record)
    return record["expected_receipt"]


def check(vault, verified, folder):
    """Reconstruct receipts and check every declared round without importing respondent code."""
    registration = verified["registration"]
    paths = [folder / f"execution-{n}.json" for n in (1, 2, 3)]
    found = set(folder.glob("execution-*.json"))
    if not bound(registration["plan"]):
        if found:
            raise RegistrationError("execution records require a file-bound registration")
        return {"status": "not_supplied", "rounds": []}
    if found != set(paths):
        raise RegistrationError("expected three execution records")
    previous = None
    receipts = []
    for number, path in enumerate(paths, 1):
        accepted = read_json(vault / f"accepted-{number}.json")
        expected = _manifest(registration, accepted["submission"], previous)
        try:
            observed = read_json(path)
        except (ValueError, OSError) as exc:
            raise RegistrationError("cannot read execution record") from exc
        if digest(expected) != digest(observed):
            raise RegistrationError("execution record differs")
        previous = expected["expected_receipt"]
        receipts.append({"round": number, "manifest_sha256": digest(expected)})
    if previous != verified["final_receipt"]:
        raise RegistrationError("final receipt differs")
    return {"status": "matched", "rounds": receipts}
