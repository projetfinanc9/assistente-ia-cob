"""Envios de cobrança iniciados manualmente no painel."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
from hmac import compare_digest
import json
import logging
import os
import re
from typing import Annotated, Literal
from urllib.parse import quote, urlsplit
from uuid import UUID, uuid5
from zoneinfo import ZoneInfo

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query, Response, Request
from httpx import HTTPError
from postgrest.exceptions import APIError
from pydantic import AwareDatetime, BaseModel, Field, StringConstraints, ValidationError
import requests

from laura_canais import CENTRO_QUINTA_DA_LIBERDADE, VINCULOS_EMPREENDIMENTOS
from zenvia_boleto_pdf import link_com_nome, router as pdf_router
from zenvia_piloto import RespostaZenvia, autorizar_previa, enviar_template, listar_clientes_cobranca, listar_clientes_inadimplencia
from zenvia_respostas import router as respostas_router, webhook_configurado
from laura_atendimento import router as laura_router

router = APIRouter(prefix="/zenvia/cobranca-manual", tags=["Cobrança manual"])
router.include_router(respostas_router)
router.include_router(pdf_router)
router.include_router(laura_router)
TABELA = "zenvia_envios_manuais"
AGENDAMENTOS = "zenvia_agendamentos"
log = logging.getLogger(__name__)
SegredoEnvio = Annotated[str | None, Header(alias="X-Zenvia-Send-Key")]
IdSienge = Annotated[str, StringConstraints(pattern=r"^[1-9][0-9]{0,19}$")]
FUSO_COBRANCA = ZoneInfo("America/Sao_Paulo")


class Modelo(BaseModel):
    id: str = Field(min_length=1)
    nome: str = Field(min_length=1)
    campos: dict[str, Literal["cliente", "saldo", "vencimento", "quantidade"]] = Field(default_factory=dict)
    boleto_dias: int | None = Field(default=None, ge=0, le=30)


class Remetente(BaseModel):
    id: str = Field(min_length=1)
    nome: str = Field(min_length=1)
    modelos: list[Modelo] = Field(min_length=1)


class Catalogo(BaseModel):
    remetentes: list[Remetente] = Field(min_length=1)


class ParcelaSelecionada(BaseModel):
    titulo: IdSienge
    parcela: IdSienge


class Destinatario(BaseModel):
    id: IdSienge
    versao: str = Field(pattern=r"^[a-f0-9]{64}$")
    boleto: ParcelaSelecionada | None = None
    boletos: list[ParcelaSelecionada] | None = Field(default=None, min_length=1)


class Lote(BaseModel):
    id: UUID
    origem: Literal["cobranca", "inadimplencia"] = "cobranca"
    empresa: int | None = Field(default=None, gt=0)
    centro_custo: int | None = Field(default=None, gt=0)
    inicio: date | None = None
    fim: date | None = None
    apenas_vencidas: bool = False
    remetente: str = Field(min_length=1, max_length=200)
    modelo: str = Field(min_length=1, max_length=200)
    clientes: list[Destinatario] = Field(min_length=1, max_length=5)
    resposta_automatica: str | None = Field(default=None, min_length=1, max_length=1000)


class Agendamento(Lote):
    origem: Literal["cobranca"] = "cobranca"
    clientes: list[Destinatario] = Field(min_length=1)
    agendado_em: AwareDatetime


class BuscaHistorico(BaseModel):
    pagina: int = Field(default=1, ge=1)
    busca: str = Field(default="", max_length=120)
    remetente: str = Field(default="", max_length=200)


def ler_catalogo() -> Catalogo | None:
    valor = os.getenv("ZENVIA_CATALOGO_WHATSAPP")
    if not valor:
        return None
    try:
        return Catalogo.model_validate_json(valor)
    except ValidationError:
        raise HTTPException(503, "Revise o catálogo de números e modelos no backend.") from None


@router.get("/opcoes", dependencies=[Depends(autorizar_previa)])
def opcoes(response: Response):
    response.headers["Cache-Control"] = "no-store"
    catalogo = ler_catalogo()
    habilitado = bool(catalogo and all(os.getenv(chave) for chave in (
        "ZENVIA_API_TOKEN", "ZENVIA_SEND_KEY", "SUPABASE_SERVICE_ROLE_KEY"
    )))
    return {
        "habilitado": habilitado,
        "agendamento": habilitado and agendamento_habilitado(),
        "resposta_automatica": webhook_configurado(),
        "remetentes": catalogo.remetentes if catalogo else [],
        "hoje": datetime.now(FUSO_COBRANCA).date(),
    }


@router.get("/empreendimentos")
def empreendimentos_cobranca(response: Response):
    response.headers["Cache-Control"] = "no-store"
    subdominio = os.getenv("SIENGE_SUBDOMINIO") or os.getenv("SIENGE_SUBDOMAIN") or ""
    if subdominio.strip().casefold() in {"ccontrol", "cctcontrol"}:
        return [{
            "id": 130, "nome": "Ccontrol · Centro de custo 130 (teste)",
            "empresa": 58, "centro_custo": 130, "remetente": "",
        }]

    from supabase_client import supabase

    if supabase is None:
        raise HTTPException(503, "O cadastro de empreendimentos está indisponível.")
    try:
        registros = supabase.table("empreendimentos_cobranca").select(
            "enterprise_id,company_id,enterprise_codes"
        ).in_("enterprise_id", list(VINCULOS_EMPREENDIMENTOS)).or_(
            f"ativo.eq.true,enterprise_id.eq.{CENTRO_QUINTA_DA_LIBERDADE}"
        ).execute().data
    except (APIError, HTTPError):
        raise HTTPException(503, "Não foi possível carregar os empreendimentos cadastrados.") from None
    opcoes = []
    for registro in registros:
        id_empreendimento = registro["enterprise_id"]
        codigos = registro["enterprise_codes"]
        empresa = registro["company_id"]
        if not empresa or codigos != [id_empreendimento]:
            continue
        nome, remetente = VINCULOS_EMPREENDIMENTOS[id_empreendimento]
        opcoes.append({"id": id_empreendimento, "nome": nome, "empresa": empresa,
                       "centro_custo": codigos[0], "remetente": remetente})
    return sorted(opcoes, key=lambda item: item["nome"])


@router.get("/historico", dependencies=[Depends(autorizar_previa)])
def historico(response: Response, pagina: Annotated[int, Query(ge=1)] = 1):
    return listar_historico(response, pagina, "")


@router.post("/historico", dependencies=[Depends(autorizar_previa)])
def pesquisar_historico(filtros: BuscaHistorico, response: Response):
    return listar_historico(response, filtros.pagina, filtros.busca.strip(), filtros.remetente)


@router.get("/dashboard", dependencies=[Depends(autorizar_previa)])
def resumo_dashboard(response: Response, inicio: date | None = None, fim: date | None = None):
    from supabase_client import supabase

    response.headers["Cache-Control"] = "no-store"
    if inicio and fim and inicio > fim:
        raise HTTPException(422, "A data inicial deve ser anterior ou igual à final.")
    if supabase is None or not os.getenv("SUPABASE_SERVICE_ROLE_KEY"):
        raise HTTPException(503, "O resumo de cobranças está indisponível.")

    consultas = {
        "tentativas": supabase.table(TABELA).select("lote_id", count="exact"),
        "aceitas": supabase.table(TABELA).select("lote_id", count="exact").eq("status", "aceito"),
        "com_resposta": supabase.table(TABELA).select(
            "lote_id,zenvia_respostas_manuais!inner(id)", count="exact"
        ).eq("status", "aceito").limit(1, foreign_table="zenvia_respostas_manuais"),
        "avisos_aceitos": supabase.table(TABELA).select(
            "lote_id", count="exact"
        ).eq("status", "aceito").eq("aviso_status", "aceito"),
    }
    desde = inicio_historico()
    totais = {}
    try:
        for indicador, consulta in consultas.items():
            if desde:
                consulta = consulta.gte("criado_em", desde.isoformat())
            if inicio:
                consulta = consulta.gte("dia", inicio.isoformat())
            if fim:
                consulta = consulta.lte("dia", fim.isoformat())
            total = consulta.limit(1).execute().count
            if total is None:
                raise HTTPException(503, "O banco não retornou os totais de cobranças.")
            totais[indicador] = total
    except (APIError, HTTPError):
        raise HTTPException(503, "Não foi possível consultar o resumo de cobranças.") from None
    return totais


def inicio_historico() -> datetime | None:
    desde = os.getenv("ZENVIA_HISTORICO_DESDE")
    if not desde:
        return None
    try:
        instante = datetime.fromisoformat(desde)
        if instante.utcoffset() is not None:
            return instante.astimezone(timezone.utc)
    except ValueError:
        pass
    raise HTTPException(503, "O início do histórico de cobranças está inválido.")


LIMITE_ATIVIDADE_POR_TIPO = 30


@router.get("/dashboard/atividade", dependencies=[Depends(autorizar_previa)])
def atividade_dashboard(response: Response):
    response.headers["Cache-Control"] = "no-store"
    db = banco_agendamentos()
    agora = datetime.now(FUSO_COBRANCA)
    meia_noite = agora.replace(hour=0, minute=0, second=0, microsecond=0)
    fim_do_dia = meia_noite + timedelta(days=1)
    desde = inicio_historico()
    inicio_do_dia = max(meia_noite, desde) if desde else meia_noite

    def envios_de_hoje():
        return db.table(TABELA).select("lote_id", count="exact").gte(
            "criado_em", inicio_do_dia.isoformat()
        ).lt("criado_em", fim_do_dia.isoformat()).limit(1)

    def com_corte(consulta, campo):
        return consulta.gte(campo, desde.isoformat()) if desde else consulta

    campos_envio = "lote_id,cliente_id,remetente,modelo,criado_por,agendado,dados_mensagem"
    try:
        tentativas = envios_de_hoje().execute().count
        aceitas = envios_de_hoje().eq("status", "aceito").execute().count
        respostas_hoje = com_corte(
            db.table("zenvia_respostas_manuais").select("id,zenvia_envios_manuais!inner(criado_em)", count="exact"),
            "zenvia_envios_manuais.criado_em",
        ).gte("recebido_em", inicio_do_dia.isoformat()).lt("recebido_em", fim_do_dia.isoformat()).limit(1).execute().count
        envios_recentes = com_corte(
            db.table(TABELA).select(f"{campos_envio},status,criado_em"), "criado_em"
        ).order("criado_em", desc=True).order("lote_id").order("cliente_id").limit(LIMITE_ATIVIDADE_POR_TIPO).execute().data
        respostas_recentes = com_corte(
            db.table("zenvia_respostas_manuais").select(
                f"id,texto,recebido_em,envio:zenvia_envios_manuais!inner({campos_envio},criado_em)"
            ), "envio.criado_em",
        ).order("recebido_em", desc=True).order("id").limit(LIMITE_ATIVIDADE_POR_TIPO).execute().data
        agendamentos = db.table(AGENDAMENTOS).select(
            "id,agendado_em,quantidade,nome_modelo,centro_custo:lote->>centro_custo", count="exact"
        ).eq("instancia", instancia_sienge()).eq("status", "pendente").gte(
            "agendado_em", agora.isoformat()
        ).order("agendado_em").order("id").limit(3).execute()
    except (APIError, HTTPError):
        raise HTTPException(503, "Não foi possível consultar a atividade de cobranças.") from None

    if None in (tentativas, aceitas, respostas_hoje, agendamentos.count):
        raise HTTPException(503, "O banco não retornou os totais de cobranças.")

    try:
        catalogo = ler_catalogo()
    except HTTPException:
        catalogo = None
    remetentes = {item.id: item for item in (catalogo.remetentes if catalogo else [])}

    def detalhes_envio(registro):
        dados = registro["dados_mensagem"] or {}
        remetente = remetentes.get(registro["remetente"])
        modelo = next((item.nome for item in remetente.modelos if item.id == registro["modelo"]), None) if remetente else None
        return {
            "empresa": remetente.nome if remetente else None,
            "modelo": dados.get("modelo") or modelo,
            "cliente": dados.get("cliente") or f"Cliente #{registro['cliente_id']}",
            "mensagem": dados.get("texto"),
            "tem_boleto": bool(dados.get("anexo")),
            "criado_por": registro.get("criado_por"), "agendado": registro.get("agendado"),
        }

    empreendimentos = {str(codigo): nome for codigo, (nome, _) in VINCULOS_EMPREENDIMENTOS.items()}
    return {
        "hoje": agora.date(),
        "tentativas": tentativas,
        "aceitas": aceitas,
        "respostas": respostas_hoje,
        "agendamentos": agendamentos.count,
        "proximos": [
            {**registro, "empresa": empreendimentos.get(registro["centro_custo"])}
            for registro in agendamentos.data
        ],
        "atividade": [
            {**detalhes_envio(registro), "id": f"{registro['lote_id']}/{registro['cliente_id']}",
             "tipo": "envio", "data": registro["criado_em"], "status": registro["status"]}
            for registro in envios_recentes
        ] + [
            {**detalhes_envio(registro["envio"]), "id": registro["id"], "tipo": "resposta",
             "data": registro["recebido_em"], "resposta": registro["texto"]}
            for registro in respostas_recentes
        ],
    }


def listar_historico(response: Response, pagina: int, busca: str, remetente_id: str = ""):
    from supabase_client import supabase

    response.headers["Cache-Control"] = "no-store"
    if supabase is None or not os.getenv("SUPABASE_SERVICE_ROLE_KEY"):
        raise HTTPException(503, "O histórico de envios está indisponível.")

    tamanho = 25
    inicio = (pagina - 1) * tamanho
    try:
        consulta = supabase.table(TABELA).select(
            "lote_id,cliente_id,remetente,modelo,status,mensagem_id,criado_em,criado_por,agendado,dados_mensagem,"
            "ultimas_respostas:zenvia_respostas_manuais(texto,recebido_em)"
        ).eq("status", "aceito").limit(1, foreign_table="ultimas_respostas")
        # A ordem do relacionamento é independente da ordem da lista de envios.
        consulta.params = consulta.params.set("ultimas_respostas.order", "recebido_em.desc,id.desc")
        desde = inicio_historico()
        if desde:
            consulta = consulta.gte("criado_em", desde.isoformat())
        if remetente_id:
            consulta = consulta.eq("remetente", remetente_id)
        if busca:
            # A lista lógica do PostgREST exige aspas e escape dos caracteres reservados.
            literal = re.sub(r"[\\%_*]", lambda sinal: "\\" + sinal[0], busca)
            literal = literal.replace("\\", "\\\\").replace('"', '\\"')
            colunas = ("cliente_id", "dados_mensagem->>cliente", "dados_mensagem->>telefone",
                       "dados_mensagem->>texto", "dados_mensagem->>modelo")
            consulta = consulta.or_(",".join(f'{coluna}.ilike."%{literal}%"' for coluna in colunas))
        registros = consulta.order("criado_em", desc=True).order("lote_id").order("cliente_id").range(
            inicio, inicio + tamanho
        ).execute().data
    except (APIError, requests.RequestException):
        raise HTTPException(503, "Não foi possível consultar o histórico de envios.") from None

    try:
        catalogo = ler_catalogo()
    except HTTPException:
        catalogo = None
    nomes = {
        (remetente.id, modelo.id): modelo.nome
        for remetente in (catalogo.remetentes if catalogo else [])
        for modelo in remetente.modelos
    }
    for registro in registros[:tamanho]:
        dados = registro.get("dados_mensagem") or {}
        registro["modelo_nome"] = dados.get("modelo") or nomes.get((registro["remetente"], registro["modelo"]))

    return {
        "historico": registros[:tamanho],
        "tem_proxima": len(registros) > tamanho,
        "empresas": [{"id": item.id, "nome": item.nome} for item in (catalogo.remetentes if catalogo else [])],
    }


import bloqueios
def telefone_sienge(cliente_id: str) -> str | None:
    from sienge.sienge_config import BASE_URL, json_headers

    resposta = requests.get(f"{BASE_URL}/customers/{cliente_id}", headers=json_headers, timeout=10)
    resposta.raise_for_status()
    telefones = resposta.json().get("phones") or []
    for telefone in sorted(telefones, key=lambda item: not item.get("main")):
        texto = str(telefone.get("number") or "").strip()
        if not re.fullmatch(r"[+0-9 ()-]+", texto):
            continue
        numero = re.sub(r"\D", "", texto)
        if len(numero) in (10, 11):
            numero = "55" + numero
        if re.fullmatch(r"55[1-9][0-9][2-9][0-9]{7,8}", numero):
            return numero
    return None


def campos_modelo(modelo: Modelo, cliente: dict) -> dict[str, str]:
    total = f"{Decimal(cliente['saldo']):,.2f}".translate(str.maketrans(",.", ".,"))
    valores = {
        "cliente": cliente["nome"],
        "saldo": f"R$ {total}",
        "quantidade": str(len(cliente["parcelas"])),
        "vencimento": date.fromisoformat(cliente["parcelas"][0]["vencimento"]).strftime("%d/%m/%Y"),
    }
    return {campo: valores[origem] for campo, origem in modelo.campos.items()}


def consultar_texto_template(token: str, modelo_id: str) -> str | None:
    try:
        resposta = requests.get(
            f"https://api.zenvia.com/v2/templates/{quote(modelo_id, safe='')}",
            headers={"X-API-TOKEN": token},
            timeout=3,
            allow_redirects=False,
        )
        if resposta.status_code != 200:
            return None
        componentes = resposta.json().get("components") or {}
        textos = [componentes.get(campo, {}).get("text") for campo in ("header", "body", "footer")
                  if isinstance(componentes.get(campo), dict)]
        return "\n\n".join(texto for texto in textos if isinstance(texto, str) and texto) or None
    except (requests.RequestException, ValueError, AttributeError):
        return None


def resposta_cliente(id_cliente: str, status: str, detalhe: str | None = None) -> dict:
    return {"id": id_cliente, "status": status, "detalhe": detalhe}


class BoletoIndisponivel(ValueError):
    pass


def selecionar_parcela_boleto(destino: Destinatario, cliente: dict, dias: int, dia: str) -> dict:
    escolha = destino.boleto
    if escolha is None:
        raise BoletoIndisponivel("Selecione a parcela do boleto.")
    parcela = next((item for item in cliente["parcelas"]
                    if (item["titulo"], item["parcela"]) == (escolha.titulo, escolha.parcela)), None)
    if parcela is None:
        raise BoletoIndisponivel("A parcela selecionada não está mais em aberto na consulta.")
    vencimento = date.fromisoformat(dia) + timedelta(days=dias)
    if parcela["vencimento"] != vencimento.isoformat():
        raise BoletoIndisponivel(f"Este modelo exige vencimento em {vencimento:%d/%m/%Y}.")

    return parcela


def preparar_boleto(destino: Destinatario, cliente: dict, dias: int, dia: str) -> tuple[dict, str]:
    from sienge.sienge_config import BASE_URL, json_headers

    parcela = selecionar_parcela_boleto(destino, cliente, dias, dia)
    escolha = destino.boleto
    assert escolha is not None

    try:
        resposta = requests.get(
            f"{BASE_URL}/payment-slip-notification",
            headers=json_headers,
            params={"billReceivableId": escolha.titulo, "installmentId": escolha.parcela},
            timeout=10,
            allow_redirects=False,
        )
        if resposta.status_code in (401, 403):
            raise BoletoIndisponivel("A API do Sienge precisa de acesso à geração de boleto de segunda via.")
        if resposta.status_code == 429:
            raise BoletoIndisponivel("O Sienge atingiu o limite de consultas de boletos.")
        if resposta.status_code in (404, 422):
            raise BoletoIndisponivel("O Sienge não disponibilizou a segunda via desta parcela.")
        if resposta.status_code != 200:
            raise BoletoIndisponivel(f"Não foi possível consultar o boleto no Sienge (HTTP {resposta.status_code}).")
        resultados = resposta.json().get("results")
        link = resultados[0].get("urlReport") if isinstance(resultados, list) and len(resultados) == 1 else None
        partes = urlsplit(link) if isinstance(link, str) else None
    except BoletoIndisponivel:
        raise
    except (requests.RequestException, ValueError, AttributeError):
        raise BoletoIndisponivel("Não foi possível obter um boleto válido do Sienge.") from None
    if not partes or partes.scheme != "https" or not partes.hostname or partes.username is not None:
        raise BoletoIndisponivel("O Sienge não disponibilizou um endereço válido para o PDF do boleto.")
    return parcela, link


def selecionar_modelo(lote: Lote, catalogo: Catalogo | None) -> Modelo:
    remetente = next((item for item in catalogo.remetentes if item.id == lote.remetente), None) if catalogo else None
    modelo = next((item for item in remetente.modelos if item.id == lote.modelo), None) if remetente else None
    if not modelo:
        raise HTTPException(422, "O modelo escolhido não está vinculado a esse remetente.")
    if modelo.boleto_dias is not None and lote.origem != "cobranca":
        raise HTTPException(422, "Este lembrete com boleto é exclusivo da Cobrança Manual.")
    if len({cliente.id for cliente in lote.clientes}) != len(lote.clientes):
        raise HTTPException(422, "A seleção contém clientes repetidos.")
    for destino in lote.clientes:
        if destino.boletos is None:
            continue
        chaves = {(item.titulo, item.parcela) for item in destino.boletos}
        if destino.boleto or modelo.boleto_dias is None or len(chaves) != len(destino.boletos):
            raise HTTPException(422, "Selecione cada parcela uma única vez em um modelo com boleto.")
    return modelo


def destinos_por_parcela(lote: Lote):
    for destino in lote.clientes:
        if destino.boletos is None:
            yield lote, destino, {}
            continue
        for boleto in destino.boletos:
            chave = uuid5(lote.id, f"{destino.id}/{boleto.titulo}/{boleto.parcela}")
            yield lote.model_copy(update={"id": chave}), destino.model_copy(
                update={"boleto": boleto, "boletos": None}
            ), {"boleto": boleto.model_dump()}


def consultar_clientes_do_lote(lote: Lote) -> dict:
    if lote.origem == "inadimplencia":
        atualizados = listar_clientes_inadimplencia(lote.empresa, lote.centro_custo)
    else:
        if lote.centro_custo is None or lote.inicio is None or lote.fim is None:
            raise HTTPException(422, "Informe o centro de custo e o período da cobrança.")
        atualizados = listar_clientes_cobranca(lote.centro_custo, lote.inicio, lote.fim, lote.apenas_vencidas)
    return {item["id"]: item for item in atualizados}


@router.post("/boletos/validar", dependencies=[Depends(autorizar_previa)])
def validar_boletos(lote: Lote, response: Response):
    response.headers["Cache-Control"] = "no-store"
    modelo = selecionar_modelo(lote, ler_catalogo())
    if modelo.boleto_dias is None:
        raise HTTPException(422, "Escolha um modelo com boleto.")
    clientes = consultar_clientes_do_lote(lote)
    dia = datetime.now(FUSO_COBRANCA).date().isoformat()
    resultados = []
    for _, destino, identificacao in destinos_por_parcela(lote):
        cliente = clientes.get(destino.id)
        if not cliente or cliente["versao"] != destino.versao:
            resultado = resposta_cliente(destino.id, "ignorado", "A consulta mudou. Atualize os dados do Sienge.")
        else:
            try:
                preparar_boleto(destino, cliente, modelo.boleto_dias, dia)
                resultado = resposta_cliente(destino.id, "disponivel")
            except BoletoIndisponivel as erro:
                resultado = resposta_cliente(destino.id, "ignorado", str(erro))
        resultados.append({**resultado, **identificacao})
    return {"resultados": resultados}


def enviar_cliente(db, lote: Lote, destino: Destinatario, cliente: dict | None, modelo: Modelo, token: str, dia: str,
                   texto_template: str | None = None, telefones: dict[str, str | None] | None = None,
                   criado_por=None, agendado=False):
    id_cliente = destino.id
    registro = {
        "lote_id": str(lote.id), "cliente_id": id_cliente, "remetente": lote.remetente,
        "criado_por": criado_por, "agendado": agendado,
        "modelo": modelo.id, "versao": destino.versao, "dia": dia, "status": "processando",
    }
    if lote.resposta_automatica is not None:
        registro["resposta_automatica"] = lote.resposta_automatica.strip()
    def buscar_registro():
        return db.table(TABELA).select("status,detalhe").eq(
            "lote_id", str(lote.id)
        ).eq("cliente_id", id_cliente).execute().data

    existente = buscar_registro()
    if existente:
        return resposta_cliente(id_cliente, existente[0]["status"], existente[0].get("detalhe"))
    if not cliente or cliente["versao"] != destino.versao:
        return resposta_cliente(id_cliente, "ignorado", "O saldo mudou no Sienge. Atualize a consulta.")
    try:
        if telefones is not None and id_cliente in telefones:
            telefone = telefones[id_cliente]
        else:
            telefone = telefone_sienge(id_cliente)
            if telefones is not None:
                telefones[id_cliente] = telefone
    except (requests.RequestException, ValueError, AttributeError):
        return resposta_cliente(id_cliente, "ignorado", "Não foi possível consultar o telefone no Sienge.")
    if not telefone:
        return resposta_cliente(id_cliente, "ignorado", "O cliente não possui telefone brasileiro válido.")

    if bloqueios.restrito(id_cliente, telefone):
        return resposta_cliente(id_cliente, "ignorado", "Cobrança não autorizada. Consulte o administrador.")
    link = None
    if modelo.boleto_dias is not None:
        try:
            parcela, link = preparar_boleto(destino, cliente, modelo.boleto_dias, dia)
        except BoletoIndisponivel as erro:
            return resposta_cliente(id_cliente, "ignorado", str(erro))
        cliente = {**cliente, "saldo": parcela["saldo"], "parcelas": [parcela]}
        registro["versao"] = sha256(f'boleto:{parcela["titulo"]}:{parcela["parcela"]}'.encode()).hexdigest()

    campos = campos_modelo(modelo, cliente)
    registro["dados_mensagem"] = {
        "cliente": cliente["nome"],
        "telefone": telefone,
        "modelo": modelo.nome,
        "texto": re.sub(r"\{\{\s*([^{}]+?)\s*\}\}", lambda campo: campos.get(campo[1], campo[0]), texto_template)
        if texto_template else None,
        "campos": campos.copy(),
        "anexo": destino.boleto.model_dump() if link is not None and destino.boleto else None,
    }
    if link is not None:
        campos["documentUrl"] = link_com_nome(link, parcela["titulo"], parcela["parcela"])

    try:
        db.table(TABELA).insert(registro).execute()
    except APIError as erro:
        if erro.code != "23505":
            raise
        existente = buscar_registro()
        if existente:
            return resposta_cliente(id_cliente, existente[0]["status"], existente[0].get("detalhe"))
        detalhe = ("Já existe um envio para este boleto e modelo nesta data." if modelo.boleto_dias is not None
                   else "Já existe um envio para esse modelo e saldo nesta data.")
        return resposta_cliente(id_cliente, "ignorado", detalhe)

    try:
        if bloqueios.restrito(id_cliente, telefone):
            raise RespostaZenvia("Cobrança não autorizada após a reserva.", "recusado")
        mensagem_id = enviar_template(token, lote.remetente, modelo.id, telefone, campos)
        status, detalhe = "aceito", None
    except RespostaZenvia as erro:
        mensagem_id, status, detalhe = None, erro.status, str(erro)
    gravacao = {"status": status, "detalhe": detalhe, "mensagem_id": mensagem_id}
    db.table(TABELA).update(gravacao).eq("lote_id", str(lote.id)).eq("cliente_id", id_cliente).execute()
    return resposta_cliente(id_cliente, status, detalhe)


def agendamento_habilitado() -> bool:
    return len(os.getenv("ZENVIA_AGENDAMENTO_CHAVE", "")) >= 32


def verificar_chave_envio(chave_envio: str | None):
    esperada = os.getenv("ZENVIA_SEND_KEY")
    if not esperada:
        raise HTTPException(503, "O envio pela Zenvia ainda não foi configurado.")
    if not chave_envio or not compare_digest(chave_envio.encode(), esperada.encode()):
        raise HTTPException(401, "Chave de envio inválida.")


def contexto_envio(lote: Lote):
    token = os.getenv("ZENVIA_API_TOKEN")
    catalogo = ler_catalogo()
    if not token or not catalogo:
        raise HTTPException(503, "O envio pela Zenvia ainda não foi configurado.")
    if lote.resposta_automatica is not None:
        if not lote.resposta_automatica.strip():
            raise HTTPException(422, "Escreva o texto da resposta automática.")
        if not webhook_configurado():
            raise HTTPException(503, "A resposta automática da Zenvia está indisponível.")
    return banco_agendamentos(), selecionar_modelo(lote, catalogo), token


def banco_agendamentos():
    from supabase_client import supabase

    if supabase is None or not os.getenv("SUPABASE_SERVICE_ROLE_KEY"):
        raise HTTPException(503, "O registro de envios está indisponível.")
    return supabase


def enviar_lote(supabase, lote: Lote, modelo: Modelo, token: str, dia: str, progresso=None, criado_por=None, agendado=False):
    clientes = consultar_clientes_do_lote(lote)
    texto_template = consultar_texto_template(token, modelo.id)
    try:
        resultados = []
        telefones: dict[str, str | None] = {}
        for indice, (envio, destino, identificacao) in enumerate(destinos_por_parcela(lote)):
            if progresso and indice % 5 == 0:
                progresso()
            resultado = enviar_cliente(
                supabase, envio, destino, clientes.get(destino.id), modelo, token, dia, texto_template, telefones,
                criado_por=criado_por, agendado=agendado
            )
            resultados.append({**resultado, **identificacao})
        return {"resultados": resultados}
    except (APIError, requests.RequestException):
        raise HTTPException(503, "O registro de envios falhou. Consulte o lote antes de repetir.") from None


@router.post("/enviar", dependencies=[Depends(autorizar_previa)])
def enviar(lote: Lote, request: Request, chave_envio: SegredoEnvio = None):
    verificar_chave_envio(chave_envio)
    db, modelo, token = contexto_envio(lote)
    return enviar_lote(db, lote, modelo, token, datetime.now(FUSO_COBRANCA).date().isoformat(),
                       criado_por=request.state.perfil["email"])


def instancia_sienge() -> str:
    from sienge.sienge_config import subdominio

    return subdominio.strip().casefold()


@router.post("/agendamentos", status_code=201, dependencies=[Depends(autorizar_previa)])
def agendar(lote: Agendamento, chave_envio: SegredoEnvio = None, request: Request = None):
    if not agendamento_habilitado():
        raise HTTPException(503, "O agendamento ainda não foi configurado.")
    verificar_chave_envio(chave_envio)
    db, modelo, _ = contexto_envio(lote)
    if lote.centro_custo is None or lote.inicio is None or lote.fim is None or not 0 <= (lote.fim - lote.inicio).days < 31:
        raise HTTPException(422, "Informe o centro de custo e um período de até 31 dias.")
    data_envio = lote.agendado_em.astimezone(FUSO_COBRANCA).date()
    if modelo.boleto_dias is not None:
        vencimento = data_envio + timedelta(days=modelo.boleto_dias)
        if not lote.inicio <= vencimento <= lote.fim or any(not (item.boleto or item.boletos) for item in lote.clientes):
            raise HTTPException(422, f"Selecione as parcelas com vencimento em {vencimento:%d/%m/%Y}.")
    dados = lote.model_dump(mode="json", exclude={"agendado_em"})
    instante = lote.agendado_em.astimezone(timezone.utc)
    registro = {"criado_por": request.state.perfil["email"] if request else None,
                "id": str(lote.id), "agendado_em": instante.isoformat(), "lote": dados,
                "instancia": instancia_sienge(), "quantidade": sum(len(item.boletos or [None]) for item in lote.clientes),
                "nome_modelo": modelo.nome}
    try:
        existente = db.table(AGENDAMENTOS).select("agendado_em,lote,status,instancia").eq("id", str(lote.id)).execute().data
        if not existente:
            if instante <= datetime.now(timezone.utc):
                raise HTTPException(422, "Escolha uma data e hora futuras.")
            db.table(AGENDAMENTOS).upsert(registro, on_conflict="id", ignore_duplicates=True).execute()
            existente = db.table(AGENDAMENTOS).select("agendado_em,lote,status,instancia").eq("id", str(lote.id)).execute().data
        atual = existente[0]
        dados_atuais = Agendamento.model_validate({
            **atual["lote"], "agendado_em": atual["agendado_em"],
        }).model_dump(mode="json", exclude={"agendado_em"})
    except (APIError, HTTPError, IndexError, ValidationError):
        raise HTTPException(503, "Não foi possível confirmar o agendamento. Confira a lista antes de repetir.") from None
    if (dados_atuais != dados or atual["instancia"] != registro["instancia"]
            or datetime.fromisoformat(atual["agendado_em"]) != instante):
        raise HTTPException(409, "Este lote já foi agendado com outros dados.")
    return {"id": str(lote.id), "status": atual["status"], "agendado_em": atual["agendado_em"]}


@router.get("/agendamentos", dependencies=[Depends(autorizar_previa)])
def listar_agendamentos(response: Response):
    response.headers["Cache-Control"] = "no-store"
    db = banco_agendamentos()
    try:
        return db.table(AGENDAMENTOS).select(
            "id,agendado_em,status,quantidade,nome_modelo,resumo"
        ).eq("instancia", instancia_sienge()).order("agendado_em", desc=True).limit(50).execute().data
    except (APIError, HTTPError):
        raise HTTPException(503, "O histórico de agendamentos está indisponível.") from None


@router.delete("/agendamentos/{lote_id}", dependencies=[Depends(autorizar_previa)])
def cancelar_agendamento(lote_id: UUID, chave_envio: SegredoEnvio = None):
    verificar_chave_envio(chave_envio)
    try:
        atualizados = banco_agendamentos().table(AGENDAMENTOS).update({"status": "cancelado"}).eq(
            "id", str(lote_id)
        ).eq("instancia", instancia_sienge()).eq("status", "pendente").execute().data
    except (APIError, HTTPError):
        raise HTTPException(503, "Não foi possível confirmar o cancelamento.") from None
    if not atualizados:
        raise HTTPException(409, "O agendamento já foi iniciado ou encerrado.")
    return {"id": str(lote_id), "status": "cancelado"}


def executar_agendamento(db, item: dict):
    id_lote = item["id"]
    try:
        lote = Agendamento.model_validate({**item["lote"], "agendado_em": item["agendado_em"]})
        agora = datetime.now(FUSO_COBRANCA).date()
        if lote.agendado_em.astimezone(FUSO_COBRANCA).date() != agora or item["instancia"] != instancia_sienge():
            gravacao = {"status": "expirado"}
        else:
            _, modelo, token = contexto_envio(lote)
            def manter_reserva():
                if datetime.now(FUSO_COBRANCA).date() != agora or item["instancia"] != instancia_sienge():
                    raise RuntimeError("O contexto do agendamento mudou.")
                atualizados = db.table(AGENDAMENTOS).update({
                    "iniciado_em": datetime.now(timezone.utc).isoformat()
                }).eq("id", id_lote).eq("status", "processando").execute().data
                if not atualizados:
                    raise RuntimeError("A reserva do agendamento foi perdida.")

            resultados = enviar_lote(db, lote, modelo, token, agora.isoformat(), manter_reserva,
                                     criado_por=item.get("criado_por"), agendado=True)["resultados"]
            resumo = {status: sum(x["status"] == status for x in resultados) for status in
                      ("aceito", "ignorado", "recusado", "incerto", "processando")}
            status = "conferir" if resumo["incerto"] or resumo["processando"] else "concluido"
            gravacao = {"status": status, "resumo": resumo}
    except Exception:
        # Uma interrupção pode ter ocorrido depois de o provedor aceitar parte do lote.
        log.warning("Não foi possível concluir o agendamento %s.", id_lote)
        gravacao = {"status": "conferir"}
    db.table(AGENDAMENTOS).update(gravacao).eq("id", id_lote).eq("status", "processando").execute()


@router.post("/agendamentos/processar", status_code=202, include_in_schema=False)
def processar_agendamentos(tarefas: BackgroundTasks, chave: Annotated[str | None, Header(alias="X-Zenvia-Agendamento-Key")] = None):
    esperada = os.getenv("ZENVIA_AGENDAMENTO_CHAVE", "")
    if not agendamento_habilitado() or not chave or not compare_digest(chave.encode(), esperada.encode()):
        raise HTTPException(401, "Executor de agendamentos não autorizado.")
    db = banco_agendamentos()
    try:
        itens = db.rpc("zenvia_reservar_agendamento", {}).execute().data
    except (APIError, HTTPError):
        raise HTTPException(503, "A fila de agendamentos está indisponível.") from None
    if itens:
        tarefas.add_task(executar_agendamento, db, itens[0])
    return {"reservado": bool(itens)}
