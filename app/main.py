from typing import Dict

from fastapi import FastAPI


app = FastAPI(
    title="Distributed Job Platform",
    version="0.1.0",
)


@app.get("/health")
def health_check() -> Dict[str, str]:
    return {"status": "ok"}
