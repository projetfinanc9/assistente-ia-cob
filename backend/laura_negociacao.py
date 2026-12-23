"""Pré-negociação do piloto. Consulta somente leitura, sem contratar acordos."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import re
import unicodedata

BR = timezone(timedelta(hours=-3))


def normalizar(texto):
    return unicodedata.normalize("NFKD", texto.casefold()).encode("ascii", "ignore").decode().strip(" .!?")


def intencao(texto):
    return bool(re.search(r"\b(?:re[- ]?)?negoci\w*|\bacordo\b|\bparcelar\b", normalizar(texto)))


def moeda(valor):
    return "R$ " + format(Decimal(valor), ",.2f").translate(str.maketrans(",.", ".,"))


def pendencias(cliente, canal, hoje):
    from zenvia_piloto import listar_clientes_inadimplencia
    lista = listar_clientes_inadimplencia(canal["empresa"], canal["centro"])
    titular = next((c for c in lista if c["id"] == str(cliente)), None)
    if not titular:
        return None
    parcelas = [p for p in titular["parcelas"] if date.fromisoformat(p["vencimento"]) < hoje]
    if not parcelas:
        return None
    total = sum(Decimal(p["saldo"]) for p in parcelas)
    return {"nome": titular["nome"], "parcelas": [
        f"{date.fromisoformat(p['vencimento']):%d/%m/%Y} · {moeda(p['saldo'])}" for p in parcelas
    ], "total": moeda(total), "consulta": hoje.strftime("%d/%m/%Y")}


def avancar(fluxo, entrada, canal, atendimento, agora, validar, humano, assunto):
    from zenvia_chatbot import confirmar_titular

    def passar(motivo, mensagem="Vou encaminhar seu pedido ao Financeiro para conferência."):
        atendimento.update(status="aguardando", motivo="Renegociação · " + motivo)
        return None, mensagem

    t = normalizar(entrada)
    if humano or assunto == "pagamento":
        return passar("Atendimento solicitado")
    if t in {"cancelar", "sair", "parar", "pare", "cancelar renegociacao"}:
        atendimento.update(status="resolvida")
        return None, "Encerrei a simulação. Nenhum acordo foi feito."
    if not fluxo:
        return {"etapa": "cpf", "limite": (agora + timedelta(minutes=15)).isoformat()}, (
            "Vamos consultar as parcelas em atraso? Envie só o CPF do titular, com ou sem pontuação. "
            "Vou conferir este WhatsApp no cadastro. Para falar com a equipe, digite ATENDENTE.")
    if agora >= datetime.fromisoformat(fluxo["limite"]):
        return passar("Sessão expirada")
    etapa = fluxo["etapa"]
    if etapa == "cpf":
        cpf = re.sub(r"[. -]", "", entrada)
        if not re.fullmatch(r"[0-9]{11}", cpf):
            erros = fluxo.get("erros", 0) + 1
            if erros >= 3:
                return passar("Formato do documento")
            return {**fluxo, "erros": erros}, "Confira os 11 números do CPF e envie apenas o documento."
        empreendimento = validar(atendimento["remetente"], canal)
        titular = confirmar_titular(cpf, atendimento["telefone"])
        if not titular:
            return passar("Cadastro não confirmado")
        dados = pendencias(titular[0], canal, agora.astimezone(BR).date())
        if not dados:
            return passar("Sem parcelas vencidas na consulta",
                          "Não encontrei parcelas vencidas neste empreendimento. Vou pedir ao Financeiro que confira.")
        atendimento["negociacao"] = {**dados, "empreendimento": empreendimento}
        parcelas = dados["parcelas"]
        linhas = "\n".join(parcelas[:20])
        extra = f"\nMais {len(parcelas)-20} parcela(s) incluída(s) no total." if len(parcelas)>20 else ""
        return {**fluxo, "etapa": "proposta", "cliente": titular[0]}, (
            f"Parcelas em atraso em {dados['consulta']}:\n{linhas}{extra}\n"
            f"Total consultado: {dados['total']}.\n\nComo gostaria de pagar? Pode escrever com suas palavras, "
            "por exemplo, à vista ou com entrada e o restante parcelado. O Financeiro vai avaliar sua proposta.")
    dados = atendimento["negociacao"]
    if not t or len(entrada) > 500 or re.search(r"@|sk-|https?://|(?:\d[ .()/-]*){11}", entrada, re.I):
        return passar("Proposta requer conferência")
    if etapa == "proposta":
        dados["proposta"] = entrada
        return {**fluxo, "etapa": "data"}, (
            "Para quando você prevê o primeiro pagamento ou a entrada? "
            "Se ainda não souber, pode dizer que está a definir.")
    if etapa == "data":
        dados["data"] = entrada
        return {**fluxo, "etapa": "confirmar"}, (
            f"Anotei sua proposta: {dados['proposta']}\nPrimeiro pagamento: {entrada}\n"
            "Posso enviar para análise do Financeiro? Responda SIM, CORRIGIR ou CANCELAR. "
            "A proposta ainda não foi aprovada.")
    if t in {"corrigir", "nao", "alterar"}:
        dados.pop("data", None)
        dados.pop("proposta", None)
        return {**fluxo, "etapa": "proposta"}, "Como gostaria de reformular sua proposta?"
    if t in {"sim", "confirmo", "pode", "pode enviar", "ok", "confirmar", "pode sim"}:
        dados["confirmada"] = True
        return passar("Aguardando análise", "Obrigado! Vou encaminhar sua proposta ao Financeiro para análise. "
                      "A equipe dará o retorno por aqui. Nenhum acordo foi fechado.")
    return {**fluxo}, "Responda SIM para encaminhar, CORRIGIR para ajustar ou CANCELAR para sair."
