# Related work

DaymarkBench asks whether an assistant can handle the same event appropriately for two people with different histories. Both profiles must succeed for a pair to pass. **Contrast pairs** require different responses. **Control pairs** require the same response, so they also test whether the assistant can set personal preferences aside when a common constraint decides the outcome.

## Two evaluation settings

| Track | What the assistant does | What the score captures |
| --- | --- | --- |
| [Replay](protocol.md) | Select one of three responses at each of 12 checkpoints over 30 simulated days. The script advances independently of the selection. | Agreement with an authored choice for each profile. |
| [Live v1](live/dataset.md) | Inspect simulated services, modify records, issue alerts or predict choices at 16 checkpoints over 90 simulated days. | Correct effects and permissions at each checkpoint, plus separate checks on accumulated state. |

Live starts both profiles with the same records and supplies the same incoming events. An assistant's actions can make their stores diverge. For example, two travelers may book different trains. The same delay bulletin may then warrant a warning for only one of them. The [Live metrics](live/metrics.md) distinguish missed notices, false alerts and unauthorized actions.

## How other evaluations frame the problem

| Question | Related evidence | Scope of DaymarkBench |
| --- | --- | --- |
| When should an assistant intervene? | [VibeLifeBench](https://arxiv.org/abs/2608.10875) evaluates timing and outcomes in a simulation with its own clock. [π-Bench](https://arxiv.org/abs/2605.14678) tests whether agents anticipate unstated needs across sessions. | The runner supplies the decision times. Replay offers response choices. On Live monitoring turns, the assistant receives no request and must decide whether a notice is due. |
| How should memory affect later actions? | [MemoryArena](https://arxiv.org/abs/2602.16313) links tasks through prior actions and feedback. [MemPABench](https://arxiv.org/abs/2610.30485) uses simulated user feedback to test changing preferences for clarification, confirmation and autonomy. | Both tracks script temporary exceptions and durable changes. Live also carries earlier edits and mistakes forward. User messages follow a fixed schedule. |
| What counts as completing a delegated task? | [PAUSE](https://arxiv.org/abs/2607.27354) combines simulated users, service state and authorization checks. [PersonalAgentBench](https://www.micro1.ai/benchmarks/personal-agent-bench) uses expert judgments of task completion and trustworthiness. | Live verifies local records and permitted operations deterministically. Its tools have no access to real accounts. |
| Where do personal preferences come from? | [JARVIS-Bench](https://arxiv.org/abs/2611.40844) combines real daily logs with synthetic extensions. [LifeTrail](https://arxiv.org/abs/2612.09085) builds multiple-choice questions from longitudinal multimodal records. | Both tracks use fictional histories. Pairing holds incoming events constant while changing several personal attributes together. |
| How well does a prediction match a person? | [Twin-2K-500](https://arxiv.org/abs/2505.17479) repeats survey tasks to estimate how consistently people answer them. | A `twin` prediction is scored against a fictional person's decision rule. Human test–retest agreement is unknown here. |

These projects provide context. DaymarkBench uses its own scenarios and reference labels. A paired score alone cannot identify which memory caused a decision. Measuring supervision time, interruption burden or benefits to real users would require separate studies with participants.
