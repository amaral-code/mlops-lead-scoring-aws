"""API de score. Na Lambda, atrás do Mangum; na máquina, com uvicorn."""
import json
import os
import uuid
from datetime import UTC, datetime
from functools import lru_cache
from typing import Annotated

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from mangum import Mangum
from pydantic import BaseModel, ConfigDict, Field

from . import modelo

app = FastAPI(title="Score de leads da NovaTech", docs_url=None, redoc_url=None, openapi_url=None)
MODELO = modelo.carregar()

Texto = Annotated[str, Field(min_length=1, max_length=60)]
Contagem = Annotated[int, Field(ge=0, le=100_000, strict=True)]
SimNao = Annotated[int, Field(ge=0, le=1, strict=True)]


class Lead(BaseModel):
    # campo a mais é recusado: e-mail ou telefone mandado por engano não entra nem no registro
    model_config = ConfigDict(extra="forbid")
    industry: Texto
    company_size: Texto
    seniority: Texto
    channel: Texto
    page_views: Contagem
    email_opens: Contagem
    attended_webinar: SimNao
    requested_demo: SimNao
    # opcional: há quantos dias o lead está aberto sem converter; sem ele, a chance é a da entrada
    dias_em_aberto: Annotated[int, Field(ge=0, le=3650, strict=True)] | None = None


class Pedido(BaseModel):
    model_config = ConfigDict(extra="forbid")
    leads: Annotated[list[Lead], Field(min_length=1, max_length=100)]


@lru_cache
def _s3():
    import boto3
    from botocore.config import Config
    # o registro não pode segurar a resposta
    return boto3.client("s3", config=Config(connect_timeout=1, read_timeout=2, retries={"max_attempts": 1}))


def registrar(linhas: list[dict]) -> None:
    balde = os.environ.get("BALDE")
    if not balde:
        return
    agora = datetime.now(UTC)
    corpo = "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in linhas)
    try:
        _s3().put_object(Bucket=balde, Key=f"predicoes/data={agora.date()}/{uuid.uuid4().hex}.jsonl", Body=corpo.encode())
    except Exception as e:
        print(json.dumps({"aviso": "registro falhou", "erro": type(e).__name__}))


@app.exception_handler(RequestValidationError)
async def invalido(_, e):
    # o erro padrão devolve o valor recebido; aqui só o campo e o motivo
    return JSONResponse({"erros": [{"campo": ".".join(map(str, x["loc"])), "motivo": x["type"]} for x in e.errors()]}, 422)


@app.get("/saude")
def saude():
    return {"ok": True, "versao": MODELO["versao"]}


@app.post("/score")
def score(p: Pedido):
    saida = [modelo.pontuar(MODELO, x.model_dump()) for x in p.leads]
    # o drift compara entradas e a chance de entrada com o treino; a idade não entra no registro
    registrar([{**x.model_dump(exclude={"dias_em_aberto"}), "chance": s["chance_na_entrada"], "versao": MODELO["versao"]}
               for x, s in zip(p.leads, saida, strict=True)])
    return {"versao": MODELO["versao"], "resultados": saida}


handler = Mangum(app, lifespan="off")
