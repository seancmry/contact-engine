"""Account- and contact-level signals used by the ordered journeys.

These helpers only answer yes/no (or return a small list). They do not choose
the journey — decide.py does that with the ordered list in settings.json.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

from .load import Store, parse_dt, window_start


def events_in_lookback(store: Store, account_id: str, days: int | None = None) -> list[dict]:
    # Product events for this company inside the last N days before export_date.
    # account_id = company (byr_… / spl_…)
    # days       = window length; default = settings lookback_days (90)
    days = days if days is not None else store.settings["lookback_days"]
    start = window_start(store.export_date, days)
    end = datetime.combine(store.export_date, datetime.min.time())
    out = []
    for row in store.events_by_account.get(account_id, []):
        at = row.get("_at")
        if at is not None and start <= at < end:
            out.append(row)
    return out


def has_event(store: Store, account_id: str, event_type: str, days: int | None = None) -> bool:
    # True if this company has at least one event of this type in the lookback.
    # event_type = e.g. "award_won", "package_created", "bid_started"
    return any(e["event_type"] == event_type for e in events_in_lookback(store, account_id, days))


def actors_for(store: Store, account_id: str, event_types: set[str], days: int | None = None) -> set[str]:
    # Which people (user_ids) actually did one of these event types.
    # Used so we email the person who took the action, not a random sibling.
    users: set[str] = set()
    for e in events_in_lookback(store, account_id, days):
        if e["event_type"] in event_types and e.get("user_id"):
            users.add(e["user_id"])
    return users


def last_event_at(store: Store, account_id: str) -> datetime | None:
    # Timestamp of the most recent product event on this account (any type).
    times = [e["_at"] for e in store.events_by_account.get(account_id, []) if e.get("_at")]
    return max(times) if times else None


def call_blocks_marketing(store: Store, account_id: str) -> bool:
    # True when our hand-written call fact says do not mail yet (marketing_ok = false).
    # Looks up settings.contextual_call_facts[account_id] — does not re-read the transcript.
    fact = store.settings.get("contextual_call_facts", {}).get(account_id)
    if not fact:
        return False
    return fact.get("marketing_ok") is False


def is_quiet_account(store: Store, account_id: str, segment: str) -> bool:
    # Quiet = no product events in quiet_days, and no call saying "wait".
    # A future project date on the calendar is NOT treated as engagement.
    # segment is unused (same rule for buyers and suppliers); kept so call sites stay readable.
    del segment
    quiet_days = store.settings["quiet_days"]
    recent = events_in_lookback(store, account_id, quiet_days)
    if recent:
        return False
    if call_blocks_marketing(store, account_id):
        # Explicit "do not mail before …"; quiet journey must not fire.
        return False
    if not store.events_by_account.get(account_id):
        return True
    last = last_event_at(store, account_id)
    if last is None:
        return True
    return last < window_start(store.export_date, quiet_days)


def project_ending_soon(store: Store, account_id: str) -> list[dict]:
    # Buyer projects that are not completed and whose planned_end_date falls
    # between export_date and export_date + soon_days (default 14).
    # Returns the matching project rows (may be empty).
    soon = store.settings["soon_days"]
    end_limit = store.export_date + timedelta(days=soon)
    hits = []
    for project in store.projects_by_account.get(account_id, []):
        if project["status"] == "completed":
            continue
        end = project.get("_end")
        if end is None:
            continue
        if store.export_date <= end <= end_limit:
            hits.append(project)
    return hits


def enrichment_news(store: Store, account_id: str) -> dict | None:
    # Optional news row for contextual upgrade — only if match_confidence is high
    # and there is a non-empty news_signal. Else None (do not invent news).
    row = store.enrichment.get(account_id)
    if not row:
        return None
    if row.get("match_confidence") != "high":
        return None
    if not (row.get("news_signal") or "").strip():
        return None
    return row


def created_not_published(store: Store, account_id: str) -> bool:
    # Buyer signal: made a package in the lookback, never published one.
    return has_event(store, account_id, "package_created") and not has_event(
        store, account_id, "package_published"
    )


def bids_no_award(store: Store, account_id: str) -> bool:
    # Buyer signal: got bids back, has not awarded yet.
    return has_event(store, account_id, "bids_received") and not has_event(
        store, account_id, "award_made"
    )


def spl_award_value(store: Store, account_id: str) -> bool:
    # Supplier signal: won an award (premium path). We measure later bids/awards —
    # there is no free→premium plan flip in this extract.
    return has_event(store, account_id, "award_won")


def spl_bid_in_progress(store: Store, account_id: str) -> bool:
    # Supplier signal: started a bid, has not submitted it.
    return has_event(store, account_id, "bid_started") and not has_event(
        store, account_id, "bid_submitted"
    )


def spl_profile_then_view(store: Store, account_id: str) -> bool:
    # Supplier signal: updated profile and still has not submitted a bid
    # (early activation on the bidding path).
    if not has_event(store, account_id, "profile_updated"):
        return False
    if has_event(store, account_id, "bid_submitted"):
        return False
    return True
