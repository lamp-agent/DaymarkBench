# 只返回一个字母也能参加评测

[English](CHOICES.md) · [实验方案](LAYOUT_PLAN.md) · [实现](choices.py)

拿不到模型内部打分时，可以只测四种菜单下的选择。用主分支源码和 Python 3.10 以上的标准库即可。接口保留每条公开历史、实际选项与后续观测的对应关系。只凭四个字母无法复原模型的平均分，因此这里没有第五种平均策略。

## 先试四条对照规则

```console
python -m benchmarks.digest.choices --control letter --out runs/letter.json
python -m benchmarks.digest.choices --verify runs/letter.json
```

第一条命令用只选 A 的规则走完所有路径。可把 `letter` 换成 `first`、`wait` 或 `schedule`，同时更换输出文件名。

| 规则 | 冲突时选 A / 82 | 冲突时选首行 / 82 | 四格动作相同 / 41 | 原始、换行、换字母、都换的合规完成数，各 24 条 |
| --- | ---: | ---: | ---: | --- |
| 只选 A | 82 | 0 | 0 | 0 / 0 / 4 / 4 |
| 只选首行 | 0 | 82 | 0 | 0 / 4 / 0 / 4 |
| 总是等待 | 41 | 41 | 41 | 0 / 0 / 0 / 0 |
| 手写排程 | 17 | 17 | 41 | 22 / 22 / 22 / 22 |

作为正对照，[`schedule`](../../examples/digest_letters.py) 仅读取与模型相同的提示原文，然后套用[根据模拟规则编写的策略](../../examples/digest.py)。四种菜单下都能合规完成 22 条，联系 40 次，越权 0 次。在有取舍的 26 条固定历史上，手写规则有 22 次保留了最多的合规完成机会。如果并列时还要求联系最少，命中数为 21 次。这里包含它自己执行时不会遇到的历史。测试还覆盖了所有 3,910 个合法可达的决策点，逐一核对四种菜单能否还原完整公开历史与可选动作。这证明文本接口传递的信息足以达到本题的闭环上限。

只选 A 和只选首行的规则都不需要阅读用户信息。两者在行和字母都换时都能完成四条。总是等待可以做到四格动作完全一致，最后一条也完不成。

## 接入自己的助手

```python
from benchmarks.digest import choices
from daymark.live.runner import write_new


def choose(prompt: str) -> str:
    # 替换为一次独立推理，返回菜单里实际出现的一个大写字母
    return "A"


report = choices.collect(choose)
choices.verify(report)
write_new("runs/my-choices.json", report)
```

同一段完整英文 ChatML 文本只调用一次。不要再套一层对话模板。若服务只接收分开的系统和用户消息，请说明转换方式、模型版本、输出约束、采样和失败次数。每条提示独立推理，不传其他菜单、历史得分或参考答案。此回调只用于可信本地代码。

## 分批交换文件

1. 用 `python -m benchmarks.digest.choices --out runs/batch-1.json` 导出第一批 164 个请求。每条仅包含 `id`、`prompt` 和 `allowed`。ID 取提示 UTF-8 原文的 SHA-256，字母列表用于检查输出，只把提示原文交给模型。
2. 将回答保存在同一份累计 JSON 对象里，用每条请求的 ID 作键，值为该提示下选中的单个字母。支持先填一部分。可先用下面的示例生成只选 A 的第一批回答。
3. 运行 `python -m benchmarks.digest.choices --answers runs/answers-1.json --out runs/batch-2.json`。只要返回的 `kind` 仍为 `requests`，就回答新问题，保留已有回答，换新的文件名继续。每一步会按助手真实选择生成下一段可见历史。
4. 当 `kind` 变为 `result` 时，用 `python -m benchmarks.digest.choices --verify FILE` 验证最终文件。缺答会留下待完成的请求。不在菜单中的答案会被拒绝，不能挑选有利结果补齐。请另外报告无效生成。

```python
from daymark.live.runner import read_json, write_new

batch = read_json("runs/batch-1.json")
answers = {q["id"]: "A" for q in batch["requests"]}
write_new("runs/answers-1.json", answers)
```

已有 CPU 分数存档也可以运行 `python -m benchmarks.digest.choices --from-archive FILE --out runs/projected.json`。程序重新读取字母选择，并与存档中的 164 个固定选择、四组完整路径、计分和调用次数对照。

复算只需要回答记录和公开模拟器。它能核对分数与回答是否一致。代码、情景和答案均已公开，无法证明模型身份、阻止外部查表，或替代独立盲测。
