# Data schema

Six CSV files and a folder of call transcripts, UTF-8, one header row. The data is synthetic and covers both audiences: Buyer (200 accounts) and Supplier (4,000 accounts). `data/EXPORT_INFO.txt` gives the export date and the time windows. All timestamps are UTC.

The data is clean enough to work with. Data hygiene is not the point of this exercise. Known limitations: enrichment is patchy (and thin for Supplier), and a few contacts and accounts are test or special cases that the rules in the brief cover.

The structure has three levels: an **account** (what Sales and Salesforce see) has one or several **companies** (branches), and **contacts** belong to a company. A buyer account has one or several companies. A supplier account is one company. The company name and city are on the contact.

## accounts.csv

One row per account.

| Column | Meaning |
| --- | --- |
| account_id | Unique id, `byr_0001` or `spl_0001` |
| name | Company name |
| segment | `buyer` or `supplier` |
| bundesland | German state of the head office |
| created_at | Date the account was created |
| owner | Salesforce owner: `sales_xx` for Sales, `cs_xx` for Customer Success, empty if none |
| is_test | `true` if flagged as an internal test account |
| trade | Supplier only: the trade (for example `elektro`, `dach`, `maler`). Empty for Buyer |
| plan | Supplier: `free` or `premium`. Buyer: `paid` |

## contacts.csv

One row per contact (a person we can email).

| Column | Meaning |
| --- | --- |
| user_id | Unique id |
| account_id | The account the contact belongs to |
| company_id | The company (branch) the contact belongs to |
| company_name, city | Name and city of that company |
| role | `admin`, `project_lead` or `viewer` |
| email_consent | `yes` or `no`, as stored in our CRM for this contact |
| in_holdout | `true` if the contact is in the global marketing holdout (10% of contacts), else `false` |
| last_login_at | Last login in the data, empty if none |
| created_at | Date the contact was created |

## events.csv

Product events in the 90 days before the export date.

| Column | Meaning |
| --- | --- |
| event_id | Unique id |
| account_id, user_id | Who did it |
| event_type | Buyer: `login`, `project_created`, `package_created`, `package_published`, `bids_received`, `award_made`. Supplier: `login`, `package_viewed`, `profile_updated`, `bid_started`, `bid_submitted`, `award_won` |
| occurred_at | ISO-8601 timestamp, UTC |
| object_id | Buyer: the project (`prj_...`). Supplier: the bid package (`pkg_...`). Empty for logins and profile updates |

## projects.csv

Buyer only.

| Column | Meaning |
| --- | --- |
| project_id, account_id | Ids |
| planned_end_date | Planned end date of the project |
| status | `active`, `on_hold` or `completed` |

## sends.csv

Marketing emails sent to contacts in the 12 months before the export date.

| Column | Meaning |
| --- | --- |
| send_id | Unique id |
| user_id | The recipient |
| flow | Buyer: `byr_newsletter`, `byr_tips`, `byr_reactivation`, `byr_webinar`. Supplier: `spl_newsletter`, `spl_tips`, `spl_reactivation`, `spl_premium_offer` |
| sent_at | When it was sent (UTC) |
| opened, clicked | `1` if the contact opened or clicked |
| unsubscribed, complained | `1` if the contact unsubscribed or marked it as spam from this email |

## enrichment.csv

Optional. Company data from an enrichment tool, one row per account that was matched. Not every account is in it: most Buyer accounts are, only about a third of Supplier accounts are. Use it or leave it.

| Column | Meaning |
| --- | --- |
| account_id | The account |
| employees | Headcount |
| news_signal | A recent news item, if any (for example a new location, a change in management, an acquisition) |
| news_date | Date of that news |
| match_confidence | `high`, `medium` or `low`: how sure the tool is that it matched the right company |

## calls/

`calls/index.csv` has one row per call transcript: `call_id`, `account_id`, `call_date`, `call_type`, `held_by`, `duration_min`, `file`. Each `call_NNN.txt` is a German excerpt with a short header (account, date, type) followed by the automatic transcript, lightly cleaned. Names are fictional. About one in three Buyer accounts has a call in reality; this folder holds a sample of thirty. Supplier accounts almost never have one.
