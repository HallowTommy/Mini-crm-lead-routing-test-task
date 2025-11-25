from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel


# ----- Operator -----

class OperatorBase(BaseModel):
    name: str
    is_active: bool = True
    load_limit: int = 10


class OperatorCreate(OperatorBase):
    pass


class OperatorUpdate(BaseModel):
    name: Optional[str] = None
    is_active: Optional[bool] = None
    load_limit: Optional[int] = None


class OperatorOut(OperatorBase):
    id: int

    class Config:
        from_attributes = True


# ----- Source -----

class SourceBase(BaseModel):
    name: str


class SourceCreate(SourceBase):
    pass


class SourceOut(SourceBase):
    id: int

    class Config:
        from_attributes = True


class OperatorWeightIn(BaseModel):
    operator_id: int
    weight: int


class SourceWeightsUpdate(BaseModel):
    operators: List[OperatorWeightIn]


# ----- Lead & Contact -----

class LeadBase(BaseModel):
    external_id: str


class LeadCreate(LeadBase):
    pass


class LeadOut(LeadBase):
    id: int

    class Config:
        from_attributes = True


class ContactCreate(BaseModel):
    lead_external_id: str
    source_id: int
    message: str | None = None  # просто для примера, никуда не сохраняем сейчас


class ContactOut(BaseModel):
    id: int
    lead_id: int
    source_id: int
    operator: Optional[OperatorOut]
    created_at: datetime
    status: str

    class Config:
        from_attributes = True


class LeadWithContacts(LeadOut):
    contacts: List[ContactOut] = []
