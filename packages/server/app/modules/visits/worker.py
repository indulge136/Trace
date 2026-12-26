"""Run once per Compose project. No user request is required to settle deadlines."""

import logging
import time
from datetime import timedelta
from pathlib import Path

from sqlalchemy import select

from app.core import SessionLocal, now

from .models import Claim, Task
from .service import DONE, enabled, expire


def scan(stamp=None):
    stamp = stamp or now()
    with SessionLocal() as db:
        ids = list(
            db.scalars(
                select(Task.id)
                .where(Task.status.not_in(DONE))
                .order_by(Task.next_action_at)
            )
        )
    for key in ids:
        with SessionLocal.begin() as db:
            if db.get_bind().dialect.name == "sqlite":
                db.connection().exec_driver_sql("BEGIN IMMEDIATE")
            t = db.scalar(
                select(Task).filter_by(id=key).with_for_update(skip_locked=True)
            )
            if t:
                expire(db, t, stamp)
    with SessionLocal.begin() as db:
        for claim in db.scalars(
            select(Claim)
            .join(Task, Task.id == Claim.task_id)
            .where(
                Task.status.in_(DONE),
                Task.updated_at < stamp - timedelta(days=30),
                Claim.proximity.is_not(None),
            )
        ):
            claim.proximity = None
        if enabled():
            from .samples import seed

            seed(db, refresh=True)


if __name__ == "__main__":
    while True:
        try:
            scan()
            Path("/tmp/visit-heartbeat").touch()
        except Exception:
            logging.getLogger(__name__).exception("Visit scan failed")
        time.sleep(30)
