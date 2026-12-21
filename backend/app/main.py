from fastapi import FastAPI

app = FastAPI(
    title="Pokédex API",
    version="0.1.0"
)


@app.get("/health", tags=["Health"])
def verificar_saude():
    return {"status": "ok"}