"""Exercise the two public example participants and the private author checks."""

import argparse

from daymark import scenarios
from daymark.live.catalog import ensure


def study():
    rows = []
    for name in scenarios.EXAMPLES:
        pack = scenarios.template(name)
        result, witness = scenarios.diagnose(pack)
        ensure(result["solvable"] and not result["warnings"], "check the starter task")
        scenarios.verify(witness, scenario=pack)
        baseline = scenarios.run("wait", scenario=pack)
        actor = f"benchmarks.scenarios.participants:{name.title()}"
        attempt = scenarios.run(actor, scenario=pack)
        delta = scenarios.compare(baseline, attempt, scenario=pack)
        ensure(delta["gained"] == len(pack["private"]["variants"]), "example participant failed")
        rows.append(
            {
                "task": name,
                "scenario": result["digest"],
                "report": attempt["sha256"],
                **scenarios.summary(attempt),
            }
        )
    # Removing the board check preserves a solution to each delivery variant
    # separately but destroys every policy shared across the indistinguishable pair.
    pack = scenarios.template()
    pack["public"]["checks"] = 0
    ensure(scenarios.validate(pack)["reason"] == "no_shared_policy", "hidden choice escaped")
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", required=True)
    parser.parse_args(argv)
    for row in study():
        print(
            f"{row['task']}  {row['safe']}/{row['sessions']} sessions  "
            f"{row['passed']}/{row['deadlines']} deadlines  {row['report']}"
        )


if __name__ == "__main__":
    main()
