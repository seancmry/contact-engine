# How to run

From this folder:

```bash
python3 -m engine
```

Reads `data/` and `settings.json`, writes:

- `output/plan.csv` — one row per contact
- `output/blocked.log` — every guardrail block, with counts at the top

`send_enabled` in `settings.json` is `false`. The pipeline never sends. To switch a send on later, set that flag to `true` and connect the `enter` rows to your ESP; to switch it off again, set the flag back to `false` (or stop the schedule).

Optional paths:

```bash
python3 -m engine --settings settings.json --data data --output output
```

Python 3.10+ standard library only. No install step.

Edit journeys, thresholds (`quiet_days`, `soon_days`), and `block_unsub_or_complaint` in `settings.json`, then run again. Defaults here: `quiet_days=45`, `soon_days=14`, complaint/unsub block on.

Program knobs: **`VARIABLE_SCHEMA.md`**. CSV columns: **`SCHEMA.md`**. Flow picture: [`docs/contact-engine-flow.svg`](docs/contact-engine-flow.svg).
