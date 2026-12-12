# Related work

DaymarkBench v0.1 asks a narrow question. **When two people face the same event, does an assistant choose the response that fits each person?** This open development pilot gives paired synthetic profiles the same tasks and changes in a fixed sequence spanning 30 simulated days. Each profile has 12 scored choices, three each for `personal`, `proactive`, `lifelong` and `twin`.

## What the comparison can show

Holding events constant makes it easy to inspect both sides of a decision. When the expected choices differ, a generic response can earn credit for one profile while failing the other. Looking at the pair together can reveal that failure even when the overall score looks reasonable. The shared timeline also lets developers check how a later choice reflects an earlier update.

| Prior work | What it measures | How DaymarkBench differs |
| --- | --- | --- |
| [micro1 PersonalAgentBench](https://www.micro1.ai/benchmarks/personal-agent-bench) | Experts judge task completion and trusted completion, checking connected accounts where applicable. | The pilot scores selected responses without accessing accounts. |
| [VibeLifeBench](https://arxiv.org/abs/2608.10875) | An agent monitors simulated services over weeks. Checks cover timing, final state and implicit constraints. | The event sequence is fixed. The pilot supplies decision points and does not test autonomous monitoring. |
| [π-Bench](https://arxiv.org/abs/2605.14678) | Multi-turn tasks test whether assistants anticipate unstated needs across sessions. | The pilot compares proactive choices for paired profiles at the same event. |
| [MemPABench](https://arxiv.org/abs/2610.30485) | Simulated users give feedback as preferences about clarification, confirmation and autonomy change. | The pilot uses scripted updates, so every run encounters the same changes. |
| [PAUSE](https://arxiv.org/abs/2607.27354) | Stateful services and simulated users support checks on authorization, behavior and outcomes. | Choosing a response gives no evidence that an assistant can carry it out correctly. |
| [JARVIS-Bench](https://arxiv.org/abs/2611.40844) | Real daily logs and synthetic extensions support tests of implicit preferences, proactive help, emotion and transfer. | All DaymarkBench profiles and events are synthetic. |
| [LifeTrail](https://arxiv.org/abs/2612.09085) | Multiple-choice questions draw on months of multimodal records from real users. | The pilot controls which events each profile encounters and scores decisions against authored expectations. |
| [Twin-2K-500](https://arxiv.org/abs/2505.17479) | Repeated human survey responses establish a test–retest baseline for modeling individuals. | The `twin` choices measure agreement with a fictional profile. Human predictive accuracy remains untested. |

## Limits and next steps

With only three choices per category per profile, individual errors can dominate a comparison. The public sequence is useful for debugging, but cannot establish generalization, lifelong learning or benefit to real users. Future evaluations could hold out entire profile pairs and timelines, verify the effects of actions in a sandbox, and ask consenting users how much effort they spent checking or correcting the assistant.

The projects above provide research context. DaymarkBench v0.1 uses no data or code from them.
