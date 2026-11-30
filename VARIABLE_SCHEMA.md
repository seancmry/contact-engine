# Variable schema — contact engine

Plain-English map of every control knob and data bag the runner uses. Read this before defending the PR. There is **no third-party SDK** — only Python + CSV + `settings.json`.

## Headline card

| Knob (say this) | Real name | Default | Job |
| --- | --- | --- | --- |
| Send switch | `send_enabled` | `false` | Off = plan only. Never mail from this dry run. |
| Quiet window | `quiet_days` | `45` | No product events in this many days → quiet journey eligible. |
| Project “soon” | `soon_days` | `14` | Buyer project planned end within this → ending-soon journey. |
| Lookback | `lookback_days` | `90` | How far back awards/bids/packages count. |
| Mail cap | `frequency_days` + `max_emails_in_window` | `7` / `2` | Prior sends in the window + planned journey emails must stay ≤ 2. |
| Unsub block | `block_unsub_or_complaint` | `true` | Block if send history has unsub or complaint (Lifecycle: default on; her sign-off to turn off). |
| Journey lists | `spl_journeys` / `byr_journeys` | ordered arrays | First matching story wins. `emails_in_7_days` is how many that story would add toward the cap. |

## System map

```text
settings.json + data/*.csv
        │
        ▼
  load.py  →  Store (everything in memory)
        │
        ▼
  decide.py  →  for each contact: guardrails → journey → who → level → one plan row
        │         signals.py answers “did this account trigger story X?”
        │         guardrails.py answers “hard stop?”
        ▼
  write.py  →  output/plan.csv + output/blocked.log
```

CLI (`python3 -m engine`): `--settings`, `--data`, `--output` (defaults = this folder’s paths).

`python3 -m engine.explain` uses those same files and writes `output/switch-traces.json`. No new knobs. It does not send, and it does not overwrite `plan.csv`. For the 30-day quiet example it sets `quiet_days` to 30 in memory, then puts 45 back.

## Modules (what each file is for)

| File | Job | If you delete it |
| --- | --- | --- |
| `engine/__main__.py` | Parse paths, call load → decide → write, print counts | No one-command runner |
| `engine/load.py` | Read CSVs + settings into `Store` | No data in memory |
| `engine/guardrails.py` | Test / consent / holdout / unsub-complaint / frequency | Illegal or rude mail |
| `engine/signals.py` | Account-level “did award_won happen?” helpers | Journeys cannot fire |
| `engine/decide.py` | Ordered journeys, Buyer recipient pick, plan row shape | No decisions |
| `engine/write.py` | Write CSV + blocked log | Nothing left to write |
| `engine/explain.py` | One real contact per demo switch, six-check trace | The page keeps its hand-written examples |
| `settings.json` | All knobs + journey order + three call demos | Hard-coded behaviour |

Platform’s **`SCHEMA.md`** is the *data extract* (CSV columns). This file is the *program* knobs and bags.

## Settings keys (full)

| Name | Type | Required? | Job | Wrong / missing |
| --- | --- | --- | --- | --- |
| `export_date` | string `YYYY-MM-DD` | yes | “Today” for windows and quiet/soon | Windows shift; quiet/soon wrong |
| `send_enabled` | bool | yes | Master send switch | `true` without approval → later AC hook could mail |
| `quiet_days` | int | yes | Quiet eligibility | Too low = noisy; too high = quiet never fires |
| `soon_days` | int | yes | Project-ending eligibility | Too wide = thin cells; too tight = miss deadlines |
| `lookback_days` | int | yes | Event lookback for signals | Must match extract (~90d) |
| `frequency_days` | int | yes | Rolling window for mail count | Misaligned with “7 days” rule |
| `max_emails_in_window` | int | yes | Cap including prior sends | Over-mail or false blocks |
| `block_unsub_or_complaint` | bool | yes | Extra block beyond CRM consent | `false` without Lifecycle sign-off |
| `spl_journeys` | array of journey objects | yes | Supplier ordered stories | Empty = no Supplier enters |
| `byr_journeys` | array of journey objects | yes | Buyer ordered stories | Empty = no Buyer enters |
| `contextual_call_facts` | map account_id → fact | no | Three hand demos | Missing = no contextual upgrades / call waits |
| `transcript_confidence` | object | no | Later scale thresholds | Unused in week-1 decide path |

### One journey object

| Name | Type | Job |
| --- | --- | --- |
| `id` | string | Internal match key in `decide.py` |
| `process` | string | Name written to `plan.csv` (ActiveCampaign process) |
| `priority` | int | Place in the ordered list (also written to the plan) |
| `level` | string | Default personalisation: `generic` / `segment` / `contextual` |
| `emails_in_7_days` | int | How many emails this enter would add toward the cap |
| `week4_weight` | number | Named for later scoring; **unused** in week 1 |

### One call-fact object (`contextual_call_facts`)

| Name | Type | Job |
| --- | --- | --- |
| `call_id` | string | Which transcript demo |
| `fact_type` | string | Label for handover |
| `fact` | string | English fact |
| `confidence` | string | `high` / `medium` / `low` → mapped via `transcript_confidence.label_map` |
| `german_line` | string | Demo German line for contextual |
| `marketing_ok` | bool | `false` → no_send “wait on call” for that account |

## `Store` (in-memory bag after load)

| Name | Type | Job |
| --- | --- | --- |
| `settings` | dict | The JSON above |
| `export_date` | date | Parsed export day |
| `accounts` | dict account_id → row | Account facts (segment, plan, owner, is_test) |
| `contacts` | list of rows | Everyone we score |
| `events_by_account` / `events_by_user` | dict → list | Product events |
| `projects_by_account` | dict → list | Buyer projects (planned_end_date) |
| `sends_by_user` | dict → list | Prior marketing sends (frequency + unsub/complaint) |
| `enrichment` | dict account_id → row | Optional news (contextual upgrade only) |
| `unsub_or_complaint` | set of user_id | Anyone with unsub=1 or complained=1 in sends |
| `event_types_by_account` | dict → set | Fast “has this event type?” lookups |

## Plan row (`plan.csv` columns)

| Column | Job |
| --- | --- |
| `user_id` / `account_id` / `segment` | Who |
| `action` | `enter` or `no_send` |
| `process` | Journey name if enter; empty if not |
| `priority` | Order place of that journey |
| `level` | generic / segment / contextual |
| `signals` | Short tags (e.g. `award_won\|plan:free`) |
| `reason` | Human why |
| `blocked_by` | Guardrail name if blocked; else empty |
| `handover` | Extra context for Lifecycle (owner, call fact, …) |

## Guardrail reasons (`blocked_by`)

| Value | Meaning |
| --- | --- |
| `test_account` | Account flagged test |
| `no_consent` | `email_consent` ≠ yes |
| `holdout` | Contact in global 10% holdout |
| `unsub_or_complaint` | Send history unsub or complaint (setting on) |
| `frequency_cap` | Prior sends + planned journey emails > max |

## How to rehearse (no SDK)

1. Say the system map in one breath (load → decide → write).
2. Name the six knobs and what Lifecycle already confirmed.
3. Open `decide.py`: `match_supplier` / `match_buyer` = ordered list; recipient pick = actors or latest login.
4. Open `guardrails.py`: five hard stops in order.
5. Run `python3 -m engine` and read one `enter` row and one `blocked` line from the outputs.
