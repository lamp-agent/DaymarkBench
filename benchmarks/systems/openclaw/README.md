# OpenClaw Agent Core on Delegation

[简体中文](README.zh-CN.md) · [Delegation protocol](../../delegation/README.md) · [Shared model transport](../frameworks/common.py) · [Other framework sessions](../frameworks/README.md)

This adapter uses the public `openclaw/plugin-sdk/agent-core` export in [OpenClaw 2026.12.20](https://github.com/openclaw/openclaw/releases/tag/v2026.12.20). A fresh process owns each monthly session. The SDK's `Agent.prompt` manages its 16-turn history. The simulator executes and scores each decision independently.

The [Python reference](../../../examples/delegation_local.py) and the SDK use the same system prompt, observations and model settings. A Python transport checks the full SDK transcript before sending each request to a local Chat Completions endpoint. Only normalized actions return to the SDK. Invalid actions stay invalid. Matching the model inputs makes this a test of session and transport behavior. It covers a tool-free Agent Core session and makes no claim about Gateway, plugins or live deployments.

## Install into a fresh directory

Use Python 3.10+, Node.js 26 and npm from the repository root. Installation requires network access. This example uses the lock file and disables lifecycle scripts.

```sh
install_dir=$(mktemp -d)
cp benchmarks/systems/openclaw/package*.json "$install_dir/"
npm ci --prefix "$install_dir" --ignore-scripts --omit=optional --no-audit --no-fund
export DAYMARK_OPENCLAW="$install_dir/node_modules/openclaw/openclaw.mjs"
python -m unittest tests.test_daymark_openclaw -v
```

The optional `test_sdk_controls_fresh_sessions_over_real_wire` should pass. It checks two fresh sessions, action normalization, request contents and usage counters using the pinned SDK and an HTTP fixture on loopback. Fixed replies exercise the transport only. This test skips if `DAYMARK_OPENCLAW` is unset. See the [PowerShell instructions](README.zh-CN.md) for Windows.

## Connect your local model

Use the port and ID of a local model service with JSON mode. Give the numeric loopback address and port only. The adapter appends `/v1/chat/completions`. The minimum panel runs 16 monthly sessions and makes 256 model calls.

```sh
export DAYMARK_BASE_URL=http://127.0.0.1:8080
export DAYMARK_MODEL=your-local-model
python -m benchmarks delegation run --agent benchmarks.systems.openclaw:create --sampled --label openclaw-core --out runs/openclaw.json
python -m benchmarks delegation verify runs/openclaw.json
```

Only the Python transport accesses the model. It sends no credentials, ignores proxies and refuses redirects. Each Node process reads the installed dependencies and [worker.mjs](worker.mjs) with an empty temporary home. It inherits no personal profile or provider credentials and uses only stdio to communicate with Python. [Node permissions](https://nodejs.org/download/docs/latest/api/permissions.html) restrict file writes, network access, subprocesses, worker threads and native addons. Use a trusted installation and a trusted local server.

In Python, each completed turn appends a record to `actor.usage`. It includes request count, provider-reported input and output tokens, and elapsed milliseconds including startup on the first turn. Missing token counts stay null. Offline replay checks the decisions and outcomes independently of timing.
