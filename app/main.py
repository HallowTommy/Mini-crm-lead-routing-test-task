from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func

from . import db, models, schemas, services


app = FastAPI(title="Mini CRM Lead Routing")


def get_db():
    database = db.SessionLocal()
    try:
        yield database
    finally:
        database.close()


@app.on_event("startup")
def on_startup():
    models.Base.metadata.create_all(bind=db.engine)


# ----- Operators -----

@app.post("/operators", response_model=schemas.OperatorOut)
def create_operator(
    payload: schemas.OperatorCreate, db_: Session = Depends(get_db)
):
    op = models.Operator(**payload.dict())
    db_.add(op)
    db_.commit()
    db_.refresh(op)
    return op


@app.get("/operators", response_model=list[schemas.OperatorOut])
def list_operators(db_: Session = Depends(get_db)):
    return db_.query(models.Operator).all()


@app.patch("/operators/{operator_id}", response_model=schemas.OperatorOut)
def update_operator(
    operator_id: int,
    payload: schemas.OperatorUpdate,
    db_: Session = Depends(get_db),
):
    op = db_.query(models.Operator).get(operator_id)
    if not op:
        raise HTTPException(status_code=404, detail="Operator not found")

    for field, value in payload.dict(exclude_unset=True).items():
        setattr(op, field, value)

    db_.commit()
    db_.refresh(op)
    return op


# ----- Sources & weights -----

@app.post("/sources", response_model=schemas.SourceOut)
def create_source(
    payload: schemas.SourceCreate, db_: Session = Depends(get_db)
):
    src = models.Source(**payload.dict())
    db_.add(src)
    db_.commit()
    db_.refresh(src)
    return src


@app.get("/sources", response_model=list[schemas.SourceOut])
def list_sources(db_: Session = Depends(get_db)):
    return db_.query(models.Source).all()


@app.put("/sources/{source_id}/weights")
def set_source_weights(
    source_id: int,
    payload: schemas.SourceWeightsUpdate,
    db_: Session = Depends(get_db),
):
    src = db_.query(models.Source).get(source_id)
    if not src:
        raise HTTPException(status_code=404, detail="Source not found")

    # Удаляем старые настройки и создаём новые (просто и понятно)
    db_.query(models.OperatorSourceWeight).filter_by(source_id=source_id).delete()

    for item in payload.operators:
        op = db_.query(models.Operator).get(item.operator_id)
        if not op:
            raise HTTPException(
                status_code=400, detail=f"Operator {item.operator_id} not found"
            )
        osw = models.OperatorSourceWeight(
            operator_id=item.operator_id, source_id=source_id, weight=item.weight
        )
        db_.add(osw)

    db_.commit()
    return {"status": "ok"}


# ----- Contacts / leads -----

@app.post("/contacts", response_model=schemas.ContactOut)
def create_contact(
    payload: schemas.ContactCreate,
    db_: Session = Depends(get_db),
):
    src = db_.query(models.Source).get(payload.source_id)
    if not src:
        raise HTTPException(status_code=404, detail="Source not found")

    lead = services.get_or_create_lead(db_, payload.lead_external_id)
    operator = services.choose_operator_for_source(db_, payload.source_id)

    contact = models.Contact(
        lead_id=lead.id,
        source_id=payload.source_id,
        operator_id=operator.id if operator else None,
    )
    db_.add(contact)
    db_.commit()
    db_.refresh(contact)

    return contact


@app.get("/leads", response_model=list[schemas.LeadOut])
def list_leads(db_: Session = Depends(get_db)):
    return db_.query(models.Lead).all()


@app.get("/leads/{lead_id}", response_model=schemas.LeadWithContacts)
def get_lead(lead_id: int, db_: Session = Depends(get_db)):
    lead = db_.query(models.Lead).get(lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    return lead



# ----- Stats -----

@app.get("/stats/operators")
def operator_stats(db_: Session = Depends(get_db)):
    """
    Простая статистика распределения обращений по операторам и источникам.
    """
    rows = (
        db_.query(
            models.Operator.id.label("operator_id"),
            models.Operator.name.label("operator_name"),
            models.Source.id.label("source_id"),
            models.Source.name.label("source_name"),
            func.count(models.Contact.id).label("contacts_count"),
        )
        .join(models.Contact, models.Contact.operator_id == models.Operator.id)
        .join(models.Source, models.Source.id == models.Contact.source_id)
        .group_by(
            models.Operator.id,
            models.Operator.name,
            models.Source.id,
            models.Source.name,
        )
        .all()
    )

    # Можно возвращать просто список словарей, без отдельной схемы
    return [
        {
            "operator_id": r.operator_id,
            "operator_name": r.operator_name,
            "source_id": r.source_id,
            "source_name": r.source_name,
            "contacts_count": r.contacts_count,
        }
        for r in rows
    ]
