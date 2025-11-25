import random
from typing import Optional

from sqlalchemy.orm import Session

from . import models


def get_or_create_lead(db: Session, external_id: str) -> models.Lead:
    lead = db.query(models.Lead).filter_by(external_id=external_id).first()
    if lead:
        return lead
    lead = models.Lead(external_id=external_id)
    db.add(lead)
    db.commit()
    db.refresh(lead)
    return lead


def get_operator_load(db: Session, operator_id: int) -> int:
    return (
        db.query(models.Contact)
        .filter(
            models.Contact.operator_id == operator_id,
            models.Contact.status == "open",
        )
        .count()
    )


def choose_operator_for_source(
    db: Session, source_id: int
) -> Optional[models.Operator]:
    """
    Возвращает оператора с учётом:
    - активность is_active
    - лимит load_limit по открытым контактам
    - весов OperatorSourceWeight.weight по данному source_id
    """

    q = (
        db.query(models.OperatorSourceWeight)
        .join(models.Operator)
        .filter(models.OperatorSourceWeight.source_id == source_id)
        .filter(models.Operator.is_active.is_(True))
    )

    candidates = []
    for osw in q.all():
        load = get_operator_load(db, osw.operator_id)
        if load < osw.operator.load_limit:
            candidates.append((osw.operator, osw.weight))

    if not candidates:
        return None

    operators, weights = zip(*candidates)
    total = sum(weights)
    r = random.uniform(0, total)
    upto = 0
    for op, w in candidates:
        upto += w
        if upto >= r:
            return op

    # На всякий случай
    return operators[-1]
