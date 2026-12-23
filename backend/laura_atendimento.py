"""Caixa de atendimento para os canais autorizados no piloto da Laura."""

from base64 import b64decode
from datetime import datetime, timedelta
import logging
import os
import re
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Response, Request
from pydantic import BaseModel, Field
import requests

import bloqueios
from laura_piloto import classificar, conversar
import laura_negociacao
from laura_canais import ASSISTENTES, VINCULOS_EMPREENDIMENTOS, identidade, personalizar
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


def _validar_canal(remetente, canal):
    from zenvia_envios import empreendimentos_cobranca

    for item in empreendimentos_cobranca(Response()):
        if (item["id"] == canal["empreendimento"] and item["empresa"] == canal["empresa"]
                and item["centro_custo"] == canal["centro"] and item["remetente"] == remetente):
            return item["nome"]
    raise ValueError("Canal sem vínculo confirmado")


def _segunda_via(estado, entrada, canal, atendimento, agora):
    """Somente o piloto autorizado. Nenhum documento ou código passa pelo modelo."""
    from zenvia_chatbot import (confirmar_titular, digest, listar_opcoes, obter_sienge,
                                telefone_cadastrado, texto)
    from zenvia_boleto_pdf import link_com_nome, origem_autorizada

    telefone, remetente = atendimento["telefone"], atendimento["remetente"]
    chave = digest("boleto-laura", remetente, telefone, canal["empresa"],
                   canal["empreendimento"], canal["centro"])
    fluxo = estado.get("segunda_via")
    if not fluxo:
        _validar_canal(remetente, canal)
        return {"etapa": "documento", "acao": "1", "consultas": 1,
                "limite": (agora + timedelta(minutes=15)).isoformat()}, texto(
            "Para pedir a segunda via, envie só o CPF do titular, com ou sem pontuação. "
            "Vou conferir se este WhatsApp está no cadastro do titular. "
            "Se preferir, escreva ATENDENTE.")
    if agora >= datetime.fromisoformat(fluxo["limite"]):
        raise ValueError("Sessão expirada")
    etapa = fluxo["etapa"]
    if etapa == "documento":
        documento = re.sub(r"[. -]", "", entrada.strip())
        if not re.fullmatch(r"[0-9]{11}", documento):
            erros = fluxo.get("erros", 0) + 1
            if erros >= 3:
                raise ValueError("Formato inválido")
            return {**fluxo, "erros": erros}, texto(
                "Confira se o CPF tem 11 números e envie só o CPF, com ou sem pontuação.")
        _validar_canal(remetente, canal)
        titular = confirmar_titular(documento, telefone)
        if not titular:
            raise ValueError("Cadastro não confirmado")
        cliente, _ = titular
        opcoes = listar_opcoes(cliente, canal, "1")
        if not opcoes:
            raise ValueError("Sem boletos disponíveis")
        itens = "\n".join(f"{i}. {item['rotulo']}" for i, item in enumerate(opcoes, 1))
        return {**fluxo, "etapa": "escolha", "cliente": cliente, "opcoes": opcoes,
                "contato": digest(chave, cliente, documento)}, texto(
            "Qual boleto você quer receber? Responda com o número da lista.\n" + itens)
    if etapa != "escolha" or not re.fullmatch(r"[1-9]|10", entrada):
        raise ValueError("Opção inválida")
    if int(entrada) > len(fluxo["opcoes"]):
        raise ValueError("Parcela fora da lista")
    selecionada = fluxo["opcoes"][int(entrada) - 1]
    cliente = fluxo["cliente"]
    _validar_canal(remetente, canal)
    dados = obter_sienge(f"customers/{cliente}")
    cpf = re.sub(r"\D", "", str(dados.get("cpf") or ""))
    if (not telefone_cadastrado(telefone, dados) or len(cpf) != 11
            or digest(chave, cliente, cpf) != fluxo["contato"]):
        raise ValueError("Cadastro alterado")
    if bloqueios.restrito(cliente, telefone, cpf):
        raise ValueError("Requer atendimento")
    if selecionada not in listar_opcoes(cliente, canal, "1"):
        raise ValueError("Parcela alterada")
    titulo, parcela = selecionada["titulo"], selecionada["parcela"]
    resultado = obter_sienge("payment-slip-notification", {
        "billReceivableId": titulo, "installmentId": parcela,
    }).get("results")
    if not isinstance(resultado, list) or len(resultado) != 1:
        raise ValueError("PDF indisponível")
    url = resultado[0].get("urlReport")
    if not isinstance(url, str) or not origem_autorizada(url):
        raise ValueError("Origem não autorizada")
    link = link_com_nome(url, str(titulo), str(parcela))
    if link == url:
        raise ValueError("Link protegido indisponível")
    return None, {"type": "file", "fileUrl": link, "fileMimeType": "application/pdf",
                  "fileName": "segunda-via-boleto.pdf"}


def _motivo_boleto(erro):
    # Nunca repassar mensagens externas, URLs, parâmetros ou dados do titular.
    if isinstance(erro, ValueError):
        detalhe = str(erro)
        if detalhe in {
            "Canal sem vínculo confirmado", "Sessão expirada", "Formato inválido",
            "Cadastro não confirmado", "Sem boletos disponíveis", "Opção inválida",
            "Parcela fora da lista", "Cadastro alterado", "Parcela alterada",
            "PDF indisponível", "Origem não autorizada", "Link protegido indisponível",
            "Resposta inesperada do Sienge.", "Requer atendimento",
        } or re.fullmatch(r"Sienge HTTP [1-5][0-9]{2}", detalhe):
            return detalhe
    if isinstance(erro, requests.Timeout):
        return "Tempo de consulta excedido"
    return "Falha técnica na consulta"


def _apresentar(atendimento, fala):
    nome = atendimento.get("assistente")
    if nome and len(atendimento["mensagens"]) == 1 and not fala.startswith("Olá! Sou a "):
        return f"Olá! Sou a {nome}, assistente virtual da {atendimento['empreendimento_nome']}.\n\n{fala}"
    return fala


def _atender_boleto(estado, atendimento, canal, entrada, evento, agora, humano, assunto):
    from zenvia_chatbot import configuracao, responder, texto
    from httpx import HTTPError
    from postgrest.exceptions import APIError
    from smtplib import SMTPException

    remetente, telefone = atendimento["remetente"], atendimento["telefone"]
    novo = {"assunto": "boleto", "atendimento": atendimento}
    atendimento.update(status="laura", motivo=None, responsavel=None)
    try:
        if humano or assunto in {"negociacao", "pagamento"} or configuracao(remetente, telefone) != canal:
            raise ValueError("Requer atendimento")
        if assunto == "pausa" or entrada.casefold() in {"cancelar", "sair"}:
            fluxo, conteudo = None, texto("Solicitação cancelada. Nenhum boleto foi enviado.")
        else:
            fluxo, conteudo = _segunda_via(estado, entrada, canal, atendimento, agora)
        if fluxo:
            novo["segunda_via"] = fluxo
        else:
            atendimento["status"] = "resolvida"
    except (ValueError, TypeError, AttributeError, KeyError, OSError, SMTPException, HTTPError,
            APIError, HTTPException, requests.RequestException) as erro:
        motivo = _motivo_boleto(erro)
        etapa = (estado.get("segunda_via") or {}).get("etapa")
        if etapa not in ("documento", "escolha", "codigo"):
            etapa = "inicio"
        logging.getLogger(__name__).warning("Segunda via | %s | %s", etapa, motivo)
        atendimento.update(status="aguardando", motivo=f"Segunda via · {motivo}")
        conteudo = texto("Vou encaminhar seu pedido de boleto ao Financeiro para continuar o atendimento.")
    if conteudo["type"] == "text":
        conteudo = texto(_apresentar(atendimento, conteudo["text"]))
    try:
        aceita = configuracao(remetente, telefone) == canal and responder(remetente, telefone, evento, conteudo)
    except requests.RequestException:
        aceita = False
    resumo = "📎 Segunda via de boleto" if conteudo["type"] == "file" else conteudo["text"]
    registrar(atendimento, atendimento.get("assistente", "Laura"), resumo, agora, "aceita" if aceita else "sem confirmação")
    if not aceita:
        novo.pop("segunda_via", None)
        atendimento.update(status="aguardando", motivo="Segunda via sem confirmação da Zenvia")
    if atendimento["status"] == "aguardando":
        atendimento.update(chamado_id=str(uuid4()), transferido_em=agora.isoformat())
    return novo


def tratar_conversa(estado, remetente, telefone, evento, entrada, canal):
    from zenvia_chatbot import agora_utc, configuracao, responder, texto

    agora = agora_utc()
    atendimento = estado.get("atendimento")
    if not atendimento or atendimento["status"] in {"resolvida", "encerrada"}:
        estado = {"assunto": estado.get("assunto") if atendimento and atendimento["status"]=="resolvida" else "inicio"}
        atendimento = {"status": "laura", "responsavel": None, "motivo": None, "mensagens": [],
                       "remetente": remetente, "telefone": telefone, "empresa": canal["empresa"]}
    atendimento.update(identidade(canal, remetente))
    atendimento["ultima_entrada"] = agora.isoformat()
    piloto_pdf = canal.get("modo") == "laura_multi" and os.getenv("LACA_LAURA_SEGUNDA_VIA") == "1"
    privada = bool(estado.get("segunda_via")) or (piloto_pdf and len(re.sub(r"\D", "", entrada)) >= 6) or len(entrada) > 500 or re.search(r"@|sk-|(?:\d[ .()/-]*){6}|https?://", entrada, re.I)
    fluxo = estado.get("negociacao")
    if fluxo and fluxo["etapa"] == "cpf":
        privada = True
    registrar(atendimento, "Cliente", "[Dados omitidos no piloto]" if privada else
              entrada or "[Mensagem sem texto]", agora)
    if atendimento["status"] in HUMANOS:
        return {**estado, "atendimento": atendimento}

    doc = bloqueios.digitos(entrada)
    if bloqueios.restrito((fluxo or estado.get("segunda_via") or {}).get("cliente"), telefone,
                           doc if len(doc) in (11, 14) else None):
        atendimento.update(status="aguardando", motivo="Conferência pelo Financeiro",
                           chamado_id=str(uuid4()), transferido_em=agora.isoformat(), responsavel=None)
        return {"atendimento": atendimento, "assunto": "inicio"}

    anterior = estado.get("assunto", "inicio")
    if anterior == "pausa":
        anterior = "inicio"
    assunto = classificar(entrada, anterior)
    normalizada = entrada.casefold()
    explicitamente_humano = bool(re.search(r"\b(atendente|humano|pessoa|falar com (?:o )?financeiro)\b", normalizada))
    negociar = piloto_pdf and (fluxo or (not estado.get("segunda_via") and laura_negociacao.intencao(entrada)))
    if piloto_pdf and not negociar and (estado.get("segunda_via") or (
        not privada and (assunto == "boleto" or re.search(r"\b2[ªaº°]?\s*via\b", normalizada))
    )):
        return _atender_boleto(estado, atendimento, canal, entrada, evento, agora, explicitamente_humano, assunto)
    motivos = {"boleto": "Solicitação de boleto", "negociacao": "Solicitação de negociação",
               "pagamento": "Conferência de pagamento"}
    atendimento.update(status="laura", responsavel=None, motivo=None)
    andamento = None
    if negociar:
        from httpx import HTTPError
        from postgrest.exceptions import APIError
        try:
            andamento, fala = laura_negociacao.avancar(
                fluxo, entrada, canal, atendimento, agora, _validar_canal, explicitamente_humano, assunto)
        except (HTTPError, APIError, HTTPException, requests.RequestException, ValueError,
                TypeError, AttributeError, KeyError, ArithmeticError, OSError) as erro:
            logging.getLogger(__name__).warning("Renegociação | %s", _motivo_boleto(erro))
            atendimento.update(status="aguardando", motivo="Renegociação · Conferir consulta ao Sienge")
            fala = "Não consegui concluir a consulta agora. Vou encaminhar seu pedido ao Financeiro."
        assunto = "negociacao"
    elif piloto_pdf and not privada and re.fullmatch(r"(oi+|olá|ola|bom dia|boa (tarde|noite)|menu)[!.? ]*", normalizada):
        fala = "Olá! Sou a Laura, assistente virtual da LACA. Digite BOLETO para a segunda via, RENEGOCIAR para consultar atrasos ou ATENDENTE para falar com a equipe."
    elif piloto_pdf or explicitamente_humano or assunto in motivos or not entrada or privada:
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
        if not negociar:
            fala = personalizar(fala, canal, remetente)
        fala = _apresentar(atendimento, fala)
        aceita = False
        try:
            aceita = configuracao(remetente, telefone) == canal and responder(remetente, telefone, evento, texto(fala))
        except requests.RequestException:
            pass
        registrar(atendimento, atendimento.get("assistente", "Laura"), fala, agora, "aceita" if aceita else "sem confirmação")
        if not aceita:
            atendimento.update(status="aguardando", motivo="Resposta da assistente sem confirmação")
        elif assunto in {"vencidas", "a_vencer", "todas", "pausa"} and atendimento["status"] == "laura":
            atendimento["status"] = "resolvida"
    if atendimento["status"] == "aguardando":
        atendimento.update(chamado_id=str(uuid4()), transferido_em=agora.isoformat())
    resultado = {"assunto": assunto, "atendimento": atendimento}
    if andamento and atendimento["status"] == "laura":
        resultado["negociacao"] = andamento
    return resultado


def banco():
    from zenvia_chatbot import SESSOES
    from supabase_client import supabase

    if os.getenv("LACA_LAURA_CAIXA_ATIVA") != "1" or supabase is None or not os.getenv("SUPABASE_SERVICE_ROLE_KEY"):
        raise HTTPException(503, "A caixa de atendimento do piloto ainda não está ativa.")
    return supabase.table(SESSOES)


@router.get("/configuracao")
def configuracao_caixa(response: Response):
    response.headers["Cache-Control"] = "no-store"
    return {"ativa": os.getenv("LACA_LAURA_CAIXA_ATIVA") == "1", "assistentes": [
        {"nome": nome, "empreendimento": VINCULOS_EMPREENDIMENTOS[codigo][0],
         "com_numero": bool(VINCULOS_EMPREENDIMENTOS[codigo][1])}
        for codigo, nome in ASSISTENTES.items()
    ]}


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
        from controle_assistentes import NUMEROS, vinculo
        if conversa["remetente"] in NUMEROS:
            dados, _ = vinculo(conversa["remetente"])
            canal = {**dados, "modo": "laura_multi"} if dados else None
        else:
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
