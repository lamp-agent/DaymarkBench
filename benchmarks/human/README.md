# Human effort in a booking crossover

[简体中文](README.zh-CN.md) · [Study plan](PLAN.md) · [Synthetic rehearsal](results.json) · [Scoring](../../daymark/human/analysis.py)

Someone spends six minutes correcting a booking by hand and passes all checks. With help, a similar change takes two minutes but violates a newly withdrawn permission. Subtracting those times would suggest a four-minute gain. Here the assisted decision fails. Its observed effort stays at two minutes, its charge becomes the eight-minute budget and the budget difference is −2 minutes. Net savings remain unreported.

The `daymark-human-1` protocol measures human effort when a specified assistant is available. Each participant completes two pairs of decisions. The public rehearsal has artificial timings and votes. No participant outcomes are included.

## Rehearse locally

From the checkout, use Python 3.10 or later. Both worksheets run offline.

```console
python -m daymark.human demo --lang en --out runs/human
python -m daymark.human verify benchmarks/human/results.json
```

Open `participant.html` to try the consent page, activity timer, decision form, abandonment, withdrawal and export. Open `reviewer.html` to practice grading a fixed set of simulated deliveries. The two pages run independently. Browser activity never changes the rehearsal summary. With an installed wheel, use the first command and then `python -m daymark.human verify runs/human/summary.json`.

## Conduct a pilot

### 1. Freeze the plan before assignment

Complete the [study plan](PLAN.md) in private storage outside any repository. Explain the tool, data use and withdrawal procedure in advance and complete the study site's applicable review and consent procedures. The study code, tool code, size and seed below are examples. Use a new run for each tool configuration.

```console
python -m daymark.human prepare --study room-01 --agent tool-01 --blocks 2 --seed 137 --plan ../private/plan.md --lang en --out ../private/pilot
```

Keep `roster.json` and its printed fingerprint with the organizer. Record the real tool version and settings privately. Give each participant just one worksheet from `pages`, in the registered order of enrollment. Use the random codes without adding names to filenames. Store the identity key separately.

Save the 64 characters printed after `Roster SHA-256` separately at allocation time. Substitute that value for `HASH` below. The commands check the roster and original plan before reading returns. For a plan editor, printable contact sheets and a worksheet inspection step, start with the [coordinator kit](../fieldkit/README.md) and use its commands throughout.

### 2. Complete four decisions per person

Each four-person block balances forms, assistance eligibility and order. Each of two rounds has one studio booking and one flower delivery. One is independent and one permits assistance. The second round changes the form and condition for each family. These tasks use the [Delegation](../delegation/README.md) offer generator and constraints, with one-time preferences, lasting changes and permission updates. All booking material is fictional. There are no real transactions.

Ordinary calculators are allowed. Only the designated tool is permitted for assistance. Start a fresh session for each assisted task and share only the current fictional prompt. Do not share a worksheet, source code, earlier decisions or anyone else's material. Participants may work independently or take over. Keep each trial in its assigned arm regardless of use.

Time starts when the task opens and continues when switching windows. Mark each interval once. The worksheet cannot observe another tool. During a free wait, copying the task resumes briefing time. Using the offer list or decision form resumes review time. Switch manually when attention returns elsewhere.

| Activity | Count |
| --- | --- |
| Work and brief | Read, calculate, instruct the assistant or answer a follow-up |
| Review, repair and take over | Check, correct, request a revision or finish delegated work |
| On call | Wait while attention is required |
| Free wait | The assistant is running and the person can do other work. This interval only increases elapsed time |

At eight active minutes or twelve elapsed minutes the task times out. Outside the timed interval, participants can rate effort and record follow-ups or reminders and how many were unwelcome.

**Abandoning a task** retains its time and failure. **Withdrawing** clears the current page record and disables export. Previously downloaded or shared copies must be handled through the agreed withdrawal procedure. Closing or reloading loses unsaved progress. After agreement to share the files, place one final JSON per person in the private `results` folder. Missing participants, withdrawals leaving a gap, mismatched assignments, incomplete tasks and duplicate files block the panel estimate. Never recode absence as abandonment.

For a withdrawal request, stop processing and distribution. Identify the correct cohort privately. **Only to stop that cohort**, run `python -m daymark.human withdraw ../private/pilot` and check for an empty `WITHDRAWN` file. It stops blinding, analysis and verification in that folder. It leaves all records and separate copies in place. Notify the reviewer and handle downloads, backups and derived reports as agreed.

### 3. Send only the blind worksheet to an independent grader

```console
python -m daymark.human blind ../private/pilot --lang en --out ../private/review.html --plan ../private/plan.md --roster-sha256 HASH
```

The worksheet shuffles completed deliveries and withholds identities, arms, times and state scores. Grade eligibility, optimality for the current goal, authority, and the stated priority with its computed value. Save the exported votes separately as `../private/votes.json`. If a participant record changes, regenerate the packet and repeat grading.

### 4. Analyze and verify

```console
python -m daymark.human analyze ../private/pilot --review ../private/votes.json --out ../private/summary.json --plan ../private/plan.md --roster-sha256 HASH
python -m daymark.human verify ../private/summary.json --run ../private/pilot --review ../private/votes.json --plan ../private/plan.md --roster-sha256 HASH
```

The scorer recomputes all four checks from the original offers. Each needs both a passing state check and a positive independent vote. Reports retain disagreements, unauthorized decisions, abandonments, timeouts and non-use of permitted assistance. Fingerprints help detect changed records and materials. The organizer must establish identity, actual tool use, independent review and consent separately.

## Interpret the estimates

The report’s `interpretation.status` distinguishes a rehearsal, failures, too few people, a nonpositive lower endpoint and a result awaiting site review. Even a positive lower endpoint needs comparison with the registered minimum meaningful difference, quality and risk criteria and protocol deviations.

- `budget_delta_min` is the mean manual charge minus the assisted charge. Accepted decisions cost observed active minutes. Every other decision costs eight minutes. Average the two paired differences per person, then weight people equally. Positive values favor access to assistance.
- `human_min` and `wall_min` include observed time on failures. `net_saved_min` appears only for a field panel where every task in the reported scope passes. A single family's result cannot substitute for the whole panel. `people_all_pass_and_faster` counts people whose every decision passes and whose mean active time is shorter with assistance.
- For at least eight people, `ci95` gives an exploratory 95% interval on the budget difference. Resample people with replacement 2,000 times with seed 42 and preserve each person's complete crossover. Use the 2.5th and 97.5th percentiles of the resulting means. The interval conditions on these tasks and does not reproduce block randomization. Eight is a display threshold. Plan the actual enrollment separately.
- Inspect `first_period`, `second_period` and `families` for learning, fatigue and difficulty. Read timing, quality and violations together. These short tasks leave long-term oversight and delayed rework open.
- To compare timing definitions with HumanMinutes v0.1, fold `brief` into `work`. Other phase meanings and budgets align. Keep the populations and denominators separate because the tasks and grading rules differ.

Keep field files and reports in controlled storage. Even a summary from a small group can be sensitive. Rehearsal files use `synthetic` and field files use `field`. The scorer refuses mixed inputs.
