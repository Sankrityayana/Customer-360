from pydantic import BaseModel, Field


class CustomerOut(BaseModel):
    id: str
    full_name: str
    phone: str | None
    email: str


class CustomerUpdate(BaseModel):
    # Only these two: email, role and is_active are identity and permission, not profile.
    full_name: str | None = Field(default=None, min_length=1, max_length=160)
    phone: str | None = Field(default=None, max_length=32)


class TransactionOut(BaseModel):
    id: str
    transaction_reference: str
    merchant_name: str
    amount: str
    currency: str
    transaction_date: str
    status: str


class TransactionPage(BaseModel):
    items: list[TransactionOut]
    total: int
    limit: int
    offset: int
