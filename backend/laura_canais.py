"""Regras de isolamento do piloto multicanal. Não usa credenciais ou clientes."""
import json
import re


def carregar_canais(valor):
    def sem_repeticao(pares):
        obj = dict(pares)
        if len(obj) != len(pares):
            raise ValueError("Chave repetida")
        return obj
    return json.loads(valor, object_pairs_hook=sem_repeticao)


def canal_piloto(canais, remetente, telefone):
    if not isinstance(canais, dict) or not 1 <= len(canais) <= 5:
        return None
    empresas = set()
    empreendimentos = set()
    for numero, item in canais.items():
        if not isinstance(item, dict) or not re.fullmatch(r"55[0-9]{10,11}", numero):
            return None
        if item.get("ativo") is not True:
            continue
        if not all(type(item.get(k)) is int and item[k] > 0 for k in ("empresa", "empreendimento", "centro")):
            return None
        if item["empresa"] in empresas or item["empreendimento"] in empreendimentos:
            return None
        if not re.fullmatch(r"55[0-9]{10,11}", str(item.get("piloto", ""))) or item["piloto"] in canais:
            return None
        empresas.add(item["empresa"])
        empreendimentos.add(item["empreendimento"])
    canal = canais.get(remetente, {})
    if canal.get("ativo") is not True or canal.get("piloto") != telefone:
        return None
    return {k: canal[k] for k in ("empresa", "empreendimento", "centro")}


CENTRO_QUINTA_DA_LIBERDADE = 87
VINCULOS_EMPREENDIMENTOS = {
    53: ("Quinta das Flores", "559184095229"),
    86: ("Quinta das Mangueiras", "559184165990"),
    CENTRO_QUINTA_DA_LIBERDADE: ("Quinta da Liberdade", ""),
    135: ("Quinta das Orquídeas", "559184295040"),
}


ASSISTENTES = {53: "Flor", 86: "Rosa", 135: "Flora", CENTRO_QUINTA_DA_LIBERDADE: "Aurora"}


def identidade(canal, remetente):
    codigo = canal.get("empreendimento")
    nome, numero = VINCULOS_EMPREENDIMENTOS.get(codigo, ("", ""))
    if (canal.get("modo") == "laura_multi" and numero and numero == remetente
            and canal.get("centro") == codigo and codigo in ASSISTENTES):
        return {"assistente": ASSISTENTES[codigo], "empreendimento_nome": nome}
    return {}


def personalizar(fala, canal, remetente):
    perfil = identidade(canal, remetente)
    if not perfil or not fala:
        return fala
    return fala.replace("assistente virtual da LACA", "assistente virtual da " + perfil["empreendimento_nome"]).replace("Laura", perfil["assistente"])
