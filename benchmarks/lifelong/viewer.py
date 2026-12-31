"""Turn a verified exhibition study into a local bilingual report."""

import json
from base64 import b64encode
from hashlib import sha256
from pathlib import Path

from daymark.lifelong import VERSION
from daymark.live.catalog import ensure
from daymark.live.runner import read_json


def render(archive=None, lang="zh"):
    from .study import ARCHIVE, PANEL

    ensure(lang in ("zh", "en"), "expected zh or en")
    if archive is None:
        archive = read_json(ARCHIVE)
    ensure(
        archive.get("protocol") == VERSION and archive.get("study") == "exhibition-1",
        "unknown Lifelong study",
    )
    cells = archive["cells"]
    ensure(
        [(c["days"], c["agent"], c["slots"], c["session"]) for c in cells] == list(PANEL),
        "missing or reordered study conditions",
    )
    for cell in cells:
        s = cell["summary"]
        ensure(
            len(archive["seeds"]) * 16 == s["timelines"] > 0
            and s["decisions"] == s["timelines"] * cell["days"]
            and s["changes"] == s["resolved"] + s["censored"],
            "incorrect study counts",
        )
    payload = json.dumps(archive, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    payload = payload.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    template = Path(__file__).with_name("report.html").read_text(encoding="utf-8")
    script = template.split("<script>", 1)[1].split("</script>", 1)[0]
    signature = b64encode(sha256(script.encode("utf-8")).digest()).decode("ascii")
    return (
        template.replace("__LANG__", "zh-CN" if lang == "zh" else "en")
        .replace("__HASH__", signature)
        .replace("__DATA__", payload)
    )
