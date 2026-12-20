"""Shadow estimates only. Amounts are integer ACP accounting units, never floats."""

from dataclasses import dataclass

BASE_BPS = {"workflow": 1500, "ai": 1000, "compute": 500}


@dataclass(frozen=True)
class QuoteLine:
    recipient: str
    service: str
    amount: int
    discount_bps: int = 0


@dataclass(frozen=True)
class Allocation:
    recipient: str
    charge: int
    platform_fee: int
    payout: int


def allocate(lines: list[QuoteLine]) -> tuple[Allocation, ...]:
    """Apply one fee to each distinct service share. Round half up."""
    if not lines:
        raise ValueError("Empty quote")
    result = []
    seen = set()
    for line in lines:
        key = (line.recipient, line.service)
        if not line.recipient.strip() or line.service not in BASE_BPS or key in seen:
            raise ValueError("Invalid or duplicate share")
        seen.add(key)
        if type(line.amount) is not int or line.amount <= 0:
            raise ValueError("Expected positive integer units")
        rate = BASE_BPS[line.service]
        if (
            type(line.discount_bps) is not int
            or not 0 <= line.discount_bps <= rate - 500
        ):
            raise ValueError("Discount outside permitted range")
        base = (line.amount * rate + 5000) // 10000
        fee = (line.amount * (rate - line.discount_bps) + 5000) // 10000
        savings = base - fee
        charge = line.amount - (savings + 1) // 2
        result.append(Allocation(line.recipient, charge, fee, charge - fee))
    return tuple(result)
