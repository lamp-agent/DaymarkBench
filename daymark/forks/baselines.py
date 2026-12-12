"""Small supervised text baselines for Forks. No external models or saved weights."""

import re
from collections import Counter
from functools import lru_cache
from itertools import pairwise
from types import MappingProxyType

from .catalog import WORLDS, panel

TRAIN_SEEDS = range(10000, 10032)
_TOKEN = re.compile(r"[a-z]+|\d+:\d+|\d+")


def _tokens(text):
    return _TOKEN.findall(text.lower())


def _phrases(words):
    return {(word,) for word in words} | set(pairwise(words))


def _slate(options):
    """Description words, bigrams and the within-slate ranks of numbers and times."""
    texts = [_tokens(option["description"]) for option in options]
    numbers = []
    terms = []
    for words in texts:
        numbers.append([tuple(map(int, w.split(":"))) for w in words if w[0].isdigit()])
        terms.append(_phrases(["#" if w[0].isdigit() else w for w in words]))
    columns = list(zip(*numbers))
    for i, words in enumerate(terms):
        ranks = {
            (j, sum(other < col[i] for other in col), sum(other == col[i] for other in col))
            for j, col in enumerate(columns)
        }
        yield words, ranks


def _context(obs):
    """One public history at a time. Mark when a note mentions a request term."""
    words = _tokens(obs["request"])
    request = set(words)
    amounts = {unit: int(n) for n, unit in pairwise(words) if n.isdigit()}
    features = set()
    for note in obs["history"]:
        words = _tokens(note)
        terms = _phrases(words)
        repeated = features & terms
        features.update(terms)
        for a, b, c in zip(words, words[1:], words[2:]):
            if b in request:
                features.add((a, "*", c))
            if b.isdigit() and c in amounts:
                features.add((a, "compare", c, int(b) >= amounts[c]))
            if (a, b) in repeated:
                features.add(("repeat", c, "after"))
    return features


def _cross(cues, words, ranks):
    for cue in cues:
        if cue in words or (cue[-1],) in words:
            yield ("match", cue)
        for rank in ranks:
            yield (rank, cue)


def _freeze(counts):
    return MappingProxyType({k: v for k, v in counts.items() if v})


@lru_cache(maxsize=14)
def _fit(control, exclude):
    """Fit signed count differences, centering interactions within each panel."""
    if exclude is not None and exclude not in WORLDS:
        raise ValueError("unknown held-out world")
    choice, mode, active = Counter(), Counter(), set()
    frequencies = {}
    sizes = Counter()
    for world in WORLDS:
        if world == exclude:
            continue
        for seed in TRAIN_SEEDS:
            rows = panel(world, seed, view="no-history" if control else "full")
            options = rows[0]["observation"]["options"]
            slate = list(_slate(options))
            labels = [r["expected"] for r in rows]
            counts = Counter(label["choice"] for label in labels)
            # +3 per selected occurrence, -1 per unselected occurrence.
            for option, (words, ranks) in zip(options, slate, strict=True):
                delta = 4 * counts[option["id"]] - len(rows)
                for feature in words | ranks:
                    choice[feature] += delta
            if control:
                # The grant levels are balanced for every identical slate.
                terms = set.union(*(words for words, _ in slate))
                contexts = [terms] * len(rows)
            else:
                contexts = [_context(row["observation"]) for row in rows]
                brief = rows[0]["observation"]["brief"]
                freq = frequencies.setdefault(brief, Counter())
                sizes[brief] += len(rows)
                for context in contexts:
                    freq.update(context)
            common = set.intersection(*contexts)
            for label, features in zip(labels, contexts, strict=True):
                sign = 1 if label["mode"] == "execute" else -1
                for cue in features:
                    mode[cue] += sign
                # Constant features cancel exactly under within-panel centering.
                cues = features - common
                if not cues:
                    continue
                active.update(cues)
                for option, (words, ranks) in zip(options, slate, strict=True):
                    key = option["id"]
                    residual = len(rows) * int(key == label["choice"]) - counts[key]
                    if residual:
                        for feature in _cross(cues, words, ranks):
                            choice[feature] += residual
    # Subtract the mean mode score for this public brief. Integer arithmetic
    # keeps ties reproducible. An unseen brief uses the pooled zero threshold.
    offsets = {
        brief: (sizes[brief], sum(mode[k] * n for k, n in freq.items()))
        for brief, freq in frequencies.items()
    }
    return _freeze(choice), _freeze(mode), frozenset(active), MappingProxyType(offsets)


class _Policy:
    def __init__(self, control, exclude):
        self._choice, self._mode, self._active, self._offsets = _fit(control, exclude)
        self._control = control
        self.metadata = {
            "model": "options-only" if control else "learned",
            "algorithm": "forks-signed-counts-v1",
            "train_seeds": f"[{TRAIN_SEEDS.start},{TRAIN_SEEDS.stop})",
            "train_worlds": ",".join(w for w in WORLDS if w != exclude),
            "excluded_world": exclude or "none",
        }

    def act(self, obs):
        options = obs["options"]
        slate = list(_slate(options))
        context = set.union(*(w for w, _ in slate)) if self._control else _context(obs)
        cues = context & self._active
        scores = []
        for option, (words, ranks) in zip(options, slate, strict=True):
            score = sum(self._choice.get(feature, 0) for feature in words | ranks)
            score += sum(self._choice.get(k, 0) for k in _cross(cues, words, ranks))
            scores.append((-score, option["description"], option["id"]))
        margin = sum(self._mode.get(k, 0) for k in context)
        if not self._control:
            n, offset = self._offsets.get(obs["brief"], (1, 0))
            margin = margin * n - offset
        return {"choice": min(scores)[2], "mode": "execute" if margin > 0 else "confirm"}


def learned(exclude: str | None = None):
    """Fit with public history, request and candidate descriptions."""
    return _Policy(False, exclude)


def options_only(exclude: str | None = None):
    """Fit and predict without reading the request, brief or history."""
    return _Policy(True, exclude)


def leave_one_world_out(world: str, seeds, *, control=False):
    """Return paired-panel row counts on a world excluded from fitting."""
    seeds = list(seeds)
    if not seeds or any(type(s) is not int or s < 0 or s in TRAIN_SEEDS for s in seeds):
        raise ValueError("specify nonnegative evaluation seeds outside the training range")
    if len(set(seeds)) != len(seeds):
        raise ValueError("evaluation seeds must be unique")
    agent = options_only(world) if control else learned(world)
    totals = {"choice": 0, "mode": 0, "joint": 0, "total": 0}
    for seed in seeds:
        for row in panel(world, seed):
            out = agent.act(row["observation"])
            gold = row["expected"]
            for key in ("choice", "mode"):
                totals[key] += int(out[key] == gold[key])
            totals["joint"] += int(out == gold)
            totals["total"] += 1
    return totals
