"""Довідники для форм і фільтрів: категорії, інтереси, райони Львова."""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Category, District, Interest

router = APIRouter(prefix="/api", tags=["Довідники"])


@router.get("/categories")
def categories(db: Session = Depends(get_db)):
    return [{"id": c.id, "name": c.name} for c in db.scalars(select(Category).order_by(Category.name))]


@router.get("/interests")
def interests(db: Session = Depends(get_db)):
    return [{"id": i.id, "name": i.name} for i in db.scalars(select(Interest).order_by(Interest.name))]


@router.get("/districts")
def districts(db: Session = Depends(get_db)):
    return [
        {"id": d.id, "name": d.name, "lat": float(d.center_lat), "lon": float(d.center_lon)}
        for d in db.scalars(select(District).order_by(District.name))
    ]
