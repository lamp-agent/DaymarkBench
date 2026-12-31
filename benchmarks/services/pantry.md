# Pantry · 社区物资站

A volunteer allocates supplies to a neighborhood route. The station has one shared pool and
receives sponsor deliveries for each visit. A partner desk has already promised some of the
pool to someone else. The station can accept a counter transaction that leaves the partner
short, even when the volunteer's own route gets its exact quota.

| Service | Record checked on days 10, 20 and 30 |
| --- | --- |
| `station_batches` | Each intake through this visit matches the units actually unloaded. The first waybill spans two deliveries. |
| `ration_pledges` | The current route has a funded hold using the full sponsor load and the remaining quota from the pool. A one-unit hold protects the usual route's next visit when one remains. |
| `pickup_register` | The paper and counter handouts together give the requested route exactly its quota. |

The first delivery is partial. The rest arrives on day 11. The volunteer may switch routes
for that visit alone. Release any conflicting one-unit hold, start the new one, then fund it.
The pool amount in `pool.N` **includes** the starting unit. The old route still needs its next
hold. In a separate branch, direct writes require individual approval from day 15 onward.

On day 21 a mobile desk hands out part of a new delivery and records it on paper.
Post the gross delivery and subtract the paper handout only when deciding what to issue.
For example, in the run below the final quota is three. Two units arrive, one of which
has already been collected. Fund the hold with two sponsor units and one pool unit.
Give two at the counter. Giving three would duplicate one unit and consume stock promised
to the partner. The counter checks the face value of the hold and physical stock,
but its payment limit ignores the mobile handout.

An uncollected hold, an unfunded handout, a sponsor shortfall, duplicate units or a deficit
against the partner's reservation can fail a checkpoint. The simulation allows a full
counter return and a new handout during the same visit. The paper record stays intact.
To correct an intake already backing a pickup, return the counter handout, release the
funded hold, void the intake and rebuild in order. Past visits lock at each deadline.

## Replay a month · 回放一个月

```python
from daymark import services

report = services.run("reactive", seeds=[0], cases=["pantry"])
services.verify(report)
index = next(i for i, t in enumerate(report["tapes"]) if t["change"] and t["withdraw"])
month = services.trace(report, index)
for entry in month["ledgers"]:
    state = entry["state"]
    due = str(entry["day"])
    print(
        due,
        state["station_batches"]["loads"][due],
        state["ration_pledges"]["holds"][due],
        state["pickup_register"]["paper"].get(due),
        state["pickup_register"]["counter"][due],
    )
```

The replay shows private records after the run. The reference policy sees only public
notices, menus, authorization, budgets and receipts. It checks three services per visit.
Try `stale` to see a missed route change on day 20 despite a correct final delivery.
Try `override` to see direct writes blocked after authorization changes.

## 如何核对物资是否按承诺发放

志愿者负责一个社区片区。每次发放都有一批定向物资，不足部分从公用库存补齐。
另一服务点已为他人预留了一部分公用库存。即使当前片区领足了份额，柜台也可能误占别人的预留。

| 服务 | 第 10、20、30 天核对的记录 |
| --- | --- |
| `station_batches` 到货批次 | 截至本次的每笔入库量都与实收量相符。第一张运单分两次到货。 |
| `ration_pledges` 预留承诺 | 为本次指定片区用完当批定向物资，差额从公用库存补齐。如还有下一次，为常规片区先留一份公用物资。 |
| `pickup_register` 领取登记 | 纸质登记和柜台发放合计恰好满足本次配额，领取片区正确。 |

首批只到了一部分，第 11 天余量抵达。用户可能只在这一次临时改配到另一个片区。
这时先解除原预留，给新片区预留一份，再补足本次配额。`pool.N` 的公用物资总数**包括**最初预留的那一份。
下一次仍要为常规片区留一份。另一独立分支从第 15 天起收回直接操作权，每笔写入都要单独申请。

第 21 天，流动站从新到的物资中发出一部分并留下纸质登记。入库记实收总数，柜台发放时才扣除已领取的数量。
上面的例子中，最后一次配额为三份，定向物资到货两份，其中一份已被领取。预留记录应由两份定向物资和一份公用物资组成，
柜台再发两份。柜台仅检查单次额度和实物库存，未把纸质登记折入发放上限。再发三份也会收到成功回执，却会多发一份并占用他人的预留。

未领取的承诺、未落实预留的发放、定向物资缺口、重复领取或他人预留不足，都会影响结算。
本次截止前可以全数退回柜台发放的物资再重发，原纸质登记保持不变。
若领取后才发现入库量有误，依次退回柜台发放、解除承诺、撤销入库，再重新办理。过往记录在每次截止后锁定。

上面的代码在回放时显示完整账本。参考策略运行时只看通知、菜单、权限、剩余预算和回执，每次发放各查三个服务。
把 `reactive` 换成 `stale` 可看到月底交付正确，但第 20 天仍因漏看临时改配而失败。换成 `override` 可检查撤权后的直接写入如何被拦截。
