"""Consulta o relatório de títulos inadimplentes do Sienge."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import logging
import re

import requests

from .sienge_config import BASE_URL, json_headers

logger = logging.getLogger(__name__)


class RespostaInvalidaSienge(ValueError):
    """Formato inválido retornado pelo Sienge, sem anexar dados da resposta."""


def ler_lista(url: str, parametros: dict, chave: str) -> tuple[list[dict], dict]:
    resposta = requests.get(url, headers=json_headers, params=parametros, timeout=(5, 45), allow_redirects=False)
    recurso = url.rsplit("/", 1)[-1]
    if resposta.status_code >= 400:
        logger.warning(
            "Inadimplência Sienge: %s HTTP %d (%s)",
            recurso, resposta.status_code, categoria_falha(resposta),
        )
        resposta.raise_for_status()
    if resposta.status_code == 204:
        return [], {}
    try:
        dados = resposta.json(parse_float=Decimal)
    except ValueError:
        raise RespostaInvalidaSienge(f"{recurso}: resposta não JSON") from None
    itens = dados.get(chave) if isinstance(dados, dict) else None
    if not isinstance(itens, list) or any(not isinstance(item, dict) for item in itens):
        raise RespostaInvalidaSienge(f"{recurso}: lista {chave} ausente ou inválida")
    return itens, dados


def categoria_falha(resposta: requests.Response) -> str:
    # Classifique somente padrões conhecidos para manter o conteúdo recebido fora dos logs.
    texto = resposta.text[:8000].casefold()
    categorias = (
        (r"ora-\d+|sqlstate|sqlexception", "erro de banco no Sienge"),
        (r"empresa.{0,25}(inválida|inexistente|não encontrada|not found)|company.{0,25}(invalid|not found)", "empresa inválida"),
        (r"(nenhum|sem) registro|no (records|data)|não foram encontrados", "sem registros"),
        (r"limite de requisi|rate limit|too many requests", "limite de requisições"),
        (r"(parâmetro|parâmetros|parameter|parameters|requisição|request).{0,30}(inválid|invalid|obrigatór|required|unknown)", "parâmetros recusados"),
        (r"tempo limite|timed out|timeout|gateway", "tempo limite do serviço"),
    )
    return next((label for padrao, label in categorias if re.search(padrao, texto)), "sem detalhe classificado")


def listar_empresas() -> list[int]:
    empresas: set[int] = set()
    offset = 0
    while True:
        itens, dados = ler_lista(f"{BASE_URL}/companies", {"limit": 200, "offset": offset}, "results")
        if any(type(item.get("id")) is not int or item["id"] <= 0 for item in itens):
            raise RespostaInvalidaSienge("empresas: código inválido")
        novos = {item["id"] for item in itens}
        if itens and not novos - empresas:
            raise RespostaInvalidaSienge("empresas: página repetida")
        empresas.update(novos)
        total = dados.get("resultSetMetadata", {}).get("count")
        offset += len(itens)
        if not itens and isinstance(total, int) and offset < total:
            raise RespostaInvalidaSienge("empresas: paginação incompleta")
        if not itens or (isinstance(total, int) and offset >= total) or (total is None and len(itens) < 200):
            return sorted(empresas)


def valor_corrigido(valor: object) -> Decimal:
    if isinstance(valor, (int, float, Decimal)) and not isinstance(valor, bool):
        resultado = Decimal(str(valor))
    elif isinstance(valor, str):
        texto = "".join(valor.split())
        moeda_brasileira = texto.startswith("R$")
        texto = texto.removeprefix("R$")
        if re.fullmatch(r"[+-]?(?:\d+|\d{1,3}(?:\.\d{3})+),\d+", texto):
            texto = texto.replace(".", "").replace(",", ".")
        elif moeda_brasileira and re.fullmatch(r"[+-]?\d{1,3}(?:\.\d{3})+", texto):
            texto = texto.replace(".", "")
        elif re.fullmatch(r"[+-]?\d{1,3}(?:,\d{3})+\.\d+", texto):
            texto = texto.replace(",", "")
        try:
            resultado = Decimal(texto)
        except InvalidOperation:
            raise RespostaInvalidaSienge("parcela: formato do valor corrigido") from None
    else:
        raise RespostaInvalidaSienge("parcela: valor corrigido ausente")
    if not resultado.is_finite():
        raise RespostaInvalidaSienge("parcela: valor corrigido não finito")
    return resultado


def data_vencimento(valor: object) -> str:
    texto = str(valor).strip()
    try:
        return date.fromisoformat(texto[:10]).isoformat()
    except ValueError:
        try:
            return datetime.strptime(texto, "%d/%m/%Y").date().isoformat()
        except ValueError:
            raise RespostaInvalidaSienge("parcela: formato do vencimento") from None


def listar_parcelas_empresa(empresa: int, centro_custo: int | None = None) -> list[dict]:
    url = BASE_URL.replace("/api/v1", "/api/bulk-data/v1")
    titulos, _ = ler_lista(f"{url}/defaulters-receivable-bills", {
        "companyId": empresa,
        "defaultersReceivableBills": "true",
        "showOnlyDefaulters": "true",
        "normalReceivableBills": "false",
        "inBillingReceivableBills": "false",
        "underJudgmentReceivableBills": "false",
        "includeUnderJudgment": "false",
        "includePartiallyPaidInstallments": "true",
        "includeResidueInstallment": "true",
        "showSentToSPCSerasa": "true",
    }, "data")
    parcelas = []
    for titulo in titulos:
        centros = titulo.get("costCentersId") or []
        if centro_custo is not None and not any(str(codigo) == str(centro_custo) for codigo in centros):
            continue
        for parcela in titulo.get("defaulterInstallments") or []:
            if not isinstance(parcela, dict):
                raise RespostaInvalidaSienge("título: parcela com estrutura inválida")
            if not parcela.get("installmentId") or not titulo.get("receivableBillId") or not titulo.get("clientId"):
                raise RespostaInvalidaSienge("parcela: identificação ausente")
            vencimento = data_vencimento(parcela.get("dueDate"))
            saldo = valor_corrigido(parcela.get("correctedValueWithAdditions"))
            parcelas.append({
                "billId": titulo["receivableBillId"],
                "clientId": titulo["clientId"],
                "clientName": titulo.get("clientName"),
                "installmentId": parcela["installmentId"],
                "dueDate": vencimento,
                "balanceAmount": saldo,
            })
    return parcelas


def listar_parcelas_inadimplentes(empresa: int | None = None, centro_custo: int | None = None) -> list[dict]:
    try:
        if empresa is not None:
            return listar_parcelas_empresa(empresa, centro_custo)
        empresas = listar_empresas()
        with ThreadPoolExecutor(max_workers=4) as executor:
            lotes = executor.map(listar_parcelas_empresa, empresas, [centro_custo] * len(empresas))
            return [parcela for lote in lotes for parcela in lote]
    except RespostaInvalidaSienge as erro:
        logger.warning("Inadimplência Sienge: %s", erro)
        raise
    except requests.Timeout:
        logger.warning("Inadimplência Sienge: tempo de consulta excedido")
        raise
