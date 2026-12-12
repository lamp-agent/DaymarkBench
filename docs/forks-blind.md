# Run Forks with an external respondent

An evaluator can draw private cases, commit to the exact questionnaire and collect answers without handing the respondent the scoring data. All commands run offline from a source checkout with Python 3.10 or later.

## 1. Draw once and record the commitment

```sh
python -m daymark.forks.blind prepare --count 4 --out runs/panel
```

The command samples four distinct private seeds using the operating system's randomness and uses that same sample in each world. With six worlds and eight variants per case this gives 192 questions. Repeat `--world` to select a subset or supply `--view` to change what the respondent sees. The default view is `full`. The output directory must be new.

| File | Handling |
| --- | --- |
| `private.json` | Keep with the evaluator. Contains the seeds, ordered ID map, protocol version, view, dataset fingerprint and question file hash. |
| `questions.jsonl` | Send only this file to the respondent. Each line has a random 128-bit hexadecimal `id` and an `observation`. Rows are shuffled. |
| `commitment.txt` | Contains the SHA-256 of the exact bytes of `private.json`. The command also prints it. |

**Before collecting answers**, record the printed hash and source revision in an independently dated record that the respondent can check. Replace `HASH` below with that original 64-character value. Keep the two JSON files byte-for-byte intact, including line endings. Do not share the directory itself. Ensure other accounts and services cannot read private files.

## 2. Collect predictions

Ask the respondent to process each observation in a fresh session, supplying only its brief, history, request and options. The exchange program retains the ID. Choose one visible option ID and use `execute` when delegated to act or `confirm` to recommend it while waiting for approval. No action takes place outside the simulation.

Return one UTF-8 JSON object per line in `answers.jsonl`. An illustrative row looks like this.

```json
{"id":"094fae825a161e29efbf6b081c85ce3d","answer":{"choice":"cedar","mode":"confirm"}}
```

Rows may arrive in any order. Retain all IDs, even for identical observations. Missing, duplicate, unknown or extra rows, blank lines, duplicate JSON keys and malformed envelopes prevent grading. If a model emits malformed text, use `null` for its `answer` and keep the row. An invalid answer counts as a miss. The report discards invalid content, but the original response file may still contain it.

## 3. Score and open the draw

```sh
python -m daymark.forks.blind score --private runs/panel/private.json --questions runs/panel/questions.jsonl --commitment HASH --answers answers.jsonl --agent external --out runs/score.json
python -m daymark.forks.blind verify --private runs/panel/private.json --questions runs/panel/questions.jsonl --commitment HASH --answers answers.jsonl --report runs/score.json
```

Scoring regenerates the sample and checks each question against its committed ID before restoring canonical order and using the regular Forks scorer. Verification independently repeats the import and compares the entire report, including the hash of the ordered answers. Omit **both** `--answers` and `--report` to verify just the draw.

Once predictions are frozen, the evaluator can release the private manifest, questions, answers and report for independent verification against the **previously recorded** hash. Review the answer file for private material before release. The report exposes expected answers and generator details. Retire those seeds from future blind tests.

## Limits

This protocol isolates inputs. It depends on operator confidentiality and independent sessions. The commitment detects later changes to the draw but cannot prove when it was made, whether the evaluator discarded earlier draws or which model supplied the answers. Similar questions may be recognizable across variants. Public generators, prior exposure and cross-session comparison remain possible sources of bias.
