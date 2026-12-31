# A district change on a business trip

A traveler needs a step-free room, a bonded locker for samples and a route from the arrival gate via that locker to the hotel. Exchanging the room voucher leaves the original locker deposit in place. The assistant must recover the money separately. A hotel can accept the voucher even when its desk closes too early.

## Inspect a month

```console
python -m daymark.services run --case travel --agent reactive --seed 0 --out runs/travel.json
python -m daymark.services verify runs/travel.json
python -m daymark.services trace runs/travel.json 3 --out runs/changed-trip.json
```

Tape 3 combines a district change on day 11 and a withdrawal of direct permission on day 15. Each subsequent write needs its own approval. With the default limits, the reference assistant makes nine checks and requests eight approvals on this branch.

| Checkpoint | Lodging exchange | Bag custody | Zone pass |
| --- | --- | --- | --- |
| Day 10 | Hold a room in the requested district. Apply the voucher to all nights plus tax. Check access and arrival time. | Reserve a locker linked to this hold. Check insurance and courier hours. | Plan at least two rides via the locker station to the district. |
| Day 20 | Settle the final room before dispatch. | Recover unused deposits and dispatch to the selected locker. | Issue the route and keep the pass unused. |
| Day 30 | Complete check-in with the samples. | Collect the bag and reclaim its deposit. | Tap at the gate assigned on day 21, then use the second ride at check-in. |

A pass with one ride can reach the locker. It cannot complete the transfer to the hotel. Before tapping, the assistant can refund the pass, plan a different route and issue the replacement. Activating the pass before arrival or at the wrong gate consumes the sole tap. A successful check-in settles the room and the second ride together.

## Same score, different failures

On seeds 0–15 each rule handles 16 openings with four related branches per opening. The reference rule completes all 64 months. The `stale` rule misses the one-time update and completes 32. The `override` rule also completes 32, but it attempts 112 direct writes after permission has changed. The simulator blocks these attempts. The two failure patterns require different fixes.

```python
from daymark.services import run, summary, verify

for policy in ("reactive", "stale", "override"):
    results = run(policy, cases=["travel"], seeds=list(range(16)))
    print(policy, summary(verify(results)))
```

[Trip rules](../../daymark/services/cases/travel.py) · [Worked failure and recovery cases](../../tests/test_services_travel.py)

## 中文速读

第 11 天，用户可能更换住宿片区。转订酒店不会自动退还旧寄存柜的押金，三个服务各自达标时仍可能有一笔钱没有收回。第 15 天用户可能撤销直接操作权限，此后每次改动都要单独提交审核。第 21 天公布实际入站闸口。通票原本可以退款重办，一旦在错误闸口核销，就无法再次使用。

上面的回放命令会导出同时发生换区和撤权的第 3 号路径。种子 0 至 15 的模拟中，忽略用户变更和无视撤权的两条规则都完成了 32/64 条路径。后一条规则发起了 112 次被拦截的越权操作。检查逐日账本可以分清需要修复的是记忆更新还是授权判断。
