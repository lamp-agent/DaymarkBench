# Carrying a month of state across turns

[Compare six recorded conversations](RESULTS.md) · [Study files](records/)

[中文](README.zh-CN.md) · [Locked design](../panel/EXTENSIONS.md) · [OpenClaw](openclaw/README.md) · [Python frameworks](frameworks/README.md)

Does switching the runtime change the conversation the assistant sees? Start one isolated session for each of 16 branches of the same studio booking. A turn includes the assistant's instructions, observations so far and prior actions. The bridge checks every request against that transcript, then passes it to a local Ollama server. It accepts one request per decision. A local model only sees public observations. No real accounts, plugins or external tools are connected.

The comparison uses a Python reference, OpenClaw Agent Core, LangGraph, Pydantic AI, OpenAI Agents SDK and smolagents. The adapters use a common action interface, which removes many differences between the products. Results concern these particular session implementations. They do not estimate the capabilities of deployed assistants.

## Run on your machine

For live inference use a checkout, an isolated Python 3.12 environment with the [pinned requirements](frameworks/requirements.txt), and the [pinned OpenClaw runtime](openclaw/README.md). Install the checkpoint named in the [experiment](../panel/PLAN.md) in a local Ollama instance. The collector verifies its digest. Use a new output path. The following example collects one of the six runtimes.

```console
python -m benchmarks.systems.study --collect python --sessions runs/months/python --out runs/runtimes/python.json
python -m benchmarks.systems.study --unpack runs/runtimes/python.json --out runs/python-run.json
python -m daymark.delegation verify runs/python-run.json
```

Use `openclaw`, `langgraph`, `pydantic_ai`, `openai_agents` and `smolagents` for the other five runs, changing the two output paths each time. The adapter, model settings, prompt and dependency declarations are bound to each session directory. To recover an interrupted run, keep its paths and add `--resume`. This replays completed months. An interrupted month starts again. After all six runs, use `python -m benchmarks.systems.study --summarize --records runs/runtimes --out runs/sessions.json`.

Offline verification reconstructs inputs, actions and scores from the recordings. It does not call a model or install a runtime. It cannot attest to who created a file. The reported request and token counts cover retained sessions. The inner timing includes the local request and, depending on the adapter, framework overhead. The wall clock covers the decision method, including lazy initialization. Setup outside that method and failed attempts are excluded. Compare the action traces before interpreting scores.

## Checkpoint any Delegation agent

```console
daymark batch run --agent patient --revision example-1 --world studio --seed 200 --repeats 2 --out runs/batch
daymark batch verify runs/batch
```

Replace `patient` with a trusted Python factory. Use a public revision label for the exact code and model configuration. Add `--sampled` for a stochastic agent. The plan, paired run files, usage tables and index are portable. Keep the checkpoint cache local. Missing usage is reported as unknown. A simulation action is an attempt, and a failed action may never reach a service.
