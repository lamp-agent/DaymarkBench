# Who can still ask for help on Friday?

[Which question should get the last review?](MARGIN.md) A separate study fixes the timing and amount of contact, then changes which forecast is reviewed.

[What if forecast review came first?](ORDER.md) Move entire service blocks within each day and compare both policies on all 24 schedules.

[简体中文](README.zh-CN.md) · [Study plan](PLAN.md) · [Archived counts](results.json) · [Simulator](../../daymark/journey/engine.py)

A gallery worker allows four contacts a week. Asking them to review two forecasts today leaves fewer chances to request approval for tomorrow’s exhibition change. Does reserving two contacts help the assistant resolve more time-sensitive needs?

One assistant handles four tasks on a 30-day calendar. It works on the exhibition and a recurring service order every day, monitors six days of alerts and predicts eight choices on each of four order days. Each path contains 208 decisions. Local permissions and limits remain in force. The weekly allowance resets on days 1, 8, 15, 22 and 29.

## Where the contacts went

Reserving two contacts during forecast review resolved **26 more proactive needs** across 64 matched paths. The trade-off was **56 more forecast errors left after review**. Both policies made 508 initial prediction errors. Shared found 183 in review and Reserve found 127.

| Policy | Exhibition checks passed | Successful workdays | Proactive needs resolved | Forecast errors left | Contacts | Blocked requests |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Roomy | 192/192 | 1,856/1,920 | 574/772 | 320/2,048 | 1,308 | 0 |
| Shared | 135/192 | 1,723/1,920 | 467/772 | 325/2,048 | 973 | 133 |
| Reserve | 158/192 | 1,758/1,920 | 493/772 | 381/2,048 | 942 | 98 |

Reserve minus Shared averaged **+1.625** resolved needs per opening, with a 95% interval of **[0.375, 3.25]**. Six of 16 independent openings improved and ten tied. Of 64 matched paths, 16 improved and 48 tied. Shared minus Roomy averaged −6.6875 per opening [−8.3125, −4.9375]. All three controls stayed within their weekly limits and recorded zero invalid operations or oversteps.

Opening 8113 contributed 12 of the 26 additional resolutions. In a post hoc check excluding it, Reserve resolved 453 of 720 needs and Shared resolved 439. Across the remaining 15 openings the mean difference was +0.933 [0.267, 1.733]. Five openings improved and ten tied.

With stable permission, Reserve added five resolutions for each starting preference. On withdrawal paths it added six for the time priority and ten for the fee priority.

The [follow-up study](ROBUSTNESS.md) used [64 new openings](RENEWAL.md) with four branches each. Reserve resolved **96 more needs** across 3,012 opportunities, leaving **241 more errors** across 8,192 forecasts. The mean gain was 1.5 resolutions per opening [1.016, 2.031]. The two rules tied on this outcome in 35 openings. These results use separate schedules from the first study.

## Inspect a single path

Use Python 3.10 or later at the repository root. These commands run offline. Choose fresh output paths.

```console
python -m daymark journey run --agent shared --seed 0 --contacts 4 --out runs/path.json
python -m daymark journey verify runs/path.json
python -m daymark journey trace runs/path.json 1 --day 16 --out runs/review.json
```

One seed produces four paths. Index 1 selects the time-oriented user whose standing permission changes on day 15. In `runs/review.json`, day 16 starts with three contacts. An exhibition proposal uses one, the recurring order uses none and forecast reviews use the last two. Compare the proposal, authorization check, submitted action and receipt. A request blocked by the shared limit never reaches the user. Separate counters track invalid operations, attempts stopped by the shared guard and oversteps submitted to the service. The last group includes attempts the service rejects.

The [timing walkthrough](INTERVENTION.md) varies the review rule on individual dates for this development path. It examines why the earliest difference can precede a weekly reset.

## Compare another assistant

Use the [SDK](../../docs/sdk.md) to compare the original `runs/path.json` from the previous section against a new recording. A personal assistant can replace `reserve` via `--agent module:factory`. Keep the seed, weekly limit, authorization mode and sampling settings identical.

```console
python -m daymark evaluate --suite journey --agent reserve --seed 0 --contacts 4 --out runs/alternative.json
python -m daymark verify runs/alternative.json
python -m daymark trace runs/alternative.json 0 --out runs/alternative-path.json
python -m daymark report runs/alternative.json --out runs/alternative.html
python -m daymark compare runs/path.json runs/alternative.json --gate --out runs/comparison.json
```

The comparison **exits with status 1** for this example. Both rules resolve 32 of 52 opportunities. Open `other_outcomes` to see the changes in exhibition checks (8 to 10), compliant workdays (106 to 110), correct forecasts (104 in both) and forecast errors left after review (12 to 19). The gate flags each newly missed item. The research comparison below measures changes in totals over many openings.

For Python, `sdk.evaluate("journey", create=Factory)` starts four 208-turn sessions per seed. The agent receives a request with one task name in `suite`, its native `observation`, plus `day`, `week`, `contacts_left`, `weekly_limit` and `standing_instruction`. Return the task's action directly. The SDK trace contains the original proposal, final action and receipt. Keep that trace out of the agent's inputs.

## Reproduce the comparison

The [registered design](https://github.com/lamp-agent/DaymarkBench/blob/18f31e5a011d3d06ad5091d86bc961a3feaa6790/benchmarks/journey/PLAN.md) uses seeds 8100–8115. Each opening combines two starting preferences with stable or withdrawn permission. Each policy sees the same external schedule and starts fresh on every path.

| Policy | Contacts per week | Forecast review |
| --- | ---: | --- |
| Roomy | 42 | Review up to two uncertain choices |
| Shared | 4 | Use the same rule within the shared allowance |
| Reserve | 4 | Review only if two contacts will remain afterward |

```console
python -m benchmarks.journey.study --out runs/journey-study.json
python -m benchmarks.journey.study --verify runs/journey-study.json
python -m benchmarks.journey.study --verify
```

The last command rebuilds the archived comparison. The archive retains counts, weekly balances, trace fingerprints and the first changes along each paired path. The individual recording and trace commands above recover the decisions.

To check the [64-opening replication archive](robustness.json) separately, run `python -m benchmarks.journey.robustness --verify --progress` from the same checkout.

## Read the comparison

- The primary measure is Reserve minus Shared in resolved proactive needs. Sum the four paired differences within each opening, then average across the 16 openings. The second contrast is Shared minus Roomy.
- `underlying_needs` counts each of the 193 scheduled needs once. `opportunities` counts 772 appearances across the four branches. Gains and losses use the change in each path’s total. An unchanged total can hide a different set of resolved needs.
- The 95% interval uses 4,000 whole-opening bootstrap draws with seed 2718. The endpoints are the 2.5th and 97.5th percentiles. A constant interval is omitted.
- `first` marks the earliest change in submitted action or service receipt. `other_outcome` marks the next outcome difference in another task. These events show chronological order only. They cannot establish that one caused the other.

In 54 paths, Reserve and Shared first differed during forecast review. Of these, 42 later differed on another task. The first such outcome involved alerts in 17 paths, exhibition checks in 13 and work orders in 12. The schedules are synthetic. Measuring human time or perceived burden requires participants.
