"""Build the bilingual, self-contained Twin-2K-500 review from public aggregates."""

import argparse
import json
from base64 import b64encode
from hashlib import sha256
from pathlib import Path

from daymark.live.catalog import digest
from daymark.live.runner import read_json, write_text

HERE = Path(__file__).parent
# Canonical JSON hashes pin the reviewed releases, independent of line endings.
# Never pass through additional columns or files from a participant cache.
RELEASES = {
    "analysis": "2dbdb297fe4038b65c529b2fd47e949c751f298026e76eb872eea27d28ac2f3f",
    "memory": "106ab03b4eb1284d832f5f27313eb5463f9512134f68dd595950e026155a2db2",
    "crossings": "d11190059fda44fec36af46aef02e3b1a0651c9623549e931df20b805cc38984",
    "orientation": "4e49d5fc61bf234362f67635d6f9fca872a287ebaa1c12c879c20416d3c8c605",
}


def render(directory: Path = HERE) -> str:
    """Embed only the approved survey aggregates. The follow-up is optional."""
    studies = {}
    for name, expected in RELEASES.items():
        path = directory / f"{name}.json"
        if name == "orientation" and not path.exists():
            continue
        data = read_json(path)
        if digest(data) != expected:
            raise ValueError(f"{path.name} differs from the reviewed public aggregate")
        studies[name] = data
    payload = json.dumps(studies, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    payload = payload.replace("&", r"\u0026").replace("<", r"\u003c").replace(">", r"\u003e")
    template = (HERE / "report.html").read_text(encoding="utf-8")
    script = template.split("<script>", 1)[1].split("</script>", 1)[0]
    signature = b64encode(sha256(script.encode("utf-8")).digest()).decode("ascii")
    return template.replace("__HASH__", signature, 1).replace("__STUDIES__", payload, 1)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="new offline HTML report")
    args = parser.parse_args(argv)
    try:
        write_text(args.out, render())
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"Saved {args.out}")


if __name__ == "__main__":
    main()
