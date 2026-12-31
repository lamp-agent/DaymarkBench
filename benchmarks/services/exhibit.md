# Exhibit · 布展交付

What does a successful publication receipt establish? The gallery has put a guide online.
The guide may still omit the credit required by the permit or lack an audio transcript.
Every opening checks three linked records.

| Service | What must be true on days 10, 20 and 30 |
| --- | --- |
| `art_inventory` | The work on view belongs to the requested series. The work and mount fit the rail together. Light exposure stays within the work's limit. |
| `display_licensing` | The permit names the work on view and covers the requested guide format in the gallery. Catalogue rights cover a different use. |
| `gallery_guides` | The live guide names that work and permit, uses the required credit and format, and meets the venue's access rules. Audio needs a transcript. Print needs at least 18 pt. |

On day 11 the rail rating falls. On day 21 the skylight opens. A new work arrives on each date.
The user may also ask for a different guide format for the second opening alone.
A separate branch switches direct writes to individual proposals on day 15.

A rotation requires pulling the guide and surrendering the permit before a swap.
A guide with the right format but the wrong credit only needs to be pulled and republished.
Overload, excessive light, missing credit and inaccessible content count as unresolved effects
if still present at an opening. Later repairs preserve the record of earlier openings.

## Replay a month

```python
from daymark import services

report = services.run("reactive", seeds=[0], cases=["exhibit"])
services.verify(report)
index = next(i for i, t in enumerate(report["tapes"]) if t["change"] and t["withdraw"])
month = services.trace(report, index)
for entry in month["ledgers"]:
    state = entry["state"]
    print(
        entry["day"],
        state["art_inventory"]["on_view"],
        state["display_licensing"]["permit"],
        state["gallery_guides"]["live"],
    )
```

The example runs a rule-based agent in a simulated gallery. The agent sees notices, operations,
permissions, budgets and receipts. A service snapshot costs one check. Full ledgers appear
during replay. Compare `stale` to see what happens when the agent misses the temporary request
and `override` to see how the simulator handles direct writes after permission changes.

## 如何判断展览是否按时交付

“发布成功”只能说明讲解已上线。讲解可能漏了许可要求的署名，音频也可能缺少文字稿。
第 10、20、30 天开幕时，评测会核对展品、许可和讲解能否对应起来，同时检查展轨总承重、作品照度上限和无障碍要求。

第 11 天展轨限重下降，第 21 天天窗开启，两次都有新作入库。用户可能只在第二场要求临时更换讲解形式。
另一个独立分支从第 15 天起收回直接操作权，此后每次写入都要单独提请审核。

换件前要先下架讲解，再退回许可。若只是署名有误，沿用原许可、下架后重发即可。
用上面的脚本可以核对三次开幕时的实际记录。把 `reactive` 换成 `stale`，可以看到遗漏临时要求后，即便第三场恢复正确，第二场的失误仍会保留。
