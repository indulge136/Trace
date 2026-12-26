"""Read-only P0 cohort report. Never output individual answers or identities."""

import argparse
import json
from datetime import timedelta
from statistics import median

from sqlalchemy import exists, func, select

from app.core import SessionLocal, now, utc
from app.samples import DEMO_ID

from .models import Case, Claim, Event, Report, Task


def summarize(db, stamp, exclude_users=()):
    first_claim = (
        select(func.min(Claim.created_at))
        .where(Claim.task_id == Task.id)
        .scalar_subquery()
    )
    first_report = (
        select(func.min(Report.submitted_at))
        .where(Report.task_id == Task.id, Report.edition == 1)
        .scalar_subquery()
    )
    cancelled = exists().where(
        Event.task_id == Task.id,
        Event.action == "cancelled",
        Event.actor_id == Task.requester_id,
    )
    excluded = [DEMO_ID, *exclude_users]
    rows = db.execute(
        select(
            Task.created_at,
            Task.due_at,
            Task.decision,
            first_claim,
            first_report,
            exists().where(Case.task_id == Task.id),
        ).where(
            Task.due_at < stamp - timedelta(hours=48),
            ~Task.requester_id.startswith("observer-visit-preview-"),
            Task.requester_id.not_in(excluded),
            ~exists().where(Claim.task_id == Task.id, Claim.helper_id.in_(excluded)),
            ~(cancelled & first_claim.is_(None)),
        )
    )
    choices = dict.fromkeys(("keep", "change", "cancel", "unsure", "missing"), 0)
    waits = []
    total = on_time = useful = disputes = 0
    for created, due, feedback, claimed, submitted, disputed in rows:
        total += 1
        disputes += int(disputed)
        if claimed:
            waits.append((utc(claimed) - utc(created)).total_seconds())
        choice = feedback.get("window_choice") or "missing"
        choices[choice] += 1
        if submitted and utc(submitted) < utc(due):
            on_time += 1
            useful += int(choice in ("keep", "change", "cancel"))

    def rate(count):
        return round(count / total, 4) if total else None

    return {
        "eligible": total,
        "choices": choices,
        "useful_rate": rate(useful),
        "feedback_rate": rate(total - choices["missing"]),
        "claimed_rate": rate(len(waits)),
        "first_claim_median_seconds": median(waits) if waits else None,
        "on_time_rate": rate(on_time),
        "dispute_rate": rate(disputes),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exclude-user", action="append", default=[])
    args = parser.parse_args()
    with SessionLocal() as session:
        print(json.dumps(summarize(session, now(), args.exclude_user), indent=2))
