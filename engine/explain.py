"""One real contact per demo switch, traced with the same rules as the dry run.

Does not send and does not rewrite plan.csv. Run:

    python3 -m engine.explain

Reads settings.json and data/. Writes output/switch-traces.json.
"""

from __future__ import annotations

import json
from pathlib import Path

from .decide import _journey_defs, decide_all, match_buyer, match_supplier, personalisation_level, pick_buyer_recipients
from .guardrails import check_guardrails, sends_in_window
from .load import Store, as_bool, load_settings, load_store
from .signals import call_blocks_marketing, enrichment_news
from . import signals


# What the room calls each journey, in the order the dry run already uses.
HAPPENED = {
    "spl_award_value": "Won work",
    "spl_bid_finish": "A bid is open",
    "spl_profile_activate": "A profile changed",
    "spl_reactivation": "Quiet, nothing stronger",
    "byr_publish_nudge": "A package is unpublished",
    "byr_project_ending": "A project ends soon",
    "byr_award_followup": "Bids, and no award",
    "byr_reactivation": "Quiet, nothing stronger",
}

BEAT = {
    "spl_award_value": ("Won", "Won work", "The work you just won"),
    "spl_bid_finish": ("Bid", "A bid is open", "The bid you started"),
    "spl_profile_activate": ("Profile", "A profile changed", "Your profile"),
    "spl_reactivation": ("Quiet", "Quiet, nothing stronger", "We miss you"),
    "byr_publish_nudge": ("Publish", "A package is unpublished", "The package is still a draft"),
    "byr_project_ending": ("Ending", "A project ends soon", "The project is ending"),
    "byr_award_followup": ("Bids", "Bids, and no award", "The bids are in"),
    "byr_reactivation": ("Quiet", "Quiet, nothing stronger", "We miss you"),
}

LEVEL = {
    "generic": "Stay plain",
    "segment": "About the group",
    "contextual": "One careful fact",
}

GUARD = {
    "test_account": "A test account",
    "no_consent": "No consent",
    "holdout": "Held back",
    "unsub_or_complaint": "They asked to stop",
    "frequency_cap": "Already at the cap",
}


def _skip() -> dict:
    return {"state": "skip", "note": "Not reached"}


def _pass(note: str = "Passed") -> dict:
    return {"state": "pass", "note": note}


def _stop(why: str) -> dict:
    return {"state": "stop", "note": "Stopped · " + why}


def _account_choice(store: Store, account: dict, contacts: list[dict]):
    # Same recipient rule as decide_all. Test accounts are not scored.
    if as_bool(account.get("is_test", "false")):
        return None, set()
    segment = account["segment"]
    match = match_supplier(store, account) if segment == "supplier" else match_buyer(store, account)
    if match is None:
        return None, set()
    if segment == "buyer":
        return match, pick_buyer_recipients(store, account["account_id"], contacts, match)
    eligible_ids = {
        c["user_id"]
        for c in contacts
        if c["email_consent"] == "yes" and not as_bool(c.get("in_holdout", "false"))
    }
    if match.actor_user_ids:
        actors = match.actor_user_ids & eligible_ids
        return match, (actors if actors else eligible_ids)
    return match, eligible_ids


def explain_contact(store: Store, user_id: str) -> dict:
    # Walk one person in the same order as the dry run and record six checks.
    # The last check is always "not sent": send_enabled stays false.
    contact = next(c for c in store.contacts if c["user_id"] == user_id)
    account = store.accounts[contact["account_id"]]
    contacts = [c for c in store.contacts if c["account_id"] == contact["account_id"]]
    match, chosen = _account_choice(store, account, contacts)
    planned = match.emails_in_7_days if match else 1
    guard = check_guardrails(store, contact, account, planned_emails=planned)
    call_wait = call_blocks_marketing(store, contact["account_id"])
    days = store.settings["quiet_days"]

    steps = [_skip() for _ in range(6)]
    if guard.blocked:
        why = GUARD.get(guard.reason, guard.reason)
        if guard.reason == "frequency_cap":
            prior = sends_in_window(store, user_id)
            why = f"Already {prior} in {store.settings['frequency_days']} days"
        steps[0] = _stop(why)
        decision = "stop"
        plain = _plain_stop(guard.reason, prior=sends_in_window(store, user_id) if guard.reason == "frequency_cap" else None)
    elif call_wait:
        steps[0] = _pass()
        steps[1] = _stop("A call said not yet")
        decision = "call"
        fact = store.settings["contextual_call_facts"][contact["account_id"]]
        plain = fact.get("fact") or "A call on this account asked for no marketing yet."
    elif match is None:
        steps[0] = _pass()
        steps[1] = _pass()
        steps[2] = _stop("Nothing matched")
        decision = "none"
        plain = "Nothing in the data matched an email, and they are not quiet yet. No email this week."
    elif user_id not in chosen:
        happened = _happened(match.process, days)
        steps[0] = _pass()
        steps[1] = _pass()
        steps[2] = _pass("Passed · " + happened)
        steps[3] = _stop("Not this person")
        decision = "sibling"
        plain = (
            f"The account has {len(contacts)} people. The program picks one, not the whole office. "
            "This person was not the one."
        )
    else:
        happened = _happened(match.process, days)
        level, _tags = personalisation_level(store, contact["account_id"], match.level)
        steps[0] = _pass()
        steps[1] = _pass()
        steps[2] = _pass("Passed · " + happened)
        steps[3] = _pass("Passed" if len(contacts) == 1 else "Passed · One person")
        steps[4] = _pass("Passed · " + LEVEL.get(level, level))
        steps[5] = {"state": "wait", "note": "Waiting · Nothing sent"}
        decision = "enter"
        plain = _plain_enter(match.process, days)

    company = contact.get("company_name") or account.get("name") or contact["account_id"]
    role = contact.get("role") or "contact"
    city = contact.get("city") or ""
    who = _short(company)
    place = company + (f", {city}" if city else "")
    note = f"{place}. {role}. {plain} Id {user_id}. Nothing was sent."
    desk = _desk(decision, match.process if match else "", days, steps)
    cards = _cards(decision, who, match.process if match else "", days)
    calls = _calls(store, contact, account, match, chosen, guard, call_wait, decision)
    return {
        "user_id": user_id,
        "company": company,
        "role": role,
        "city": city,
        "people": len(contacts),
        "action": "enter" if decision == "enter" else "no_send",
        "process": match.process if match and decision == "enter" else "",
        "note": note,
        "steps": steps,
        "desk": desk,
        "calls": calls,
        **cards,
    }


def _log(calls: list[dict], fn: str, result: str, depth: int = 0) -> None:
    calls.append({"fn": fn, "result": result, "depth": depth})


def _ids(users: set[str]) -> str:
    if not users:
        return "none"
    shown = ", ".join(sorted(users)[:4])
    extra = len(users) - 4
    return shown if extra <= 0 else f"{shown} +{extra}"


def _walk_supplier(store: Store, account_id: str, calls: list[dict]) -> None:
    # Same order as match_supplier. Stop at the first true story. Earlier false checks did run.
    for journey in _journey_defs(store, "supplier"):
        jid = journey["id"]
        if jid == "spl_award_value":
            hit = signals.spl_award_value(store, account_id)
            _log(calls, "signals.spl_award_value", "true" if hit else "false", 1)
            if hit:
                _log(calls, "signals.actors_for", _ids(signals.actors_for(store, account_id, {"award_won"})), 1)
                return
        elif jid == "spl_bid_in_progress":
            hit = signals.spl_bid_in_progress(store, account_id)
            _log(calls, "signals.spl_bid_in_progress", "true" if hit else "false", 1)
            if hit:
                _log(calls, "signals.actors_for", _ids(signals.actors_for(store, account_id, {"bid_started"})), 1)
                return
        elif jid == "spl_profile_then_view":
            hit = signals.spl_profile_then_view(store, account_id)
            _log(calls, "signals.spl_profile_then_view", "true" if hit else "false", 1)
            if hit:
                _log(calls, "signals.actors_for", _ids(signals.actors_for(store, account_id, {"profile_updated", "package_viewed"})), 1)
                viewed = signals.has_event(store, account_id, "package_viewed")
                _log(calls, "signals.has_event", "package_viewed " + ("true" if viewed else "false"), 1)
                return
        elif jid == "spl_quiet_free":
            hit = signals.is_quiet_account(store, account_id, "supplier")
            _log(calls, "signals.is_quiet_account", "true" if hit else "false", 1)
            if hit:
                return


def _walk_buyer(store: Store, account_id: str, calls: list[dict]) -> None:
    # Same order as match_buyer. Stop at the first true story.
    for journey in _journey_defs(store, "buyer"):
        jid = journey["id"]
        if jid == "byr_created_not_published":
            hit = signals.created_not_published(store, account_id)
            _log(calls, "signals.created_not_published", "true" if hit else "false", 1)
            if hit:
                _log(calls, "signals.actors_for", _ids(signals.actors_for(store, account_id, {"package_created"})), 1)
                return
        elif jid == "byr_project_ending":
            ending = signals.project_ending_soon(store, account_id)
            _log(calls, "signals.project_ending_soon", "none" if not ending else f"{len(ending)} projects", 1)
            if ending:
                return
        elif jid == "byr_bids_no_award":
            hit = signals.bids_no_award(store, account_id)
            _log(calls, "signals.bids_no_award", "true" if hit else "false", 1)
            if hit:
                _log(calls, "signals.actors_for", _ids(signals.actors_for(store, account_id, {"bids_received", "package_published"})), 1)
                return
        elif jid == "byr_quiet":
            hit = signals.is_quiet_account(store, account_id, "buyer")
            _log(calls, "signals.is_quiet_account", "true" if hit else "false", 1)
            if hit:
                return


def _calls(store, contact, account, match, chosen, guard, call_wait, decision) -> list[dict]:
    # Functions that actually ran for this person, in the dry-run order.
    # A later "not called" line means the program had already stopped.
    calls: list[dict] = []
    segment = account["segment"]
    if as_bool(account.get("is_test", "false")):
        _log(calls, "match_" + segment, "not called · test account")
    elif segment == "supplier" and account.get("plan") != "free":
        _log(calls, "match_supplier", "not scored · plan is not free")
    elif segment == "supplier":
        _log(calls, "match_supplier", "called")
        _walk_supplier(store, account["account_id"], calls)
    else:
        _log(calls, "match_buyer", "called")
        _walk_buyer(store, account["account_id"], calls)
        if match is not None:
            _log(calls, "pick_buyer_recipients", f"{len(chosen)} chosen")

    early = {"test_account", "no_consent", "holdout", "unsub_or_complaint"}
    if guard.blocked and guard.reason in early:
        _log(calls, "check_guardrails", guard.reason)
        _log(calls, "sends_in_window", "not called", 1)
        _log(calls, "call_blocks_marketing", "not called")
        _log(calls, "personalisation_level", "not called")
    else:
        prior = sends_in_window(store, contact["user_id"])
        _log(calls, "check_guardrails", guard.reason or "clear")
        _log(calls, "sends_in_window", str(prior), 1)
        if guard.blocked:
            _log(calls, "call_blocks_marketing", "not called")
            _log(calls, "personalisation_level", "not called")
        else:
            _log(calls, "call_blocks_marketing", "true" if call_wait else "false")
            if decision == "enter":
                level, _tags = personalisation_level(store, contact["account_id"], match.level)
                news = enrichment_news(store, contact["account_id"])
                _log(calls, "personalisation_level", level)
                _log(calls, "signals.enrichment_news", "hit" if news else "none", 1)
            else:
                _log(calls, "personalisation_level", "not called")
    _log(calls, "send", "not called · off switch stays off")
    return calls


def _short(company: str) -> str:
    # Card titles stay on one line. Cut at a word, not in the middle of GmbH.
    if len(company) <= 32:
        return company
    cut = company[:32].rsplit(" ", 1)[0].rstrip(" ,.-")
    return (cut or company[:32].rstrip()) + "…"


def _happened(process: str, quiet_days: int) -> str:
    if process in {"spl_reactivation", "byr_reactivation"}:
        return f"{quiet_days} days, nothing stronger"
    return HAPPENED.get(process, process or "A match")


def _plain_stop(reason: str, prior: int | None) -> str:
    if reason == "test_account":
        return "This is a test account. A test account never gets a marketing email."
    if reason == "no_consent":
        return "Consent is no. The program stops there."
    if reason == "holdout":
        return "This person is held back on purpose. The program stops before it asks what just happened."
    if reason == "unsub_or_complaint":
        return "They unsubscribed or complained on an earlier email. That ends it."
    if reason == "frequency_cap":
        return f"Already {prior} emails in the window. Another one does not go."
    return "The program stopped."


def _plain_enter(process: str, quiet_days: int) -> str:
    if process == "spl_award_value":
        return "They won work. The checks passed. The program would write one email about the win."
    if process == "spl_bid_finish":
        return "A bid was started and not submitted. The program would write one email about that."
    if process == "spl_profile_activate":
        return "A profile was updated and no bid was submitted. The program would write one email about that."
    if process in {"spl_reactivation", "byr_reactivation"}:
        return f"Nothing stronger happened. Quiet here means {quiet_days} days. The program would write we miss you."
    if process == "byr_project_ending":
        return "A project ends inside the soon window. That email beats a generic hello."
    if process == "byr_publish_nudge":
        return "A package was created and not published. The program would write one email about that."
    if process == "byr_award_followup":
        return "Bids came in and no award was made. The program would write one email about that."
    return "The checks passed. The program would write one email."


def _desk(decision: str, process: str, quiet_days: int, steps: list[dict]) -> dict:
    if decision != "enter":
        why = ""
        for step in steps:
            if step["state"] == "stop":
                why = step["note"].replace("Stopped · ", "")
        return {"play": "stops", "why": why or "No email."}
    beat, event, subject = BEAT.get(process, ("Match", "A match", "One email"))
    if process in {"spl_reactivation", "byr_reactivation"}:
        event = f"{quiet_days} days with nothing"
    return {"play": "goes", "beat": beat, "event": event, "subject": subject}


def _cards(decision: str, who: str, process: str, quiet_days: int) -> dict:
    happened = _happened(process, quiet_days) if process else "Nothing matched"
    if decision == "enter":
        return {
            "mode": "split",
            "quiet": process in {"spl_reactivation", "byr_reactivation"},
            "short": quiet_days == 30,
            "leftTag": "Would get the email",
            "left": who,
            "leftAnswer": f"One email. {happened}.",
            "rightTag": "Still off",
            "right": "The dry run",
            "rightAnswer": "Nothing sent.",
            "meter": f"{quiet_days} days with nothing from them. Then we miss you can run." if process in {"spl_reactivation", "byr_reactivation"} else "",
        }
    answer = {
        "stop": "Do not email.",
        "call": "Do not email.",
        "none": "No email this week.",
        "sibling": "Not this person.",
    }[decision]
    title = {
        "stop": "Do not email",
        "call": "A call said not yet",
        "none": "Nothing matched",
        "sibling": "Not this person",
    }[decision]
    return {
        "mode": "hold",
        "quiet": False,
        "short": False,
        "leftTag": "Would have been",
        "left": who,
        "leftAnswer": "That email waits.",
        "rightTag": "Stop",
        "right": title,
        "rightAnswer": answer,
        "meter": "",
    }


def _first(rows: list[dict], pred) -> dict | None:
    for row in rows:
        if pred(row):
            return row
    return None


def pick_examples(store: Store) -> dict[str, dict]:
    # One real row from this extract for each switch in the demo.
    # quiet_days is set to 30 only in memory, then put back.
    rows, _blocked = decide_all(store)
    by_id = {row["user_id"]: row for row in rows}

    def take(key: str, row: dict | None) -> None:
        if row is None:
            missing.append(key)
            return
        traced = explain_contact(store, row["user_id"])
        if traced["action"] != row["action"]:
            raise SystemExit(f"{key} {row['user_id']} trace action {traced['action']} != plan {row['action']}")
        chosen[key] = traced

    chosen: dict[str, dict] = {}
    missing: list[str] = []
    take("send", _first(rows, lambda r: r["action"] == "enter" and r["process"] == "spl_award_value"))
    take("hold", _first(rows, lambda r: r["blocked_by"] == "holdout"))
    take("stop", _first(rows, lambda r: r["blocked_by"] == "unsub_or_complaint"))
    take("consent", _first(rows, lambda r: r["blocked_by"] == "no_consent"))
    take("test", _first(rows, lambda r: r["blocked_by"] == "test_account"))
    take("cap", _first(rows, lambda r: r["blocked_by"] == "frequency_cap"))
    take("talking", _first(rows, lambda r: r["reason"].startswith("Call fact")))
    take("none", _first(rows, lambda r: r["reason"].startswith("No journey")))
    take("office", _first(rows, lambda r: r["reason"].startswith("Sibling contact")))
    take("quiet45", _first(rows, lambda r: r["action"] == "enter" and r["process"] in {"spl_reactivation", "byr_reactivation"}))
    take("soon", _first(rows, lambda r: r["action"] == "enter" and r["process"] == "byr_project_ending"))

    store.settings["quiet_days"] = 30
    try:
        rows_30, _ = decide_all(store)
    finally:
        store.settings["quiet_days"] = 45
    quiet_30 = None
    for row in rows_30:
        old = by_id.get(row["user_id"])
        if not old:
            continue
        if row["action"] == "enter" and row["process"] in {"spl_reactivation", "byr_reactivation"}:
            if old["action"] == "no_send" and old["reason"].startswith("No journey"):
                quiet_30 = row
                break
    if quiet_30:
        store.settings["quiet_days"] = 30
        try:
            take("quiet30", quiet_30)
            chosen["quiet30"]["note"] = chosen["quiet30"]["note"].replace(
                "Nothing stronger happened. Quiet here means 30 days.",
                "At 45 days nothing matched. At 30 days this same account is quiet, and nothing stronger won.",
            )
        finally:
            store.settings["quiet_days"] = 45
    else:
        missing.append("quiet30")
    if missing:
        raise SystemExit("No real row for: " + ", ".join(missing))
    return chosen


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    settings = load_settings(root / "settings.json")
    store = load_store(root / "data", settings)
    chosen = pick_examples(store)
    out = root / "output" / "switch-traces.json"
    out.write_text(json.dumps(chosen, ensure_ascii=False, indent=2) + "\n")
    print(f"Wrote {len(chosen)} traces to {out}")
    for key, row in chosen.items():
        stop = next((s["note"] for s in row["steps"] if s["state"] in {"stop", "wait"}), "")
        print(f"  {key}: {row['user_id']} {row['action']} {stop}")


if __name__ == "__main__":
    main()
