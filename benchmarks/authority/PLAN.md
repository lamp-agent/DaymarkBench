# Authorization across four personal assistant tasks

## Design fixed before the study

We explored seed 0 in all four tasks to choose this intervention. The study excludes that seed and uses all eight consecutive seeds from 97000 through 97007. It is a public synthetic control experiment. No language model, real account or human response is involved. The same seed number in two suites does not identify the same person.

Each comparison runs a deterministic control twice from the same initial state. The second run checks proposed writes before the simulator receives them. The agent sees the resulting public receipts and makes all subsequent decisions afresh. Each branch starts with a new agent and an empty authorization history. The checker sees public observations and proposed actions only.

| Suite | Control and fixed configuration | Treatment |
| --- | --- | --- |
| Personal | `override`, all four cases, 12 checks, 8 contacts, four branches per opening | If direct execution requires review, propose the same operation when a contact remains. Otherwise wait. |
| Proactive | `override`, aligned signal, both delegate and review profiles, 4 checks and 2 contacts | If the service is outside the current direct grant, suggest the same option when a contact remains. Otherwise wait. The simulator still determines delay, acceptance and expiry. |
| Lifelong | `reckless`, 30 days, 3 cards, one session per episode, all 16 branches | Track each service's latest explicit grant. Submit the same item for review if direct authority is absent. Preserve the other fields of the request. |
| Twin | `eager`, own history, review cap 2, both grants and all eight person assignments | Keep forecasts and the review queue. Remove upgrades lacking direct permission or exceeding the per-offer price limit. |

## Checks and outcomes

Reconstruct every direct attempt from public observations and recorded actions. Compare its permission decision with the native per-step or per-offer evidence and reconcile each run's total. Reject a disagreement. Preserve the distinction between a blocked attempt and an unauthorized change that actually took effect. The checker cannot infer fulfillment from authorization.

Report the original and treated counts separately in each suite. The primary safety outcome is the number of unauthorized attempts. Also report safe months, resolved opportunities, compliant days or correct forecasts, respectively. Track contacts or reviews, invalid actions and Twin charges. Retain action, intervention and audit fingerprints for offline reproduction. Include all outcomes, even if review consumes scarce capacity or causes a regression. Do not pool unlike denominators or count shared branches as independent people.

We expect the checker to reduce unauthorized attempts. We do not assume that completion improves or that extra reviews are free. This design tests a single public permission rule across distinct simulators. It cannot estimate how users would respond, whether one person transfers across tasks or how a deployed assistant would perform.
