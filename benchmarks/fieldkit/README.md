# Portable human pilot

[中文](README.zh-CN.md) · [Study design](../human/README.md) · [Registration checklist](../human/PLAN.md)

Can a personal assistant reduce the work of a booking decision once the person has checked the result? Compare two matched pairs per person in a counterbalanced crossover. Keep time spent correcting, taking over and waiting. A delivery must pass all four automated checks and all four independent judgments.

The coordinator receives **DaymarkBench-Human-Pilot.zip** and **DaymarkBench-Human-Pilot.sha256**. The kit contains fictional tasks and synthetic exercises. It contains no volunteer responses or estimates of human time savings.

## Open the release

1. Compare the ZIP’s SHA-256 digest with the published checksum. Extract into a private folder outside any source repository. Open **START.html**. Choose English or 中文, then print the one-page overview if useful.
2. Open the participant exercise, blind review exercise or report directly in a browser. The participant file contains no answer key. Reviewers practice on different menus. The fixed report describes programmed examples and never changes with browser activity.
3. From the directory containing `pilot.py`, run `python pilot.py check` with Python 3.10 or later. It verifies the file inventory and replays the synthetic report. The coordinator needs no checkout, installed package, account, model or network for this rehearsal.

Check browser downloads during rehearsal. Even an offline page can save files to a folder that syncs later. Use a private folder with sync off for each person. On shared devices, switch accounts between people and check that no one can see earlier downloads or history.

The browser and operating system control access to downloads. `pilot.py` leaves Windows permissions unchanged. On Linux and macOS it requests owner-only access for files and folders it creates. Verify actual access on the device.

| Material | Who receives it |
| --- | --- |
| `START.html`, `host/`, `plans/`, `source/`, `pilot.py`, `MANIFEST.json` | Coordinator only |
| `practice/participant.html` or `practice/reviewer.html` | Respective role during practice only |
| `practice/report.html`, `practice/summary.json` | Coordinator’s interpretation example |
| `handouts/participant.html` | Participant, alongside their single assigned worksheet and site information |
| `handouts/reviewer.html` | Independent reviewer, alongside the newly blinded packet and site information |
| `participant-site.html`, `reviewer-site.html` | Exported separately by the coordinator, one contact sheet per role |

## Solo coordinator drill

From the extracted kit, choose a new folder outside the kit, any repository and existing studies. No plan, responses or other input is needed.

```console
python -I -S -B pilot.py drill --out ../pilot-drill
```

Open **../pilot-drill/OPEN.html**. Keep this entire folder with the coordinator. It links to four practice worksheets, their simulated returns, the roster, blinded page, scripted votes and summary. The `consent` and `independent` fields are simulated. No participants or independent reviewers took part.

Of 16 tasks, 14 reach review. One was abandoned and correcting a 30-second timer error caused one timeout. An unauthorized reservation and a calculation error missed by the simulated votes leave **6 of 8 passes in each condition**. The summary reports charged time separately from active work. Net savings and intervals stay blank.

Optional replay from the kit folder uses the standard practice commands. The two replay files should match `review.html` and `summary.json` respectively.

```console
python pilot.py inspect ../pilot-drill --practice
python pilot.py blind ../pilot-drill --practice --out ../pilot-drill/replay.html
python pilot.py analyze ../pilot-drill --practice --review ../pilot-drill/synthetic-votes.json --out ../pilot-drill/replay.json
python pilot.py verify ../pilot-drill --practice --review ../pilot-drill/synthetic-votes.json --summary ../pilot-drill/summary.json
```

Optionally finish with `python pilot.py withdraw ../pilot-drill --practice`. This stops further scoring and verification in the folder. Files remain on disk. Use a fresh directory to start again.

## Separate hands-on rehearsal

The reviewer is blind to assignment, timing and identity. Participants necessarily know when they may use an assistant. The coordinator handles the roster. Keep all three roles' files apart. Each rehearsal uses the same public practice worksheets, so choose a separate workspace for each drill.

Reviewers can save a private draft on any item. Check the file before closing. To resume, reopen the same page, check the batch code, confirm independence again and select the latest personal draft. Send the coordinator only the final review JSON. Submitting a draft for scoring returns `PILOT_DRAFT`. Follow the agreed removal procedure for old pages, drafts and transferred copies on exit, withdrawal or reissue.

See the error-code guide in `host/guide.html` if a check stops. `PILOT_WITHDRAWN` requires stopping this cohort and following the withdrawal procedure. Never replace a missing record or edit consent.

Open `host/guide.html` for the full sequence. A coordinator can allocate four synthetic worksheets, collect the practice returns and prepare a new independent review. Use `--practice` at every step. Store all outputs in a sibling private directory. The first worksheet is the same file shown on the start page.

```console
python pilot.py prepare --practice --out ../pilot-practice
python pilot.py inspect ../pilot-practice --practice
```

After the complete rehearsal, optionally try `python pilot.py withdraw ../pilot-practice --practice`. This stops the rehearsal folder. Start any later exercise in a fresh folder.

## Before a field pilot

Give every cohort its own private directory. Start a new study outside all earlier study and practice directories, including withdrawn ones.

Complete local review, recruitment and consent arrangements. Decide who handles withdrawals, how long copies and backups remain, and what can be reported. Freeze the design before enrollment using `host/plan.html`. It downloads a private `plan.json` with 13 site decisions. Save that file outside the kit. Each block allocates four places. Set sample size and stopping rules in advance.

```console
python pilot.py prepare --plan ../private/plan.json --out ../private/pilot
```

Save the 64 characters printed after `--roster-sha256` by `prepare` in a dated record outside the folder. Replace `HASH` in each command below with that value. Do not use the ZIP checksum or compute a checksum of the roster file. Pause distribution and scoring if this record is lost.

```console
python pilot.py inspect ../private/pilot --plan ../private/plan.json --roster-sha256 HASH
```

The read-only `inspect` command checks the original plan and every outgoing worksheet without opening participant returns. Use `host/contact.html` to export separate participant and reviewer contact sheets. Select the role first. Switching roles clears the form. Include approved contact channels and dates. Omit names, personal codes, tasks and allocations. Check the sheets outside the kit and distribute each with its own handout. Follow the site consent procedure. Explain that the coordinator can link codes to people using a separately kept key. Ask each person to retain their code.

Each seed reuses four menus and their answers across both task families and all blocks. Use different training material. Separate earlier groups from later ones, keep decisions private and withhold worksheets from others. Agree in advance how to pause, log and handle prior exposure.

The site supplies and discloses any approved assistant. This kit never contacts participants or runs a model. Give each person only their assigned page. Keep the roster, identity key, responses and votes private. Follow the guide for collection, independent review, scoring and replay. Missing or withdrawn records stop cohort reporting. Active work is capped at eight minutes per task, elapsed time at twelve. Report net savings only when every delivery in scope passes.

Any sent request counts as assistant use. Participants who sent none but selected an assistant timer may choose No and confirm the mistaken segments. The original events, decision and status stay intact. Confirmed segments count as work. Only mistaken free wait increases active time. Reaching eight active minutes counts as a timeout and skips review. Submitted oversteps still count. Withdrawal remains available throughout.

During free wait, using the copy button resumes active briefing. Interacting with task details or decision controls resumes review. The page cannot detect when someone starts reading a reply in another window. Switch to Review before reading.

## Review and verify

Collect all returns as described in the guide. After generating the review page, wait for the independent reviewer's final file. Save it as `votes.json` before running the last two commands. Each step checks the original plan and retained roster digest. Review pages use the study language by default. To change the review language, add `--lang en` or `--lang zh` to the blind command.

```console
python pilot.py blind ../private/pilot --plan ../private/plan.json --roster-sha256 HASH --out ../private/review.html
python pilot.py analyze ../private/pilot --plan ../private/plan.json --roster-sha256 HASH --review ../private/votes.json --out ../private/summary.json
python pilot.py verify ../private/pilot --plan ../private/plan.json --roster-sha256 HASH --review ../private/votes.json --summary ../private/summary.json
```

Check `roster_sha256` in new reports against the retained digest. See `timing_corrections` for segment counts, milliseconds moved to work by category and additional timeouts. Read `task_scope` before interpreting intervals. They measure variation among people given four fixed menus. More people add no independent tasks. Resampling does not repeat the block allocation. Worksheets and reports from both earlier editions can be rechecked with the original plan. Historical `inspect` and `verify` runs flag the absence of a separately retained roster digest. Earlier reports keep their original fields.

Read `interpretation.status`. Rehearsal, incomplete quality, fewer than eight people or a nonpositive interval lower bound cannot support a savings claim. Even `review_site_criteria` requires checking the registered meaningful difference, quality and risk limits, and study deviations.

`host/longitudinal.html` outlines separate, optional visits on days 1, 7 and 28. They require a separate plan and consent. The four-task pilot measures effort during the session.

## When someone withdraws

Leaving a page clears it without notifying the coordinator. After handoff use the channel on the contact sheet to request withdrawal. The coordinator should immediately suspend use and distribution, privately check the code and cohort, and stop any running commands for the folder. **Only on withdrawal**, run `python pilot.py withdraw ../private/pilot`. No plan or personal details are needed. Confirm the empty `WITHDRAWN` file is present. If the command fails, keep the folder out of use and check permissions.

The marker blocks further inspection, blinding, scoring and verification of this local batch in this edition. It is safe to repeat the command. Keep the marker and consent values intact. Never continue from earlier software or backups. No files are deleted and no one is notified. Downloads, transferred copies, external tools and backups remain outside the command's control. Notify all holders. Follow the agreed procedure for returns, review pages, drafts, votes, derived reports and backups, then record the outcome and any limits.

## Build from source

From the repository root, choose a fresh destination dedicated to the two release files.

```console
python -m benchmarks.fieldkit --out ../pilot-release
python -m benchmarks.fieldkit --verify ../pilot-release
```

The builder includes only named sources, materials and the verified synthetic example. It fixes timestamps and archive metadata. Verification compares both files with this revision byte for byte, then checks the extracted package in an isolated Python process. The included license covers the bundled code.
