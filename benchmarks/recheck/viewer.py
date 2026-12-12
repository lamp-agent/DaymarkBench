"""Build a bilingual, offline guide to the Recheck and Scope survey studies."""

import argparse
import json
from base64 import b64encode
from hashlib import sha256
from pathlib import Path

from daymark.live.catalog import digest
from daymark.live.runner import read_json, write_text

HERE = Path(__file__).parent
# Pin normalized JSON, independent of indentation and line endings. Public results only.
RELEASES = {
    "recheck": "813794feca0bc42c83009f79d8853ea89107a703b5dacebf5eadd5352511fbd4",
    "scope": "4ed5cc72233fc8f7ddc56d13cf7f4706cc4915e888bf4b0d13d2627d5f08fef8",
}


def render(directory: Path = HERE.parent) -> str:
    """Embed the two reviewed primary studies. Do not scan for other analyses."""
    studies = {}
    for name, expected in RELEASES.items():
        aggregate = read_json(directory / name / "results.json")
        if digest(aggregate) != expected:
            raise ValueError(f"{name}/results.json differs from the reviewed public aggregate")
        studies[name] = aggregate
    payload = json.dumps(studies, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    payload = payload.replace("&", r"\u0026").replace("<", r"\u003c").replace(">", r"\u003e")
    template = (HERE / "report.html").read_text(encoding="utf-8")
    script = template.split("<script>", 1)[1].split("</script>", 1)[0]
    signature = b64encode(sha256(script.encode("utf-8")).digest()).decode("ascii")
    return template.replace("__HASH__", signature, 1).replace("__STUDIES__", payload, 1)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="new HTML file")
    args = parser.parse_args(argv)
    try:
        write_text(args.out, render())
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"Saved {args.out}")


if __name__ == "__main__":
    main()
