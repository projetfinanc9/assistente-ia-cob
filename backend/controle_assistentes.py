"""Controle administrativo. Cada revisão registra a operação e o estado em uma única inserção."""
import os
import re
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from acessos import supa
from laura_canais import ASSISTENTES, VINCULOS_EMPREENDIMENTOS, canal_piloto, carregar_canais

router = APIRouter(prefix="/assistentes")
LOG = "/rest/v1/laca_assistentes_log"
NUMEROS = {numero: codigo for codigo, (_, numero) in VINCULOS_EMPREENDIMENTOS.items() if numero}


class Mudanca(BaseModel):
    alvo: int = Field(strict=True)
    revisao: int = Field(ge=0, strict=True)
    modo: Literal["teste", "producao", "desativado"]
    confirmar: bool = Field(strict=True)


def consultar(limite=1):
    rows = supa(LOG, params={"order": "revisao.desc", "limit": limite})
    if not isinstance(rows, list):
        raise HTTPException(503, "Não foi possível consultar os modos.")
    return rows


def vinculo(numero):
    try:
        canais = carregar_canais(os.getenv("LACA_LAURA_CANAIS", "{}"))
        piloto = canais[numero]["piloto"]
        dados = canal_piloto(canais, numero, piloto)
        if dados and dados["centro"] == dados["empreendimento"] == NUMEROS[numero]:
            return dados, piloto
    except (ValueError, TypeError, KeyError):
        pass
    return None, None


def modo_atual(rows, codigo):
    if not rows:
        return "teste" if VINCULOS_EMPREENDIMENTOS[codigo][1] else "desativado"
    return rows[0]["modos"].get(str(codigo), "desativado")


def disponivel():
    return (os.getenv("LACA_LAURA_ATIVA") == "1" and os.getenv("LACA_LAURA_CAIXA_ATIVA") == "1"
            and bool(os.getenv("ZENVIA_API_TOKEN")) and len(os.getenv("LACA_CHATBOT_SEGREDO", "")) >= 32)


def autorizado(numero, telefone):
    dados, piloto = vinculo(numero)
    if not dados or not disponivel() or not re.fullmatch(r"55[0-9]{10,11}", telefone or "") or telefone in NUMEROS:
        return None
    try:
        modo = modo_atual(consultar(), NUMEROS[numero])
    except HTTPException:
        return None
    if modo == "producao" or (modo == "teste" and telefone == piloto):
        return {**dados, "modo": "laura_multi", "ia": bool(os.getenv("LACA_LAURA_OPENAI_KEY"))}
    return None


def admin(request):
    perfil = request.state.perfil
    if "admin" not in perfil["permissoes"]:
        raise HTTPException(403, "Exclusivo para administradores.")
    return perfil["email"]


@router.get("")
def painel(request: Request, response: Response):
    admin(request)
    response.headers["Cache-Control"] = "no-store"
    rows = consultar(30)
    canais = []
    for codigo, nome in ASSISTENTES.items():
        empreendimento, numero = VINCULOS_EMPREENDIMENTOS[codigo]
        dados, piloto = vinculo(numero)
        motivo = ("WhatsApp sem vínculo" if not numero else "Confira o vínculo no Render" if not dados
                  else "Automação indisponível no servidor" if not disponivel() else "")
        canais.append(dict(id=codigo, nome=nome, empreendimento=empreendimento, numero=numero,
                           piloto=piloto[-4:] if piloto else "", motivo=motivo, modo=modo_atual(rows, codigo)))
    return {"revisao": rows[0]["revisao"] if rows else 0, "canais": canais,
            "historico": [{k: v for k, v in row.items() if k != "modos"} for row in rows]}


@router.post("")
def alterar(request: Request, dados: Mudanca):
    autor = admin(request)
    alvo, modo = dados.alvo, dados.modo
    if not dados.confirmar or (alvo not in ASSISTENTES and not (alvo == 0 and modo == "desativado")):
        raise HTTPException(422, "Confirme uma alteração válida.")
    rows = consultar()
    if dados.revisao != (rows[0]["revisao"] if rows else 0):
        raise HTTPException(409, "O painel mudou. Atualize antes de confirmar.")
    if modo != "desativado":
        numero = VINCULOS_EMPREENDIMENTOS[alvo][1]
        canal, _ = vinculo(numero)
        if not canal or not disponivel():
            raise HTTPException(409, "Canal indisponível. Verifique o vínculo e o servidor.")
        if modo == "producao":
            from laura_atendimento import _validar_canal
            from zenvia_respostas import webhook_configurado
            if not webhook_configurado() or os.getenv("LACA_LAURA_SEGUNDA_VIA") != "1":
                raise HTTPException(409, "Confira o webhook e a segunda via antes de liberar.")
            try:
                _validar_canal(numero, canal)
            except (ValueError, HTTPException):
                raise HTTPException(409, "Confira empresa, empreendimento e centro de custo do canal.")
    modos = {str(k): modo if alvo in (0, k) else modo_atual(rows, k) for k in ASSISTENTES}
    supa(LOG, "POST", append_only=True, json=dict(revisao=dados.revisao + 1, autor=autor,
                                                alvo=alvo, modo=modo, modos=modos))
    return {"revisao": dados.revisao + 1}
