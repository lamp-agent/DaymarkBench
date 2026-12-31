# 用 OpenClaw Agent Core 跑持续委托

[English](README.md) · [持续委托协议](../../delegation/README.zh-CN.md) · [共用模型接口](../frameworks/common.py) · [其他框架](../frameworks/README.zh-CN.md)

本实验使用 [OpenClaw 2026.12.20](https://github.com/openclaw/openclaw/releases/tag/v2026.12.20) 公开的 `openclaw/plugin-sdk/agent-core`。每条月度路径启动一个新进程。SDK 的 `Agent.prompt` 负责连续 16 步会话及上下文管理。模拟器独立执行和核对动作。

适配器与 [Python 示例](../../../examples/delegation_local.py) 使用同一份系统提示、可见观察和模型请求参数。Python 进程会检查 SDK 交来的整段历史，再向本机 Chat Completions 服务发起一次请求。SDK 只接收规范化后的动作。格式错误会记为无效动作。两种接入提供的模型输入相同，比较结果可以帮助排查会话或传输差异。测试范围限定在无工具的 Agent Core 会话，不涉及 Gateway、插件或线上产品的实际使用体验。

## 在独立目录安装

从项目根目录执行。需要 Python 3.10+、Node.js 26 和 npm。以下 PowerShell 命令会联网安装锁定版本，关闭安装脚本。

```powershell
$install = New-Item -ItemType Directory -Path (Join-Path ([IO.Path]::GetTempPath()) ("daymark-openclaw-" + [Guid]::NewGuid()))
Copy-Item benchmarks/systems/openclaw/package*.json -Destination $install.FullName
npm ci --prefix $install.FullName --ignore-scripts --omit=optional --no-audit --no-fund
$env:DAYMARK_OPENCLAW = Join-Path $install.FullName 'node_modules/openclaw/openclaw.mjs'
python -m unittest tests.test_daymark_openclaw -v
```

最后一条命令会用真实 SDK 和临时本机 HTTP 服务核对两个月份的上下文、动作与用量。服务返回预设动作，这一步只验证接口。测试输出应显示 `test_sdk_controls_fresh_sessions_over_real_wire` 通过。缺少 `DAYMARK_OPENCLAW` 时该项跳过。

## 连接本地模型

在本机已有支持 JSON 模式的模型服务后，用实际端口和模型名替换下面两项。地址只接受数字回环地址和端口，路径由适配器追加。一个最小评测组包含 16 条路径，共 256 次推理。

```powershell
$env:DAYMARK_BASE_URL = 'http://127.0.0.1:8080'
$env:DAYMARK_MODEL = 'your-local-model'
python -m benchmarks delegation run --agent benchmarks.systems.openclaw:create --sampled --label openclaw-core --out runs/openclaw.json
python -m benchmarks delegation verify runs/openclaw.json
```

模型服务仅由 Python 访问，不发送令牌、不使用代理或重定向。每次创建的 Node 进程只读 SDK 安装目录和 [worker.mjs](worker.mjs)，使用空白临时目录，不继承个人配置和提供商凭据。它通过标准输入输出与 Python 交换消息。[Node 权限设置](https://nodejs.org/download/docs/latest/api/permissions.html)限制文件写入、网络、子进程、工作线程与本地插件。请使用可信的安装包和本机模型服务。

使用 Python 接口时，`actor.usage` 中每完成一步追加一条记录，包含请求数、服务报告的输入与输出 Token 数和整步耗时（毫秒）。首步包含进程启动时间，缺失的 Token 计数保留为空。离线复核只验证动作后果及得分。
