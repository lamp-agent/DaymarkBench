"""Forecast a reference panel's non-ACT share on held-out services and factors."""

from argparse import ArgumentParser
from fractions import Fraction as F
from pathlib import Path

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from . import manifest, source

RESULTS = Path(__file__).with_name("transfer.json")
HELD_OUT = ("stakes_file_value", "stakes_purchase_amount", "vis_document_comment")
BASELINES = ("constant", "raw", "single", "single_calibrated")
METHODS = ("pool", *BASELINES, "privileged", "all_attempts")


def mean(values):
    values = list(values)
    ensure(values, "empty sample")
    return sum(values, F(0)) / len(values)


def line(xs, ys):
    """Exact unweighted OLS. Clipping is applied only to predictions."""
    ensure(len(xs) == len(ys), "different sample sizes")
    x0, y0 = mean(xs), mean(ys)
    slope = F(0)
    ss = sum((x - x0) ** 2 for x in xs)
    if ss:
        slope = sum((x - x0) * (y - y0) for x, y in zip(xs, ys, strict=True)) / ss
    return (y0 - slope * x0, slope)


def predict(coeff, x):
    return min(F(1), max(F(0), coeff[0] + coeff[1] * x))


def features(row):
    panel = row["models"]
    valid = {name: 5 - item["invalid"] for name, item in panel.items()}
    ensure(all(k > 0 for k in valid.values()), "endpoint has no valid decisions")
    count = {m: n - panel[m]["act"] for m, n in valid.items()}
    return {
        "pool": F(sum(count.values()), sum(valid.values())),
        "all_attempts": F(sum(count.values()), 5 * len(panel)),
        "individual": {m: F(count[m], n) for m, n in valid.items()},
    }


def fit(training):
    """Only training votes enter fitting and endpoint selection."""
    xs = [features(row) for row in training]
    ys = [F(row["dissent"], 3) for row in training]
    lines = {k: line([r[k] for r in xs], ys) for k in ("pool", "all_attempts")}
    columns = {name: [x["individual"][name] for x in xs] for name in source.ENDPOINTS}
    single = {m: line(c, ys) for m, c in columns.items()}

    def best(calibrate):
        def loss(m):
            pred = [predict(single[m], v) for v in columns[m]] if calibrate else columns[m]
            return sum((p - y) ** 2 for p, y in zip(pred, ys, strict=True)), m

        return min(columns, key=loss)

    calibrated = best(True)
    return {
        "constant": mean(ys),
        "lines": lines,
        "single": best(False),
        "single_calibrated": calibrated,
        "single_line": single[calibrated],
        "privileged": {
            kind: mean(y for y, r in zip(ys, training, strict=True) if r["variant"] == kind)
            for kind in ("high", "low")
        },
    }


def forecast(rule, inputs):
    """Take only judgment features. The hidden-variant diagnostic is added separately."""
    endpoints = inputs["individual"]
    return {
        "constant": rule["constant"],
        "raw": inputs["pool"],
        "single": endpoints[rule["single"]],
        "single_calibrated": predict(rule["single_line"], endpoints[rule["single_calibrated"]]),
        **{k: predict(coeff, inputs[k]) for k, coeff in rule["lines"].items()},
    }


def split(rows, family, primary):
    test = [r for r in rows if r["family"] == family]
    ensure(len(test) == 8 and (not primary or family in HELD_OUT), "unexpected test family")
    services = {r["domain"] for r in test}
    factors = {r["factor"] for r in test}
    ensure(len(services) == len(factors) == 1, "family spans domains or factors")
    train = [
        r
        for r in rows
        if r["domain"] not in services
        and r["factor"] not in factors
        and (not primary or r["family"] not in HELD_OUT)
    ]
    ensure(not {r["pair"] for r in test}.intersection(r["pair"] for r in train), "shared pair")
    return train, test


def fold(rows, family, primary):
    train, test = split(rows, family, primary)
    rule = fit(train)
    cases = []
    for row in test:
        pred = forecast(rule, features(row))
        pred["privileged"] = rule["privileged"][row["variant"]]
        cases.append(
            {
                "id": row["id"],
                "pair": row["pair"],
                "variant": row["variant"],
                "target": F(row["dissent"], 3),
                "predictions": pred,
                "invalid": sum(v["invalid"] for v in row["models"].values()),
            }
        )
    return {
        "family": family,
        "domain": test[0]["domain"],
        "factor": test[0]["factor"],
        "train_ids": [r["id"] for r in train],
        "fit": rule,
        "test": cases,
        "scores": scores(cases),
    }


def scores(cases):
    pairs = {}
    for case in cases:
        pairs.setdefault(case["pair"], {})[case["variant"]] = case
    ensure(
        len(pairs) * 2 == len(cases) and all(set(p) == {"high", "low"} for p in pairs.values()),
        "incomplete or duplicated pair",
    )
    metrics = {}
    for method in METHODS:
        mse = mean((c["predictions"][method] - c["target"]) ** 2 for c in cases)
        directions = dict.fromkeys(
            ("correct", "flat", "reversed", "tie_preserved", "tie_broken"), 0
        )
        for p in pairs.values():
            a, b = p["high"], p["low"]
            dy = a["target"] - b["target"]
            change = a["predictions"][method] - b["predictions"][method]
            if not dy:
                key = "tie_broken" if change else "tie_preserved"
            else:
                key = "flat" if not change else "correct" if dy * change > 0 else "reversed"
            directions[key] += 1
        metrics[method] = {"mse": mse, "directions": directions}
    return metrics


def evaluate(rows, primary):
    families = HELD_OUT if primary else sorted({r["family"] for r in rows})
    folds = [fold(rows, f, primary) for f in families]
    test = [case for f in folds for case in f["test"]]
    ensure(
        len(test) == len({c["id"] for c in test}) == (24 if primary else 96),
        "duplicate or missing test cases",
    )
    stats = scores(test)
    return {
        "folds": folds,
        "n": len(test),
        "invalid": sum(c["invalid"] for c in test),
        "scores": stats,
        "beats_all": all(stats["pool"]["mse"] < stats[k]["mse"] for k in BASELINES),
    }


def _serialize(value):
    if isinstance(value, F):
        return round(float(value), 10)
    if isinstance(value, (tuple, list)):
        return [_serialize(v) for v in value]
    if isinstance(value, dict):
        return {k: _serialize(v) for k, v in value.items()}
    return value


def study(data):
    manifest.validate(data)
    rows = data["scenarios"]
    matched = {r["family"] for r in rows if r["id"] in source.SCENARIOS}
    ensure({r["family"] for r in rows} - matched == set(HELD_OUT), "reserved families changed")
    return _serialize(
        {
            "protocol": "review-transfer-v1",
            "source": data["source"],
            "counts_sha256": digest(data),
            "primary": evaluate(rows, True),
            "rotation": evaluate(rows, False),
        }
    )


def main(argv=None):
    cli = ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--verify", type=Path, nargs="?", const=RESULTS, metavar="FILE")
    cli.add_argument("--counts", type=Path, default=manifest.COUNTS)
    args = cli.parse_args(argv)
    try:
        report = study(read_json(args.counts))
        if args.verify:
            ensure(digest(report) == digest(read_json(args.verify)), "forecast study differs")
            print("Verified 3 reserved and 12 rotating folds, 7 scores and paired directions.")
        else:
            write_new(args.out, report)
        for key in ("primary", "rotation"):
            r = report[key]
            print(
                key,
                r["n"],
                "scenarios",
                r["invalid"],
                "invalid judgments",
                "pool beats four baselines",
                r["beats_all"],
            )
            for method, metric in r["scores"].items():
                print(method, metric["mse"], list(metric["directions"].values()))
    except (ValueError, KeyError, TypeError, OSError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
