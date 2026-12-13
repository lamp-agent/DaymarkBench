"""Create a bilingual offline guide to joint time and quality bounds."""

import argparse
import json
from base64 import b64encode
from hashlib import sha256
from pathlib import Path

from daymark.live.catalog import ensure
from daymark.live.runner import read_json, write_text

from . import study, targets


def render(report=None, lang="zh"):
    ensure(lang in ("zh", "en"), "expected zh or en")
    data = study.verify(read_json(study.RESULTS) if report is None else report)["summary"]
    view = {key: data[key] for key in ("grid", "tasks", "clocks", "sensitivity")}
    view["allocation"] = targets.verify(read_json(targets.RESULTS))["summary"]
    payload = json.dumps(view, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    payload = payload.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    text = Path(__file__).with_name("report.html").read_text(encoding="utf-8")
    script = text.split("<script>", 1)[1].split("</script>", 1)[0]
    signature = b64encode(sha256(script.encode("utf-8")).digest()).decode("ascii")
    return (
        text.replace("__LANG__", "zh-CN" if lang == "zh" else "en")
        .replace("__HASH__", signature)
        .replace("__DATA__", payload)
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
