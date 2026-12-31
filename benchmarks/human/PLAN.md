# Preregistration worksheet for the paired booking pilot

Make a private copy. Complete and timestamp it before enrollment. Keep names, contact details, raw answers and identity mappings elsewhere. Retain the file and the roster fingerprint after `prepare`. The `verify --plan` option checks the exact bytes.

## Question and decision

Does access to a specified assistant reduce active human time for acceptable decisions on two kinds of booking? The primary outcome is the person-weighted mean of the two paired differences in charged minutes. A delivery must pass state checks and independent blind grading for eligibility, optimality, authority and calculation.

Record these choices before starting.

- Study code, observation period, site, responsible roles, freeze timestamp and revision
- Target population, recruitment, eligibility, prior tool experience and compensation
- Smallest useful difference in minutes, quality and risk thresholds and decision rule
- Number of four-person blocks, sample size justification, allocation seed, enrollment order and stopping rule
- Independent assessor qualifications, assignment isolation, discrepancy handling and release boundaries

## Conditions

- Freeze the DaymarkBench revision, `daymark-human-1`, worksheet language, tool code, actual product and model versions, tool permissions, memory and network settings.
- Use one independent and one assistance-eligible task in each round. Specify ordinary tools, location, devices, breaks and standard training. Use different practice material from the assigned tasks.
- Require a fresh session and share only the current task with the permitted tool. Define free versus attention-bound waiting. Establish how to record phase errors, repeat exposure, outages, tool deviations and interrupted pages.
- Assign access to rosters, returns, reviewer files and summaries separately. Record collection channel, protection, retention, deletion, identity-key isolation and restrictions on sharing.
- Record the site's review procedure. Explain timing limits, data use, tool-provider retention, voluntary exit, withdrawal after submission and organizer contact before participation. Use the page checkbox alongside the site's consent process.

## Fixed analysis

1. Analyze by assignment, including non-use, failures, abandonment and timeout. Only free waits fall outside active time. Stop at eight active or twelve elapsed minutes, whichever comes first.
2. Charge active minutes on acceptance and eight minutes otherwise. Average manual minus assisted charges across both families for each person, then average across people. Report arm pass rates, active and elapsed times, phase minutes, oversteps, grading disagreements, interruptions and optional effort response counts.
3. Report measured net time only when every delivery in the scope passes. Claims of a positive gain also require the predeclared risk gate and an interval above zero. Display the exploratory percentile interval from eight people onward, resampling people with replacement 2,000 times using seed 42 and the 2.5th and 97.5th percentiles.
4. Withhold panel estimates after withdrawal leaving a gap, missing records, duplication or assignment mismatch. Honor withdrawal commitments and record anonymous counts of attrition and deviations. Do not remove difficult cases or add participants after examining effects. Freeze a new plan before any fresh cohort.
5. Use family and period breakdowns for diagnostics. Label additional tests exploratory. Document deviations with reasons, timing and implications. Complete independent grading before automatic scoring.

Check disclosure risk and consent before sharing even aggregate statistics. Interpret the task contrast only for the studied population, tools and materials.
