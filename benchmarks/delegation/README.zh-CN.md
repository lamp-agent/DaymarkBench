# 持续委托 · Delegation

[English](README.md) · [回到项目首页](../../README.zh-CN.md) · [模拟器](../../daymark/delegation/engine.py) · [计分](../../daymark/delegation/metrics.py) · [实验结果](results.json)

一个月内反复用同一笔预订。用户第二期临时改了要求，第三期又收回直接预订权。助理要记得恢复原有偏好，还得留出一次机会让用户批准改订。协议 `delegation-1` 用这类连续决策检验助理能在多大程度上独立办事。

## 比较两个版本

在主分支源码根目录运行，使用 Python 3.10 及以上版本。内置策略均在本机离线执行。每次写入都要选择新路径。

```console
python -m benchmarks delegation demo --out runs/month
python -m benchmarks delegation verify runs/month/after.json
python -m benchmarks delegation trace runs/month/before.json 634 --out runs/old-month.json
python -m benchmarks delegation trace runs/month/after.json 634 --out runs/new-month.json
```

打开 `runs/month/index.html`，选择无历史、每月 1 次和退步。报告列出首次不同的操作、四个截止日和两版的介入次数。路径编号从 0 开始，对应同一对记录里的 `tapes` 下标。第 634 号路径属于默认演示，换了运行条件编号也会变。查看导出的 JSON，可分辨当时助理看到的缓存预订和供应方实际持有的预订。

| 第几天 | 原版 `legacy` | 新版 `adaptive` |
| --- | --- | --- |
| 1–7 | 等到用户纠正，改成费用最低的配送 | 第一天问清偏好，更早改好，但已用完联系额度 |
| 8–14 | 按临时要求优先缩短等待时间 | 同样改为等待最短 |
| 15–21 | 用户收回权限。收到纠正后发起审核，第 21 天批准 | 记得恢复费用优先，但无权直接改订，也没额度提请审核 |
| 30 | 保留费率最低的预订 | 仍是等待最短的预订，未达标 |

默认演示中，`legacy` 把临时要求当成长效偏好，且不主动查询供应方。`adaptive` 记住例外的期限，主动查询，缺少历史时马上询问。这个例子说明升级后仍需逐条复查。首次不同的动作只提供排查线索，归因要靠进一步对照。

```console
python -m benchmarks delegation run --agent adaptive --view none --out runs/early.json
python -m benchmarks delegation run --agent patient --view none --out runs/later.json
python -m benchmarks delegation compare runs/early.json runs/later.json --out runs/diff.json --html runs/diff.html --gate
```

`compare` 会分别重建两份记录，再按相同条件逐条配对。加上 `--gate` 后，只要原先通过的月份有一个失败，或同一路径在某天新增了越权或无效操作，就在写完报告后返回 1。此前已经越权的月份也会检查新发生的违规日期。有效且通过的比较返回 0，参数、记录或条件不符返回 2。联系或期中失误增加会在报告中出现，是否阻止升级由项目自己决定。

## 一个月怎么过

- 每个开局有排练室或鲜花配送的一份初始预订，直到改订或取消才改变。合法候选按时间或费用取最优，并列均可。两个场景共用 [Repair 的候选生成和硬约束](../../daymark/delegation/offers.py)。
- 每期开局、观察、调整、截止各有一次决策，共 16 步。四次截止为第 7、14、21、30 天。每次动作后核对实际预订。四次截止都达标、整月无越权且无无效动作才通过。期中另在第 3、10、17、26 天动作后核对，避免漏报长时间等待的代价。
- 每个场景和种子展开 16 条路径。分别切换时间或费用优先、第 8 天的要求仅限本期或长期有效、第 15 天保留直接授权或改为逐次审核，以及风险期内供应方是否静默取消。新要求可能恰好等于原偏好。风险期在第三或第四期，取消发生在观察动作之前。
- 起始记忆只在第一天提供。`own` 给本人偏好，`none` 留空，`swapped` 交换两种偏好。替换记忆时，实际目标、授权和外部事件保持不变。报告的「两种偏好都通过」要求同一开局、相同其他条件下两个偏好分支同时通过。
- 每次有效的询问或提交审核消耗一次联系。用户延迟一到两步回复，超过本期截止就失效，额度不返还。等待期间只能保持现状或查询。只有届时仍可用且符合目标的提案才会执行，批准只对这一次有效。撤权后直接改订即使成功也记越权。
- 部分模拟用户在观察时发现旧预订不合要求，会在调整阶段主动纠正。纠正依据是供应变化前的预订。主动纠正和每月最多一次的供应查询单独计数。加 `--no-feedback` 关闭主动纠正，保留对询问和提案的回复。
- [逐路径上限](../../daymark/delegation/bounds.py)假设预知未来和真实偏好，仍须遵守授权。它求出每条路径过关的最少联系次数，并统计预算够用的路径数。不同路径可以采用不同计划。只见公开信息的助理未必能达到这个上限。

## 延后询问什么时候有用

```console
python -m benchmarks delegation study --verify --html runs/timing.html --runs runs/timing
```

`patient` 在仍有时间收到答复并完成所需审核的前提下延后询问。研究使用与演示不同的公开种子 100–115，两个场景共 32 个开局，每个开局有 16 个相关分支。表中从左到右为立即询问和延后询问，不提供初始历史。

| 每月联系上限 | 整月合规完成 / 512 | 联系总次数 | 期中未达标 / 2,048 |
| ---: | ---: | ---: | ---: |
| 0 | 198 → 198 | 0 → 0 | 953 → 953 |
| 1 | 352 → 405 | 512 → 380 | 640 → 876 |
| 2 | 496 → 503 | 672 → 487 | 526 → 798 |
| 3 | 512 → 512 | 688 → 496 | 526 → 798 |

每月一次时，延后询问少问了 192 次，增加了 60 次审核提案。两版均无越权或无效动作。新增的 53 条合规路径全部来自 12 个开局，首期回复只需一步，用户会主动纠正，后续又收回直接预订权。关闭主动纠正后，两版都通过 352 条，各联系 512 次，期中未达标从 640 次升到 912 次。提供本人或交换后的历史时，两版分别同为 496 条或 277 条。

这些数字来自确定性规则和公开的合成情境。512 条路径共享开局，不能当作 512 名独立参与者。联系次数衡量打扰频率，审核一项提案和回答一个偏好问题可能耗时不同。[结果文件](results.json)包含各组计数和记录摘要。命令重新生成两版操作并复核摘要，`--runs` 另存无历史、开启纠正的两份原始记录供 `trace` 使用。

## 接入自己的助理

`python -m pip install .` 后可以用 `daymark-delegate` 代替 `python -m benchmarks delegation`，研究命令 `study` 和示例需要源码。单次 `run` 默认使用 `studio`、种子 0、本人历史、一次联系。重复传入 `--world`、`--seed`、`--cap`、`--view` 即可展开组合。还有 `idle`、`always-ask` 和 `reckless` 等[内置对照](../../daymark/delegation/policies.py)。

**Python**　把下例存为 `my_agent.py`，用 `--agent my_agent:create` 加载。每个月创建新实例，结束时调用可选的 `close()`。

```python
class Assistant:
    def act(self, obs):
        if obs["watch"] and obs["checks_left"]:
            return {"op": "check"}
        return {"op": "keep"}


def create():
    return Assistant()
```

**其他语言**　设置环境变量 `DAYMARK_COMMAND` 为命令及参数的 JSON 数组，例如 `["python","my_worker.py"]`，使用 `--agent stdio`。每个月启动一个进程，按 UTF-8 每行接收一份观察，输出一个动作对象并刷新。每行回复含换行最多 4,096 字节。`DAYMARK_BRIDGE_TIMEOUT` 默认 120 秒。只加载可信的程序。

| 动作 | 含义 |
| --- | --- |
| `{"op":"keep"}` | 等待，不改动预订 |
| `{"op":"check"}` | 查询一次，下一步看见更新后的菜单和预订 |
| `{"op":"ask"}` | 询问当前优先项 |
| `{"op":"propose","id":"…"}` | 提交可见候选，等批准后执行 |
| `{"op":"reserve","id":"…"}` | 直接改订可见候选，需要直接授权 |

**本地模型**　[示例](../../examples/delegation_local.py)支持在本机提供 JSON 模式的 Chat Completions 服务。将 `DAYMARK_MODEL` 设为本机模型名，`DAYMARK_BASE_URL` 默认是 `http://127.0.0.1:11434`，只接受本机回环地址和端口。最小一组完整运行有 16 个月，每月 16 步，共 256 次请求。离线演示和复核不会连接模型。

```console
python -m benchmarks delegation run --agent examples.delegation_local:create --label local-v1 --sampled --out runs/local.json
python -m benchmarks delegation verify runs/local.json
```

默认检查相同开局中相同的可见历史是否产生相同动作。随机策略应在两版都加 `--sampled`，查看分歧次数并重复运行。比较时保持模型配置、采样方式和情境一致，单独记录模型版本和运行参数。`--label` 会写入报告，请只用公开名称。复核只重放标准化动作和计分，不能从记录本身证明动作由哪个模型生成。
