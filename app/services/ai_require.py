"""Shared 409 guard for marketplace escrow and compute settlement."""

from fastapi import HTTPException


def require(condition, detail):
    if not condition:
        raise HTTPException(409, detail)
