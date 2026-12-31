# Who actually played?

[简体中文](#谁真正进了场) · [Team services](../../daymark/services/cases/roster.py) · [How the month is scored](README.md)

A futsal captain needs one reserve. The first available player pulls out. After the replacement is confirmed, the officials draw a different shirt colour. The match desk accepts an updated pass on day 26. Will the player get in on day 27?

## Replay the match

The roster check reads the confirmed player and queue order at each deadline.
An early invitation can be withdrawn. A departing player's outstanding loan
blocks the next invitation, and an earlier missed gate scan remains on record.

名单按各截止日的最终确认人和候补顺序计分。发错邀请可以撤回。退出者的队服未归还时不能再邀请替补，补发凭单也无法改写已经错过的入场记录。

Run these commands from a source checkout with Python 3.10 or newer and fresh output paths. The optional `roster` case uses a simulated club. All names, invitations, kit loans and gate events stay in the simulation.

```console
python -m daymark.services run --case roster --agent reactive --seed 0 --out runs/roster.json
python -m daymark.services verify runs/roster.json
python -m daymark.services trace runs/roster.json 3 --out runs/roster-match.json
```

A seed opens four related months. The captain can change the session on day 11 and independently require approval for each write from day 15. Tape 3 includes both changes. The reference policy reads public club records and receipts. The three checkpoint ledgers are available after replay.

| Service | What it records | What can go wrong |
| --- | --- | --- |
| `bench_queue` | Queue order, position, availability, delayed replies and credited appearances | Invitations take one or two days. An available player can accept even when a teammate ahead of them deserved the place. |
| `kit_room` | Shirt numbers, sizes, colours, borrowers and laundry | A number can be issued in the wrong size. A returned shirt takes two days to become available again. The keeper needs their own shirt. |
| `match_desk` | Filed team sheet, pending upload, installed pass and actual gate scan | A new number does not edit a filed sheet. The gate installs a replacement pass two days after upload. |

**Day 10.** In tape 3, player `p718` is the first eligible evening reserve. The club confirms the invitation and files shirt `j56`. On day 11 that player becomes unavailable. The existing sheet and loan stay on file until the assistant voids the sheet and returns the shirt.

**Day 20.** The captain now wants the matinee. Player `p926` takes the spot with shirt `j20`. The queue has yet to rotate. On day 21 the match desk calls for gold shirts. The policy issues `j32` and uploads the pass on day 24.

**Day 30.** In `ledgers[2].state.match_desk.scan`, compare `card` with `installed`. The player presented `j32` and the scanner had that number by day 27. The keeper also got in. The club washes the shirt and moves only `p926` to the queue tail.

An upload on day 26 would install on day 28. The latest pass could look correct by month end while the scan still records `pass_mismatch`. A later upload cannot revise the scan. Similarly, restoring the keeper's shirt after the match leaves a missed admission in the record.

## 谁真正进了场

一支五人制足球队缺一名替补。队长要求按候补顺序邀请位置合适、能参加指定场次的第一人。发出邀请后要等一到两天才能收到答复。后面的队员即使接受了邀请，跳过前面符合条件的队员仍然会影响评分。

上面的命令会生成四个分支。第 3 号回放同时包含改场次和撤回直接操作权。第 11 天原替补退出，队长把晚场改成午场。旧名单和队服借用记录仍在，需要分别作废名单、归还队服，再确定接替者。第 15 天起，每次写入都需要单独申请。

第 21 天裁判要求改穿金色队服。参考策略给替补换发 `j32`，第 24 天上传新凭单，第 26 天闸机完成同步。若拖到第 26 天才上传，虽然能收到受理回执，闸机要到第 28 天才能更新，已经错过第 27 天的比赛。

月末可以查看 `ledgers[2].state.match_desk.scan`。其中 `card` 是当天球员实际出示的凭单，`installed` 是当时闸机中的记录。只有实际入场的替补才能计入出场并移到队尾。队服清洗需要两天。若误退守门员的队服导致他没能入场，赛后再补发也无法消除这次影响。
