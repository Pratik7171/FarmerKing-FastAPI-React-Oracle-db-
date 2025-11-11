# src/models/listing.py
from pydantic import BaseModel, Field
from typing import Optional

class Listing(BaseModel):
    date: Optional[str] = None
    crop: str = Field(..., example="Pomegranate")
    market: Optional[str] = None
    district: Optional[str] = None
    price: float = Field(..., example=9000.0)
    farmer: Optional[str] = None
    grade: Optional[str] = None
    freshness: Optional[str] = None
    image_url: Optional[str] = None
    status: Optional[str] = None
