"""Buyer-visible metadata only; never decrypt or retain intermediate answers."""
from uuid import UUID


def _offer_id(value):
    if not isinstance(value, str):
        return False
    try:
        return str(UUID(value)) == value
    except ValueError:
        return False


def _steps(route):
    steps = route.get("steps")
    offers = route.get("offers")
    if (
        not isinstance(steps, list)
        or not 2 <= len(steps) <= 5
        or not isinstance(offers, dict)
    ):
        return []
    for step in steps:
        if (
            not isinstance(step, dict)
            or not isinstance(step.get("choices"), list)
            or not 1 <= len(step["choices"]) <= 2
            or any(
                not _offer_id(oid)
                or not isinstance(offers.get(oid), dict)
                or not isinstance(offers[oid].get("model"), str)
                or not 1 <= len(offers[oid]["model"]) <= 100
                for oid in step["choices"]
            )
        ):
            return []
    return steps


def recorded_step_offers(route):
    """Collect actual saved responses by position, never claims or planned IDs.

    Sequential execution records a prefix. Parallel branches persist by index
    before final aggregation, including a branch that finishes out of order.
    Historical records without branch evidence remain unknown.
    """
    steps = _steps(route)
    recorded = {}
    executed = route.get("executed")
    retained = route.get("completed_step_offers")
    branches = route.get("branches")
    for i, step in enumerate(steps):
        candidates = []
        if isinstance(executed, list) and len(executed) <= len(steps) and i < len(executed):
            candidates.append(executed[i])
        if isinstance(retained, dict) and str(i) in retained:
            candidates.append(retained[str(i)])
        branch = branches.get(str(i)) if isinstance(branches, dict) else None
        if isinstance(branch, dict) and isinstance(branch.get("answer"), str) and branch["answer"]:
            candidates.append(branch.get("offer"))
        if candidates and all(
            isinstance(oid, str) and oid in step["choices"] and oid == candidates[0]
            for oid in candidates
        ):
            recorded[str(i)] = candidates[0]
    return recorded


def retain_step_offers(route):
    """Keep offer identities only before clearing transient encrypted branches."""
    recorded = recorded_step_offers(route)
    # Preserve explicit unknowns at terminal cleanup, including conflicts.
    return {
        **route,
        "completed_step_offers": {str(i): recorded.get(str(i)) for i, _ in enumerate(_steps(route))},
    }


def step_receipts(route):
    steps = _steps(route)
    if not steps:
        return []
    recorded = recorded_step_offers(route)
    offers = route["offers"]
    return [
        {
            "position": i + 1,
            "planned_offer_id": step["choices"][0],
            "planned_model": offers[step["choices"][0]]["model"],
            "recorded_offer_id": recorded.get(str(i)),
            "recorded_model": offers[recorded[str(i)]]["model"] if str(i) in recorded else None,
        }
        for i, step in enumerate(steps)
    ]
