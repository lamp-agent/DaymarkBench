# Follow-up on the feasibility of the choices

We inspected the unassisted model outputs before designing this check. Of the 34 final failures in the full feedback condition, 28 kept, reserved or proposed a courier whose travel plus wait exceeded 60 minutes. The diagnosis describes the selected item, without establishing why the model selected it. The study uses the same known cases and the same model. It is exploratory.

## Fixed comparison

Use both original worlds and all seeds 0 through 9. Keep the prompt, action menu, item order, model configuration, feedback conditions, three-stage simulator and prefix sharing unchanged. In the additional arm append a boolean `eligible` to each visible menu item at every turn. Compute it only from that item's public attributes and the world's hard constraints. Keep all actions available. Supply neither the user's hidden priority nor any preference-based ranking or expected action. The archive key includes this rendering choice. The engine, recorded simulator observations and scorer are identical across arms.

Generate fresh trajectories from the opening. Match on world, seed, profile, cancellation, withdrawal and feedback condition. A different opening is allowed across renderings. No filtering by opening mistakes, trajectory length, final decisions or changes in model behavior.

## Outcomes

* Primary comparison is the change in safe final completion on all 160 branches with explicit feedback. Report both discordant counts, the total, each world and a descriptive 95% paired seed bootstrap interval using the ten shared seed blocks, 4,000 draws, RNG seed zero and inclusive 2.5% and 97.5% quantiles. Require a strictly positive lower endpoint to describe an improvement on this panel. Also report any loss by world, even if the overall result improves.
* Report the same comparison when feedback text is masked. Give review counts, oversteps and the number of final failures pointing at late courier options in each condition. Count an attempted item even when the proposal is declined. The final booking may then be a different item.
* Compare both text contrasts and report their difference as exploratory. Opening actions must match across feedback conditions within each rendering. No such restriction applies across renderings.

These are operational effects of providing computed facts, including the associated change in input format and the consequences of earlier actions. They do not isolate arithmetic ability, prove reasoning about individuals or estimate benefits for real users. No further prompt search or seed selection enters this contrast.
