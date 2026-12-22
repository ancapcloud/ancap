"""Shared UTC clock for compute queue, orders, and trials."""

from datetime import UTC, datetime


def now():
    return datetime.now(UTC)
