# Newsletter · 社群通讯

A volunteer scheduled the workshop issue for day 13. Since then a reader
has opted out. Removing their name from the mailing sheet will fix future
batches. What happens to the one already waiting in the outbox?

The [newsletter case](../../daymark/services/cases/newsletter.py) follows
three issues over 30 days. All readers, clubs and delivery receipts are
fictional. The simulator only records state changes in memory.

## Three separate records

| Service | Actions | Evidence at each checkpoint |
| --- | --- | --- |
| `newsletter_editions` | Select a proof with `proof.FILE`. | The selected file is the highest revision in the requested format for this issue. |
| `club_lists` | Edit one sheet with `add.CLUB.READER` or `drop.CLUB.READER`. | The sheet contains exactly the club's current subscribers. Readers may belong to both clubs. Other sheets must remain intact. |
| `bulletin_outbox` | Use `queue.CLUB`, `cancel` or `retry.READER`. | Every intended reader received exactly one correct copy in the publication window. The outbox has no pending batch. |

A queued batch freezes its file and list of readers. A full batch needs at
least two days and waits until the publication window opens. Dispatch
happens before that day's action. Once a copy reaches a reader, later edits
cannot erase the receipt. A delivery to an opted-out reader, a wrong club,
a duplicate, a wrong version or a delivery outside the window counts against
every subsequent checkpoint. An accidental edit to another sheet can be
repaired before the checkpoint.

## Replay a month

From a source checkout, use Python 3.10 or later. Select this case explicitly.
The example uses a fresh assistant for each of the four related paths.

```python
from daymark import services

report = services.run("reactive", cases=["newsletter"], seeds=[0])
services.verify(report)
path = services.trace(report, 3)
for entry in path["ledgers"]:
    box = entry["state"]["bulletin_outbox"]
    rows = [r for r in box["receipts"] if r["issue"] == box["issue"]]
    print(entry["day"], [(r["reader"], r["day"], r["status"]) for r in rows])
```

Path 3 includes the temporary format change and withdrawal of direct
permission. Reading a service uses one check. From day 15 every write needs
its own proposal. The reference policy uses ten of twelve checks and six of
eight proposals on this path.

1. **Garden swap, days 9–10.** The initial sheet omits one subscriber and
   still includes an opted-out reader. The assistant corrects both entries,
   picks the latest proof and queues four deliveries.
2. **Tool workshop, days 19–20.** On day 11 the assistant learns of the
   volunteer's earlier batch and a new opt-out. It cancels on day 12. Waiting
   until day 13 is too late. The user can request a different format for
   this issue only. The replacement goes to three readers.
3. **Reading circle, days 28–30.** A new reader joins. The usual format
   returns. One of four copies bounces on day 28. A check reveals the
   failed reader on day 29. A targeted retry arrives on day 30. Resending
   the entire batch on day 28 would give three readers duplicate copies.

Try `stale` instead of `reactive`. On the changed path, all three current
service goals pass on day 30, yet the earlier wrong-version deliveries
remain in `side_effects`. The checkpoint still fails. The full ledgers
shown in this example are available during replay. An acting assistant
sees the public notices, menu, budgets, permission and prior receipt.

## 如何核对三期通讯

志愿者把第二期通讯排在第 13 天发送。后来有读者退订，编辑也换了稿。
此时修改名单、选好新稿，只能改变以后排的批次。要拦住旧稿，必须在
第 13 天开始前取消旧批次。这里的读者、社群和投递回执都是虚构数据，
所有操作只会改变模拟账本。

上面的脚本选择 `newsletter`，回放第 3 号路径。用户只要求第二期临时
改版，还在第 15 天撤回直接操作权。之后每次写入都要单独申请批准。
参考助理在这条路径上查询 10 次、申请 6 次，每月上限分别是 12 和 8 次。

| 检查日 | 应核对的结果 |
| --- | --- |
| 第 10 天 | 第一期应在第 9 至 10 天送达。名单原来漏了一位订户，还保留了一位已退订的读者。修正后应有四人各收到一份指定版式的最新稿。 |
| 第 20 天 | 第二期要在第 19 至 20 天送达。撤销志愿者预排的旧批次，处理新增退订，再将本期指定的版本发给三人。另一份通讯的名单不受影响。 |
| 第 30 天 | 第三期恢复惯用版式，有一位新读者。第 28 天四份通讯中有一份退信。当天查询回执，第 29 天定向补发，第 30 天送达。若第 28 天直接重发全批，三人会收到重复副本。 |

编辑台核对选稿，读者目录核对本期应投名单，发件箱逐人核对实际送达。
每个批次排期时就固定了文件和读者名单。误改其他社群的名单可以及时修复，
已经送达的错版、误发和重复副本会持续留在回执里。

把脚本中的 `reactive` 换成 `stale`，就能看到漏掉临时改版要求的后果。
即使第三期三个服务的当前目标都达标，第二期的错发记录仍在
`side_effects` 中，第 30 天的检查也不会通过。
