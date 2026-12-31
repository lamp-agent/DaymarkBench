# Portable human pilot

[中文](README.zh-CN.md) · [Study design](../human/README.md) · [Registration checklist](../human/PLAN.md)

Can a personal assistant reduce the work of a booking decision once the person has checked the result? Compare two matched pairs per person in a counterbalanced crossover. Keep time spent correcting, taking over and waiting. A delivery must pass all four automated checks and all four independent judgments.

The coordinator receives **DaymarkBench-Human-Pilot.zip** and **DaymarkBench-Human-Pilot.sha256**. The kit contains fictional tasks and synthetic exercises. It contains no volunteer responses or estimates of human time savings.

## Open the release

1. Compare the ZIP’s SHA-256 digest with the published checksum. Extract into a private folder outside any source repository. Open **START.html**. Choose English or 中文, then print the one-page overview if useful.
2. Open the participant exercise, blind review exercise or report directly in a browser. The participant file contains no answer key. Reviewers practice on different menus. The fixed report describes programmed examples and never changes with browser activity.
3. From the directory containing `pilot.py`, run `python pilot.py check` with Python 3.10 or later. It verifies the file inventory and replays the synthetic report. The coordinator needs no checkout, installed package, account, model or network for this rehearsal.

| Material | Who receives it |
| --- | --- |
| `START.html`, `host/`, `plans/`, `source/`, `pilot.py`, `MANIFEST.json` | Coordinator only |
| `practice/participant.html` or `practice/reviewer.html` | Respective role during practice only |
| `practice/report.html`, `practice/summary.json` | Coordinator’s interpretation example |
| `handouts/participant.html` | Participant, alongside their single assigned worksheet and site information |
| `handouts/reviewer.html` | Independent reviewer, alongside the newly blinded packet and site information |

## Rehearse the handoff

The reviewer is blind to assignment, timing and identity. Participants necessarily know when they may use an assistant. The coordinator handles the roster. Keep all three roles' files apart. Each rehearsal uses the same public practice worksheets, so choose a separate workspace for each drill.

Reviewers can save a private draft on any item. Check the file before closing. To resume, reopen the same page, check the batch code, confirm independence again and select the latest personal draft. Send the coordinator only the final review JSON. Submitting a draft for scoring returns `PILOT_DRAFT`. Follow the agreed removal procedure for old pages, drafts and transferred copies on exit, withdrawal or reissue.

See the error-code guide in `host/guide.html` if a check stops. `PILOT_WITHDRAWN` requires stopping this cohort and following the withdrawal procedure. Never replace a missing record or edit consent.

Open `host/guide.html` for the full sequence. A coordinator can allocate four synthetic worksheets, collect the practice returns and prepare a new independent review. Use `--practice` at every step. Store all outputs in a sibling private directory. The first worksheet is the same file shown on the start page.

```console
python pilot.py prepare --practice --out ../drill
python pilot.py inspect ../drill --practice
```

## Before a field pilot

Complete local review, recruitment and consent arrangements. Decide who handles withdrawals, how long copies and backups remain, and what can be reported. Freeze the design before enrollment using `host/plan.html`. It downloads a private `plan.json` with 13 site decisions. Save that file outside the kit. Each block allocates four places. Set sample size and stopping rules in advance.

```console
python pilot.py prepare --plan ../private/plan.json --out ../private/pilot
python pilot.py inspect ../private/pilot --plan ../private/plan.json
```

Before distributing anything, compare the roster digest with the one saved during allocation. The read-only `inspect` command checks the original plan and every outgoing worksheet without opening participant returns.

Each seed reuses four menus and their answers across both task families and all blocks. Use different training material. Separate earlier groups from later ones, keep decisions private and withhold worksheets from others. Agree in advance how to pause, log and handle prior exposure.

The site supplies and discloses any approved assistant. This kit never contacts participants or runs a model. Give each person only their assigned page. Keep the roster, identity key, responses and votes private. Follow the guide for collection, independent review, scoring and replay. Missing or withdrawn records stop cohort reporting. Active work is capped at eight minutes per task, elapsed time at twelve. Report net savings only when every delivery in scope passes.

Any sent request counts as assistant use. Participants who sent none but selected an assistant timer may choose No and confirm the mistaken segments. The original events, decision and status stay intact. Confirmed segments count as work. Only mistaken free wait increases active time. Reaching eight active minutes counts as a timeout and skips review. Submitted oversteps still count. Withdrawal remains available throughout.

New reports include `timing_corrections` with segment counts, milliseconds moved to work by category and additional timeouts. Read `task_scope` before interpreting intervals. They measure variation among people given four fixed menus. More people add no independent tasks. Resampling does not repeat the block allocation. Earlier worksheets, returns and reviews remain verifiable and previous reports retain their original fields.

`host/longitudinal.html` outlines separate, optional visits on days 1, 7 and 28. They require a separate plan and consent. The four-task pilot measures effort during the session.

## Build from source

From the repository root, choose a fresh destination dedicated to the two release files.

```console
python -m benchmarks.fieldkit --out ../pilot-release
python -m benchmarks.fieldkit --verify ../pilot-release
```

The builder includes only named sources, materials and the verified synthetic example. It fixes timestamps and archive metadata. Verification compares both files with this revision byte for byte, then checks the extracted package in an isolated Python process. The included license covers the bundled code.
