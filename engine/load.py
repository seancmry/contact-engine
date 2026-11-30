"""Load the synthetic extract into memory."""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any


def parse_dt(value: str | None) -> datetime | None:
    # Turn an ISO timestamp string from a CSV into a Python datetime (no timezone).
    # value = cell text like "2026-10-01T12:00:00Z", or empty.
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00")).replace(tzinfo=None)


def parse_date(value: str | None) -> date | None:
    # Turn a date string into a date (first 10 chars = YYYY-MM-DD).
    if not value:
        return None
    return date.fromisoformat(value[:10])


def as_bool(value: str | bool) -> bool:
    # Platform CSVs store booleans as the text "true" / "false".
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() == "true"


@dataclass
class Store:
    # Everything the engine needs, already loaded. Other modules only read this bag.
    # settings          = settings.json (knobs + journeys + call facts)
    # export_date       = "today" for quiet / soon / frequency windows
    # accounts          = account_id → account row (segment, plan, owner, is_test)
    # contacts          = every person we will score (one plan row each)
    # events_by_*       = product events indexed for fast lookup
    # projects_by_account = Buyer projects (planned_end_date)
    # sends_by_user     = past marketing emails (frequency + unsub/complaint)
    # enrichment        = optional news row per account
    # unsub_or_complaint = user_ids who unsubscribed or complained on any past send
    settings: dict[str, Any]
    export_date: date
    accounts: dict[str, dict[str, Any]]
    contacts: list[dict[str, Any]]
    events_by_account: dict[str, list[dict[str, Any]]]
    events_by_user: dict[str, list[dict[str, Any]]]
    projects_by_account: dict[str, list[dict[str, Any]]]
    sends_by_user: dict[str, list[dict[str, Any]]]
    enrichment: dict[str, dict[str, Any]]
    unsub_or_complaint: set[str]
    event_types_by_account: dict[str, set[str]] = field(default_factory=dict)


def load_settings(path: Path) -> dict[str, Any]:
    # Read settings.json into a plain dict (quiet_days, journeys, send_enabled, …).
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def _read_csv(path: Path) -> list[dict[str, str]]:
    # One CSV file → list of row dicts (column name → cell text).
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def load_store(data_dir: Path, settings: dict[str, Any]) -> Store:
    # Read every Platform extract CSV under data_dir and build one Store.
    # Also pre-parses timestamps onto each event/send/project as "_at" / "_end"
    # so later code does not re-parse strings on every contact.
    accounts_rows = _read_csv(data_dir / "accounts.csv")
    contacts = _read_csv(data_dir / "contacts.csv")
    events = _read_csv(data_dir / "events.csv")
    projects = _read_csv(data_dir / "projects.csv")
    sends = _read_csv(data_dir / "sends.csv")
    enrichment_rows = _read_csv(data_dir / "enrichment.csv")

    accounts = {row["account_id"]: row for row in accounts_rows}
    events_by_account: dict[str, list[dict[str, Any]]] = defaultdict(list)
    events_by_user: dict[str, list[dict[str, Any]]] = defaultdict(list)
    event_types_by_account: dict[str, set[str]] = defaultdict(set)
    for row in events:
        row["_at"] = parse_dt(row["occurred_at"])
        events_by_account[row["account_id"]].append(row)
        if row.get("user_id"):
            events_by_user[row["user_id"]].append(row)
        event_types_by_account[row["account_id"]].add(row["event_type"])

    projects_by_account: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in projects:
        row["_end"] = parse_date(row["planned_end_date"])
        projects_by_account[row["account_id"]].append(row)

    sends_by_user: dict[str, list[dict[str, Any]]] = defaultdict(list)
    unsub_or_complaint: set[str] = set()
    for row in sends:
        row["_at"] = parse_dt(row["sent_at"])
        sends_by_user[row["user_id"]].append(row)
        if row.get("unsubscribed") == "1" or row.get("complained") == "1":
            unsub_or_complaint.add(row["user_id"])

    enrichment = {row["account_id"]: row for row in enrichment_rows}
    export_date = date.fromisoformat(settings["export_date"])

    return Store(
        settings=settings,
        export_date=export_date,
        accounts=accounts,
        contacts=contacts,
        events_by_account=dict(events_by_account),
        events_by_user=dict(events_by_user),
        projects_by_account=dict(projects_by_account),
        sends_by_user=dict(sends_by_user),
        enrichment=enrichment,
        unsub_or_complaint=unsub_or_complaint,
        event_types_by_account=dict(event_types_by_account),
    )


def window_start(export_date: date, days: int) -> datetime:
    # Start of a lookback window: export_date minus N days, at midnight.
    # Used for quiet_days, lookback_days, and the frequency rolling window.
    return datetime.combine(export_date - timedelta(days=days), datetime.min.time())
