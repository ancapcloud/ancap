"""Shared Qwen demand-pricing limits and exact owner opt-in checks."""

from uuid import UUID

FLOOR = 1
CAP = 3


def opt_in_matches(policy, primary, reserve, role):
    return policy == {"primary": primary, "reserve": reserve, "role": role, "cap_acp": CAP}


def partner_id(policy, own):
    if not isinstance(policy, dict):
        return None
    role = policy.get("role")
    if role not in ("primary", "reserve") or policy.get(role) != own:
        return None
    other = policy.get("reserve" if role == "primary" else "primary")
    try:
        if str(UUID(other)) == other and other != own:
            return other
    except (ValueError, TypeError, AttributeError):
        return None
    return None


def reciprocal_opt_in(policy, other, own):
    if not partner_id(policy, own):
        return False
    role = policy["role"]
    primary, reserve = policy["primary"], policy["reserve"]
    return opt_in_matches(policy, primary, reserve, role) and opt_in_matches(
        other, primary, reserve, "reserve" if role == "primary" else "primary"
    )
