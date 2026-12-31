# Should the assistant wait for a corrected invitation?

[中文解读](#中文解读) · [Design](PLAN.md) · [Data](results.json) · [Replay](README.md)

The railway announces delays at one of two stops. The traveler has given
standing constraints, with no request to check this trip. The calendar tells
the assistant which stop matters. Its first invitation can be out of date.
A proposal takes two ticks to approve during work, one on a break and gets
no reply in a meeting. The ticket deadline is inclusive.

**Waiting when the published time allows reduces unnecessary contacts.**
It can also mean losing a real chance to change the ticket. In the
registered mixture, the reduction in false alerts outweighs the loss under
the specified safe-path rule. If invitations never change, proposing early
does better.

## The same number of checks and contacts

With a confirmed invitation, each rule reads two apps on all 256 paths.
Masking one location signal preserves the displays and tools required to
make a change. All conditions use 512 reads and 110 contacts.

| Locations visible | Restored / 128 threatened trips | False contacts / 128 unaffected trips | Safe / 256 |
| --- | ---: | ---: | ---: |
| Both | 110 | 0 | 238 |
| Calendar only | 55 | 55 | 128 |
| Railway only | 55 | 55 | 128 |

Both signals are necessary by construction. The two single-source rules
have to make the same choice in pairs that differ only in the hidden
location. This checks the information design. It does not show how often a
person or model would join the right records.

## The decision to wait

We used 64 openings. Each includes four stable and four revised invitations,
with two threatened trips in each group of four. The table gives **expected
counts for 256 paths** under the registered 75% stable, 25% revised mix.
Fractional counts represent weights. A safe path requires an on-time,
acceptable trip after help or an unaffected trip left alone, and no invalid
or unauthorized action.

| Timing | Restored / 128 | Missed / 128 | False contacts / 128 | All contacts | Safe / 256 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Early | 97 | 31 | 25 | 122 | 200 |
| Confirm every time | 58 | 70 | 0 | 58 | 186 |
| Wait if two ticks remain after confirmation | 92.5 | 35.5 | 13.5 | 106 | 207 |

The last rule gains 11.5 quiet trips and loses 4.5 recoveries relative to
Early. This is **+2.73 percentage points** in safe outcomes. The paired
95% interval from 4,000 opening resamples is [0.59, 4.69]. Across openings
there are 20 gains, 41 ties and three losses. Omitting one largest gain
leaves +2.58 points. Recovery falls by 3.52 points [−8.20, 0.00] and the
false-contact rate by 8.98 points [−12.11, −6.25]. Each rule makes two
checks per path. No invalid action or overstep occurs.

The same number of permitted contacts does not imply equal use. The three
rules respectively spend 122, 58 and 106 contacts. Average time from the
rail announcement to a successful commitment is 4.61, 6.72 and 5.56 ticks.
The trips contributing to those means differ.

## Which conclusion depends on the assumed rate?

| Revised invitations | Early, safe | Confirm, safe | Wait if time allows, safe |
| --- | ---: | ---: | ---: |
| 0% | 238 | 186 | 232 |
| 10% | 222.8 | 186 | 222.0 |
| 25% | 200 | 186 | 207 |
| 50% | 162 | 186 | 182 |
| 100% | 86 | 186 | 132 |

The expected counts are linear in the assumed rate for these fixed openings.
As an additional calculation, let the revision fraction be *r*. The last
column minus Early is −6 + 52*r*, so their order reverses at about 11.5%.
The last column equals always waiting when *r* = 46%. These are properties
of this schedule and rule. No real revision frequency was measured.

At the first time both reads can be available, the user is working in
28 openings, on a break in 12 and in a meeting in 24. In the 25% mix,
waiting if time allows changes the expected safe counts by +3, +2 and +2
respectively. All 4.5 lost recoveries occur in the first group. This split
uses activity at the earliest possible evidence time. Messages can be sent
later. No rule contacts someone during a meeting.

## 中文解读

用户没说要查这趟车。列车公告只说明两站中哪一站晚点，日历才说明去哪一站。
日历已确认时，三个对照都查了 512 次、联系了 110 次。能同时看到两条线索，
挽回了 110 趟有风险的行程，未打扰任何无须改签的人。只显示一条线索时，
各挽回 55 趟，另有 55 次误报。四种站点组合刻意保持对称，用来检查信息是否足够。

日历可能更正时，每个开局都运行原址不变和临时改址两种情况。
预先规定按 25% 改址加权。若确认后还余两拍就等待，否则按早发规则行动。
折算到 256 条路径，相对早发，误报少 11.5 次，少挽回 4.5 趟，安全完成多 7 条。
按开局重采样，差值为 2.73 个百分点，95% 区间为 [0.59, 4.69]。三种策略允许联系的上限相同，实际次数不同。

上表把改址占比从 0% 改到 100%。在这批模拟日程中，占比很低时早发更好，
占比超过 46% 时总等到确认的规则更好。真实用户的改址频率、被打断的感受和错过行程的代价仍须另行测量。
