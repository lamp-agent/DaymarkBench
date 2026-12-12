"""Offline counterfactual review for verified Daymark Forks reports."""

import json
from base64 import b64encode
from hashlib import sha256
from importlib.resources import files

from .catalog import BITS, FACTORS

_FIELDS = ("world", "seed", "bits", "observation", "expected", "answer", "why", "passed")


def _panels(rows):
    """Group rows by scenario, then index all twelve one-factor comparisons."""
    groups = {}
    for index, row in enumerate(rows):
        group = groups.setdefault((row["world"], row["seed"]), {})
        if row["bits"] in group:
            raise ValueError("duplicate profile in a panel")
        group[row["bits"]] = index
    for (world, seed), group in groups.items():
        if tuple(sorted(group)) != BITS:
            raise ValueError("a panel needs all eight profiles")
        edges = {}
        for bit, factor in enumerate(FACTORS):
            edges[factor] = []
            for bits in BITS:
                if bits[bit] == "1":
                    continue
                left = group[bits]
                right = group[bits[:bit] + "1" + bits[bit + 1 :]]
                a, b = (rows[i]["observation"]["history"] for i in (left, right))
                changed = [i for i, (x, y) in enumerate(zip(a, b, strict=True)) if x != y]
                edges[factor].append({"left": left, "right": right, "changed": changed})
        yield {"world": world, "seed": seed, "edges": edges}


def render(report: dict) -> str:
    """Embed a verified report, including its reference answers, without provider settings."""
    if not report.get("rows"):
        raise ValueError("a report needs at least one panel")
    payload = {k: report[k] for k in ("version", "agent", "view", "digest")}
    if report["agent"] == "model":
        payload["model"] = report.get("metadata", {}).get("model", "")
    payload["metrics"] = {"rates": report["metrics"]["rates"]}
    rows = [{k: row[k] for k in _FIELDS} for row in report["rows"]]
    payload.update(rows=rows, panels=list(_panels(rows)))
    data = json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    # Script delimiters are meaningful to the HTML parser even in application/json.
    data = data.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    template = files(__package__).joinpath("report.html").read_text(encoding="utf-8")
    script = template.split("<script>", 1)[1].split("</script>", 1)[0]
    signature = b64encode(sha256(script.encode("utf-8")).digest()).decode("ascii")
    return template.replace("__HASH__", signature, 1).replace("__RUN__", data, 1)
