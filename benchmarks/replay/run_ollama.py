"""Reproduce the three replay views on a local Ollama model.

Run from the checkout with python -m benchmarks.replay.run_ollama --out runs/base.
No model pulls, raw response logs, answer feedback or automatic retries.
"""

import argparse
import hashlib
import http.client
import json
import sys
import time
from collections import Counter
from contextlib import closing
from pathlib import Path

from daymark.dataset import digest, load_cases
from daymark.runner import VIEWS, run
from examples.openai_compatible import _SYSTEM


def save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def system_prompt(plain, schema):
    if not schema:
        return plain
    return plain.split("Return only")[0] + (
        'Return only a JSON object {"choice":"KEY"} with one key from current.choices.'
    )


def response_format(current):
    return {
        "type": "object",
        "properties": {"choice": {"type": "string", "enum": list(current["choices"])}},
        "required": ["choice"],
        "additionalProperties": False,
    }


def extract(text, current, schema):
    choice = text.strip()
    if schema:
        try:
            obj = json.loads(choice)
        except ValueError:
            return ""
        if not isinstance(obj, dict) or set(obj) != {"choice"}:
            return ""
        choice = obj["choice"]
    return choice if isinstance(choice, str) and choice in current["choices"] else ""


def request(port, path, payload=None):
    with closing(http.client.HTTPConnection("127.0.0.1", port, timeout=180)) as client:
        if payload is None:
            client.request("GET", path)
        else:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            client.request("POST", path, body, {"Content-Type": "application/json"})
        response = client.getresponse()
        if response.status != 200:
            raise RuntimeError(f"Ollama {path} returned status {response.status}")
        return json.load(response)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--port", type=int, default=11434)
    parser.add_argument("--model", default="qwen3.8:27b")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--schema", action="store_true")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    cases = load_cases()
    if args.out.resolve().is_relative_to(Path(__file__).resolve().parent):
        parser.error("Choose an output directory outside the published benchmark")
    args.out.mkdir(parents=True, exist_ok=True)
    if not args.resume and any(args.out.glob("*.json")):
        parser.error("Choose a new --out to preserve previous runs")
    version = request(args.port, "/api/version")["version"]
    available = request(args.port, "/api/tags")["models"]
    local = next((m for m in available if m["name"] == args.model), None)
    if local is None or local.get("remote_host") or args.model.endswith("-cloud"):
        raise RuntimeError("Model is not installed locally")
    system = system_prompt(_SYSTEM, args.schema)
    options = {
        "temperature": 0,
        "seed": args.seed,
        "num_ctx": 8192,
        "num_predict": 64 if args.schema else 32,
    }
    config = {"model": args.model, "stream": False, "think": False, "options": options}
    meta = {
        "dataset_sha256": digest(cases),
        "ollama_version": version,
        "model": {
            "name": local["name"],
            "digest": local["digest"],
            "size": local["size"],
            "details": {
                k: v
                for k, v in local["details"].items()
                if k
                in {
                    "format",
                    "family",
                    "families",
                    "parameter_size",
                    "quantization_level",
                    "context_length",
                    "embedding_length",
                    "runner",
                }
            },
        },
        "python": sys.version.split()[0],
        "request": config,
        "runner_seed": args.seed,
        "system_sha256": hashlib.sha256(system.encode()).hexdigest(),
        "schema": args.schema,
        "api": "/api/chat",
        "views": {},
    }
    metadata = args.out / "metadata.json"
    if args.resume:
        previous = json.loads(metadata.read_text(encoding="utf8"))
        for key in meta.keys() - {"views"}:
            if previous[key] != meta[key]:
                raise ValueError(f"Cannot resume with changed {key}")
        meta = previous
    save(metadata, meta)
    total = 2 * sum(len(c["steps"]) for c in cases)

    def run_view(view):
        if view in meta["views"]:
            if not (args.out / (view + ".json")).is_file():
                raise ValueError("Missing completed result")
            return
        counter = Counter()
        reasons = Counter()
        checkpoint = args.out / f"{view}.progress.json"
        rows = []
        prior_seconds = 0
        if args.resume and checkpoint.exists():
            state = json.loads(checkpoint.read_text(encoding="utf8"))
            rows = state["rows"]
            counter.update(state["counters"])
            reasons.update(state["reasons"])
            prior_seconds = state["seconds"]
        offset = 0
        begin = time.monotonic()

        def factory():
            history = []

            def choose(current):
                nonlocal offset
                content = json.dumps({"history": history, "current": current}, ensure_ascii=False)
                hashed = hashlib.sha256(content.encode()).hexdigest()
                history.append(current)
                offset += 1
                if offset <= len(rows):
                    key, choice = rows[offset - 1]
                    if hashed != key:
                        raise ValueError("Cannot resume after observation change")
                    return choice
                messages = [
                    {"role": "system", "content": system},
                    {"role": "user", "content": content},
                ]
                payload = dict(config, messages=messages)
                if args.schema:
                    payload["format"] = response_format(current)
                data = request(args.port, "/api/chat", payload)
                if data["message"].get("thinking"):
                    raise RuntimeError("This run requires thinking disabled")
                counter["calls"] += 1
                for key in (
                    "prompt_eval_count",
                    "eval_count",
                    "total_duration",
                    "load_duration",
                    "prompt_eval_duration",
                    "eval_duration",
                ):
                    counter[key] += data.get(key, 0)
                counter["max_prompt"] = max(counter["max_prompt"], data["prompt_eval_count"])
                reasons[data.get("done_reason", "unknown")] += 1
                if counter["calls"] % 12 == 0:
                    print(view, counter["calls"], "/", total, flush=True)
                answer = extract(data["message"]["content"], current, args.schema)
                rows.append((hashed, answer))
                save(
                    checkpoint,
                    {
                        "rows": rows,
                        "counters": counter,
                        "reasons": reasons,
                        "seconds": prior_seconds + time.monotonic() - begin,
                    },
                )
                return answer

            return choose

        agent = ("ollama-schema/" if args.schema else "ollama/") + args.model
        result = run(cases, factory, agent=agent, view=view, seed=args.seed)
        wall = round(prior_seconds + time.monotonic() - begin, 3)
        save(args.out / (view + ".json"), result)
        ps = request(args.port, "/api/ps")["models"]
        loaded = next((m for m in ps if m["name"] == args.model), {})
        meta["views"][view] = {
            "wall_seconds": wall,
            "duration_unit": "ns",
            "counters": dict(counter),
            "done_reasons": dict(reasons),
            "runtime": {k: loaded.get(k) for k in ("size_vram", "size", "context_length")},
            "metrics": result["metrics"],
        }
        save(args.out / "metadata.json", meta)
        checkpoint.unlink(missing_ok=True)
        print(view, "done", wall, result["metrics"]["accuracy"], flush=True)

    for view in VIEWS:
        run_view(view)


if __name__ == "__main__":
    main()
