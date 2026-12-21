from fastapi import APIRouter, HTTPException
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.database import get_engine

router = APIRouter(tags=["Operations"])


@router.get("/health")
def verificar_saude():
    return {"status": "ok"}


@router.get("/ready")
def verificar_prontidao():
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1")).scalar_one()
    except (SQLAlchemyError, ValidationError):
        raise HTTPException(status_code=503, detail="PostgreSQL indisponível") from None
    return {"status": "ready"}
