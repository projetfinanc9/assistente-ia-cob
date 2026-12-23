"""Recebe respostas do WhatsApp e envia o aviso habilitado na cobrança."""

from datetime import datetime, timedelta, timezone
from hmac import compare_digest
import logging
import os
import re
from typing import Annotated
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Response
from httpx import HTTPError
from postgrest.exceptions import APIError
import requests

from zenvia_piloto import MESSAGES_URL, autorizar_previa
import bloqueios
from zenvia_chatbot import encaminhar_chatbot

router = APIRouter()
ENVIOS = "zenvia_envios_manuais"
RESPOSTAS = "zenvia_respostas_manuais"
logger = logging.getLogger(__name__)
ErrosBanco = (APIError, HTTPError)
URL_ASSINATURAS = "https://api.zenvia.com/v2/subscriptions"
CAMINHO_WEBHOOK = "/zenvia/cobranca-manual/webhook/respostas"


def webhook_configurado() -> bool:
    return bool(os.getenv("ZENVIA_WEBHOOK_KEY") and os.getenv("ZENVIA_API_TOKEN"))


def registrar_webhook_no_deploy():
    if os.getenv("ZENVIA_REGISTRAR_WEBHOOK") != "1" or not webhook_configurado():
        return
    base = os.getenv("RENDER_EXTERNAL_URL", "").rstrip("/")
    partes = urlsplit(base)
    if partes.scheme != "https" or not partes.hostname or partes.path or partes.query or partes.fragment:
        logger.warning("Webhook Zenvia: endereço externo inválido.")
        return
    destino = base + CAMINHO_WEBHOOK
    headers = {"X-API-TOKEN": os.environ["ZENVIA_API_TOKEN"]}
    criterios = {"channel": "whatsapp", "direction": "IN"}
    try:
        consulta = requests.get(URL_ASSINATURAS, headers=headers, timeout=6, allow_redirects=False)
        if consulta.status_code != 200:
            logger.warning("Webhook Zenvia: consulta de assinaturas retornou HTTP %s.", consulta.status_code)
            return
        for assinatura in consulta.json():
            if assinatura.get("webhook", {}).get("url") != destino:
                continue
            if (assinatura.get("eventType") == "MESSAGE" and assinatura.get("criteria") == criterios
                    and assinatura.get("status") == "ACTIVE" and assinatura.get("version") == "v2"):
                logger.info("Webhook Zenvia: assinatura ativa de mensagens recebidas no WhatsApp.")
            else:
                logger.warning("Webhook Zenvia: já existe uma assinatura com outra configuração para esta URL.")
            return
        cadastro = requests.post(
            URL_ASSINATURAS, headers=headers, timeout=6, allow_redirects=False,
            json={
                "eventType": "MESSAGE",
                "criteria": criterios,
                "version": "v2",
                "status": "ACTIVE",
                "webhook": {"url": destino, "headers": {"X-Constru-Webhook-Key": os.environ["ZENVIA_WEBHOOK_KEY"]}},
            },
        )
        if cadastro.status_code in (200, 201) and cadastro.json().get("status") == "ACTIVE":
            logger.info("Webhook Zenvia: assinatura ativa de mensagens recebidas no WhatsApp.")
        else:
            logger.warning("Webhook Zenvia: cadastro da assinatura retornou HTTP %s.", cadastro.status_code)
    except (requests.RequestException, ValueError, AttributeError, TypeError):
        logger.warning("Webhook Zenvia: não foi possível confirmar o cadastro da assinatura.")


router.add_event_handler("startup", registrar_webhook_no_deploy)


def verificar_piloto_laura():
    """Teste interno sem mensagens externas. A reserva no banco limita a uma chamada paga por piloto."""
    if os.getenv("LACA_LAURA_ATIVA") != "1" or not os.getenv("LACA_LAURA_CANAIS"):
        return
    from laura_canais import carregar_canais
    from laura_piloto import consultar_ia
    from zenvia_chatbot import configuracao, digest, EVENTOS, SESSOES
    etapa = "configuração"
    try:
        canais = carregar_canais(os.environ["LACA_LAURA_CANAIS"])
        if not webhook_configurado() or not any(
            (configuracao(numero, item.get("piloto")) or {}).get("modo") == "laura_multi"
            for numero, item in canais.items() if item.get("ativo") is True
        ):
            raise ValueError()
        etapa = "sessões"
        db = banco()
        db.table(SESSOES).select("revisao").limit(1).execute()
        etapa = "eventos"
        teste = digest("laura-validacao-flores-v1")
        reserva = db.table(EVENTOS).upsert({"id": teste}, on_conflict="id", ignore_duplicates=True).execute().data
        logger.info("Laura piloto: configuração e banco disponíveis.")
        if reserva:
            etapa = "OpenAI"
            _, fala = consultar_ia("Oi, boa tarde! Como você se chama?", "inicio")
            if not fala:
                raise ValueError()
            logger.info("Laura piloto: teste OpenAI concluído sem envio externo ao WhatsApp.")
    except Exception as exc:
        # A indisponibilidade do piloto não pode impedir a inicialização do financeiro.
        logger.warning("Laura piloto: falha em %s (%s, HTTP %s).", etapa, type(exc).__name__,
                       getattr(getattr(exc, "response", None), "status_code", "-"))


router.add_event_handler("startup", verificar_piloto_laura)


def autorizar_webhook(chave: Annotated[str | None, Header(alias="X-Constru-Webhook-Key")] = None):
    esperada = os.getenv("ZENVIA_WEBHOOK_KEY")
    if not esperada or not chave or not compare_digest(chave.encode(), esperada.encode()):
        raise HTTPException(401, "Webhook não autorizado.")


def banco():
    from supabase_client import supabase

    if supabase is None or not os.getenv("SUPABASE_SERVICE_ROLE_KEY"):
        raise HTTPException(503, "O registro da cobrança está indisponível.")
    return supabase


def numero_whatsapp(valor):
    if isinstance(valor, str) and re.fullmatch(r"\+?[0-9]{10,15}", valor):
        return valor.lstrip("+")
    return None


def data_evento(valor):
    if not isinstance(valor, str):
        return None
    try:
        instante = datetime.fromisoformat(valor.replace("Z", "+00:00"))
        return instante.astimezone(timezone.utc) if instante.tzinfo else None
    except ValueError:
        return None


@router.get("/historico/{lote_id}/{cliente_id}/respostas", dependencies=[Depends(autorizar_previa)])
def historico_respostas(lote_id: UUID, cliente_id: str, response: Response):
    response.headers["Cache-Control"] = "no-store"
    db = banco()
    try:
        envio = db.table(ENVIOS).select("resposta_automatica,aviso_status,aviso_em").eq(
            "lote_id", str(lote_id)
        ).eq("cliente_id", cliente_id).eq("status", "aceito").limit(1).execute().data
        if not envio:
            raise HTTPException(404, "Mensagem não encontrada.")
        respostas = db.table(RESPOSTAS).select("id,texto,recebido_em").eq(
            "lote_id", str(lote_id)
        ).eq("cliente_id", cliente_id).order("recebido_em", desc=True).limit(50).execute().data
    except ErrosBanco:
        raise HTTPException(503, "Não foi possível consultar as respostas.") from None
    return {**envio[0], "respostas": respostas}


def enviar_aviso(db, vinculo: dict, mensagem_id: str, remetente: str, destinatario: str, texto: str):
    token = os.getenv("ZENVIA_API_TOKEN")
    if not token or bloqueios.restrito(vinculo.get("cliente_id"), destinatario):
        return
    try:
        resposta = requests.post(
            MESSAGES_URL, headers={"X-API-TOKEN": token}, timeout=8, allow_redirects=False,
            json={"from": remetente, "to": destinatario, "idRef": mensagem_id,
                  "contents": [{"type": "text", "text": texto}]},
        )
        identificador = resposta.json().get("id") if resposta.ok else None
        if isinstance(identificador, str) and identificador:
            status = "aceito"
        else:
            status = "incerto" if resposta.ok or resposta.status_code >= 500 or resposta.status_code == 408 else "recusado"
    except (requests.RequestException, ValueError, AttributeError):
        status = "incerto"
    try:
        db.table(ENVIOS).update({"aviso_status": status, "aviso_em": datetime.now(timezone.utc).isoformat()}).match(
            vinculo
        ).eq("aviso_recebido_id", mensagem_id).execute()
    except ErrosBanco:
        logger.warning("Não foi possível confirmar o registro da resposta automática da Zenvia.")


@router.post("/webhook/respostas", status_code=204, dependencies=[Depends(autorizar_webhook)])
def receber_resposta(evento: dict, tarefas: BackgroundTasks):
    if evento.get("type") != "MESSAGE":
        return
    mensagem = evento.get("message")
    if not isinstance(mensagem, dict) or mensagem.get("direction", evento.get("direction")) != "IN":
        return
    if mensagem.get("channel", evento.get("channel")) != "whatsapp":
        return
    mensagem_id = mensagem.get("id")
    cliente = numero_whatsapp(mensagem.get("from"))
    remetente = numero_whatsapp(mensagem.get("to"))
    instante = data_evento(mensagem.get("timestamp") or evento.get("timestamp"))
    agora = datetime.now(timezone.utc)
    if (not isinstance(mensagem_id, str) or not 0 < len(mensagem_id) <= 256
            or not cliente or not remetente or not instante or instante > agora + timedelta(minutes=5)):
        return
    referencia = mensagem.get("idRef")
    if referencia is not None and (not isinstance(referencia, str) or not 0 < len(referencia) <= 256):
        return
    conteudos = mensagem.get("contents")
    textos = [
        item["text"][:4000] for item in conteudos[:15] if isinstance(item, dict)
        and isinstance(item.get("text"), str) and item["text"].strip()
    ] if isinstance(conteudos, list) else []
    texto_recebido = "\n".join(textos)[:4000] or None

    db = banco()
    try:
        if encaminhar_chatbot(db, tarefas, remetente, cliente, mensagem_id, instante, texto_recebido):
            return
        busca = db.table(ENVIOS).select("lote_id,cliente_id,resposta_automatica,aviso_recebido_id").eq(
            "status", "aceito"
        ).eq("remetente", remetente).eq("dados_mensagem->>telefone", cliente).lte("criado_em", instante.isoformat())
        if referencia:
            busca = busca.eq("mensagem_id", referencia)
        else:
            busca = busca.gte("criado_em", (instante - timedelta(days=7)).isoformat())
        envios = busca.order("criado_em", desc=True).limit(1).execute().data
        if not envios:
            return
        envio = envios[0]
        vinculo = {"lote_id": envio["lote_id"], "cliente_id": envio["cliente_id"]}
        recebidas = db.table(RESPOSTAS).upsert(
            {"id": mensagem_id, **vinculo, "recebido_em": instante.isoformat(), "texto": texto_recebido},
            on_conflict="id", ignore_duplicates=True,
        ).execute().data
        if (not envio["resposta_automatica"] or envio["aviso_recebido_id"]
                or instante <= agora - timedelta(hours=24) or not webhook_configurado()):
            return
        if not recebidas:
            existente = db.table(RESPOSTAS).select("id").eq("id", mensagem_id).match(vinculo).limit(1).execute().data
            if not existente:
                return
        reserva = db.table(ENVIOS).update(
            {"aviso_recebido_id": mensagem_id, "aviso_status": "processando"}
        ).match(vinculo).eq("status", "aceito").is_("aviso_recebido_id", "null").execute().data
    except ErrosBanco:
        raise HTTPException(503, "Não foi possível registrar o evento.") from None
    if reserva:
        tarefas.add_task(enviar_aviso, db, vinculo, mensagem_id, remetente, cliente, envio["resposta_automatica"])
