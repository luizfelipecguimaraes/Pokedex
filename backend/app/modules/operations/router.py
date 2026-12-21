from fastapi import APIRouter

router = APIRouter(tags=["Operations"])


@router.get("/health")
def verificar_saude():
    return {"status": "ok"}