# Tool use across a month of bookings

[简体中文](README.zh-CN.md) · [Compare outcomes](RESULTS.md) · [Delegation](../delegation/README.md) · [Matched session study](../systems/README.md) · [Source and dependency fingerprints](frozen.json)

A room looks right in the calendar but the supplier may have dropped it. If the assistant spends its one chance to contact the user before checking the supplier, it may have no way to approve a replacement. These five workflows handle that decision with different memory, tool selection and approval rules.

## What each workflow does

| CLI name | Persistent state within one month | How the workflow handles an action |
| --- | --- | --- |
| [langgraph](langgraph.py) | A graph checkpoint stores the standing priority, temporary exception, authority and last inventory check. | Conditional edges route the risk window to a separate inspection. A tool prices feasible offers, and a second tool prevents changing to a worse or equivalent booking. |
| [pydantic_ai](pydantic_ai.py) | A typed contract folds corrections and exceptions from a Pydantic AI Conversation. | A read tool prepares candidates. The SDK defers every write, resumes after the local review and stages only an approved change. |
| [openai_agents](openai_agents.py) | The Agents SDK Runner loads public signals and prior tool results from a private in-memory SQLite session. | The model can choose from the full menu. Input guardrails check authorization, feasibility, duplicate requests and the remaining reply window before a tool runs. |
| [smolagents](smolagents.py) | A ToolCallingAgent reads the previous inspection and action receipts from AgentMemory. | It inspects offers, chooses a monitoring or authorization tool and returns its reviewed intent. It protects the contact budget before the supplier check. |
| [openclaw](openclaw/README.md) | An isolated Agent Core process recovers prior receipts and requests from the SDK transcript. | Recall and quote tools run first. A blocked direct change can become a proposal for the same item if the user can still respond. |

The simulator alone applies the final action. Adapters receive a fresh copy of each public observation. A proposal requires the simulator’s user approval even after passing a local check. Model output is a letter indexing the current action list. It cannot supply code, a tool name, a file path or a new item ID. Invalid and truncated replies yield a wait. A provider outage interrupts collection.

## Verify a record offline

Use a source checkout with Python 3.10 or newer. Give the path of a collected `record.json` or its parent directory. Use an unused filename for exports.

```console
python -m benchmarks.workflows verify runs/graph
python -m benchmarks.workflows verify runs/graph --out runs/months.json
python -m daymark.delegation trace runs/months.json 11 --out runs/branch-11.json
python -m benchmarks.crosscheck runs/months.json --index 11 --trace runs/branch-11.json
```

The standard-library verifier checks the frozen sources, settings, session boundaries, observations, reconstructed requests, normalized replies, usage and reviewed actions. It rebuilds the booking ledger and checks it with a second implementation. Add `--native` to rerun the installed workflow with the archived choices and compare its memory, candidate list, tool trace, review and final action at each step. Neither verification mode contacts a model. Only native replay checks that the SDK produced the recorded intermediate results.

## Run locally

For the four Python workflows, use a fresh CPython 3.12 environment and the [pinned SDK packages](../systems/frameworks/requirements.txt). For OpenClaw, follow the [isolated installation](../systems/openclaw/README.md) with Node.js 26.15.1 and OpenClaw 2026.12.20. Installation needs the dependency packages. The optional tests use simulated provider replies.

```sh
python -m pip install -r benchmarks/systems/frameworks/requirements.txt
DAYMARK_TEST_FRAMEWORKS=1 python -m unittest discover -s tests -p 'test_agent_workflows*.py'
```

Collection uses an already running Ollama instance on `127.0.0.1:11434` with the [pinned Qwen checkpoint](../panel/identity.py). The server version, checkpoint digest and generation settings accompany every record. Use a new directory to start. After an interruption, repeat the command with `--resume`. It validates complete monthly checkpoints and starts the interrupted month again.

```console
python -m benchmarks.workflows collect langgraph runs/graph
python -m benchmarks.workflows verify runs/graph --native
```

The portable artifact is `record.json`. Every step stores the workflow context, candidates, selected letter or failure code, reviewed intent, tool names, token counts and elapsed times. SHA-256 covers the public observation, canonical request and normalized model receipt. Timing measures local provider latency and time inside the decision wrapper. It excludes setup outside that wrapper. The fingerprints help detect drift. They cannot authenticate hardware, elapsed time or what a provider actually executed.

## Interpretation

All workflows use `studio`, seed 200, the correct history, feedback and one monthly contact. The 16 branches share an opening and some prefixes. Each fresh session has 16 decisions. Collection makes 256 calls, one per decision, including steps with only one available choice. Additional SDK routing and checks are deterministic local operations. The server uses temperature 0, seed 0, thinking disabled, an 8,192-token context and at most 32 generated tokens.

These are Daymark implementations on five runtimes. Prompts, candidate menus and review policies vary together. Results describe those complete workflows on one synthetic opening. They cannot isolate a framework effect, rank commercial products or predict performance in another domain.
