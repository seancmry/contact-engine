# System map

```text
  [Given] data/*.csv + calls/     [Knobs] settings.json
              \                         /
               \                       /
                v                     v
            +-------------------------------+
            | engine load → signals →       |
            | guardrails → decide → write   |
            +-------------------------------+
                     |            |
                     v            v
              output/plan.csv   output/blocked.log
```

| Kind | Piece | One sentence |
|------|-------|--------------|
| Given | `data/` | Synthetic CRM, warehouse, send history, and call excerpts. |
| Knobs | `settings.json` | Journey order, quiet/soon windows, send switch, complaint block. |
| Code | `engine/` | Loads extracts, scores signals, blocks unsafe sends, writes the plan. |
| A run writes | `output/plan.csv` | One next-best marketing action per contact (or `no_send`). |
| A run writes | `output/blocked.log` | Every guardrail block with counts. |
