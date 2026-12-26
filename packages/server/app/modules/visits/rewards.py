"""Only non-transferable demo points. Each task has one terminal ledger key."""

from sqlalchemy import select

from app.core import User, fail

from .models import Account, Entry


def account(db, user_id):
    db.scalar(select(User.id).filter_by(id=user_id).with_for_update())
    acc = db.scalar(select(Account).filter_by(user_id=user_id).with_for_update())
    if not acc:
        acc = Account(user_id=user_id)
        db.add_all(
            [
                acc,
                Entry(
                    business_key="grant:" + user_id,
                    owner_id=user_id,
                    amount=100,
                    kind="grant",
                ),
            ]
        )
        db.flush()
    return acc


def reserve(db, t):
    if t.amount == 0:
        t.reward_state = "free"
        return
    owner = account(db, t.requester_id)
    if owner.available < t.amount:
        fail(409, "可用模拟积分不足", "INSUFFICIENT")
    owner.available -= t.amount
    owner.reserved += t.amount
    db.add(
        Entry(
            task_id=t.id,
            owner_id=t.requester_id,
            amount=t.amount,
            business_key="reserve:" + t.id,
            kind="reserve",
        )
    )


def settle(db, t, payout):
    if t.reward_state == "free":
        return
    if t.reward_state != "reserved":
        fail(409, "该委托已经结算")
    recipient = t.helper_id if payout else t.requester_id
    accounts = {user: account(db, user) for user in sorted({t.requester_id, recipient})}
    accounts[t.requester_id].reserved -= t.amount
    accounts[recipient].available += t.amount
    t.reward_state = "paid" if payout else "refunded"
    db.add(
        Entry(
            task_id=t.id,
            owner_id=t.requester_id,
            recipient_id=recipient,
            amount=t.amount,
            business_key="final:" + t.id,
            kind=t.reward_state,
        )
    )
