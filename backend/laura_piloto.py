"""Piloto da empresa 58. Somente cenários fictícios, sem acesso ao ERP."""
import os
import re
import unicodedata

import requests

AGENTE = "agent_6b22d4ce9260819188e706925846576b"
RESPOSTAS = {
    "vencidas": "Em 16/12/2026 há uma parcela em atraso. Ela venceu em 05/11/2026 e o saldo é R$ 850,00.",
    "a_vencer": "A próxima parcela vence em 20/12/2026, no valor de R$ 920,00.",
    "todas": "Há duas parcelas em aberto. Uma de R$ 850,00 venceu em 05/11/2026 e a outra, de R$ 920,00, vence em 20/12/2026. Juntas somam R$ 1.770,00.",
    "pagamento": "Obrigada por avisar. O financeiro precisa conferir a baixa. Não envie comprovantes neste teste.",
    "boleto": "Posso ajudar a localizar a parcela. A emissão de boletos está desativada neste teste.",
    "negociacao": "Entendo. O financeiro precisa avaliar qualquer proposta. Neste teste, não consigo registrar acordos.",
    "pausa": "Vou encerrar esta simulação. Nenhuma alteração foi feita no seu cadastro.",
    "inicio": "Olá! Sou a Laura, assistente virtual da LACA. Posso ajudar com o saldo em aberto ou o próximo vencimento.",
    "indisponivel": "Não consegui concluir a consulta agora. Tente novamente mais tarde.",
}


def classificar(entrada, anterior):
    t = unicodedata.normalize("NFKD", entrada.casefold()).encode("ascii", "ignore").decode()
    for padrao, intencao in [
        (r"\b(sair|parar|pare|atendente|humano)\b|numero errado|nao quero receber", "pausa"),
        ("paguei|pagamento feito|ja pago", "pagamento"),
        ("negoci|acordo|desconto", "negociacao"),
        ("boleto|segunda via|2.a? via", "boleto"),
        ("proxim|a vencer|quando vence|e a outra", "a_vencer"),
        ("atras|vencid|quanto devo", "vencidas"),
        ("abert|saldo|todas|parcelas|total", "todas"),
    ]:
        if re.search(padrao, t):
            return intencao
    if t in ("e o valor?", "qual valor?", "quanto?") and anterior in ("vencidas", "a_vencer", "todas"):
        return anterior
    return "inicio"


def consultar_ia(entrada, anterior):
    # Apenas a pergunta de teste e o assunto anterior. Nunca envia telefone, dados do ERP ou histórico bruto.
    headers = {"Authorization": "Bearer " + os.environ["LACA_LAURA_OPENAI_KEY"]}
    raiz = "https://api.openai.com/v1/"
    agente = requests.get(raiz + "agents/" + AGENTE, headers={**headers, "OpenAI-Beta": "agents=v1"},
                          timeout=8, allow_redirects=False)
    agente.raise_for_status()
    definicao = agente.json()
    if definicao.get("model") != "gpt-5.4-mini" or not definicao.get("instructions"):
        raise ValueError()
    resposta = requests.post(raiz + "responses", headers=headers, timeout=20, allow_redirects=False, json={
        "model": definicao["model"], "store": False, "max_output_tokens": 400,
        "instructions": definicao["instructions"] + """
Homologação fictícia. Assunto anterior: """ + anterior + """
Escolha a intenção. Para início ou conversa geral, responda em até três frases naturais.
Não use valores, documentos, links nem datas. Não peça informações pessoais.
Não confirme ações. O aplicativo exibe os dados e trata os demais assuntos.""",
        "input": entrada, "reasoning": {"effort": "none"},
        "text": {"format": {"type": "json_schema", "name": "laura", "strict": True, "schema": {
            "type": "object", "additionalProperties": False, "required": ["assunto", "texto"],
            "properties": {"assunto": {"type": "string", "enum": list(RESPOSTAS)}, "texto": {"type": "string"}}
        }}}
    })
    resposta.raise_for_status()
    import json
    for item in resposta.json()["output"]:
        for parte in item.get("content", []):
            if parte.get("type") == "output_text":
                dados = json.loads(parte["text"])
                assunto = dados["assunto"]
                fala = dados["texto"].strip()
                if assunto == "inicio" and 0 < len(fala) <= 450 and not re.search(r"\d|https?:|www\.|@|R\$|pix|senha|CPF", fala, re.I):
                    return assunto, fala
                return assunto, RESPOSTAS[assunto]
    raise ValueError()


def conversar(estado, entrada, usar_ia=False):
    anterior = estado.get("assunto", "inicio")
    if anterior == "pausa" and entrada != "reiniciar":
        return estado, None
    assunto = classificar(entrada, anterior)
    fala = RESPOSTAS[assunto]
    if re.search(r"@|sk-|(?:\d[ .()/-]*){6}|https?://", entrada, re.I) or len(entrada) > 500:
        return estado, "Use somente perguntas fictícias, sem documentos, senhas ou dados pessoais."
    if usar_ia and assunto == "inicio" and entrada != "reiniciar":
        try:
            assunto, fala = consultar_ia(entrada, anterior)
        except (requests.RequestException, ValueError, TypeError, AttributeError, KeyError):
            fala = RESPOSTAS["indisponivel"]
    return {"assunto": assunto}, "[Teste LACA · dados fictícios] " + fala
