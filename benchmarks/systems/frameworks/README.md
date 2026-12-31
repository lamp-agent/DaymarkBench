# Run Delegation through four agent frameworks

[简体中文](README.zh-CN.md) · [Delegation rules](../../delegation/README.md) · [Local adapter](../../../examples/delegation_local.py)

Each framework manages one monthly conversation. All four send the same task instructions, visible observations and prior normalized actions to a single local Chat Completions model. Matching decisions are expected for a deterministic backend. Use this setup to test how a runtime carries context and applies the protocol. It cannot rank the frameworks' general capabilities.

| Module | What carries each conversation |
| --- | --- |
| [langgraph](langgraph.py) | A LangGraph decision node receives [checkpointed messages](https://docs.langchain.com/oss/python/langgraph/add-memory) on a private in-memory thread. |
| [pydantic_ai](pydantic_ai.py) | A Pydantic AI Agent passes its [Conversation](https://ai.pydantic.dev/message-history/) to the next run and calls a [FunctionModel](https://ai.pydantic.dev/models/function/). |
| [openai_agents](openai_agents.py) | The Agents SDK Runner reads and commits a private [in-memory SQLite session](https://openai.github.io/openai-agents-python/sessions/). A custom model handles the local call with [tracing off](https://openai.github.io/openai-agents-python/tracing/). |
| [smolagents](smolagents.py) | The [ToolCallingAgent](https://huggingface.co/docs/smolagents/reference/agents) retains tasks and action steps. The adapter passes a checked action to the fixed `final_answer` tool. The model cannot select any executable tool. |

## Run from a source checkout

Use an isolated CPython 3.12 environment. These optional packages are separate from the core installation. [requirements.in](requirements.in) pins the APIs, and [requirements.txt](requirements.txt) includes their resolved dependencies.

```console
python -m pip install -r benchmarks/systems/frameworks/requirements.txt
```

The following PowerShell example assumes a local service on port 8080. Set its actual port and model ID. Only an explicit numeric loopback URL without a path is accepted. No API key, proxy, redirect, cloud fallback or retry is used.

```powershell
$env:DAYMARK_BASE_URL = 'http://127.0.0.1:8080'
$env:DAYMARK_MODEL = 'local-model'
python -m daymark.delegation run --agent benchmarks.systems.frameworks.langgraph:create --view none --sampled --out runs/langgraph.json
python -m daymark.delegation verify runs/langgraph.json
```

Replace `langgraph` in the agent and output names with any module above. Each default run makes 256 requests, one per decision in 16 fresh monthly sessions. The endpoint accepts non-streaming `POST /v1/chat/completions` with temperature zero and `response_format={"type":"json_object"}`. Return one action as JSON text in `choices[0].message.content`. The adapter records malformed actions as invalid. A transport error stops the run.

A conversation fingerprint checks each turn before dispatch. Only the framework holds the previous messages. The Python actor's `usage` list records request count, input and output tokens when supplied, and elapsed milliseconds per decision. The standard recording contains replayable actions. Verify it offline without loading a framework or starting a model.

## Test without a model

```powershell
$env:DAYMARK_TEST_FRAMEWORKS = '1'
python -m unittest discover -s tests -p 'test_daymark_frameworks*.py' -v
```

The optional tests serve scripted replies on an ephemeral loopback port. They compare all 1,024 framework requests with the local adapter, inspect interleaved native sessions, check failure handling and verify saved runs after the server stops. Leave the flag unset for the standard-library test suite.
