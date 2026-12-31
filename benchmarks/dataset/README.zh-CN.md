# DaymarkBench 公开样本

[English](README.md) · [英文数据卡与读取示例](card.md)

在项目根目录运行以下命令即可生成可直接上传到 Hugging Face 的数据目录。导出器只用 Python 3.10 及以上版本的标准库，离线运行，无需账号、模型或外部数据。

```sh
python -m benchmarks.dataset --out daymark-public
python -m benchmarks.dataset --verify daymark-public
```

请选择尚不存在的输出目录。第一条命令会生成并校验整个目录，第二条命令会在内存中重新生成同一版本，逐个比较目录结构和文件内容。请在添加仓库元数据或本地缓存前核验干净的导出目录。两条命令都会输出数据版本、总行数和数据指纹。

进入输出目录后，即可运行[读取示例](card.md#read-a-row)。Hugging Face 示例已用 `datasets==5.2.0` 和 `pyarrow==27.0.0` 在本地验证，直接读取 JSON Lines 则只需 Python。

## 1.9.0 版

导出目录含英文数据卡 `README.md`、MIT 许可证 `LICENSE`、校验清单 `manifest.json`，以及 `data/<suite>/` 下共 8 个 UTF-8 JSON Lines 文件。可以分别加载四个套件，或通过 `default` 一次加载全部 96 条样本。各文件都有相同的六个字符串字段，详见[字段说明](card.md#fields)。

| 套件 | 开发集种子 `validation` | 公开测试集种子 `test` |
| --- | --- | --- |
| Personal Delegation | 191000–191007 | 191100–191115 |
| Proactive | 192000–192007 | 192100–192115 |
| Lifelong | 193000–193007 | 193100–193115 |
| Twin | 194000–194007 | 194100–194115 |

每个种子只生成一条样本。三个连续任务套件只记录传给代理的观察，Twin 使用运行时相同的公开观察生成函数。文件内按内容标识排序。数据指纹的计算方法是先求各数据文件的 SHA-256，再把路径与摘要的映射按键排序，编码为紧凑 JSON 后计算 SHA-256。

开发集和测试集均公开，适合检查输入适配与历史上下文。历史动作固定，无法单凭这些样本给完整任务打分。完整评测须运行模拟器，让代理的操作影响后续状态。Twin 的历史选择和当前报价均为虚构，不能据此判断对真实个人的预测能力或代理权限。
