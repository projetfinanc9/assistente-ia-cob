"""Consulta o relatório de títulos inadimplentes do Sienge."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal
import re

import requests

from .sienge_config import BASE_URL, json_headers


def ler_lista(url: str, parametros: dict, chave: str) -> tuple[list[dict], dict]:
    resposta = requests.get(url, headers=json_headers, params=parametros, timeout=22, allow_redirects=False)
    resposta.raise_for_status()
    dados = resposta.json()
    itens = dados.get(chave) if isinstance(dados, dict) else None
    if not isinstance(itens, list) or any(not isinstance(item, dict) for item in itens):
        raise ValueError("Formato inesperado na consulta do Sienge")
    return itens, dados


def listar_empresas() -> list[int]:
    empresas: set[int] = set()
    offset = 0
    while True:
        itens, dados = ler_lista(f"{BASE_URL}/companies", {"limit": 200, "offset": offset}, "results")
        if any(type(item.get("id")) is not int or item["id"] <= 0 for item in itens):
            raise ValueError("Empresa sem código válido")
        novos = {item["id"] for item in itens}
        if itens and not novos - empresas:
            raise ValueError("O Sienge repetiu uma página da consulta de empresas")
        empresas.update(novos)
        total = dados.get("resultSetMetadata", {}).get("count")
        offset += len(itens)
        if not itens and isinstance(total, int) and offset < total:
            raise ValueError("A lista de empresas do Sienge veio incompleta")
        if not itens or (isinstance(total, int) and offset >= total) or (total is None and len(itens) < 200):
            return sorted(empresas)


def valor_corrigido(valor: object) -> Decimal:
    texto = str(valor).strip()
    if re.fullmatch(r"-?\d+(\.\d{1,2})?", texto):
        return Decimal(texto)
    if re.fullmatch(r"-?(?:\d+|\d{1,3}(?:\.\d{3})+),\d{1,2}", texto):
        return Decimal(texto.replace(".", "").replace(",", "."))
    raise ValueError("O Sienge retornou um valor corrigido em formato inesperado")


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
        if centro_custo is not None and centro_custo not in (titulo.get("costCentersId") or []):
            continue
        for parcela in titulo.get("defaulterInstallments") or []:
            if not parcela.get("installmentId") or not titulo.get("receivableBillId") or not titulo.get("clientId"):
                raise ValueError("O Sienge retornou uma parcela sem identificação")
            vencimento = date.fromisoformat(str(parcela.get("dueDate"))[:10]).isoformat()
            parcelas.append({
                "billId": titulo["receivableBillId"],
                "clientId": titulo["clientId"],
                "clientName": titulo.get("clientName"),
                "installmentId": parcela["installmentId"],
                "dueDate": vencimento,
                "balanceAmount": valor_corrigido(parcela.get("correctedValueWithAdditions")),
            })
    return parcelas


def listar_parcelas_inadimplentes(empresa: int | None = None, centro_custo: int | None = None) -> list[dict]:
    if empresa is not None:
        return listar_parcelas_empresa(empresa, centro_custo)
    empresas = listar_empresas()
    with ThreadPoolExecutor(max_workers=4) as executor:
        lotes = executor.map(listar_parcelas_empresa, empresas, [centro_custo] * len(empresas))
        return [parcela for lote in lotes for parcela in lote]
