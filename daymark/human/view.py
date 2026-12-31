"""Render a standalone worksheet with only an individual assignment or blinded items."""

import base64
import hashlib
import json

from .material import TEMPLATE


def render(data, lang="zh"):
    if lang not in ("zh", "en"):
        raise ValueError("language must be zh or en")
    payload = json.dumps(data, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
    payload = payload.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    html = TEMPLATE.read_text(encoding="utf-8")
    js = html.split("<script>", 1)[1].split("</script>", 1)[0]
    signature = base64.b64encode(hashlib.sha256(js.encode("utf-8")).digest()).decode("ascii")
    return (
        html.replace("__LANG__", "zh-CN" if lang == "zh" else "en")
        .replace("__HASH__", signature)
        .replace("__DATA__", payload)
    )
