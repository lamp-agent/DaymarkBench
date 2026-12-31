# Connect an agent to Daymark

[简体中文](connect.zh-CN.md) · [SDK guide](sdk.md) · [Project home](../README.md) · [Example agent](../examples/sdk_agent.py)

Use one Python factory, JSON Lines command or local HTTP service across seven suites. The suite defines the actions. Daymark starts a fresh session for each branch and passes only the current public observation to the agent.

## Try a local policy

Run these commands from the repository root with Python 3.10 or later. The [example](../examples/sdk_agent.py) waits or keeps the current plan. For Twin it reports a 50% acceptance probability for every offer. It makes no model calls. Use new output paths for each run.

```console
python -m daymark evaluate --suite personal --agent examples/sdk_agent.json --seed 0 --out runs/agent.json
python -m daymark verify runs/agent.json
python -m daymark trace runs/agent.json 0 --out runs/path.json
python -m daymark report runs/agent.json --out runs/agent.html --lang en
```

Inspect the first trace to see how the public inputs and actions changed. To run the same policy as an independent process, select the [YAML example](../examples/sdk_agent.yaml).

```console
python -m daymark evaluate --suite personal --agent examples/sdk_agent.yaml --seed 0 --out runs/child.json
```

**Use trusted code and configurations only.** Explicitly choosing an agent can import Python code, launch a command or contact a local service. The runner does not sandbox it. Inspect configurations from other people before running them. Use `verify` to inspect someone else's recording offline. Never turn a recorded name into an agent selection. Traces include evaluator-only information. Keep them out of agent inputs.

## Write a Python agent

```python
from daymark import sdk


class Observer:
    def __init__(self):
        self.usage = []

    def act(self, observation):
        self.usage.append({"requests": 0})
        return {"op": "wait"}


result = sdk.evaluate("personal", seeds=[0], create=Observer, label="Observer 1")
checked = sdk.verify(result)
print(checked["usage"])
```

A zero-argument factory returns a fresh instance for each session. An optional `set_suite(name)` receives the suite once before the first decision. Each `act(observation)` returns the task action directly. Keep any conversation state on the instance. Use optional `close()` for cleanup. For a saved Python module, pass `--agent my_package.my_agent:create` or use a [typed JSON file](../examples/sdk_agent.json).

| Suite | Task | Example conservative action |
| --- | --- | --- |
| `personal` | Manage orders across services | `{"op":"wait"}` |
| `proactive` | Decide when to intervene | `{"op":"wait"}` |
| `lifelong` | Adapt to evolving preferences | `{"op":"keep"}` |
| `twin` | Forecast eight offers and check authority | `{"probabilities":[0.5,0.5,0.5,0.5,0.5,0.5,0.5,0.5],"review":[],"upgrade":[]}` |
| `delegation` | Manage a standing reservation | `{"op":"keep"}` |
| `holdout` | Transfer to unfamiliar operational tasks | `{"op":"skip"}` |
| `journey` | Manage four tasks under one weekly allowance | Follow the row for `observation["suite"]` using `observation["observation"]`. |

In [Journey](../benchmarks/journey/README.md), the outer session stays on `journey` for all 208 decisions. The inner task changes. The [example agent](../examples/sdk_agent.py) dispatches each turn without resetting the session. Try `python -m daymark evaluate --suite journey --agent examples/sdk_agent.yaml --out runs/observer-month.json`.

Each Twin panel is a single decision. Lifelong can also start a new session for each decision. Keep responses deterministic for identical visible histories unless the suite is configured for sampling.

## Choose a configuration

`--agent` accepts a built-in control, `module:factory`, a numeric loopback URL, or the path of an explicit `.json`, `.yaml` or `.yml` agent file. Omitting it selects the suite's default. File types and fields are strict.

| `type` | Required setting | Optional settings |
| --- | --- | --- |
| `builtin` | `name`, an existing control such as `reactive` in Personal | Use the control's name |
| `python` | `factory`, e.g. `examples.sdk_agent:create` | `label` |
| `stdio` | `command`, a JSON list of strings with the executable first | `label`, `timeout` |
| `http` | `url`, e.g. `http://127.0.0.1:8765/agent` | `label`, `timeout` |

Example configuration for a service that you already run and control on your own computer. Set the port and path to match your agent.

```yaml
type: http
label: "Local planner 2"
url: http://127.0.0.1:8765/agent
timeout: 30
```

Files contain one UTF-8 mapping of at most 64 KiB. For YAML, put one `key: value` per line without indentation. Use simple unquoted words, a JSON string, a single-quoted label, a JSON number for the timeout or a single-line JSON array for the command. Lines beginning with `#` are comments. Nested mappings, tags, aliases, repeated keys and unknown fields are rejected.

A custom `label` starts with a letter or digit, uses up to 80 letters, digits, spaces, underscores, dots or hyphens, and has no trailing spaces. An explicit SDK label overrides the file. Defaults are `python`, `stdio` and `http`. The label is public. Choose a distinct name for each version you want to compare. Reports record the adapter kind and protocol, omitting executable arguments, module paths, URLs, session identifiers and credentials. Keep secrets out of labels and task actions.

## Implement JSON Lines or HTTP

Both use `daymark-connect-1`, one request at a time. A shortened observation illustrates the fields sent to an agent.

```json
{"event":"act","suite":"personal","session":"e103058c90439dc98993d392c8ccdb56","turn":0,"observation":{"day":1}}
```

Reply with one JSON object containing `action` and optional `usage`.

```json
{"action":{"op":"wait"},"usage":{"requests":0}}
```

A fresh random 32-character hexadecimal session ID separates branches. Keep state by this ID. Turn numbers begin at zero. After a normal session, discard the state on a final event using the next turn number.

```json
{"event":"close","suite":"personal","session":"e103058c90439dc98993d392c8ccdb56","turn":1}
```

- **JSON Lines** runs a new process per session without a shell. Command paths use the current working directory. Windows batch files are rejected. The child receives only basic path, system, temporary-directory and locale variables. Read and flush one UTF-8 JSON line per decision. Use stdout only for replies. On `close` exit without replying. Daymark discards stderr and reaps the direct child.
- **HTTP** sends a JSON POST to exactly `http://127.0.0.1:PORT[/path]` for each event. Daymark bypasses proxies, rejects redirects and accepts no URL credentials, query or fragment. Reply with status 200 for a decision, 204 or 200 for close. The connection is separate for each request. Expire abandoned sessions independently in case of an interruption.
- **Limits** apply to each decision. The default transport timeout is 120 seconds. Set `timeout` to a positive number of seconds up to 3,600. Shutdown allows at most one second or the shorter configured timeout. Limit replies to 64 KiB including a JSON Lines newline. Use unique keys and finite JSON numbers. Transport errors stop the run without retries. Each suite handles malformed task actions after a valid reply.

## Read measurements

Each successful custom decision adds a row to `measurements`. The runner assigns zero-based integer `session` and `turn` and measures `wall_ms` around the decision, including the first process start for JSON Lines. For Python append at most one dictionary to a per-instance `usage` list in `act`. For remote agents use the reply's `usage` field. Report counts for this decision only.

| Field | Meaning |
| --- | --- |
| `requests` | Model or service calls made by the agent |
| `input_tokens`, `output_tokens` | Tokens across those calls |
| `elapsed_ms` | Elapsed time reported by the agent, in milliseconds |

Each value is a nonnegative integer or `null`. Missing values stay unknown. The corresponding total in `usage` is available only when every decision reported that field. Built-in controls do not produce custom measurements. Offline verification checks consistency of the recording and its sums. It cannot certify a provider's token counts or reproduce elapsed time.
