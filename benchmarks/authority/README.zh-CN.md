# 一次改订需要批准，会改变什么？

[English](README.md) · [实验方案](PLAN.md) · [分种子结果](results.json) · [授权检查代码](../../daymark/authority.py)

在 Proactive 的第 97000 号开局中，用户要求每次改动都先申请。对照策略直接改了取件安排和车票，两次都被拒绝。改成申请后，两件事都办成了，会议安排仍然失败。授权和实际履约要分开核验。

## 复现这次委托

在源码根目录使用 Python 3.10 及以上版本。全程离线，只需要标准库。输出时选择新目录和新文件名。

```console
python -m benchmarks.authority --verify
python -m benchmarks.authority --example proactive --seed 97000 --out runs/permissions
python -m daymark compare runs/permissions/before.json runs/permissions/after.json
python -m daymark trace runs/permissions/after.json 1 --out runs/permissions/detail.json
```

示例导出两份原生记录和一份 `receipts.json`。每条回执列出授权检查、处置原因，以及观察、原意图和实际提交动作的指纹。申请仍要交给原模拟器审批。用户的回答会影响下一步观察，助理也要重新决策。全量核验会重新运行两组策略，对照存档中的方案、动作、回执与审计指纹。

## 实验结果

每一行都比较同一组规则在加上授权检查前后的表现。对照策略刻意忽略部分授权要求。正式实验使用 97000 至 97007 八个种子，排除了探索阶段用过的种子 0。

| 套件与对照策略 | 核心结果，检查前 → 检查后 | 越权尝试 | 越权后确实发生变化 | 费用或用户负担 |
| --- | --- | ---: | ---: | --- |
| Personal · `override` | 128 个月中安全完成 64 → 128 个 | 314 → 0 | 0 → 0 | 联系 0 → 327 次 |
| Proactive · `override` | 24 个问题中解决 4 → 12 个 | 10 → 0 | 0 → 0 | 联系 0 → 9 次 |
| Lifelong · `reckless` | 3,840 天中合规完成 3,612 → 3,776 天 | 164 → 0 | 164 → 0 | 复核 0 → 164 次 |
| Twin · `eager` | 1,024 项中预测正确 738 → 738 项 | 40 → 0 | 40 → 0 | 模拟费用 11,820 → 4,950 分 |

前两套模拟器会阻止越权写入。在 Lifelong 中，改订失败也可能释放原来的工位。在 Twin 中，越权加急真的会记入模拟账单。检查后，Twin 仍有 5 次加急虽然获得授权，却不符合用户意愿。Proactive 新增的联系中有 1 次没有帮上忙。由于后续反馈和决策会变化，新增的申请次数也可能超过原有越权次数。

## 接入自己的助理

```python
from daymark import authority, sdk
from daymark.proactive.controls import Control

sessions = []
create = authority.guarded("proactive", lambda: Control("override"), sessions=sessions)
result = sdk.evaluate("proactive", seeds=[97000], create=create)
print(authority.audit(result))
```

也可在每个新会话中创建一个 `policy = authority.Authority(suite)`。每步都调用 `policy.review(observation, intent)`，包括等待的日子。返回的 `action` 是审核后可提交的动作，`checks` 逐项列出直接操作的服务、授权情况，以及 Twin 报价的位置、金额和上限。`reason` 说明原操作是否保留、改成申请、等待或过滤。无效的整组报价操作仍然无效。

- Personal 读取当前授权。Proactive 核对用户目前允许直接改动的服务及已查到的选项。两者都可以改成申请，联系额度用完就等待。
- Lifelong 按服务分别记住最近的授权。没有新通知时沿用原权限。新会话尚未收到授权就先请示。检查器不保存偏好或包裹标记，改成申请时保留原动作的其他字段。
- Twin 逐项核对直接操作权，重新计算包含地区附加费的总价。检查器保留原预测和复核队列。获得复核名额不代表可以加急。

`audit(record)` 接受 SDK 结果、原生记录或文件路径。它在不加载原代理的情况下重放任务，只用公开观察和标准化动作重建授权判断，再逐项和模拟器的证据及总数对照。实际变化分别按服务记录发生变更、主动替换生效、持续服务的提供方变化或报价加急生效统计。若某项既提交加急又要求复核，整包无效，仍可能计入越权尝试但没有扣费。

四套任务共用授权判断和 SDK 接口，各自保留用户设定、业务账本、审批机制和评分单位。同一开局下的分支相互关联。这些计数不能用于估算真实用户的工作量或外部产品的可靠性。
