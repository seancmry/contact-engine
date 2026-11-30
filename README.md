# Contact engine

Decision engine for **who gets the next marketing email**, at which personalisation level, and why — for two marketplace audiences (buyers and suppliers).

Lifecycle owns strategy and copy. This repo is the machine underneath: signals → guardrails → ordered journeys → a dry-run plan. Nothing sends until `send_enabled` is true.

## Quick start

```bash
cd contact-engine   # this folder
python3 -m engine
```

Writes `output/plan.csv` and `output/blocked.log`. Python 3.10+, standard library only.

![Contact engine flow](docs/contact-engine-flow.png)

## What is in here

| Path | Role |
|------|------|
| `PROBLEM.md` | The product problem this engine solves |
| `SOLUTION.md` | Architecture, journeys, tests, and trade-offs |
| `SCHEMA.md` | CSV column dictionary for the sample extract |
| `AUDIENCE_OVERVIEW.md` | Scale notes for Buyer vs Supplier |
| `VARIABLE_SCHEMA.md` | Program knobs and module map |
| `SYSTEM_MAP.md` | Boxes and arrows: what reads, decides, writes |
| `settings.json` | Journeys and thresholds Lifecycle can change |
| `engine/` | Load → signals → guardrails → decide → write |
| `data/` | Synthetic sample (not production data) |
| `docs/` | Flow diagram |

## Design in one page

- One path for Supplier and Buyer; settings decide order and thresholds.
- Guardrails first (consent, holdout, frequency, unsub/complaint).
- `no_send` is a valid answer.
- Three personalisation levels: generic, segment, contextual (call facts for a small demo).
- Week-1 dry run never emails; connect `enter` rows to your ESP when you flip `send_enabled`.

## Variable schema (headline)

Central knobs in `settings.json`: journey order, `quiet_days`, `soon_days`, `block_unsub_or_complaint`, `send_enabled`, transcript confidence map. Full list: `VARIABLE_SCHEMA.md`.

## License

MIT for the engine code and docs in this repo. The sample CSVs are synthetic teaching data.
