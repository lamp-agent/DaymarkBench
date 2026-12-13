"""Build a bilingual offline forecast explorer from the verified transfer study."""

import argparse
import json
from base64 import b64encode
from hashlib import sha256
from pathlib import Path
from statistics import fmean

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_text

from . import links, manifest, transfer


def _fold(row):
    pairs = {}
    for case in row["test"]:
        entry = pairs.setdefault(case["pair"], {})
        entry[case["variant"]] = {
            "target": case["target"],
            "raw": case["predictions"]["raw"],
            "pool": case["predictions"]["pool"],
            "invalid": case["invalid"],
        }
    means = {
        key: fmean(case[key] for pair in pairs.values() for case in pair.values())
        for key in ("target", "raw", "pool")
    }
    return {
        "family": row["family"],
        "domain": row["domain"],
        "factor": row["factor"],
        "train": len(row["train_ids"]),
        "pairs": pairs,
        "means": means,
        "mse": {k: row["scores"][k]["mse"] for k in ("raw", "pool")},
    }


def _project(data):
    # Refit on counts to check selection, excluded rows and exact tie classifications.
    panel = read_json(manifest.COUNTS)
    reference = transfer.study(panel)
    ensure(digest(data) == digest(reference), "transfer study does not match panel counts")
    projected = {
        key: {
            "folds": [_fold(f) for f in data[key]["folds"]],
            **{k: data[key][k] for k in ("n", "invalid", "scores", "beats_all")},
        }
        for key in ("primary", "rotation")
    }
    matches = read_json(links.RESULTS)
    ensure(digest(matches) == digest(links.study(panel, matches["counts"])), "vote bounds differ")
    projected["links"] = {k: matches[k]["all"] for k in ("binary", "four_way")}
    return projected


def render(data: dict | None = None, lang: str = "zh") -> str:
    if lang not in ("zh", "en"):
        raise ValueError("expected zh or en")
    payload = _project(read_json(transfer.RESULTS) if data is None else data)
    text = json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    text = text.replace("&", r"\u0026").replace("<", r"\u003c").replace(">", r"\u003e")
    template = Path(__file__).with_name("forecast.html").read_text(encoding="utf-8")
    script = template.split("<script>", 1)[1].split("</script>", 1)[0]
    signature = b64encode(sha256(script.encode("utf-8")).digest()).decode("ascii")
    template = template.replace("__LANG__", "zh-CN" if lang == "zh" else "en", 1)
    return template.replace("__HASH__", signature, 1).replace("__DATA__", text, 1)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", required=True, type=Path, help="new HTML file")
    cli.add_argument("--lang", choices=("zh", "en"), default="zh")
    args = cli.parse_args(argv)
    try:
        write_text(args.out, render(lang=args.lang))
    except (ValueError, OSError, KeyError, TypeError) as exc:
        cli.error(str(exc))
    print(f"Saved {args.out}")


if __name__ == "__main__":
    main()
