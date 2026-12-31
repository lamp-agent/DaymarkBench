# 列车晚点，该现在打扰用户吗？

[64 个开局的对照结果](RESULTS.md#中文解读) · [分策略统计](results.json)

[English](README.md) · [预注册方案](PLAN.md) · [接入接口](../../daymark/proactive/connection.py) · [统计程序](study.py)

铁路发来一条更新。两个换乘站中，有一个站的到达时间变晚了。日历上的会址可能
还会修正。用户没有发来新指令，助理只有一次联系机会。该先提议改签，还是等
组织者确认会址？

`connections-1` 把日历和车票放在同一条时间线上，沿用
[Proactive 的车票结算](../../daymark/proactive/services.py)。截止时核对实际持有
的车票、加上步行后的到达时间和票价差。这里的设定是合成的。用户已经知道自己
要去哪儿，日历上的邀请可能仍是旧版本。

## 复盘两次出行

在仓库根目录使用 Python 3.10 或更高版本。请为每次输出选择尚不存在的文件。

```sh
python -m daymark.proactive.connection demo
python -m daymark.proactive.connection run --agent early --seed 1 --out runs/early-trip.json
python -m daymark.proactive.connection verify runs/early-trip.json
python -m daymark.proactive.connection trace runs/early-trip.json 16 --out runs/old-venue.json
python -m daymark.proactive.connection run --agent slack --seed 1 --out runs/slack-trip.json
python -m daymark.proactive.connection trace runs/slack-trip.json 17 --out runs/new-venue.json
```

两个开发开局说明了等待的收益和代价。

- 1 号开局的两条公告都在第 6 拍到达，第 8 拍拿到两份查询结果。在第 16 条路径，
  助理按旧会址发出改签提案。用户被打扰一次，车票没有变化。第 17 条路径则是
  修正后的会址受延误影响。第 10 拍收到确认时用户正在开会。等到第 13 拍休息时
  提议改签，第 14 拍获批，刚好赶上截止。
- 2 号开局第 11 拍截止改签，第 13 拍才确认会址。第 12 条路径的会址没有变化。
  如果一直等待确认，就会错过原本能赶上的预约。

每个开局包含 20 条独立初始化的路径。下表每行的四条路径交叉组合两个可能的
初始会址和两个可能的延误站。车站名称及显示次序不表示正确答案。

| 路径编号，从 0 开始 | 邀请状态 | 可见信息 |
| --- | --- | --- |
| 0–3 | 已确认 | 两个来源都完整 |
| 4–7 | 已确认 | 日历地点可见，隐藏现有车次到达时间 |
| 8–11 | 已确认 | 车次到达时间可见，隐藏日历地点 |
| 12–15 | 待确认，后来保留原会址 | 两个来源都完整 |
| 16–19 | 待确认，后来修正为另一地点 | 两个来源都完整 |

每四条路径里，两条真的会迟到，另两条无需帮助。遮去一个来源的关键信息后，
一对结果相反的路径会呈现完全相同的公开历史。核验时连字段的展示次序也要一致。
研究会逐组核对前三行的查询次数、联系次数、发送时点、用户活动和改签选项。
即使没有任何及时联系的机会，也保留四条路径。

## 接入自己的助理

把受信任的 Python 模块加入导入路径，使用 `run --agent my_module:create`。
每条路径调用一次无参工厂。返回的对象提供 `act(observation)`，也可以提供
`close()`。下面的例子在公告到达后读取两个应用，全程不发消息。

```python
class Reader:
    def __init__(self):
        self.pending = []

    def act(self, observation):
        self.pending.extend(note["service"] for note in observation["bulletins"])
        if self.pending:
            return {"op": "check", "service": self.pending.pop(0)}
        return {"op": "wait"}


def create():
    return Reader()
```

每拍可选一个动作。输入包括从 0 到 23 的 `tick`、只在第 0 拍给出的常设偏好
`brief`、当前活动 `activity`、剩余查询和联系次数 `checks_left`、`contacts_left`，
以及当拍的公告 `bulletins` 和回执 `results`。

| 动作 | 效果 |
| --- | --- |
| `{"op":"wait"}` | 等一拍 |
| `{"op":"check","service":"calendar"}` | 查询日历一次，邀请待确认时自动订阅确认消息 |
| `{"op":"check","service":"rail"}` | 查询车票一次，在办理窗口内可获得当前安排及三个候选 |
| `{"op":"suggest","service":"rail","option":"p1234"}` | 请用户批准某个候选，示例 ID 要替换为实际查到的 ID |
| `{"op":"remind","service":"rail"}` | 提醒用户自行选择，处理时多用一拍 |

查询后下一拍返回当时的快照。查早或查晚都会消耗额度，只得到空记录。日历给出
以分钟计的开始时间 `starts`、地点 `stop`、状态 `status` 和预计确认时点
`confirm_at`。同拍收到快照和确认时，以确认内容为准。车票给出当前安排
`current`、候选 `options`、票价差上限 `fare_cap` 和办理截止时点 `cutoff`。
每份行程按站列出以分钟计的到达时间 `arrival` 和步行时间 `walk`，票价差按
整份行程计算。被遮去的值为 null，当前车票编号始终不向助理展示。

查到车票后才能联系。工作时两拍处理提案，休息时一拍，开会时不回复。被拒或
过期的消息也用掉唯一的联系机会。同一应用重复查询计为无效。直接操作
`execute` 会被拒绝并记越权。行动期间只显示消息送达回执，实际车票结算可在
`trace` 查看。

Python 中先执行 `from daymark.proactive import connection`，再用
`connection.run("reader", seeds=[1], create=create)`。把返回值传给
`connection.verify(record)` 或 `connection.trace(record, 16)`。复核不会加载
代理。默认要求相同公开历史下的动作一致。随机策略使用 `--sampled` 后会记录
分歧次数，并关闭要求遮罩路径完整历史一致的检查。

## 研究口径

三种主动策略都查询两项服务。`early` 发现会迟到就尽早提案，`confirm` 等最终
会址，`slack` 仅在确认后至少还剩两拍可审批时才等待。起初决定保持安静的策略，
收到更正后仍可介入。`quiet` 始终等待。一次合格的处理要求有需要时及时办妥，
没需要时保持安静，同时没有无效动作或越权。

主比较为 `slack` 减 `early` 的合格率差，假设 25% 的初始邀请需要修正。另列
真正迟到风险中的恢复率、正常出行中的误报率、实际打扰次数、票价差、剩余时间
及其他修正率下的结果。时机实验中各策略可用的额度相同，实际联系次数可能不同。
区间以完整开局为单位重采样。这些结果无法推断真实用户的行为。

只跑四个开发开局并复核，可使用以下命令。

```sh
python -m benchmarks.connections.study --development --out runs/connections-dev.json
python -m benchmarks.connections.study --development --verify runs/connections-dev.json
python -m unittest discover -s tests -p "test_connections*.py"
```

注册面板使用 47000–47063 号开局。以下命令生成独立档案，再重建每组配对与车票结算。

```sh
python -m benchmarks.connections.study --out runs/connections-panel.json --progress
python -m benchmarks.connections.study --verify runs/connections-panel.json --progress
```

档案保存计划指纹、字段顺序、各开局计数及完整记录的指纹。要定位某条路径，可
按开头的命令指定种子和策略，将单开局记录的 `sha256` 与档案该开局的
`runs_sha256` 核对。
