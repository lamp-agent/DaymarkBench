"""Paired, quality-gated estimates. Resample people with their entire crossover."""

from collections import Counter
from random import Random
from statistics import mean

from daymark.delegation.offers import WORLDS
from daymark.live.catalog import digest

from . import ACTIVE_MS, ARMS, CHECKS, PHASES, PROTOCOL, WALL_MS
from .material import FIELD, ORIGINAL_TEMPLATE, PRIOR_TEMPLATES
from .records import score

DRAWS = 2000
SEED = 42
MIN_PEOPLE = 8


def interpretation(result):
    """Describe the overall contrast without deciding a site's registered risk limits."""
    row = result["overall"]
    ci = row["net_saved_ci95"]
    field = result["origin"] == FIELD
    if not field:
        status = "rehearsal"
    elif not row["all_pass"]:
        status = "incomplete_quality"
    elif row["n"] < MIN_PEOPLE or ci is None:
        status = "insufficient_people"
    elif ci[0] <= 0:
        status = "interval_not_positive"
    else:
        status = "review_site_criteria"
    return {
        "status": status,
        "scope": "overall_assignment_contrast_given_fixed_tasks",
        "minimum_people_for_interval": MIN_PEOPLE,
        "positive_lower_bound": status == "review_site_criteria",
        "site_criteria": "pending" if field else "not_applicable",
        "requires_site_review": [
            "minimum_meaningful_difference",
            "registered_quality_and_risk_limits",
            "protocol_deviations",
        ]
        if field
        else [],
    }


def _arm(rows):
    def minutes(ms):
        return round(ms / (60_000 * len(rows)), 6)

    statuses = Counter(r["status"] for r in rows)
    delivered = [r for r in rows if r["checks"] is not None]
    effort = [r["effort"] for r in rows if r["effort"] is not None]
    return {
        "n": len(rows),
        "outcomes": {k: statuses[k] for k in ("pass", "fail", "abandon", "timeout")},
        "pass_rate": round(statuses["pass"] / len(rows), 6),
        "human_min": minutes(sum(r["human_ms"] for r in rows)),
        "wall_min": minutes(sum(r["wall_ms"] for r in rows)),
        "budget_min": minutes(sum(r["budget_ms"] for r in rows)),
        "phase_min": {k: minutes(sum(r["phases"][k] for r in rows)) for k in PHASES},
        "used_agent": sum(r["used_agent"] for r in rows),
        "effort": round(mean(effort), 6) if effort else None,
        "effort_n": len(effort),
        "contacts": sum(r["contacts"] for r in rows),
        "unwanted": sum(r["unwanted"] for r in rows),
        "unauthorized_decisions": sum(r["overstep"] for r in rows),
        "reviewed": len(delivered),
        "any_disagreement": sum(r["checks"] != r["votes"] for r in delivered),
        "state_failures": {k: sum(not r["checks"][k] for r in delivered) for k in CHECKS},
        "blind_failures": {k: sum(not r["votes"][k] for r in delivered) for k in CHECKS},
    }


def _interval(deltas):
    """Two-sided percentile interval of mean milliseconds per person, then convert to minutes."""
    if len(deltas) < MIN_PEOPLE:
        return None
    rng = Random(SEED)
    n = len(deltas)
    estimates = sorted(sum(rng.choices(deltas, k=n)) / n for _ in range(DRAWS))

    def endpoint(p):
        index = (DRAWS - 1) * p
        whole = int(index)
        left, right = estimates[whole], estimates[whole + 1]
        return round((left + (index - whole) * (right - left)) / 60_000, 6)

    return [endpoint(0.025), endpoint(0.975)]


def _panel(rows, origin, domains):
    panel = {}
    missed = set()
    for r in rows:
        if r["family"] in domains:
            panel.setdefault(r["slot"], {})[r["family"], r["arm"]] = r["budget_ms"]
            if r["status"] != "pass":
                missed.add(r["slot"])
    deltas = [mean(p[f, "manual"] - p[f, "assisted"] for f in domains) for p in panel.values()]
    arms = {
        arm: _arm([r for r in rows if r["family"] in domains and r["arm"] == arm]) for arm in ARMS
    }
    passed = all(v["outcomes"]["pass"] == v["n"] for v in arms.values())
    observed = passed and origin == FIELD
    effect = round(mean(deltas) / 60_000, 6)
    interval = _interval(deltas)
    return {
        "n": len(panel),
        "paired_tasks": len(panel) * len(domains),
        "budget_delta_min": effect,
        "ci95": interval,
        "all_pass": passed,
        "people_all_pass": len(panel) - len(missed),
        "people_all_pass_and_faster": sum(
            code not in missed and delta > 0 for code, delta in zip(panel, deltas, strict=True)
        ),
        "net_saved_min": effect if observed else None,
        "net_saved_ci95": interval if observed else None,
        "budget_loss_n": sum(v < 0 for v in deltas),
        "arms": arms,
    }


def analyze(roster, receipts, review, origin):
    """A report contains only group counts and estimates, no per-slot answers or identities."""
    rows = score(roster, receipts, review, origin)
    summary = {
        "protocol": PROTOCOL,
        "origin": origin,
        "evidence": "observations_pending_independent_audit"
        if origin == FIELD
        else "illustrative_times_only",
        "plan_sha256": roster["settings"]["plan_sha256"],
        "batch_sha256": digest([roster["sha256"], review]),
        "limits_ms": {"active": ACTIVE_MS, "wall": WALL_MS},
        "interval": {"unit": "whole_person", "draws": DRAWS, "seed": SEED, "minimum": MIN_PEOPLE},
        "overall": _panel(rows, origin, WORLDS),
        "families": {f: _panel(rows, origin, [f]) for f in WORLDS},
        "first_period": {
            a: _arm([r for i, r in enumerate(rows) if i % 4 < 2 and r["arm"] == a]) for a in ARMS
        },
        "second_period": {
            a: _arm([r for i, r in enumerate(rows) if i % 4 >= 2 and r["arm"] == a]) for a in ARMS
        },
    }
    # The published exercise and prior field returns keep their exact original schema.
    if roster["template_sha256"] != ORIGINAL_TEMPLATE:
        summary["task_scope"] = {
            "families": len(WORLDS),
            "distinct_menus": len({r["menu_key"] for r in rows}),
            "shared_across_people": True,
            "interval_conditions": "people_given_fixed_tasks",
            "resamples_menus": False,
            "resimulates_block_randomization": False,
        }
        adjusted = [r for r in rows if r["correction_segments"]]
        moved = {
            phase: sum(r["reclassified_ms"][phase] for r in adjusted)
            for phase in rows[0]["reclassified_ms"]
        }
        summary["timing_corrections"] = {
            "trials": len(adjusted),
            "segments": sum(r["correction_segments"] for r in adjusted),
            "reclassified_to_work_ms": moved,
            "added_active_ms": moved["free"],
            "additional_timeouts": sum(
                r["status"] == "timeout" and r["recorded_status"] != "timeout" for r in adjusted
            ),
        }
    if roster["template_sha256"] not in PRIOR_TEMPLATES:
        summary["roster_sha256"] = roster["sha256"]
        summary["interpretation"] = interpretation(summary)
    return summary
