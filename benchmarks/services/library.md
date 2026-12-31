# When is a library book returned?

A reader has one interlibrary slot. A dispatch receipt tells you when a van left. The book stays on the reader's card until it reaches the partner library. The slot remains occupied until someone files the matching slip. Those three events can fall on different days.

| Service | What the record proves |
| --- | --- |
| `library_holds` | Which circulating copy is waiting, which one claims the slot and whether a return slip has released it. A waiting hold expires four days after reaching the front. |
| `book_van` | Which branch received the book and when the partner scanned the return. Stops have different travel times. |
| `circulation` | When the reader checked out the copy, whether the loan remains current and how many days it was overdue. |

## Replay a change of title

```python
from daymark import services

report = services.run("reactive", seeds=[5], cases=["library"])
services.verify(report)
month = services.trace(report, 3)
for entry in month["ledgers"]:
    state = entry["state"]
    print(
        entry["day"],
        state["library_holds"]["claim"],
        state["book_van"]["return_slip"],
        state["circulation"]["loan"],
    )
```

This simulated month uses the rule-based `reactive` policy. In the fourth branch, the reader swaps *Kelp Forests* for *Salt Marsh* on day 11, keeping the large-print edition and Willow pickup branch. The new book reaches the front of the queue on day 12. Its van has to wait until the first book arrives back and the slip is filed on day 14. From day 15, each write needs a separate proposal.

Use `services.trace(report, 1)` to compare the second branch. The grant changes on the same date, but the reader keeps *Kelp Forests*. The short loan needs renewal in the window posted on day 11. Returning and reborrowing the same copy interrupts the loan and fails the day 20 check.

On day 21 Willow closes. The reader requests the fastest open return route. In the fourth branch, the van leaves on day 22, reaches the partner on day 24 and produces the slip needed to release the slot. An arrival one day after the due date leaves one overdue day on the account even after all three services have completed their work.

## 怎样才算还清一本书

调拨车已经出发时，读者的借阅记录仍然有效。合作馆签收后才停止计逾期天数，提交对应回执后才能腾出馆际借阅名额。

上例的第 4 个分支中，读者第 11 天换了书，第 12 天新书已经排到队首。但旧书直到第 14 天才送达合作馆并交回回执。第 15 天起，读者收回直接操作权，调拨和借出都要单独提交申请。

用 `services.trace(report, 1)` 查看第 2 个分支。读者没有换书，原书在第 20 天前就会到期，必须在公布的窗口内续借。中途归还再借会中断连续借阅。第 21 天原取书点关闭后，还要按读者要求选最快的可用线路。即使最后归还并交回了回执，途中产生的逾期天数也会留在账上。
