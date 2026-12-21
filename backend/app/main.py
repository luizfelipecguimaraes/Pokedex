from fastapi import FastAPI
from app.modules.operations.router import router as operations_router

app = FastAPI(
    title="Pokédex API",
    version="0.1.0"
)

app.include_router(operations_router)