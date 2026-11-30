"""Ordered journey selection and Buyer contact picking.

Brain of the engine: pick the first matching story per account, decide who
gets the email, set personalisation level, emit one plan row per contact.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from .guardrails import check_guardrails
from .load import Store, as_bool, parse_dt
from . import signals


# Column order written to output/plan.csv (one row per contact).
PLAN_COLUMNS = [
    "user_id",
    "account_id",
    "segment",
    "action",
    "process",
    "priority",
    "level",
    "signals",
    "reason",
    "blocked_by",
    "handover",
]


@dataclass
class AccountMatch:
    # The winning journey for one company (or None if nothing matched).
    # journey_id       = id from settings.json (e.g. spl_award_value)
    # process          = ActiveCampaign process name written to the plan
    # priority         = place in the ordered list (1 = first)
    # level            = default personalisation (generic / segment / contextual)
    # emails_in_7_days = how many emails this enter would add toward the cap
    # signal_tags      = short labels for the plan "signals" column
    # reason           = human why (also in the plan)
    # actor_user_ids   = people who did the triggering event (prefer mailing them)
    # account_level    = True when the story is about the whole company, not one actor
    # extra_handover   = optional extra text for Lifecycle (e.g. project ids)
    journey_id: str
    process: str
    priority: int
    level: str
    emails_in_7_days: int
    signal_tags: list[str]
    reason: str
    actor_user_ids: set[str] = field(default_factory=set)
    account_level: bool = False
    extra_handover: str = ""


def _journey_defs(store: Store, segment: str) -> list[dict]:
    # Pull the ordered journey list for Supplier or Buyer from settings.json.
    # segment = "supplier" or "buyer"
    key = "spl_journeys" if segment == "supplier" else "byr_journeys"
    return store.settings[key]


def match_supplier(store: Store, account: dict) -> AccountMatch | None:
    # Walk Supplier journeys in settings order; first match wins.
    # Only free-plan suppliers get these marketing journeys.
    # account = one accounts.csv row (must include account_id and plan).
    if account.get("plan") != "free":
        return None
    account_id = account["account_id"]
    for journey in _journey_defs(store, "supplier"):
        jid = journey["id"]
        if jid == "spl_award_value" and signals.spl_award_value(store, account_id):
            actors = signals.actors_for(store, account_id, {"award_won"})
            return AccountMatch(
                journey_id=jid,
                process=journey["process"],
                priority=journey["priority"],
                level=journey["level"],
                emails_in_7_days=journey["emails_in_7_days"],
                signal_tags=["award_won", "plan:free"],
                reason="Free Supplier won an award; reinforce value toward premium without claiming an upgrade event.",
                actor_user_ids=actors,
                account_level=False,
            )
        if jid == "spl_bid_in_progress" and signals.spl_bid_in_progress(store, account_id):
            actors = signals.actors_for(store, account_id, {"bid_started"})
            return AccountMatch(
                journey_id=jid,
                process=journey["process"],
                priority=journey["priority"],
                level=journey["level"],
                emails_in_7_days=journey["emails_in_7_days"],
                signal_tags=["bid_started", "no_bid_submitted", "plan:free"],
                reason="Free Supplier started a bid and has not submitted it yet.",
                actor_user_ids=actors,
                account_level=False,
            )
        if jid == "spl_profile_then_view" and signals.spl_profile_then_view(store, account_id):
            actors = signals.actors_for(store, account_id, {"profile_updated", "package_viewed"})
            tags = ["profile_updated", "plan:free"]
            if signals.has_event(store, account_id, "package_viewed"):
                tags.append("package_viewed")
            return AccountMatch(
                journey_id=jid,
                process=journey["process"],
                priority=journey["priority"],
                level=journey["level"],
                emails_in_7_days=journey["emails_in_7_days"],
                signal_tags=tags,
                reason="Free Supplier updated their profile and has not submitted a bid yet.",
                actor_user_ids=actors,
                account_level=False,
            )
        if jid == "spl_quiet_free" and signals.is_quiet_account(store, account_id, "supplier"):
            return AccountMatch(
                journey_id=jid,
                process=journey["process"],
                priority=journey["priority"],
                level=journey["level"],
                emails_in_7_days=journey["emails_in_7_days"],
                signal_tags=[f"quiet_{store.settings['quiet_days']}d", "plan:free"],
                reason="Free Supplier has gone quiet with no recent product activity.",
                actor_user_ids=set(),
                account_level=True,
            )
    return None


def match_buyer(store: Store, account: dict) -> AccountMatch | None:
    # Walk Buyer journeys in settings order; first match wins.
    # account = one Buyer accounts.csv row.
    account_id = account["account_id"]
    for journey in _journey_defs(store, "buyer"):
        jid = journey["id"]
        if jid == "byr_created_not_published" and signals.created_not_published(store, account_id):
            actors = signals.actors_for(store, account_id, {"package_created"})
            return AccountMatch(
                journey_id=jid,
                process=journey["process"],
                priority=journey["priority"],
                level=journey["level"],
                emails_in_7_days=journey["emails_in_7_days"],
                signal_tags=["package_created", "no_package_published"],
                reason="Buyer created a package in the lookback and has not published one.",
                actor_user_ids=actors,
                account_level=False,
            )
        if jid == "byr_project_ending":
            ending = signals.project_ending_soon(store, account_id)
            if ending:
                ids = ",".join(p["project_id"] for p in ending[:3])
                return AccountMatch(
                    journey_id=jid,
                    process=journey["process"],
                    priority=journey["priority"],
                    level=journey["level"],
                    emails_in_7_days=journey["emails_in_7_days"],
                    signal_tags=[f"project_ending_{store.settings['soon_days']}d"],
                    reason="Buyer has a non-completed project with a planned end inside the soon window.",
                    actor_user_ids=set(),
                    account_level=True,
                    extra_handover=f"projects={ids}",
                )
        if jid == "byr_bids_no_award" and signals.bids_no_award(store, account_id):
            actors = signals.actors_for(store, account_id, {"bids_received", "package_published"})
            return AccountMatch(
                journey_id=jid,
                process=journey["process"],
                priority=journey["priority"],
                level=journey["level"],
                emails_in_7_days=journey["emails_in_7_days"],
                signal_tags=["bids_received", "no_award_made"],
                reason="Buyer received bids in the lookback and has not made an award.",
                actor_user_ids=actors,
                account_level=False,
            )
        if jid == "byr_quiet" and signals.is_quiet_account(store, account_id, "buyer"):
            return AccountMatch(
                journey_id=jid,
                process=journey["process"],
                priority=journey["priority"],
                level=journey["level"],
                emails_in_7_days=journey["emails_in_7_days"],
                signal_tags=[f"quiet_{store.settings['quiet_days']}d"],
                reason="Buyer is quiet with no live project or package excuse in the data.",
                actor_user_ids=set(),
                account_level=True,
            )
    return None


def pick_buyer_recipients(
    store: Store,
    account_id: str,
    contacts: list[dict],
    match: AccountMatch,
) -> set[str]:
    # Who on this Buyer account may receive the journey email.
    # contacts = all contacts.csv rows for this account_id
    # Rule: eligible = consent yes, not holdout, not test.
    # Prefer people in match.actor_user_ids (did the triggering event).
    # Else pick one person: most recent last_login_at, admin only as tie-break.
    # Returns a set of user_ids (siblings get no_send later).
    eligible = [
        c
        for c in contacts
        if c["email_consent"] == "yes"
        and not as_bool(c.get("in_holdout", "false"))
        and not as_bool(store.accounts[account_id].get("is_test", "false"))
    ]
    if not eligible:
        return set()

    if match.actor_user_ids:
        actors = {c["user_id"] for c in eligible if c["user_id"] in match.actor_user_ids}
        if actors:
            return actors

    def sort_key(c: dict):
        login = parse_dt(c.get("last_login_at")) or datetime.min
        role_rank = 0 if c.get("role") == "admin" else 1
        return (-login.timestamp() if login != datetime.min else 0, role_rank, c["user_id"])

    chosen = sorted(eligible, key=sort_key)[0]
    return {chosen["user_id"]}


def personalisation_level(store: Store, account_id: str, base_level: str) -> tuple[str, list[str]]:
    # Start from the journey's default level; upgrade to "contextual" when we have
    # a trusted marketing-ok call fact (medium/high) or high-confidence news.
    # Returns (level_string, list of short fact tags for the plan).
    tags: list[str] = []
    level = base_level
    call_fact = store.settings.get("contextual_call_facts", {}).get(account_id)
    if call_fact and call_fact.get("marketing_ok") and call_fact.get("confidence") in {
        "medium",
        "high",
    }:
        level = "contextual"
        tags.append(f"call:{call_fact['call_id']}:{call_fact['fact_type']}")
    news = signals.enrichment_news(store, account_id)
    if news:
        if level != "contextual":
            level = "contextual"
        tags.append(f"news:{news['news_signal'][:40]}")
    return level, tags


def build_handover(
    store: Store,
    account: dict,
    contact: dict,
    match: AccountMatch | None,
    level_tags: list[str],
) -> str:
    # Extra context string for Lifecycle (owner, role, plan, journey, call fact).
    # Owner alone is information — not a mute. Written into plan.csv "handover".
    parts = [
        f"owner={account.get('owner') or 'none'}",
        f"role={contact.get('role')}",
        f"plan={account.get('plan')}",
    ]
    if account.get("trade"):
        parts.append(f"trade={account['trade']}")
    if match:
        parts.append(f"journey={match.journey_id}")
        if match.extra_handover:
            parts.append(match.extra_handover)
    call_fact = store.settings.get("contextual_call_facts", {}).get(account["account_id"])
    if call_fact and call_fact.get("marketing_ok"):
        parts.append(f"call_fact={call_fact['fact_type']}|conf={call_fact['confidence']}")
    if level_tags:
        parts.append("facts=" + ";".join(level_tags))
    return "; ".join(parts)


def decide_all(store: Store) -> tuple[list[dict], list[str]]:
    # Score every contact once. Returns:
    #   rows          = plan.csv rows (enter / no_send / blocked)
    #   blocked_lines = text lines for blocked.log (counts header + detail)
    #
    # Pass 1: for each account, pick the winning journey and the recipient set.
    # Pass 2: for each contact, apply guardrails → call wait → journey → who → level.
    by_account: dict[str, list[dict]] = {}
    for contact in store.contacts:
        by_account.setdefault(contact["account_id"], []).append(contact)

    rows: list[dict] = []
    blocked_lines: list[str] = []
    blocked_counts: dict[str, int] = {}

    # Pre-compute account matches once (not once per contact on multi-contact Buyers).
    matches: dict[str, AccountMatch | None] = {}
    recipients: dict[str, set[str]] = {}
    for account_id, account in store.accounts.items():
        segment = account["segment"]
        if as_bool(account.get("is_test", "false")):
            matches[account_id] = None
            recipients[account_id] = set()
            continue
        if segment == "supplier":
            matches[account_id] = match_supplier(store, account)
        else:
            matches[account_id] = match_buyer(store, account)
        match = matches[account_id]
        contacts = by_account.get(account_id, [])
        if match is None:
            recipients[account_id] = set()
        elif segment == "buyer":
            recipients[account_id] = pick_buyer_recipients(store, account_id, contacts, match)
        else:
            # Supplier: prefer actors; else all eligible contacts on the account (usually one).
            eligible_ids = {
                c["user_id"]
                for c in contacts
                if c["email_consent"] == "yes" and not as_bool(c.get("in_holdout", "false"))
            }
            if match.actor_user_ids:
                actors = match.actor_user_ids & eligible_ids
                recipients[account_id] = actors if actors else eligible_ids
            else:
                recipients[account_id] = eligible_ids

    for contact in store.contacts:
        account = store.accounts[contact["account_id"]]
        segment = account["segment"]
        match = matches[contact["account_id"]]
        planned = match.emails_in_7_days if match else 1
        guard = check_guardrails(store, contact, account, planned_emails=planned)

        if guard.blocked:
            blocked_counts[guard.reason] = blocked_counts.get(guard.reason, 0) + 1
            blocked_lines.append(
                f"{contact['user_id']} account={contact['account_id']} segment={segment} "
                f"blocked_by={guard.reason}"
            )
            rows.append(
                {
                    "user_id": contact["user_id"],
                    "account_id": contact["account_id"],
                    "segment": segment,
                    "action": "no_send",
                    "process": "",
                    "priority": "",
                    "level": "",
                    "signals": "",
                    "reason": f"Blocked by guardrail: {guard.reason}.",
                    "blocked_by": guard.reason,
                    "handover": build_handover(store, account, contact, None, []),
                }
            )
            continue

        # Explicit call "no marketing" → no_send even if a journey matched.
        if signals.call_blocks_marketing(store, contact["account_id"]):
            fact = store.settings["contextual_call_facts"][contact["account_id"]]
            rows.append(
                {
                    "user_id": contact["user_id"],
                    "account_id": contact["account_id"],
                    "segment": segment,
                    "action": "no_send",
                    "process": "",
                    "priority": "",
                    "level": "",
                    "signals": f"call:{fact['call_id']}:{fact['fact_type']}",
                    "reason": "Call fact says marketing should wait; recorded for Lifecycle, no send.",
                    "blocked_by": "",
                    "handover": build_handover(store, account, contact, None, [fact["fact_type"]]),
                }
            )
            continue

        if match is None:
            rows.append(
                {
                    "user_id": contact["user_id"],
                    "account_id": contact["account_id"],
                    "segment": segment,
                    "action": "no_send",
                    "process": "",
                    "priority": "",
                    "level": "",
                    "signals": "",
                    "reason": "No journey matched; no send is a valid answer.",
                    "blocked_by": "",
                    "handover": build_handover(store, account, contact, None, []),
                }
            )
            continue

        chosen = recipients[contact["account_id"]]
        if contact["user_id"] not in chosen:
            rows.append(
                {
                    "user_id": contact["user_id"],
                    "account_id": contact["account_id"],
                    "segment": segment,
                    "action": "no_send",
                    "process": "",
                    "priority": "",
                    "level": "",
                    "signals": ",".join(match.signal_tags),
                    "reason": "Sibling contact selected for this account journey.",
                    "blocked_by": "",
                    "handover": build_handover(store, account, contact, match, []),
                }
            )
            continue

        level, level_tags = personalisation_level(store, contact["account_id"], match.level)
        signal_str = ",".join(match.signal_tags + level_tags)
        rows.append(
            {
                "user_id": contact["user_id"],
                "account_id": contact["account_id"],
                "segment": segment,
                "action": "enter",
                "process": match.process,
                "priority": str(match.priority),
                "level": level,
                "signals": signal_str,
                "reason": match.reason,
                "blocked_by": "",
                "handover": build_handover(store, account, contact, match, level_tags),
            }
        )

    # Summary header for the blocked log.
    summary = [
        f"Blocked log for export_date={store.export_date.isoformat()} "
        f"send_enabled={store.settings.get('send_enabled')}",
        "Counts by reason: "
        + ", ".join(f"{k}={v}" for k, v in sorted(blocked_counts.items()))
        if blocked_counts
        else "Counts by reason: none",
        "---",
    ]
    return rows, summary + blocked_lines
