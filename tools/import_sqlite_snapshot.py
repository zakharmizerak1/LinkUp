"""Import a verified SQLite snapshot into an empty, isolated PostgreSQL database."""

import argparse
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3

from sqlalchemy import create_engine, func, make_url, select, text

from app.models import Base


ORDER = ("users", "categories", "interests", "user_interests", "activities",
         "join_requests", "conversations", "messages")
TIMESTAMPS = {"created_at", "starts_at"}


def normalized_time(value):
    parsed = datetime.fromisoformat(value)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def eligible_rows(snapshot):
    data = {name: [dict(row) for row in snapshot.execute(f"SELECT * FROM {name}")] for name in ORDER}
    selected = {name: [] for name in ORDER}
    reasons = Counter()
    kept_users = set()
    email_counts = Counter(row["email"].strip().lower() for row in data["users"])

    for row in data["users"]:
        email = row["email"].strip().lower()
        if email == "demo@linkup.local" or not email or email_counts[email] > 1:
            reasons["demo_or_ambiguous_account"] += 1
            continue
        row["email"] = email
        kept_users.add(row["id"])
        selected["users"].append(row)
    for name in ("categories", "interests"):
        selected[name] = data[name]
    selected["user_interests"] = [row for row in data["user_interests"] if row["user_id"] in kept_users]

    kept_activities = set()
    for row in data["activities"]:
        if row["host_id"] not in kept_users or datetime.fromisoformat(row["starts_at"]).tzinfo is None:
            reasons["excluded_host_or_unknown_start_timezone"] += 1
            continue
        kept_activities.add(row["id"])
        selected["activities"].append(row)
    selected["join_requests"] = [row for row in data["join_requests"]
                                 if row["activity_id"] in kept_activities and row["user_id"] in kept_users]
    selected["conversations"] = [row for row in data["conversations"] if row["activity_id"] in kept_activities]
    kept_chats = {row["id"] for row in selected["conversations"]}
    selected["messages"] = [row for row in data["messages"]
                            if row["conversation_id"] in kept_chats and row["sender_id"] in kept_users]
    return data, selected, reasons


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    args = parser.parse_args()
    url = make_url(os.environ["LINKUP_IMPORT_TEST_URL"])
    if url.drivername != "postgresql+psycopg":
        raise SystemExit("Set LINKUP_IMPORT_TEST_URL to an isolated PostgreSQL database.")
    with closing(sqlite3.connect(args.snapshot.resolve().as_uri() + "?mode=ro", uri=True)) as snapshot:
        snapshot.row_factory = sqlite3.Row
        if snapshot.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise SystemExit("Invalid SQLite snapshot.")
        if snapshot.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise SystemExit("The SQLite snapshot has orphaned references.")
        source, rows, reasons = eligible_rows(snapshot)

    engine = create_engine(url, hide_parameters=True)
    inserted = {}
    with engine.begin() as target:
        tables = Base.metadata.tables
        if any(target.scalar(select(func.count()).select_from(table)) for table in tables.values()):
            raise SystemExit("Target contains data. Use a new disposable database.")
        for name in ORDER:
            table = tables[name]
            records = [
                {key: normalized_time(value) if key in TIMESTAMPS else value
                 for key, value in row.items() if key in table.c}
                for row in rows[name]
            ]
            if records:
                target.execute(table.insert(), records)
                if "id" in table.c:
                    target.execute(text("SELECT setval(pg_get_serial_sequence(:name, 'id'), :id, true)"),
                                   {"name": name, "id": max(row["id"] for row in records)})
            inserted[name] = target.scalar(select(func.count()).select_from(table))
            if inserted[name] != len(records):
                raise RuntimeError(f"Unexpected imported row count for {name}.")
    engine.dispose()
    print(json.dumps({
        "imported": inserted,
        "excluded": {name: len(source[name]) - inserted[name] for name in ORDER},
        "exclusion_reasons": reasons,
    }, sort_keys=True))


if __name__ == "__main__":
    main()
