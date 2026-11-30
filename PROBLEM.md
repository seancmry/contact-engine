# Problem: a contact engine for buyers and suppliers

Build the technical solution that decides which **marketing emails** go to whom, with what level of personalisation, and why, for both marketplace audiences. Lifecycle owns strategy and content. The engine is the machine underneath.

**A scoped MVP beats an exhaustive build.** Focus on the decision engine: who to contact, with what, at which level, and why. Call transcripts are one input among several.

## Domain

A B2B construction tendering marketplace in DACH. buyers (Buyers) post bid packages; suppliers (Suppliers) bid on them. Both receive marketing.

## Starting point

Onboarding and time-based flows exist. What is missing is a per-contact decision: who should hear from us next and why.

- **Supplier:** many contacts, roughly one per account, few signals (logins, package views, bids, profile updates).
- **Buyer:** fewer accounts, many contacts per account, richer signals (projects, packages, bids, awards), and call transcripts for about one in three accounts.

**Marketing emails only.** Sales, Customer Success, renewals, and deal work stay out of scope. A new contact on a Buyer account enters a marketing process; they are not handed a personal intro workflow from this engine.

## Outcomes (in order)

- **Supplier:** move free Suppliers toward premium via bidding and awards.
- **Buyer:** get bid packages published (bids and awards follow).

Rank and weights are settings Lifecycle can change.

## What the engine must do

- **Test and learn.** New ideas testable against a control.
- **As relevant as possible.** More context → more personalisation; thin context → a plain message.
- **One system for both audiences.** Shared core; call out what differs.
- **Signals Lifecycle can add and drop.** Thresholds in settings, not hard-coded.
- **Nothing goes out unchecked.** Rules enforced in code; blocks visible in a log.

Starter signals: quiet account; Supplier profile update; Supplier bid in progress; Buyer project ending soon; Buyer packages with bids but no award; something said on a call.

## Delivered shape

1. Proposal: what information goes where; which group enters which process at which level.
2. Pipeline: one command on `data/` → `output/plan.csv` (one decision per contact; `no_send` allowed). At least two journeys per audience.
3. Three personalisation levels (generic / segment / contextual), with a small call-fact demo.
4. Guardrails in code + dry run (`send_enabled` false).
5. Short written notes on transcripts at scale, test-and-learn, ESP/CRM connection, and human approval.

Assume BigQuery (warehouse), Salesforce (CRM), ActiveCampaign (send). Sample extract: ~200 Buyer and ~4,000 Supplier accounts. Real scale is larger (~600 Buyer, ~40k Supplier); note what changes.

See `SOLUTION.md` for the implementation that ships in this repo.
