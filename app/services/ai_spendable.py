"""Lock a ledger account and return its spendable ACP balance."""

from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select

from app.db.models import Account
from app.services import ledger


async def spendable(session, kind, owner):
    if await ledger.is_ledger_invariant_halted(session):
        raise HTTPException(503, "Ledger paused")
    account = await ledger.get_or_create_account(session, kind, UUID(str(owner)))
    await ledger.lock_account_for_spend(session, account.id)
    await session.scalar(
        select(Account.id).where(Account.id == account.id).with_for_update()
    )
    balance = await ledger.balance_for_account(session, account.id, "ACP")
    return account, balance.get("ACP", Decimal(0))
