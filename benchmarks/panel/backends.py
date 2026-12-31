"""Optional local inference providers. Importing this module does not load a model."""

import http.client
import json
from contextlib import closing

from daymark.live.catalog import ensure

from .decisions import LETTERS


def local(port, path, payload=None, timeout=180):
    ensure(type(port) is int and 0 < port <= 65535, "bad loopback port")
    with closing(http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)) as client:
        if payload is None:
            client.request("GET", path)
        else:
            client.request(
                "POST", path, json.dumps(payload).encode(), {"Content-Type": "application/json"}
            )
        response = client.getresponse()
        ensure(response.status == 200, f"local provider returned {response.status}")
        data = response.read(2**22 + 1)
        ensure(len(data) <= 2**22, "local provider response too large")
        return json.loads(data)


def ollama(port):
    model = "qwen3.8:27b"
    items = [item for item in local(port, "/api/tags")["models"] if item["name"] == model]
    ensure(len(items) == 1, "expected installed local Qwen checkpoint")
    ident = items[0]["digest"]
    ensure(
        ident == "aaee06c39dcf2437cde036998d960e1fc1494b8191be7cc9657d01e509097813",
        "Qwen model digest differs",
    )
    options = {"temperature": 0, "seed": 0, "num_ctx": 4096, "num_predict": 32}
    meta = {
        "model": model,
        "sha256": ident,
        "server": local(port, "/api/version")["version"],
        "provider": "ollama",
        "think": False,
        "options": options,
        "format": "choice-schema",
    }

    def choose(instructions, user):
        reply = local(
            port,
            "/api/chat",
            {
                "model": model,
                "think": False,
                "stream": False,
                "options": options,
                "keep_alive": "2m",
                "messages": [
                    {
                        "role": "system",
                        "content": instructions + " Use JSON with the single key choice.",
                    },
                    {"role": "user", "content": user},
                ],
                "format": {
                    "type": "object",
                    "properties": {"choice": {"type": "string", "enum": list(LETTERS)}},
                    "required": ["choice"],
                    "additionalProperties": False,
                },
            },
        )
        ensure(reply["done"] and reply["model"] == model, "incomplete response or different model")
        try:
            value = json.loads(reply["message"]["content"])
        except (ValueError, TypeError):
            value = None
        valid = (
            reply.get("done_reason") != "length"
            and type(value) is dict
            and set(value) == {"choice"}
            and value["choice"] in list(LETTERS)
        )
        return (
            value["choice"] if valid else "invalid",
            reply["prompt_eval_count"],
            reply["eval_count"],
        )

    return meta, choose


def onnx(tag, root):
    from benchmarks.digest import cpu

    score, info = cpu.load(tag, root, alphabet=LETTERS, threads=4)

    def choose(instructions, user):
        text = (
            f"<|im_start|>system\n{instructions}<|im_end|>\n"
            f"<|im_start|>user\n{user}<|im_end|>\n<|im_start|>assistant\n"
        )
        logits, n = score(text)
        return LETTERS[logits.index(max(logits))], n, 1

    return info, choose
