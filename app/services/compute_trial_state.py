"""Running-trial predicate shared by queue matching and order idleness."""

from sqlalchemy import or_, select

from app.db.models import ComputeTrial as Trial
from app.services import compute_clock


def active(node_id):
    return (
        select(Trial.id)
        .where(
            Trial.status == "running",
            Trial.deadline > compute_clock.now(),
            or_(Trial.first_id == node_id, Trial.second_id == node_id),
        )
        .exists()
    )
