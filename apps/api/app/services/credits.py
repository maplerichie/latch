from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import api_error
from app.models import CreditAccount, CreditLedger, DownloadJob, User


def get_account(db: Session, user_id: str, lock: bool = False) -> CreditAccount:
    statement = select(CreditAccount).where(CreditAccount.user_id == user_id)
    if lock:
        statement = statement.with_for_update()
    account = db.scalar(statement)
    if not account:
        account = CreditAccount(user_id=user_id, balance=0, reserved=0)
        db.add(account)
        db.flush()
    return account


def grant_signup(db: Session, user: User, amount: int) -> None:
    operation = f"signup:{user.id}"
    if db.scalar(select(CreditLedger).where(CreditLedger.operation == operation)):
        return
    account = get_account(db, user.id, lock=True)
    account.balance += amount
    db.add(
        CreditLedger(
            user_id=user.id,
            operation=operation,
            kind="grant",
            amount=amount,
        )
    )


def reserve(db: Session, user: User, job: DownloadJob, amount: int) -> None:
    account = get_account(db, user.id, lock=True)
    if account.balance - account.reserved < amount:
        raise api_error(
            402,
            "insufficient_credits",
            f"This download needs {amount} credits; you have {account.balance - account.reserved}.",
        )
    account.reserved += amount
    db.add(
        CreditLedger(
            user_id=user.id,
            job_id=job.id,
            operation=f"reserve:{job.id}",
            kind="reserve",
            amount=amount,
        )
    )


def capture(db: Session, job: DownloadJob) -> None:
    if db.scalar(select(CreditLedger).where(CreditLedger.operation == f"capture:{job.id}")):
        return
    account = get_account(db, job.user_id, lock=True)
    if account.reserved < job.quote or account.balance < job.quote:
        raise RuntimeError("Credit reservation is inconsistent")
    account.balance -= job.quote
    account.reserved -= job.quote
    db.add(
        CreditLedger(
            user_id=job.user_id,
            job_id=job.id,
            operation=f"capture:{job.id}",
            kind="capture",
            amount=job.quote,
        )
    )


def release(db: Session, job: DownloadJob) -> int:
    if db.scalar(select(CreditLedger).where(CreditLedger.operation == f"release:{job.id}")):
        return 0
    if db.scalar(select(CreditLedger).where(CreditLedger.operation == f"capture:{job.id}")):
        return 0
    account = get_account(db, job.user_id, lock=True)
    if account.reserved < job.quote:
        return 0
    account.reserved -= job.quote
    db.add(
        CreditLedger(
            user_id=job.user_id,
            job_id=job.id,
            operation=f"release:{job.id}",
            kind="release",
            amount=job.quote,
        )
    )
    return job.quote
