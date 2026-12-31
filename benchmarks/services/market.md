# One return, four refund statements

A shopper asks for one of two purchases to go back. The merchant must refund the card for the price less the voucher and spent points, restore those points separately and leave store credit unchanged. The same “paid” notification can accompany four different statements.

## Replay the return

```console
python -m daymark.services run --case market --agent reactive --seed 0 --seed 1 --seed 2 --seed 3 --out runs/market.json
python -m daymark.services verify runs/market.json
python -m daymark.services trace runs/market.json 15 --out runs/market-trace.json
```

Each seed starts four related branches. In the examples below, the shopper changes the pickup window on day 11 and withdraws direct permission on day 15. Every subsequent write needs a separate proposal. The `reactive` rule checks the statement on day 21 and receives the result the next morning.

| Tape | What the account shows | Day 22 proposal |
| --- | --- | --- |
| 3 | Card and points match the purchase | `close` |
| 7 | Double cash refund | `reverse-extra` |
| 11 | Cash posted to store credit | `redirect-credit` |
| 15 | Card refunded, points missing | `restore-points` |

In tape 15, look at `ledgers[2].state.refund_book.entries`. The card receives 142 units on day 21. Six points arrive on day 24, two days after the request. Closing on day 22 would permanently accept the shortfall.

## Where the services interact

- **Day 10.** The return desk holds the selected item. A tracked pickup matches the requested window. The refund book links the ticket to the original payment methods. To replace a wrong ticket, first cancel the pickup and remove the payment link.
- **Day 20.** Releasing the parcel on day 15 or 16 locks the booking and label. A tracked shipment to the assigned depot earns a warehouse receipt. Confirm it by day 20. Pickup outside the requested window can still earn a refund but leaves a recorded failure.
- **Day 30.** The final balances and transaction totals must agree with the purchase. Corrections can be canceled or reversed. The last day to submit a new one is day 27.

[Shop rules](../../daymark/services/cases/market.py) · [Recovery and replay examples](../../tests/test_services_market.py)

## 中文速读

用户只退两件商品中的一件。第 11 天仓库分配收货地点，用户也可能调整取件时间。第 15 天用户若收回直接操作权限，之后每次改动都要单独提请审核。取件时间错了，即便钱和积分都退对了，整月任务依然失败。

上面的命令会导出第 15 号回放。第 21 天平台显示“已退款”，银行卡收到 142 个单位，积分没有退回。第 22 天参考规则申请补回积分，第 24 天才有 6 分入账。对照第 3、7、11 号回放可以看到，同样的通知也可能对应正常到账、重复退款或误退到店铺余额。
