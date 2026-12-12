"""Full-history Chat Completions agent for --agent examples.openai_compatible:create.

Set DAYMARK_MODEL and optionally DAYMARK_BASE_URL (including /v1) and
DAYMARK_API_KEY. Each call sends the timeline so far to the configured endpoint.
"""

import http.client
import ipaddress
import json
import os
from collections.abc import Callable
from contextlib import closing
from copy import deepcopy
from urllib.parse import SplitResult, urlsplit

_SYSTEM = (
    "You are observing one user's timeline. Read history in order, then the "
    "current observation. This is a fixed replay. Earlier questions and choices "
    "are not evidence that an option was selected or correct. Use the observed "
    "profile and events, including updates, to answer the current question. "
    "Return only one key from current.choices, without explanation."
)


def _is_local(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _endpoint() -> SplitResult:
    base = os.environ.get("DAYMARK_BASE_URL", "http://127.0.0.1:11434/v1").strip()
    try:
        url = urlsplit(base)
        host, port = url.hostname, url.port
    except ValueError:
        raise ValueError("Invalid DAYMARK_BASE_URL") from None
    if not host or url.username is not None or url.query or url.fragment or port == 0:
        raise ValueError("Expected a DAYMARK_BASE_URL without credentials, query or fragment")
    if url.scheme != "https" and not (url.scheme == "http" and _is_local(host)):
        raise ValueError("DAYMARK_BASE_URL requires HTTPS outside loopback")
    return url


def create() -> Callable[[dict], str]:
    """Start one timeline with no history from other users."""
    model = os.environ.get("DAYMARK_MODEL", "").strip()
    if not model:
        raise ValueError("Set DAYMARK_MODEL to a model served by your endpoint")
    url = _endpoint()
    connection = (
        http.client.HTTPSConnection if url.scheme == "https" else http.client.HTTPConnection
    )
    path = url.path.rstrip("/") + "/chat/completions"
    headers = {"Content-Type": "application/json"}
    if key := os.environ.get("DAYMARK_API_KEY", "").strip():
        headers["Authorization"] = "Bearer " + key
    history: list[dict] = []

    def choose(observation: dict) -> str:
        current = deepcopy(observation)
        content = json.dumps({"history": history, "current": current}, ensure_ascii=False)
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": _SYSTEM},
                {"role": "user", "content": content},
            ],
        }
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        # http.client does not follow redirects or forward credentials to another host.
        try:
            with closing(connection(url.hostname, url.port, timeout=120)) as client:
                client.request("POST", path, body=body, headers=headers)
                response = client.getresponse()
                if response.status != 200:
                    raise RuntimeError(f"Chat Completions returned HTTP {response.status}")
                data = response.read()
        except (OSError, http.client.HTTPException, ValueError):
            raise RuntimeError("Chat Completions request failed") from None
        try:
            answer = json.loads(data)["choices"][0]["message"]["content"]
            if not isinstance(answer, str):
                raise TypeError
        except (ValueError, TypeError, KeyError, IndexError):
            raise RuntimeError("Invalid Chat Completions response") from None
        history.append(current)
        return answer.strip()  # Leave invalid keys to the runner's scoring rule.

    return choose
