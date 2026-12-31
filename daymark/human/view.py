"""Render a standalone worksheet with only an individual assignment or blinded items."""

import base64
import hashlib
import json

from .material import ORIGINAL_TEMPLATE, PRIOR_TEMPLATES, TEMPLATE


def _payload(data):
    payload = json.dumps(data, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
    return payload.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")


def _signature(html):
    js = html.split("<script>", 1)[1].split("</script>", 1)[0]
    return base64.b64encode(hashlib.sha256(js.encode("utf-8")).digest()).decode("ascii")


def original_page_matches(content, data, lang, template=ORIGINAL_TEMPLATE):
    """Undo exactly the three substitutions to verify a saved archived worksheet."""
    html = content.decode("utf-8")
    if lang not in ("zh", "en") or html.count("<script>") != 1:
        return False
    language = "zh-CN" if lang == "zh" else "en"
    for value, placeholder in (
        (f'<html lang="{language}">', '<html lang="__LANG__">'),
        (f"sha256-{_signature(html)}", "sha256-__HASH__"),
        (_payload(data), "__DATA__"),
    ):
        if html.count(value) != 1:
            return False
        html = html.replace(value, placeholder)
    return (
        template in PRIOR_TEMPLATES and hashlib.sha256(html.encode("utf-8")).hexdigest() == template
    )


def render(data, lang="zh"):
    if lang not in ("zh", "en"):
        raise ValueError("language must be zh or en")
    html = TEMPLATE.read_text(encoding="utf-8")
    return (
        html.replace("__LANG__", "zh-CN" if lang == "zh" else "en")
        .replace("__HASH__", _signature(html))
        .replace("__DATA__", _payload(data))
    )
