"""Create a bilingual offline guide to memory and independent performance."""

import argparse
import json
from base64 import b64encode
from hashlib import sha256
from pathlib import Path

from daymark.live.catalog import ensure
from daymark.live.runner import read_json, write_text

from . import evaluate, study


def _encode(view):
    payload = json.dumps(view, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return payload.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")


def render(report=None, lang="zh"):
    ensure(lang in ("zh", "en"), "expected zh or en")
    verified = study.verify(read_json(study.RESULTS) if report is None else report)
    extra = evaluate.midpoint(read_json(evaluate.RESULTS), verified)
    text = Path(__file__).with_name("report.html").read_text(encoding="utf-8")
    script = text.split("<script>", 1)[1].split("</script>", 1)[0]
    signature = b64encode(sha256(script.encode("utf-8")).digest()).decode("ascii")
    return (
        text.replace("__LANG__", "zh-CN" if lang == "zh" else "en")
        .replace("__HASH__", signature)
        .replace("__DATA__", _encode(verified["summary"]))
        .replace("__FOLLOWUP__", _encode(extra))
    )


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--lang", choices=["zh", "en"], default="zh")
    args = p.parse_args(argv)
    try:
        write_text(args.out, render(lang=args.lang))
        print(f"Saved {args.out}")
    except (ValueError, OSError, TypeError, KeyError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
