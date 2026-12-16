"""Servidor isolado para testes locais. Não importa a aplicação de produção."""
from pathlib import Path
from typing import Literal

import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from laura_piloto import RESPOSTAS, conversar
from laura_canais import canal_piloto
from zenvia_envios import VINCULOS_EMPREENDIMENTOS

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])


class Teste(BaseModel):
    mensagem: str = Field(min_length=1, max_length=500)
    assunto: str = "inicio"
    perfil: Literal["piloto", "outro"]
    canais: dict[str, dict] | None = None
    remetente: str = ""
    telefone: str = ""


@app.get("/teste-local/canais")
def opcoes():
    return [{"nome": nome, "remetente": numero, "empreendimento": str(codigo),
             "centro": str(codigo), "empresa": "", "piloto": "", "ativo": False}
            for codigo, (nome, numero) in VINCULOS_EMPREENDIMENTOS.items()]


@app.post("/teste-local/laura")
def simular(teste: Teste):
    if teste.canais is not None and not canal_piloto(teste.canais, teste.remetente, teste.telefone):
        return {"assunto": "inicio", "texto": None, "rota": "Atendimento habitual"}
    if teste.perfil != "piloto":
        return {"assunto": "inicio", "texto": None, "rota": "Atendimento habitual"}
    assunto = teste.assunto if teste.assunto in RESPOSTAS else "inicio"
    estado, fala = conversar({"assunto": assunto}, teste.mensagem.strip().casefold(), usar_ia=False)
    return {"assunto": estado["assunto"], "texto": fala, "rota": "Piloto da Laura"}


app.mount("/", StaticFiles(directory=Path(__file__).resolve().parents[1] / ".dist-laura", html=True))

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=5861, access_log=False)
