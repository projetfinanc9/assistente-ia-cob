"""Bloqueios válidos para todos os empreendimentos do Sienge."""
import os
import re
import hmac
from datetime import date, datetime
from datetime import timezone, timedelta

import requests
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from acessos import supa

router = APIRouter(prefix="/bloqueios")
BASE = "/rest/v1/laca_bloqueios"
MOTIVOS = ["Processo judicial", "Distrato em andamento", "Solicitação da diretoria",
           "Negociação especial", "Análise jurídica", "Outros"]
PUBLICO = "cliente,revisao,nome,ativo,motivo,observacao,autor,criado_em,ate"


def digitos(valor):
    return re.sub(r"\D", "", str(valor or ""))


def telefone(valor):
    n = digitos(valor)
    return "55" + n if len(n) in (10, 11) else n


def marca(tipo, valor):
    segredo = os.getenv("LACA_CHATBOT_SEGREDO", "")
    if len(segredo) < 32:
        raise HTTPException(503, "Não foi possível validar os bloqueios.")
    return hmac.digest(segredo.encode(), f"bloqueio:{tipo}:{valor}".encode(), "sha256").hex()


def ativos(campos):
    itens = []
    while True:
        pagina = supa(BASE + "_ativos", params={"select": campos, "order": "cliente",
                                               "limit": 100, "offset": len(itens)})
        if not isinstance(pagina, list):
            raise HTTPException(503, "Lista de bloqueios indisponível.")
        itens.extend(pagina)
        if len(pagina) < 100:
            return itens


def cadastro(cliente):
    from zenvia_chatbot import obter_sienge
    if not str(cliente).isdigit() or int(cliente) <= 0:
        raise ValueError()
    dados = obter_sienge(f"customers/{int(cliente)}")
    if str(dados.get("id")) != str(cliente):
        raise ValueError()
    return dados


def documento(dados):
    return digitos(dados.get("cpf") or dados.get("cnpj"))


def restrito(cliente=None, numero=None, doc=None):
    """Qualquer erro impede a cobrança. Nunca repassar o motivo ao WhatsApp."""
    try:
        lista = ativos("cliente,documento,telefones,chave")
        if not lista:
            return False
        chave = marca("versao", 1)
        tel = marca("tel", telefone(numero)) if numero else None
        if any(b["chave"] != chave or str(b["cliente"]) == str(cliente)
               or tel in b["telefones"] for b in lista):
            return True
        if cliente is None and not doc:
            return not numero
        cpf = digitos(doc) if doc else documento(cadastro(cliente))
        return len(cpf) not in (11, 14) or marca("doc", cpf) in {b["documento"] for b in lista}
    except (HTTPException, requests.RequestException, KeyError, TypeError, ValueError, AttributeError):
        return True


class Busca(BaseModel):
    termo: str = Field(min_length=1, max_length=100)


@router.post("/buscar")
def buscar(busca: Busca):
    from zenvia_chatbot import obter_sienge
    termo = busca.termo.strip()
    numeros = digitos(termo)
    try:
        if termo.isdigit() and len(termo) < 11:
            itens = [cadastro(int(termo))]
        else:
            if re.fullmatch(r"[0-9./ -]+", termo) and len(numeros) in (11, 14):
                filtro = {"cpf" if len(numeros) == 11 else "cnpj": numeros}
            elif len(termo) >= 3 and any(c.isalpha() for c in termo):
                filtro = {"name": termo}
            else:
                raise HTTPException(422, "Informe código, CPF, CNPJ ou ao menos 3 letras.")
            itens = obter_sienge("customers", {**filtro, "limit": 20})["results"]
            itens = [i for i in itens if (termo.casefold() in i["name"].casefold()
                     if "name" in filtro else documento(i) == numeros)]
        return [{"cliente": int(i["id"]), "nome": i["name"], "final": documento(i)[-4:]} for i in itens]
    except (ValueError, KeyError, TypeError, AttributeError, requests.RequestException):
        raise HTTPException(422, "Não foi possível localizar o cadastro no Sienge.")


@router.get("")
def painel():
    return dict(motivos=MOTIVOS, ativos=ativos(PUBLICO),
                historico=supa(BASE, params={"select": PUBLICO, "order": "criado_em.desc", "limit": 50}))


class Alteracao(BaseModel):
    cliente: int = Field(gt=0, strict=True)
    ativo: bool = Field(strict=True)
    revisao: int = Field(ge=0, strict=True)
    motivo: str = Field(max_length=60)
    observacao: str = Field(max_length=500)
    ate: date | None = None


@router.post("")
def alterar(a: Alteracao, request: Request):
    perfil = request.state.perfil
    if "admin" not in perfil["permissoes"]:
        raise HTTPException(403, "Acesso restrito.")
    if a.ate and a.ate < datetime.now(timezone(timedelta(hours=-3))).date():
        raise HTTPException(422, "Escolha hoje ou uma data futura.")
    if a.ativo and (a.motivo not in MOTIVOS or (a.motivo == "Outros" and not a.observacao.strip())):
        raise HTTPException(422, "Informe o motivo do bloqueio.")
    if not a.ativo and not a.observacao.strip():
        raise HTTPException(422, "Justifique a liberação.")
    rows = supa(BASE, params={"cliente": f"eq.{a.cliente}", "order": "revisao.desc", "limit": 1})
    rev = rows[0]["revisao"] if rows else 0
    if a.ativo:
        if supa(BASE + "_ativos", params={"cliente": f"eq.{a.cliente}", "select": "cliente"}):
            raise HTTPException(409, "Este cliente já está bloqueado.")
        try:
            dados = cadastro(a.cliente)
            doc = documento(dados)
            tels = {telefone(t.get("number")) for t in dados.get("phones") or []}
            item = dict(nome=dados["name"], documento=marca("doc", doc) if doc else None,
                        telefones=[marca("tel", n) for n in tels if n.startswith("55") and len(n) in (12,13)],
                        chave=marca("versao", 1))
        except (ValueError, requests.RequestException, KeyError, TypeError, AttributeError):
            raise HTTPException(503, "Não foi possível confirmar o cadastro no Sienge.")
    else:
        if not rows or not rows[0]["ativo"] or a.revisao != rev:
            raise HTTPException(409, "A lista mudou. Atualize o painel.")
        item = {k: rows[0][k] for k in ("nome", "documento", "telefones", "chave")}
    supa(BASE, "POST", append_only=True, json=dict(**item, cliente=a.cliente, revisao=rev+1,
         autor=perfil["email"], ativo=a.ativo, motivo=a.motivo if a.ativo else "Desbloqueio",
         observacao=a.observacao.strip(), ate=a.ate.isoformat() if a.ativo and a.ate else None))
    return {"ok": True}


@router.get("/total")
def total():
    return {"total": len(ativos("cliente"))}
