"""Company guardrails plus unsub/complaint block (Lifecycle: default on; sign-off to disable)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from .load import Store, as_bool, window_start


@dataclass
class GuardResult:
    # blocked = True means do not mail this contact.
    # reason  = short label written to plan.csv blocked_by and the blocked log
    #           (test_account, no_consent, holdout, unsub_or_complaint, frequency_cap).
    blocked: bool
    reason: str = ""


def sends_in_window(store: Store, user_id: str) -> int:
    # How many marketing emails this person already got in the rolling frequency window.
    # Counts every row in sends.csv (old multi-touch flows included).
    # user_id = the contact we are checking.
    start = window_start(store.export_date, store.settings["frequency_days"])
    end = datetime.combine(store.export_date, datetime.min.time())
    count = 0
    for row in store.sends_by_user.get(user_id, []):
        at = row.get("_at")
        if at is not None and start <= at < end:
            count += 1
    return count


def check_guardrails(
    store: Store,
    contact: dict,
    account: dict,
    planned_emails: int = 1,
) -> GuardResult:
    # Bouncer: first hard stop wins. Order matches company rules + Lifecycle extras.
    # contact         = one contacts.csv row (consent, holdout, user_id)
    # account         = that person's accounts.csv row (is_test, …)
    # planned_emails  = how many emails the matched journey would add (usually 1)
    # Returns GuardResult(blocked=False) only if every check passes.
    if as_bool(account.get("is_test", "false")):
        return GuardResult(True, "test_account")
    if contact.get("email_consent") != "yes":
        return GuardResult(True, "no_consent")
    if as_bool(contact.get("in_holdout", "false")):
        return GuardResult(True, "holdout")
    if store.settings.get("block_unsub_or_complaint", True):
        if contact["user_id"] in store.unsub_or_complaint:
            return GuardResult(True, "unsub_or_complaint")
    prior = sends_in_window(store, contact["user_id"])
    max_emails = store.settings["max_emails_in_window"]
    if prior + planned_emails > max_emails:
        return GuardResult(True, "frequency_cap")
    return GuardResult(False, "")
