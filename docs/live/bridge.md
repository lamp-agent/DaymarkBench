# Connect a trusted external agent

The [stdio bridge](../../daymark/live/bridge.py) lets a program in any language drive Live. It starts a fresh process on the first observation of each policy session. By default that process serves one user for all 16 checkpoints over 90 simulated days. The `reset` view starts a new session at every event.

## Run the example

From the repository root, set `DAYMARK_COMMAND` to a JSON array. The first string names the executable. Each additional string is a separate argument. Prefer absolute paths. The bridge starts the program directly with no shell. On Windows use an executable, avoiding batch files.

PowerShell

```powershell
$exe = (Get-Command python -CommandType Application | Select-Object -First 1).Source
$script = (Resolve-Path -LiteralPath examples/stdio_agent.py).Path
$env:DAYMARK_COMMAND = ConvertTo-Json -InputObject @($exe, "-u", $script) -Compress
```

macOS or Linux

```sh
export DAYMARK_COMMAND='["python3","-u","examples/stdio_agent.py"]'
```

Then run these commands with your Python 3.10+ interpreter. Use a new output path for each trial.

```console
python -m daymark.live run --agent daymark.live.bridge:create --world office --seeds 0 --out runs/stdio.json
python -m daymark.live verify runs/stdio.json
```

The [example](../../examples/stdio_agent.py) matches the read-only `monitor` control. It reads the feed once on blank checks and ends each window with `done`. It needs no model or network connection. Verification replays recorded actions locally without running the external program.

## Wire format

Read one UTF-8 JSON object per line from stdin. Write exactly one UTF-8 JSON object followed by a newline to stdout, flush and wait for the next line. Exit on EOF. Keep stdout free of progress messages. The bridge discards stderr. Store memory only within the current session.

The first line of each event includes `day`, `brief`, `message`, `namespaces` and `remaining`. An optional `history` array follows the chosen history view. A blank message signals an autonomous check. Later lines carry `day`, `remaining` and the public tool `result` with `ok`, sometimes `records` or `error`. A successful tool response means that the simulator executed the call. The program receives no grade, hidden target, profile identifier or future event.

Example exchange with an abbreviated brief

| Direction | One JSON line |
| --- | --- |
| Input | `{"day":7,"brief":"Check the feed.","message":"","namespaces":["feed","calendar","club"],"remaining":8}` |
| Output | `{"op":"list","namespace":"feed"}` |
| Input | `{"day":7,"remaining":7,"result":{"ok":true,"records":{}}}` |
| Output | `{"op":"done"}` |

Other accepted action shapes are `{"op":"put","path":"calendar/plan","value":"s102"}`, `{"op":"delete","path":"calendar/plan"}`, `{"op":"alert","value":"n102"}` and `{"op":"predict","value":"s102"}`. Use only the simulated services and the current user's instructions. Each argument is a single printable string of at most 120 characters. Reserve one of the eight calls for `done` to end the event.

Each response is limited to 4,096 bytes including its newline. A well-formed object with invalid action fields consumes a turn as `invalid`. Broken framing, duplicate keys, malformed JSON, non-object responses, transport errors and timeouts abort the trial. The response timeout covers writing the request and reading the response. Set `DAYMARK_BRIDGE_TIMEOUT` in seconds (default 120, greater than 0 and at most 3,600). On close the bridge allows a short grace period and kills an unresponsive direct child. The agent must manage any descendants.

## Trust and reproducibility

**Only run trusted programs.** The bridge provides no sandbox. The process runs with your account's permissions in the current directory and can access files and networks. Its inherited environment is limited to PATH, locale, temporary-directory and Windows system variables. Keep credentials out of arguments and logs. For a fair run the agent must rely solely on public observations and must never consult benchmark code, reports or answer keys.

The report includes the protocol version, timeout and SHA-256 of the argument array. The hash does not identify changes to program contents. Record the code revision, dependencies, model configuration and randomness settings alongside the world, seeds and view. Use a fresh cache directory after changing the program or configuration.
