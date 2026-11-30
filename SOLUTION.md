# Solution: the contact engine

**Author:** Sean Murray  
**Stack:** plain Python 3, standard library  
**AI assist:** Cursor for scaffolding the runner and drafting this write-up. Journeys, thresholds, the Buyer contact rule, and the three call facts were chosen from the extract. Guardrail counts and sample `plan.csv` rows were checked by hand after each run.

Five parts, in this order. A thin version that runs beats a big one that does not.

---
## The output contract (part 2)

- Code under `engine/`. One command in `RUN.md`: `python3 -m engine` from this folder.
- `output/plan.csv`: one row per contact (5,870), columns as specified.
- `output/blocked.log`: readable list of every guardrail block, with counts at the top.
- Settings live in `settings.json` (journeys, thresholds, `send_enabled`, unsub/complaint block default on by default. Week-4 weights are present and unused.

---

## 1. The proposal to the Lifecycle manager (the core)

### a. What information goes where

```text
┌─────────────┐   ┌──────────────┐   ┌────────────────┐
│ Salesforce  │   │  BigQuery    │   │ ActiveCampaign │
│ consent     │   │  events 90d  │   │ sends history  │
│ holdout     │   │  projects    │   │ (later: tags / │
│ owner,role  │   │  enrichment  │   │  single-email  │
│ plan,test   │   │  call text   │   │  automations)  │
└──────┬──────┘   └──────┬───────┘   └────────┬───────┘
       │                 │                    │
       └────────────┬────┴────────────────────┘
                    ▼
         ┌──────────────────────┐
         │ Contact engine       │
         │ settings.json        │
         │ guardrails + order   │
         │ send_enabled=false   │
         └──────────┬───────────┘
                    ▼
         plan.csv + blocked.log
                    │
         Lifecycle manager edits settings
                    │
     Week 1: no SF write (RevOps ~2 weeks)
     Later: optional SF custom fields ←── RevOps
            AC tags from enter rows
```

**Sync logic.** Warehouse and CRM extracts feed the engine. The engine does not overwrite CRM facts. When `send_enabled` is true, `enter` rows become ActiveCampaign entries for **new** single-email automations we control (`emails_in_7_days` is auditable). Existing multi-touch flows are not entered in week 1, but **every** prior send in the rolling window still counts toward the frequency cap (confirmed by Lifecycle). Salesforce custom fields, if wanted, wait on RevOps (~2 weeks) and are week 4+.

**Who wins when sources disagree.** Consent and holdout: CRM. Unsub/complaint: ActiveCampaign send history (hard block when the setting is on). Owner: CRM information only. Product behaviour: warehouse. Open negotiations / open account issues: Salesforce (not in this extract; see assumptions).

**What she changes.** Journey order, `quiet_days`, `soon_days`, lookbacks, process names, `emails_in_7_days`, `block_unsub_or_complaint` (default on; Lifecycle sign-off to turn off), `send_enabled`, transcript thresholds.

### b. Which group gets which level of personalisation

Sizes from the dry run on the 26 Oct 2026 extract (non-test Buyer = 200 accounts).

| Group | Size (from the data) | Enters which process | Level | Who writes copy | Engine hands over | Why this level |
| --- | --- | --- | --- | --- | --- | --- |
| Supplier free, award won | 103 accounts / 104 contacts | `spl_award_value` | segment | Lifecycle manager | award flags, trade, plan | Primary Supplier path in the brief; reinforce value toward premium |
| Supplier free, bid started not submitted | 354 accounts / 355 contacts | `spl_bid_finish` | segment | Lifecycle manager | bid flags | Shared product behaviour |
| Supplier free, profile updated, no bid submitted | 90 accounts / 96 contacts | `spl_profile_activate` | segment | Lifecycle manager | profile / view flags | Her starter signal |
| Supplier free, quiet | 783 accounts / 845 contacts | `spl_reactivation` | generic | Lifecycle manager | quiet window | Thin per-account signal |
| Buyer, created not published | 19 accounts / 25 contacts | `byr_publish_nudge` | segment (+ contextual if trusted fact) | Lifecycle manager | package flags, owner | Directly serves publish |
| Buyer, project ending ≤14d | 28 accounts / 28 contacts | `byr_project_ending` | segment | Lifecycle manager | project ids | Time-bound account signal |
| Buyer, bids received, no award | 45 accounts / 85 contacts | `byr_award_followup` | segment / contextual | Lifecycle manager | bid/award flags, call facts | Secondary to publish |
| Buyer quiet (no events in 45d) | 13 accounts / 13 contacts | `byr_reactivation` | generic → contextual | Lifecycle manager | quiet + call facts | Calendar alone is not engagement |
| Sibling / no match / call "wait" | rest | `no_send` | — | — | reason | Valid answer |

**Who is emailed on a Buyer account.** Event actors when the journey is event-shaped. Otherwise one contact: most recent `last_login_at`, admin only as last tie-break. Siblings get `no_send`. Salesforce owner alone is **not** a marketing mute (Defaults:). Stay out of an account when there are contract negotiations, open complaints, or other open issues (Lifecycle rule). This extract has no negotiation / open-issue flag, so week 1 cannot enforce that gate from data; proposed SF fields below.

### c. What the data lets us say

**Supplier.** National tests on fat signals work. Contact-level holdout is usable. We cannot observe `plan` flipping to premium in this extract (no upgrade event). We **do** measure leading indicators on the path the brief named: award_won, bid_submitted, bid_started. `spl_award_value` exists for that reason. 1,625 free contacts already received `spl_premium_offer` in 90 days; week-1 journeys are new single-email processes so frequency stays auditable.

**Buyer.** Tests only as national, **account-level** questions (design below). Contact holdout splits 94/200 accounts in this extract. Berlin HQ = 3 accounts; city Berlin ≠ HQ Berlin. Do not A/B by Land.

**Dropped as its own journey.** Enrichment news (28 Buyer rows). Still usable as contextual upgrade when match confidence is high.

**Not trusted yet.** Supplier enrichment news. City or Land slices for Buyer tests. Role as who-matters.

**Defaults.** `quiet_days=45` and `soon_days=14` confirmed by Lifecycle as starting points. She changes them in settings.

### d. The note

Hi — here is the machine underneath your marketing emails.

One engine for Supplier and Buyer. You own strategy and copy. I own who is next, at which personalisation level, and why. Shared code loads the extract, applies company guardrails, walks an ordered list from `settings.json`, and writes one row per contact.

Week 1 puts free Suppliers on the premium path in brief order: award winners first (value reinforcement, not a fake upgrade claim), then finish an open bid, then profile activation, then quiet reactivation. Buyers go toward publishing first, then project ending, then bids-without-award, then quiet. Quiet means no product events in 45 days. A project date in 2027 does not count as engagement; busy-now work is caught by the earlier Buyer journeys. No-send is valid.

Guardrails are proved in the blocked log. CRM consent is required but not enough: unsub/complaint in send history also blocks (~1,164), setting default on, Lifecycle sign-off to turn off. Complaint is a hard block. The pipeline never sends until you flip `send_enabled`.

Trade-offs: ordered list in week 1 (weights named for week 4). No Salesforce write in week 1. New single-email processes only; frequency still counts every prior send.

Defaults: quiet/soon defaults, the unsub/complaint setting, week-1 single-email autos, and owner-as-info. Buyer test design is below. After launch you own the settings file; I own the runner and the guardrails.

- **Week 1:** dry-run plan + blocked log; ordered journeys; flag off. Switch off = leave `send_enabled` false.
- **Week 4:** optional weights; Supplier contact-level tests; first Buyer account-clustered primary test; optional SF open-issue fields after RevOps.
- **By 3 months:** first solid Buyer test read (one fat national question).
- **Later:** call-fact extraction at Buyer scale with the confidence rules below.

---

## 2. Signals and next best action

**Supplier (free only), order:** `award_won` → `spl_award_value`; `bid_started` without `bid_submitted` → `spl_bid_finish`; `profile_updated` without `bid_submitted` → `spl_profile_activate`; quiet → `spl_reactivation`.

**Buyer, order:** created not published; project ending within `soon_days`; bids without award; quiet (no events in `quiet_days`).

First match in `settings.json` wins. `priority` is that place. Week-4 weights unused.

---

## 3. Levels of personalisation, with one demonstration

- **Generic:** process name, segment, reason.
- **Segment:** plus trade/plan/signal tags.
- **Contextual:** plus structured call or high-confidence news facts.

| Call | Account | Fact type | Confidence | German line | marketing_ok |
| --- | --- | --- | --- | --- | --- |
| call_001 | byr_0096 | product_interest | high | Mehr Auswertungen zu Bieterquoten. Wenn Sie neue Funktionen testen, wären wir gern dabei. | true |
| call_009 | byr_0177 | thin_bidder_coverage | high | Bei Elektro hatten wir nur einen einzigen Bieter, bei Trockenbau gar keinen. | true |
| call_021 | byr_0035 | seasonal_pause | high | Eine Erinnerung Mitte Februar wäre gut. Vorher bitte nicht. | false |

When unsure, or when the fact is pricing, renewal, support, or a deal, it does not enter a marketing line.

---

## 4. Guardrails and dry run

| Guardrail | Proof on this run |
| --- | --- |
| Test account | 10 blocked |
| Consent | 10 blocked |
| Holdout | 602 blocked |
| Unsub/complaint (Lifecycle: default on) | 1,164 blocked |
| Frequency | 4 blocked |

**Switch on / off.** Set `send_enabled` true only after a human has approved the plan (or a sampled batch). Set it false again to stop. Week 1 keeps the flag false.

---

## 5. Explain, do not build

**Calls at scale.** Fact schema: pause-until, bidder-coverage, opt-out-of-marketing, product-interest. LLM proposes facts with a numeric confidence. Map: high≈0.9, medium≈0.7, low≈0.35 (in `settings.json`).

- Confidence ≥ 0.85 → auto-apply if `marketing_ok`
- 0.50–0.85 → human review queue (Lifecycle samples before apply)
- &lt; 0.50 → drop; fall back to segment or generic

Unsure on CS-domain content → no marketing fact. Review queue metric: share of medium facts accepted/rejected per week; stop auto-apply if reject rate on sampled autos rises.

**Test and learn — Buyer volumes (Lifecycle asked for a proposal).**

Keep the CRM `in_holdout` flag **contact-level** exactly as it is. Holdout always wins: those contacts never get marketing email.

Experiment assignment is a **separate** layer. For Buyer I randomise at **account** level (`hash(account_id)` → treatment or control). Why: Buyer KPIs are account outcomes (package published, bids, awards). Contact-level treatment would mail one person at a Buyer while a sibling sits in control, and the account metric would be unreadable. Supplier stays contact-level; the holdout already works there.

When holdout **splits** an account (94/200 Buyer accounts in this extract): the account can still enter the experiment if it has **≥1** non-holdout, consent-ok, not-unsub/complaint contact. Only those mailable contacts may receive treatment mail. Holdout siblings stay `no_send` / holdout. Analysis is at account level: treated accounts vs control accounts on the account KPI. If an account has **zero** mailable contacts after holdout and guardrails, it is **excluded from that test** (not forced into control as if we observed a clean no-mail baseline).

Volume rule for a solid read within **3 months**: one primary national Buyer test at a time on a fat signal (first candidate: created-not-published → `byr_publish_nudge`), 8–12 week observation, no Berlin/Land slices (Berlin HQ = 3 accounts). Parallel thin cells wait. Stop if complaint rate rises or the eligible cell is too small to read. Supplier: national contact-level tests on fat signals (award / bid path).

**ActiveCampaign and Salesforce.** Week 1: decision table → new AC single-email automations when enabled. Frequency counts all prior sends in the window. SF: source of truth for consent/owner; new fields need RevOps (~2 weeks). Proposed week-4 fields for the stay-out rule: open contract negotiation, open complaint / issue (account-level). Until those exist, week 1 blocks send-history complaints on the contact and does not invent a mute from owner alone. At 40k Supplier, what breaks first is chatty per-contact CRM writes — keep one-pass batch decisions.

**Human approve.** Sample `enter` rows by journey before enabling send. If nobody approves, flag stays false.

---

## What I did not get to

Week-4 weight scoring in code; automated call extraction beyond three demos; live AC/SF connection; review UI; Salesforce open-negotiation / open-issue fields (not in this extract); changing the CRM holdout model (Lifecycle wants it contact-level).

## The one part I am least sure about

Enforcing “stay out when contract negotiations or other open issues” before Salesforce exposes those flags. Week 1 assumption: no mute from owner alone; contact-level complaint/unsub already hard-blocks; account open-issue gate waits on RevOps fields.

