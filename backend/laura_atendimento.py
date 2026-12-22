"""Caixa de atendimento para os canais autorizados no piloto da Laura."""

from base64 import b64decode
from datetime import datetime, timedelta
import os
import re
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Response, Request
from pydantic import BaseModel, Field
import requests

from laura_piloto import classificar, conversar
from zenvia_piloto import autorizar_previa

router = APIRouter(prefix="/laura/atendimentos", dependencies=[Depends(autorizar_previa)])
Status = Literal["laura", "resolvida", "aguardando", "em_atendimento", "encerrada"]
HUMANOS = {"aguardando", "em_atendimento"}


def registrar(atendimento, autor, mensagem, instante, status=None):
    linha = {"autor": autor, "texto": mensagem, "data": instante.isoformat()}
    if status:
        linha["status"] = status
    atendimento["mensagens"].append(linha)
    atendimento["atualizado_em"] = linha["data"]
    return linha


def tratar_conversa(estado, remetente, telefone, evento, entrada, canal):
    from zenvia_chatbot import agora_utc, configuracao, responder, texto

    agora = agora_utc()
    atendimento = estado.get("atendimento")
    if not atendimento or atendimento["status"] in {"resolvida", "encerrada"}:
        estado = {"assunto": estado.get("assunto") if atendimento and atendimento["status"]=="resolvida" else "inicio"}
        atendimento = {"status": "laura", "responsavel": None, "motivo": None, "mensagens": [],
                       "remetente": remetente, "telefone": telefone, "empresa": canal["empresa"]}
    atendimento["ultima_entrada"] = agora.isoformat()
    privada = len(entrada) > 500 or re.search(r"@|sk-|(?:\d[ .()/-]*){6}|https?://", entrada, re.I)
    registrar(atendimento, "Cliente", "[Dados omitidos no piloto]" if privada else
              entrada or "[Mensagem sem texto]", agora)
    if atendimento["status"] in HUMANOS:
        return {**estado, "atendimento": atendimento}

    anterior = estado.get("assunto", "inicio")
    if anterior == "pausa":
        anterior = "inicio"
    assunto = classificar(entrada, anterior)
    normalizada = entrada.casefold()
    explicitamente_humano = bool(re.search(r"\b(atendente|humano|pessoa|falar com (?:o )?financeiro)\b", normalizada))
    motivos = {"boleto": "Solicitação de boleto", "negociacao": "Solicitação de negociação",
               "pagamento": "Conferência de pagamento"}
    atendimento.update(status="laura", responsavel=None, motivo=None)
    if explicitamente_humano or assunto in motivos or not entrada or privada:
        atendimento.update(status="aguardando", motivo=motivos.get(assunto, "Solicitação de atendimento humano"))
        fala = "Vou encaminhar sua conversa para a equipe do Financeiro continuar o atendimento."
    else:
        novo, fala = conversar({"assunto": anterior}, entrada, canal["ia"])
        assunto = novo.get("assunto", assunto)
        sem_solucao = assunto == "inicio" and not re.fullmatch(
            r"(oi+|olá|ola|bom dia|boa (tarde|noite)|reiniciar|menu|obrigad[oa])[!.? ]*", normalizada
        )
        if assunto in motivos or sem_solucao or not fala or "Não consegui concluir a consulta" in fala:
            atendimento.update(status="aguardando", motivo=motivos.get(assunto, "Consulta indisponível"))
            fala = "Vou encaminhar sua conversa para a equipe do Financeiro continuar o atendimento."
    if fala:
        aceita = False
        try:
            aceita = configuracao(remetente, telefone) == canal and responder(remetente, telefone, evento, texto(fala))
        except requests.RequestException:
            pass
        registrar(atendimento, "Laura", fala, agora, "aceita" if aceita else "sem confirmação")
        if not aceita:
            atendimento.update(status="aguardando", motivo="Resposta da Laura sem confirmação")
        elif assunto in {"vencidas", "a_vencer", "todas", "pausa"} and atendimento["status"] == "laura":
            atendimento["status"] = "resolvida"
    if atendimento["status"] == "aguardando":
        atendimento.update(chamado_id=str(uuid4()), transferido_em=agora.isoformat())
    return {"assunto": assunto, "atendimento": atendimento}


def banco():
    from zenvia_chatbot import SESSOES
    from supabase_client import supabase

    if os.getenv("LACA_LAURA_CAIXA_ATIVA") != "1" or supabase is None or not os.getenv("SUPABASE_SERVICE_ROLE_KEY"):
        raise HTTPException(503, "A caixa de atendimento do piloto ainda não está ativa.")
    return supabase.table(SESSOES)


@router.get("/configuracao")
def configuracao_caixa(response: Response):
    response.headers["Cache-Control"] = "no-store"
    return {"ativa": os.getenv("LACA_LAURA_CAIXA_ATIVA") == "1"}


def apresentar(linha):
    return {"id": str(linha["id"]), "revisao": linha.get("revisao"), **linha["estado"]["atendimento"]}


@router.get("/indicadores")
def indicadores(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    if os.getenv("LACA_LAURA_CAIXA_ATIVA") != "1":
        return {"ativa": False}
    banco()
    from supabase_client import supabase
    dados = supabase.rpc("laca_indicadores", {}).execute().data
    fila = dados.pop("fila")
    if set(request.state.perfil["permissoes"]) & {"admin", "atendimento"}:
        dados["ids"] = [item for item in fila if item]
    return {"ativa": True, "pendentes": len(fila), **dados}


@router.get("")
def listar(response: Response, status: Status | None = None, pagina: int = Query(1, ge=1)):
    response.headers["Cache-Control"] = "no-store"
    tabela = banco()
    if status in {"resolvida", "encerrada"}:
        from supabase_client import supabase
        tabela = supabase.table("laca_conversas_finalizadas")
    campos = "id,estado" if status in {"resolvida", "encerrada"} else "id,estado,revisao"
    consulta = tabela.select(campos).not_.is_("estado->atendimento", "null")
    if status:
        consulta = consulta.eq("estado->atendimento->>status", status)
    inicio = (pagina - 1) * 20
    linhas = consulta.order("estado->atendimento->>atualizado_em", desc=True).order("id").range(inicio, inicio + 20).execute().data
    return {"conversas": [apresentar(linha) for linha in linhas[:20]], "tem_proxima": len(linhas) > 20}


class Acao(BaseModel):
    tipo: Literal["atribuir", "responder", "encerrar", "anexo"]
    pdf: str | None = Field(default=None, max_length=6990508)
    chamado_id: str | None = None
    revisao: int | None = None
    valor: str = Field(default="", max_length=1000)


@router.post("/{identificador}")
def agir(identificador: str, acao: Acao, response: Response, request: Request):
    from zenvia_chatbot import agora_utc, configuracao, responder, texto

    response.headers["Cache-Control"] = "no-store"
    tabela = banco()
    linhas = tabela.select("id,estado,revisao,ocupado_ate").eq("id", identificador).limit(1).execute().data
    if not linhas or not linhas[0]["estado"].get("atendimento"):
        raise HTTPException(404, "Conversa não encontrada.")
    linha = linhas[0]
    estado = linha["estado"]
    conversa = estado["atendimento"]
    agora = agora_utc()
    operador = request.state.perfil["email"]
    if conversa["responsavel"] and conversa["responsavel"] != operador and "admin" not in request.state.perfil["permissoes"]:
        raise HTTPException(409, "Outro atendente já assumiu essa conversa.")
    valor = operador if acao.tipo == "atribuir" else acao.valor.strip()
    if conversa["status"] not in HUMANOS:
        raise HTTPException(409, "A conversa não está aguardando atendimento humano.")
    if acao.tipo == "atribuir" and not 1 <= len(valor) <= 254:
        raise HTTPException(422, "Informe o nome do responsável.")
    if acao.tipo in {"responder", "anexo"}:
        if not conversa["responsavel"] or (acao.tipo == "responder" and not valor):
            raise HTTPException(422, "Atribua um responsável e escreva a resposta.")
        canal = configuracao(conversa["remetente"], conversa["telefone"])
        if not canal or canal["modo"] not in ("laura58", "laura_multi") or canal["empresa"] != conversa["empresa"]:
            raise HTTPException(409, "Este canal já não está autorizado no piloto.")
        if datetime.fromisoformat(conversa["ultima_entrada"]) <= agora - timedelta(hours=24):
            raise HTTPException(409, "A janela de resposta do WhatsApp expirou.")
    if acao.tipo == "anexo":
        from zenvia_boleto_pdf import LIMITE_PDF, publicar_anexo
        if (conversa["status"] != "em_atendimento" or conversa["responsavel"] != operador
                or not acao.chamado_id or acao.chamado_id != conversa.get("chamado_id")
                or acao.revisao != linha["revisao"]):
            raise HTTPException(409, "Atualize e confira o chamado e o responsável antes de enviar.")
        if not re.fullmatch(r"[\w .()-]{1,116}\.pdf", valor, re.I):
            raise HTTPException(422, "Confira o nome do PDF.")
        try:
            pdf = b64decode(acao.pdf or "", validate=True)
        except ValueError:
            raise HTTPException(422, "Arquivo inválido.") from None
        if (len(pdf) > LIMITE_PDF or not re.match(rb"%PDF-[12]\.\d", pdf)
                or not pdf.rstrip().endswith(b"%%EOF") or b"startxref" not in pdf):
            raise HTTPException(422, "Selecione um PDF válido de até 5 MB.")
    revisao = linha["revisao"] + 1
    reserva = tabela.update({"revisao": revisao, "ocupado_ate": (agora + timedelta(seconds=30)).isoformat()})
    if not reserva.eq("id", identificador).eq("revisao", linha["revisao"]).lte("ocupado_ate", agora.isoformat()).execute().data:
        raise HTTPException(409, "A conversa mudou. Atualize e tente novamente.")
    if acao.tipo == "atribuir":
        conversa.setdefault("assumido_em", agora.isoformat())
        conversa.update(status="em_atendimento", responsavel=valor, atualizado_em=agora.isoformat())
    elif acao.tipo == "encerrar":
        conversa.update(status="encerrada", atualizado_em=agora.isoformat())
    else:
        aceita = False
        try:
            conteudo = texto(valor)
            if acao.tipo == "anexo":
                conteudo = {"type": "file", "fileMimeType": "application/pdf",
                            "fileName": valor, "fileUrl": publicar_anexo(pdf)}
                valor = "📎 " + valor
            aceita = responder(conversa["remetente"], conversa["telefone"], str(uuid4()), conteudo)
        except HTTPException:
            tabela.update({"ocupado_ate": agora_utc().isoformat()}).eq("id", identificador).eq("revisao", revisao).execute()
            raise
        except requests.RequestException:
            pass
        registrar(conversa, operador, valor, agora, "aceita" if aceita else "sem confirmação")
    salvo = tabela.update({"estado": estado, "ocupado_ate": agora_utc().isoformat()}).eq(
        "id", identificador
    ).eq("revisao", revisao).execute()
    if not salvo.data:
        raise HTTPException(409, "Histórico não confirmado. Atualize antes de repetir a operação.")
    linha["revisao"] = revisao
    return apresentar(linha)
