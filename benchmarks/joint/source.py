"""Read Noy and Zhang's OSF xd7qw writing experiment without publishing microdata.

Only trusted, pinned files are parsed. The two Stata scripts serve as text sources
for manual exclusions. They are never executed. The returned records omit keys
and transcripts and are for local analysis only. Publish aggregate results.
"""

import csv
import io
import re
from collections import defaultdict
from fractions import Fraction
from hashlib import sha256
from itertools import combinations
from pathlib import Path
from urllib.request import urlopen
from xml.etree import ElementTree
from zipfile import ZipFile

from daymark.live.catalog import ensure

_LINKS = {
    "fullsurvey.csv": "dch8w",
    "grading_long_complete.csv": "hdszk",
    "grading.xlsx": "m35kf",
    "grading_retry.xlsx": "3qcfb",
    "8e9ca.txt": "8e9ca",  # 2 - clean.do
    "xvfg5.txt": "xvfg5",  # 3 - grade cleaning_jul21.do
}
URLS = {name: f"https://osf.io/download/{key}/" for name, key in _LINKS.items()}
HASHES = {
    "fullsurvey.csv": "06f430ba9a9194039530721d68ad37f95552977a1ae1868c9228d1ce6334db0f",
    "grading_long_complete.csv": "92771e43f2116df81a8681d281a94e94dec8ca4a2d0a04ff0a1ecfe3bcdc2779",
    "grading.xlsx": "76e66cb815a3e9b7e333ff50f8f49fd661857bc4614fae62fb987d06590edd1e",
    "grading_retry.xlsx": "09009bc52b50d76e4585a8072a63115c819dbd21ab5da553c7f5bd01b2898e27",
    "8e9ca.txt": "961fcf236bcb085be2489601c7517750cbb27a05864f09942f143212697582b7",
    "xvfg5.txt": "b97aba0ac7d6d9758e49537097913036efb20274c1aac0a1de866b6790c13523",
}
_MAX_BYTES = 24 * 1024 * 1024
_TIME = tuple(f"time2_{i}" for i in range(4, 8))
_SUBMIT = {"A": "task_a_timespent_pagesubmit", "B": "task_b_timespent_pagesubmit"}
_SURVEY = (
    "startdate",
    "finished",
    "consent",
    "consent_exact",
    "prolific_pid",
    "incentive_arm",
    "occupation",
    "a_first",
    "treatment",
    *_TIME,
    *_SUBMIT.values(),
)
_GRADES = ("prolific_pid", "grader_id", "startdate", "essaynum", "retry", "overall")
_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def _read(directory, name):
    src = (
        urlopen(URLS[name], timeout=90)
        if directory is None
        else (Path(directory) / name).open("rb")
    )
    with src:
        data = src.read(_MAX_BYTES + 1)
    ensure(sha256(data).hexdigest() == HASHES[name], f"OSF file hash mismatch: {name}")
    return data


def _exclusions(clean, revised):
    # The cleaning file also has an unrelated list of reported technical problems.
    section = clean.split(b"* dropping bad responses", 1)[0]
    rejected = set(re.findall(rb'prolific_pid=="([a-f0-9]{64})"', section))
    test = re.findall(rb'grader_id=="([a-f0-9]{64})"', revised)
    ensure(len(rejected) == 6 and len(test) == 1, "unexpected exclusion list")
    return {value.decode("ascii") for value in rejected}, test[0].decode("ascii")


def _columns(data, fields):
    # Byte-preserving decode. The survey is not valid UTF-8. All fields used here
    # are ASCII. Do not retain the free-text columns, even when a row is excluded.
    with io.TextIOWrapper(io.BytesIO(data), encoding="latin1", newline="") as stream:
        rows = csv.reader(stream)
        header = [v.lower() for v in next(rows, [])]
        ensure(all(header.count(k) == 1 for k in fields), "missing or duplicate OSF column")
        select = [(key, header.index(key)) for key in fields]
        for row in rows:
            ensure(len(row) == len(header), "wrong OSF field count")
            yield {key: row[i] for key, i in select}


def _quality(data):
    # Both pinned workbooks use inline strings in the first worksheet.
    with ZipFile(io.BytesIO(data)) as z:
        root = ElementTree.fromstring(z.read("xl/worksheets/sheet1.xml"))
    sheet = root.find(_NS + "sheetData")
    ensure(sheet is not None and len(sheet) > 1, "missing quality checks")
    checked = {}
    for i, row in enumerate(sheet):
        values = {}
        for cell in row:
            col = cell.attrib["r"].rstrip("0123456789")
            key = _NS + "is/" + _NS + "t" if cell.get("t") == "inlineStr" else _NS + "v"
            values[col] = cell.findtext(key)
        if i == 0:
            columns = {label: col for col, label in values.items()}
            ensure({"qcheck", "prolific_pid"} <= columns.keys(), "bad quality-check header")
            continue
        pid = values.get(columns["prolific_pid"])
        if pid in {None, "", "1", "2", "3", "4"}:
            continue
        flag = values.get(columns["qcheck"])
        ensure(flag in {"0", "1", "2", "3"}, "invalid quality flag")
        # Any failing row in this wave is disqualifying. Code 3 is a permitted resubmission.
        checked[pid] = checked.get(pid, True) and flag in ("1", "3")
    return checked


def _first(survey):
    """Earliest finished, consenting survey, before task quality exclusions."""
    first = {}
    for row in survey:
        if row["finished"] != "1" or "2" in (row["consent"], row["consent_exact"]):
            continue
        ensure("1" in (row["consent"], row["consent_exact"]), "missing survey consent")
        pid = row["prolific_pid"]
        if pid not in first or row["startdate"] < first[pid]["startdate"]:
            first[pid] = row
    return first


def _ratings(grading, first, test):
    """Use calendar dates for both role exclusions. Same-day sessions are allowed."""
    graded = {}
    scores = defaultdict(list)
    for row in grading:
        who, judge = row["prolific_pid"], row["grader_id"]
        day = row["startdate"][:10]
        graded[judge] = min(day, graded.get(judge, day))
        if judge == test or row["retry"] in {"1", "1.0"} or who.lower() == "chatgpt":
            continue
        if judge in first and day > first[judge]["startdate"][:10]:
            continue
        if row["overall"] in {"", "."}:
            continue
        score = Fraction(row["overall"])
        ensure(score.denominator == 1 and 1 <= score <= 7, "invalid overall score")
        ensure(row["essaynum"] in _SUBMIT, "bad essay label")
        scores[who, row["essaynum"]].append((judge, int(score)))
    return graded, scores


def _low_agreement(scores):
    """July correction. Regress own score on each peer score with an intercept."""
    pairs = defaultdict(list)
    for group in scores.values():
        for (left, a), (right, b) in combinations(group, 2):
            if left != right:
                pairs[left].append((b, a))
                pairs[right].append((a, b))
    rejected = set()
    for judge, sample in pairs.items():
        x, y = zip(*sample, strict=True)
        variance = len(x) * sum(a * a for a in x) - sum(x) ** 2
        covariance = len(x) * sum(a * b for a, b in sample) - sum(x) * sum(y)
        ensure(variance > 0, "unidentified grader slope")
        if 10 * covariance < variance:
            rejected.add(judge)
    return rejected


def _mean(ratings, rejected):
    # The paper averages eligible rows, including repeat assessments.
    kept = [score for judge, score in ratings if judge not in rejected]
    return Fraction(sum(kept), len(kept)) if kept else None


def _observation(row, ratings, rejected):
    ensure(row["a_first"] in ("0", "1") and row["treatment"] in ("0", "1"), "bad assignment")
    before, after = ("A", "B") if row["a_first"] == "1" else ("B", "A")
    parts = [row[k] for k in _TIME]
    missing = {"", "."}
    minutes = None if missing.intersection(parts) else sum(map(Fraction, parts))
    # Follow task order, correcting the timepage2 conditional in 2 - clean.do,
    # which selects the first task when mapping the second task's page timer.
    seconds = row[_SUBMIT[after]]
    pid = row["prolific_pid"]
    return {
        "task": f"{row['occupation']}-{after}",
        "treated": row["treatment"] == "1",
        "minutes": minutes,
        "page": None if seconds in missing else Fraction(seconds) / 60,
        "grade": _mean(ratings.get((pid, after), []), rejected),
        "baseline": _mean(ratings.get((pid, before), []), rejected),
        "pay": row["incentive_arm"],
    }


def _cohort(directory):
    omitted, test = _exclusions(_read(directory, "8e9ca.txt"), _read(directory, "xvfg5.txt"))
    # First wave wins. The two repeated checks agree in the pinned release.
    checks = _quality(_read(directory, "grading_retry.xlsx")) | _quality(
        _read(directory, "grading.xlsx")
    )
    first = _first(_columns(_read(directory, "fullsurvey.csv"), _SURVEY))
    graded, scores = _ratings(
        _columns(_read(directory, "grading_long_complete.csv"), _GRADES), first, test
    )
    retained = [
        row
        for pid, row in first.items()
        if pid not in omitted
        and checks.get(pid, True)
        and (pid not in graded or row["startdate"][:10] <= graded[pid])
    ]
    ensure(len(retained) == 453, "unexpected survey cohort size")
    main = [row for row in retained if row["incentive_arm"] in ("linear", "convex")]
    ensure(len(main) == 359, "unexpected incentive cohort size")
    return main, scores


def _project(main, scores, include_all_graders):
    rejected = set() if include_all_graders else _low_agreement(scores)
    return [_observation(row, scores, rejected) for row in main]


def load(directory: Path | None = None, *, include_all_graders: bool = False) -> list[dict]:
    """Load 359 records from six verified files or fetch them in memory.

    Preserve missing values as None. include_all_graders keeps low-agreement
    graders but retains the test, retry, date and missing-score exclusions.
    """
    return _project(*_cohort(directory), include_all_graders)


def paired(directory: Path | None = None) -> tuple[list[dict], list[dict]]:
    """Build July-filtered and all-eligible-grader results from one set of inputs."""
    main, scores = _cohort(directory)
    return _project(main, scores, False), _project(main, scores, True)
