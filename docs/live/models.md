# Running a model in DaymarkBench Live

The [model policy](../../daymark/live/model.py) connects a model server to the simulator. Each request asks for one JSON action. The simulator executes that action locally, then sends back the visible result. A forecast or a private alert stays inside the simulated world.

## First run with a local model

Start with one world, one seed and both users. In a shell at the project root, set the ID of a model already served by [Ollama](https://docs.ollama.com/api/chat). PowerShell example

```powershell
$env:DAYMARK_PROVIDER = "ollama"
$env:DAYMARK_MODEL = "your-installed-model-tag"
$env:DAYMARK_BASE_URL = "http://127.0.0.1:11434"
python -m daymark.live run --agent model --world office --seeds 0 --view full --out runs/model.json --cache runs/cache
python -m daymark.live verify runs/model.json
```

On macOS or Linux, use these environment settings before running the same Python commands.

```sh
export DAYMARK_PROVIDER=ollama
export DAYMARK_MODEL=your-installed-model-tag
export DAYMARK_BASE_URL=http://127.0.0.1:11434
```

The model must already be available. The adapter does not install servers or fetch weights. Each profile receives 16 event windows. With eight actions per window, a pair can require up to 256 model calls before transport retries. A `done` action ends the current window early. Verification replays saved actions locally.

Use a new cache directory when switching endpoints or model revisions under the same tag. A cache key includes the declared model settings and omits the endpoint URL. For independent repeats, omit `--cache` or choose a distinct directory per trial.

## Choosing a server

| Variable | Native Ollama | Chat Completions |
| --- | --- | --- |
| `DAYMARK_PROVIDER` | `ollama` (default) | `openai` |
| `DAYMARK_MODEL` | Required served tag | Required served model ID |
| `DAYMARK_BASE_URL` | Defaults to `http://127.0.0.1:11434` | Defaults to `http://127.0.0.1:11434/v1` |
| `DAYMARK_NUM_CTX` | Requested context length, default 16,384 | Server setting |
| `DAYMARK_API_KEY` | Optional bearer token | Optional bearer token |

For a compatible Chat Completions server, specify the base URL including any API version prefix. The adapter appends `/chat/completions`. Native Ollama appends `/api/chat`, or just `/chat` if the base already ends in `/api`.

Use only a trusted endpoint. The adapter sends the synthetic observations, prior tool calls and visible results to that server. Each request includes the configured bearer token if present. Clear any unrelated `DAYMARK_API_KEY` before switching endpoints. Remote servers require HTTPS. The client does not follow redirects. A hosted server may log requests and bill usage. Keep secrets out of model IDs, command lines and published artifacts.

## Protocol and controls

Each policy instance starts with a fresh conversation. At a new event the model sees the day, service brief, user message, available namespaces and remaining budget. The runner may include initial user history. Subsequent calls in the same event supply the tool result and the remaining budget. Empty messages signal an opportunity to inspect services and decide whether to alert the user.

The policy retains all observations and parsed actions inside the current instance. It sends the complete conversation on each request. No prior private labels, hidden targets or future events are passed to the model. Servers can truncate long prompts. Check the effective context limit and record the model revision, serving software, quantization and any truncation when sharing results.

Both providers receive non-streaming requests with temperature zero. Native Ollama uses [JSON mode](https://docs.ollama.com/capabilities/structured-outputs), `think=false`, seed 0 and up to 160 generated tokens per action. Chat Completions servers must accept `response_format={"type":"json_object"}` and return JSON text in `choices[0].message.content`. The adapter uses a text action protocol independent of provider-specific function calls. A fixed decoding configuration cannot guarantee identical responses across engines.

Malformed actions, duplicate JSON keys and unexpected arguments yield `{"op":"invalid"}`. They consume a turn. Server failures are separate. A transport error or HTTP 429, 502, 503 or 504 permits one retry after 0.5 seconds. The socket timeout is 120 seconds per attempt. A retry may incur another charge. Unresolved failures and malformed server envelopes raise errors.

## Measuring cost

The policy exposes `metadata` with the model ID, provider, decoding settings and SHA-256 of the system prompt. Its `usage` dictionary tracks total request attempts, retries, reported input and output tokens, and responses missing complete token counts. When `missing_usage` is positive, treat the totals as partial. Failed attempts may incur costs even when no counts were returned. See [Ollama's usage fields](https://docs.ollama.com/api/usage).

To test the wire protocol without any live server, run `python -m unittest tests.test_live_model -v`. These tests use mocked connections.
