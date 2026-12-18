import os
import secrets
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Security, status
from fastapi.security import APIKeyHeader

# Documentacao interativa desativada: nao expor o esquema da API sem autenticacao.
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def require_api_key(provided: Optional[str] = Security(api_key_header)) -> None:
    """Valida o header X-API-Key. Falha fechada: sem chave configurada, nega tudo."""
    expected = os.environ.get("API_KEY", "")
    valid = (
        bool(expected)
        and bool(provided)
        and secrets.compare_digest(provided.encode("utf-8"), expected.encode("utf-8"))
    )
    if not valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid or missing API key",
            headers={"WWW-Authenticate": "ApiKey"},
        )


@app.get("/", dependencies=[Depends(require_api_key)])
def root():
    return {"app": "devsecops-lab"}


@app.get("/health")
def health():
    return {"status": "ok"}
