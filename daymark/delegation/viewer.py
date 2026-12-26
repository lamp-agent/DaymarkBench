"""Render an offline, bilingual comparison of two replayed delegation runs."""

import json
from base64 import b64encode
from hashlib import sha256
from pathlib import Path

from daymark.live.catalog import ensure


def render(comparison, lang="zh"):
    """Use metrics.compare on verified runs before calling this presentation layer."""
    ensure(lang in ("zh", "en"), "expected zh or en")
    rows = comparison["rows"]
    ensure(isinstance(rows, list) and rows, "empty comparison")
    seen = set()
    for row in rows:
        key = row["view"], row["cap"]
        ensure(
            key[0] in ("own", "none", "swapped")
            and type(key[1]) is int
            and key[1] >= 0
            and key not in seen
            and row["left"]["n"] == row["right"]["n"] > 0,
            "invalid comparison group",
        )
        seen.add(key)

    # Insert the data last. Even a name containing a template marker or closing
    # script tag must remain inert text, identical to the original JSON value.
    payload = json.dumps(comparison, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    payload = payload.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    template = Path(__file__).with_name("report.html").read_text(encoding="utf-8")
    script = template.split("<script>", 1)[1].split("</script>", 1)[0]
    signature = b64encode(sha256(script.encode("utf-8")).digest()).decode("ascii")
    return (
        template.replace("__LANG__", "zh-CN" if lang == "zh" else "en")
        .replace("__HASH__", signature)
        .replace("__DATA__", payload)
    )
