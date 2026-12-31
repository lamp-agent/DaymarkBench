# Public submissions

[Prepare an entry](../docs/submit.md) · [中文提交指南](../docs/submit.zh-CN.md) · [Track definitions](../daymark/submission.py)

This directory accepts data-only contributions for the 15 published Daymark tracks. For each entry, add one regular UTF-8 JSON file up to 16 MiB directly under `submissions/`. Its filename must be `entry["sha256"] + ".json"` using the verified top-level digest. Keep pull requests limited to those JSON additions.

Check every label and recorded action for private content. Leave out code, links, credentials, configs, weights, logs and separate reports. Never put private test material here.

## Review an entry offline

Use a trusted Daymark checkout. In the example below, the received JSON is saved locally as `runs/observer-entry.json`. Substitute its actual path. Choose fresh paths for both outputs.

```console
python -m daymark submit verify runs/observer-entry.json --unpack runs/review.json
python -m daymark report runs/review.json --out runs/review.html
```

Verification rebuilds outcomes without loading the submitting agent. Do not run a contributor's agent, commands or configuration to review an entry. For a pull request, also check that the submitted filename matches the digest printed by `verify`.

Compare only within the same track, scenario fingerprint and sampling mode. Replay verifies the public simulation. System identity, model, runtime and costs are self-reported. [Private testing](../benchmarks/holdout/BLIND.md) requires separate tasks withheld from the participant. Submission commands create local files and never publish automatically.
