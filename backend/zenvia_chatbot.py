"""Autoatendimento financeiro opt-in, integrado ao webhook autenticado da Zenvia.

Standby: mantenha LACA_CHATBOT_ATIVO ausente ou igual a 0.
Antes do piloto, aplique a migração laca_chatbot e configure:
- LACA_CHATBOT_CANAIS: JSON por remetente, com empresa e centro numéricos.
- LACA_CHATBOT_MODO=menu: piloto sem dados reais. Nesse modo, use um objeto vazio
  no remetente e deixe SMTP e domínios de PDFs sem configurar.
- LACA_CHATBOT_MODO=verificacao: valida o código na Ccontrol sem consultar títulos
  nem enviar PDFs. Requer LACA_CHATBOT_EMAIL_PILOTO com o e-mail do cadastro de teste.
- LACA_CHATBOT_RESEND_API_KEY e LACA_CHATBOT_EMAIL_REMETENTE: envio do código
  pela API HTTPS do Resend.
- LACA_CHATBOT_SEGREDO: segredo aleatório de ao menos 32 caracteres.
- LACA_CHATBOT_SMTP_HOST, LACA_CHATBOT_SMTP_USUARIO, LACA_CHATBOT_SMTP_SENHA:
  credencial de envio do e-mail de verificação por SMTP com STARTTLS (porta 587).
- LACA_CHATBOT_PDF_HOSTS: domínios exatos dos PDFs do Sienge, separados por vírgula.
- LACA_CHATBOT_TELEFONES_PILOTO: números autorizados em formato DDI/DDD, separados por vírgula.
A lista de piloto é obrigatória para ativar o atendimento. O token e a chave já usados
no webhook da Zenvia continuam necessários.
Valide separadamente as permissões dos três serviços de PDF do Sienge no piloto.
"""

from datetime import date, datetime, timedelta, timezone
from email.message import EmailMessage
from hashlib import sha256
from hmac import compare_digest, new as hmac_new
import json
import logging
import os
import re
from secrets import randbelow
import smtplib
import ssl
from urllib.parse import urlsplit

from httpx import HTTPError
from postgrest.exceptions import APIError
import requests
from laura_piloto import conversar
import bloqueios
from controle_assistentes import NUMEROS, autorizado, vinculo
from laura_canais import canal_piloto, carregar_canais, personalizar

from zenvia_piloto import MESSAGES_URL, saldo_aberto

log = logging.getLogger(__name__)
SESSOES = "laca_chatbot_sessoes"
EVENTOS = "laca_chatbot_eventos"
RESEND_EMAILS = "https://api.resend.com/emails"
MENU = ("Olá! Autoatendimento da Laca Engenharia. Responda com uma opção:\n"
        "1 — Segunda via de boleto\n2 — Extrato do cliente\n3 — Saldo devedor")
FALHA_IDENTIDADE = "Não conseguimos validar o cadastro. Confira os dados ou procure o Financeiro."
FALHA_DOCUMENTO = "Não conseguimos disponibilizar o documento agora. Consulte o Financeiro."
DOCUMENTOS = {
    "1": "segunda-via-boleto.pdf",
    "2": "extrato-do-cliente.pdf",
    "3": "saldo-devedor.pdf",
}


def configuracao(remetente: str, telefone: str) -> dict | None:
    if not os.getenv("ZENVIA_API_TOKEN") or len(os.getenv("LACA_CHATBOT_SEGREDO", "")) < 32:
        return None
    if remetente in NUMEROS:
        return autorizado(remetente, telefone)
    # O piloto tem sua própria lista explícita. Não habilitar outros modos para o telefone de teste.
    try:
        if os.getenv("LACA_LAURA_ATIVA") == "1" and os.getenv("LACA_LAURA_CANAIS"):
            vinculo = canal_piloto(carregar_canais(os.environ["LACA_LAURA_CANAIS"]), remetente, telefone)
            if vinculo:
                return {**vinculo, "modo": "laura_multi", "ia": bool(os.getenv("LACA_LAURA_OPENAI_KEY"))}
    except (ValueError, TypeError):
        pass
    if os.getenv("LACA_CHATBOT_ATIVO") != "1":
        return None
    piloto = {x.strip() for x in os.getenv("LACA_CHATBOT_TELEFONES_PILOTO", "").split(",") if x.strip()}
    if telefone not in piloto:
        return None
    try:
        canal = json.loads(os.getenv("LACA_CHATBOT_CANAIS", "{}"))[remetente]
        if not isinstance(canal, dict):
            return None
        modo = os.getenv("LACA_CHATBOT_MODO", "documentos")
        if modo == "laura58":
            if (canal.get("empresa") != 58 or piloto != {telefone}
                    or os.getenv("LACA_LAURA_REMETENTE") != remetente
                    or os.getenv("LACA_LAURA_ATIVA") != "1"):
                return None
            return {"modo": modo, "ia": bool(os.getenv("LACA_LAURA_OPENAI_KEY"))}
        if modo == "menu":
            return {"modo": "menu"}
        resend = bool(os.getenv("LACA_CHATBOT_RESEND_API_KEY") and os.getenv("LACA_CHATBOT_EMAIL_REMETENTE"))
        if modo == "verificacao":
            subdominio = os.getenv("SIENGE_SUBDOMINIO") or os.getenv("SIENGE_SUBDOMAIN")
            email_piloto = os.getenv("LACA_CHATBOT_EMAIL_PILOTO", "").strip()
            if resend and subdominio in {"ccontrol", "cctcontrol"} and email_piloto:
                return {"modo": modo, "email_piloto": email_piloto}
            return None
        if modo != "documentos" or not os.getenv("LACA_CHATBOT_PDF_HOSTS"):
            return None
        smtp_configurado = all(os.getenv(k) for k in (
            "LACA_CHATBOT_SMTP_HOST", "LACA_CHATBOT_SMTP_USUARIO", "LACA_CHATBOT_SMTP_SENHA",
        ))
        if (resend or smtp_configurado) and all(type(canal[k]) is int and canal[k] > 0 for k in ("empresa", "centro")):
            return {**canal, "modo": modo}
    except (ValueError, TypeError, KeyError):
        pass
    return None


def agora_utc() -> datetime:
    return datetime.now(timezone.utc)


def digest(*campos: str) -> str:
    payload = json.dumps(campos, ensure_ascii=True).encode()
    return hmac_new(os.environ["LACA_CHATBOT_SEGREDO"].encode(), payload, sha256).hexdigest()


def obter_sienge(caminho: str, parametros: dict | None = None) -> dict:
    from sienge.sienge_config import BASE_URL, json_headers

    resposta = requests.get(f"{BASE_URL}/{caminho}", params=parametros, headers=json_headers,
                            timeout=10, allow_redirects=False)
    if resposta.status_code != 200:
        recurso = caminho if caminho in ("customers", "customer-financial-statements",
                                         "payment-slip-notification") else "outro"
        if re.fullmatch(r"customers/[0-9]+", caminho):
            recurso = "cadastro"
        log.warning("Sienge | %s | HTTP %s", recurso, resposta.status_code)
        raise ValueError(f"Sienge HTTP {resposta.status_code}")
    dados = resposta.json()
    if not isinstance(dados, dict):
        raise ValueError("Resposta inesperada do Sienge.")
    return dados


def telefone_cadastrado(telefone: str, cadastro: dict) -> bool:
    for item in cadastro.get("phones") or []:
        if not isinstance(item, dict):
            continue
        ddi = re.sub(r"\D", "", str(item.get("idd") or ""))
        numero = re.sub(r"\D", "", str(item.get("number") or ""))
        if ddi not in ("", "55"):
            continue
        if len(numero) in (10, 11):
            numero = "55" + numero
        if numero == telefone:
            return True
    return False


def confirmar_titular(documento: str, telefone: str) -> tuple[int, dict] | None:
    campo = "cpf" if len(documento) == 11 else "cnpj"
    resultados = obter_sienge("customers", {campo: documento, "limit": 2}).get("results")
    if not isinstance(resultados, list) or len(resultados) != 1:
        return None
    registro = resultados[0]
    cliente = registro.get("id")
    if type(cliente) is not int or cliente <= 0:
        return None
    cadastro = obter_sienge(f"customers/{cliente}")
    salvo = re.sub(r"\D", "", str(cadastro.get(campo) or ""))
    if salvo != documento or not telefone_cadastrado(telefone, cadastro) or bloqueios.restrito(cliente, telefone, documento):
        return None
    return cliente, cadastro


def verificar_cadastro(documento: str, telefone: str) -> tuple[int, str] | None:
    titular = confirmar_titular(documento, telefone)
    if not titular:
        return None
    cliente, cadastro = titular
    email = str(cadastro.get("email") or "").strip()
    if not re.fullmatch(r"[^\s@,;<>]+@[^\s@,;<>]+\.[^\s@,;<>]+", email):
        return None
    return cliente, email


def enviar_codigo(email: str, codigo: str):
    assunto = "Código de verificação — Laca Financeiro"
    corpo = (f"Seu código para confirmar o atendimento iniciado no WhatsApp é {codigo}.\n"
             "Ele expira em 10 minutos. Ignore este e-mail se não solicitou o atendimento.")
    chave_resend = os.getenv("LACA_CHATBOT_RESEND_API_KEY")
    remetente = os.getenv("LACA_CHATBOT_EMAIL_REMETENTE")
    if chave_resend and remetente:
        resposta = requests.post(
            RESEND_EMAILS,
            headers={"Authorization": f"Bearer {chave_resend}"},
            json={"from": remetente, "to": [email], "subject": assunto, "text": corpo},
            timeout=8, allow_redirects=False,
        )
        if not 200 <= resposta.status_code < 300:
            log.warning("Chatbot: Resend recusou o envio HTTP %s.", resposta.status_code)
            raise ValueError("O Resend não aceitou o envio do código.")
        dados = resposta.json()
        if not isinstance(dados, dict) or not isinstance(dados.get("id"), str) or not dados["id"]:
            raise ValueError("O Resend não retornou o identificador do e-mail.")
        return

    usuario = os.environ["LACA_CHATBOT_SMTP_USUARIO"]
    mensagem = EmailMessage()
    mensagem["From"] = usuario
    mensagem["To"] = email
    mensagem["Subject"] = assunto
    mensagem.set_content(corpo)
    contexto = ssl.create_default_context()
    with smtplib.SMTP(os.environ["LACA_CHATBOT_SMTP_HOST"],
                      int(os.getenv("LACA_CHATBOT_SMTP_PORTA", "587")), timeout=10) as smtp:
        smtp.starttls(context=contexto)
        smtp.login(usuario, os.environ["LACA_CHATBOT_SMTP_SENHA"])
        smtp.send_message(mensagem)


def escopo(cliente: int, canal: dict) -> dict:
    return {"customerId": cliente, "companyId": canal["empresa"], "jointVentureId": canal["centro"]}


def listar_opcoes(cliente: int, canal: dict, acao: str) -> list[dict]:
    resposta = obter_sienge("customer-financial-statements", escopo(cliente, canal))
    opcoes = {}
    etapa = 0
    for item in resposta.get("results") or []:
        etapa = max(etapa, 1)
        titulos = item.get("billsReceivable")
        for titulo in titulos if isinstance(titulos, list) else [titulos]:
            if not isinstance(titulo, dict) or titulo.get("subJudice") is True:
                continue
            identificador = titulo.get("billReceivableId")
            if type(identificador) is not int or identificador <= 0:
                continue
            if acao != "1":
                opcoes[identificador] = {"titulo": identificador, "rotulo": f"Título {identificador}"}
                continue
            for parcela in titulo.get("installments") or []:
                etapa = max(etapa, 2)
                id_parcela = parcela.get("installmentId")
                if type(id_parcela) is not int or id_parcela <= 0 or not saldo_aberto(parcela.get("currentBalance")):
                    continue
                if parcela.get("generatedBillet") is not True:
                    etapa = max(etapa, 3)
                    continue
                try:
                    vencimento = date.fromisoformat(str(parcela.get("dueDate"))[:10]).strftime("%d/%m/%Y")
                except ValueError:
                    vencimento = "vencimento indisponível"
                opcoes[(identificador, id_parcela)] = {
                    "titulo": identificador, "parcela": id_parcela,
                    "rotulo": f"Título {identificador}, parcela {id_parcela} · {vencimento}",
                }
    if not opcoes and acao == "1":
        motivos = ("extrato vazio", "sem parcelas elegíveis",
                   "sem parcela identificada com saldo aberto", "sem boleto gerado confirmado")
        log.warning("Sienge | segunda via | %s", motivos[etapa])
    return list(opcoes.values())[:10]


def gerar_documento(acao: str, cliente: int, selecao: dict, canal: dict) -> dict:
    titulo = selecao["titulo"]
    if acao == "1":
        dados = obter_sienge("payment-slip-notification",
                             {"billReceivableId": titulo, "installmentId": selecao["parcela"]})
    elif acao == "2":
        dados = obter_sienge("customer-financial-statements/pdf",
                             {**escopo(cliente, canal), "billReceivableId": titulo})
    else:
        dados = obter_sienge("current-debit-balance/pdf",
                             {"customerId": cliente, "numberTitle": titulo, "costCenterIdIn": canal["centro"]})
    registros = dados.get("results")
    candidatos = [dados, registros[0]] if isinstance(registros, list) and len(registros) == 1 else [dados]
    autorizados = {s.strip().lower() for s in os.environ["LACA_CHATBOT_PDF_HOSTS"].split(",") if s.strip()}
    for item in candidatos:
        if not isinstance(item, dict):
            continue
        link = item.get("urlReport") or item.get("url")
        if not isinstance(link, str):
            continue
        partes = urlsplit(link)
        if (partes.scheme == "https" and partes.hostname in autorizados and partes.username is None
                and partes.port in (None, 443) and not partes.fragment):
            return {"type": "file", "fileUrl": link, "fileMimeType": "application/pdf", "fileName": DOCUMENTOS[acao]}
    raise ValueError("O Sienge não devolveu um endereço de PDF autorizado.")


def texto(mensagem: str) -> dict:
    return {"type": "text", "text": mensagem}


def responder(remetente: str, telefone: str, evento: str, conteudo: dict):
    resposta = requests.post(
        MESSAGES_URL, headers={"X-API-TOKEN": os.environ["ZENVIA_API_TOKEN"]},
        json={"from": remetente, "to": telefone, "externalId": f"laca-chatbot-{digest(evento)[:32]}",
              "contents": [conteudo]},
        timeout=8, allow_redirects=False,
    )
    if not 200 <= resposta.status_code < 300:
        log.warning("Chatbot: a Zenvia não aceitou a resposta HTTP %s.", resposta.status_code)
    return 200 <= resposta.status_code < 300


def avancar(chave: str, estado: dict, entrada: str, telefone: str, canal: dict) -> tuple[dict, dict]:
    if bloqueios.restrito(estado.get("cliente"), telefone):
        return {"etapa": "encerrado"}, texto("Entre em contato com o Financeiro para continuar.")
    etapa = estado.get("etapa")
    if entrada == "menu" or etapa in (None, "encerrado"):
        menu = MENU
        if canal.get("modo") == "menu":
            menu += "\n\nEstamos testando o menu. Os documentos ainda não estão disponíveis."
        if canal["modo"] == "verificacao":
            menu += "\n\nPiloto da Ccontrol. Use apenas o cadastro de teste para validar o código por e-mail."
        return {"etapa": "menu", "consultas": estado.get("consultas", 0)}, texto(menu)
    if canal.get("modo") == "menu":
        return {"etapa": "menu"}, texto("Opção recebida. Neste teste, o menu funciona sem consultar documentos do Sienge.\n\n" + MENU)
    if etapa == "menu":
        if entrada not in DOCUMENTOS:
            return estado, texto(MENU)
        return {**estado, "etapa": "documento", "acao": entrada}, texto("Informe o CPF ou CNPJ do titular do contrato.")
    if etapa == "documento":
        if not re.fullmatch(r"[0-9./ -]{11,18}", entrada) or len(re.sub(r"\D", "", entrada)) not in (11, 14):
            return estado, texto("Informe um CPF ou CNPJ válido ou escreva MENU para voltar.")
        if estado.get("consultas", 0) >= 3:
            return {**estado, "etapa": "bloqueado"}, texto(FALHA_IDENTIDADE)
        estado = {**estado, "consultas": estado.get("consultas", 0) + 1}
        try:
            cadastro = verificar_cadastro(re.sub(r"\D", "", entrada), telefone)
            if cadastro is None:
                return estado, texto(FALHA_IDENTIDADE)
            cliente, email = cadastro
            if canal["modo"] == "verificacao" and email.casefold() != canal["email_piloto"].casefold():
                return estado, texto(FALHA_IDENTIDADE)
            codigo = f"{randbelow(1_000_000):06d}"
            enviar_codigo(email, codigo)
        except (requests.RequestException, smtplib.SMTPException, OSError, ValueError, TypeError, AttributeError):
            return estado, texto(FALHA_IDENTIDADE)
        return {
            **estado, "etapa": "codigo", "cliente": cliente, "codigo": digest(chave, codigo),
            "expira_codigo": (agora_utc() + timedelta(minutes=10)).isoformat(), "erros": 0,
        }, texto("Enviamos um código ao e-mail cadastrado no Sienge. Responda com os seis números para continuar.")
    if etapa == "codigo":
        if not re.fullmatch(r"[0-9]{6}", entrada):
            return estado, texto("Digite os seis números do código enviado ao e-mail.")
        if agora_utc() >= datetime.fromisoformat(estado["expira_codigo"]):
            return {"etapa": "menu", "consultas": estado["consultas"]}, texto("Código vencido. Digite MENU para retomar.")
        if not compare_digest(estado["codigo"], digest(chave, entrada)):
            erros = estado["erros"] + 1
            if erros >= 3:
                return {"etapa": "bloqueado", "consultas": estado["consultas"]}, texto(FALHA_IDENTIDADE)
            return {**estado, "erros": erros}, texto("Código incorreto. Confira o e-mail e tente novamente.")
        if canal["modo"] == "verificacao":
            return {"etapa": "encerrado", "consultas": estado["consultas"]}, texto(
                "Código confirmado. O teste de verificação por e-mail foi concluído."
            )
        estado = {k: v for k, v in estado.items() if k not in {"codigo", "expira_codigo", "erros"}}
        try:
            opcoes = listar_opcoes(estado["cliente"], canal, estado["acao"])
            if opcoes:
                itens = "\n".join(f"{i}. {item['rotulo']}" for i, item in enumerate(opcoes, 1))
                return {**estado, "etapa": "escolha", "opcoes": opcoes}, texto("Escolha pelo número:\n" + itens)
        except (requests.RequestException, ValueError, TypeError, AttributeError):
            pass
        return {"etapa": "encerrado", "consultas": estado["consultas"]}, texto(FALHA_DOCUMENTO)
    if etapa == "escolha":
        opcoes = estado["opcoes"]
        if not re.fullmatch(r"[0-9]{1,2}", entrada) or not 1 <= int(entrada) <= len(opcoes):
            return estado, texto("Responda com um dos números da lista ou escreva MENU.")
        try:
            arquivo = gerar_documento(estado["acao"], estado["cliente"], opcoes[int(entrada) - 1], canal)
        except (requests.RequestException, ValueError, TypeError, AttributeError):
            arquivo = texto(FALHA_DOCUMENTO)
        return {"etapa": "encerrado", "consultas": estado["consultas"]}, arquivo
    return {"etapa": "menu"}, texto(MENU)


def tratar(db, chave: str, sessao: dict | None, remetente: str, telefone: str,
           evento: str, entrada: str, canal: dict):
    agora = agora_utc()
    try:
        recebida = db.table(EVENTOS).upsert({"id": digest(evento)}, on_conflict="id",
                                           ignore_duplicates=True).execute().data
        if not recebida:
            return
        tabela = db.table(SESSOES)
        if sessao:
            if datetime.fromisoformat(sessao["ocupado_ate"]) > agora:
                return
            revisao = sessao["revisao"] + 1
            atualizada = tabela.update({"revisao": revisao, "ocupado_ate": (agora + timedelta(seconds=90)).isoformat()}).eq(
                "id", chave
            ).eq("revisao", sessao["revisao"]).execute().data
            if not atualizada:
                return
            expira = datetime.fromisoformat(sessao["expira_em"])
            estado = sessao["estado"] if expira > agora or sessao["estado"].get("atendimento") else {}
        else:
            revisao, estado, expira = 1, {}, agora
            criada = tabela.upsert({"id": chave, "revisao": revisao, "estado": estado,
                                    "expira_em": agora.isoformat(),
                                    "ocupado_ate": (agora + timedelta(seconds=90)).isoformat()},
                                   on_conflict="id", ignore_duplicates=True).execute().data
            if not criada:
                return

        caixa = canal["modo"] in ("laura58", "laura_multi") and os.getenv("LACA_LAURA_CAIXA_ATIVA") == "1"
        if caixa:
            from laura_atendimento import tratar_conversa

            novo = tratar_conversa(estado, remetente, telefone, evento, entrada, canal)
            conteudo = None
        elif canal["modo"] in ("laura58", "laura_multi"):
            novo, fala = conversar(estado, entrada, canal["ia"])
            conteudo = texto(personalizar(fala, canal, remetente)) if fala else None
        elif estado.get("etapa") == "bloqueado":
            novo, conteudo = estado, texto("A validação está bloqueada temporariamente. Procure o Financeiro.")
        else:
            novo, conteudo = avancar(chave, estado, entrada, telefone, canal)
        if expira <= agora:
            expira = agora + timedelta(minutes=15)
        atualizada = tabela.update({"estado": novo, "expira_em": expira.isoformat(),
                                    "ocupado_ate": agora_utc().isoformat()}).eq(
            "id", chave
        ).eq("revisao", revisao).execute().data
        if atualizada and conteudo:
            if canal["modo"] in ("laura58", "laura_multi") and configuracao(remetente, telefone) != canal:
                return
            responder(remetente, telefone, evento, conteudo)
    except (APIError, HTTPError, OSError, requests.RequestException, ValueError, AttributeError, TypeError):
        log.warning("Chatbot: não foi possível concluir o atendimento.")


def encaminhar_chatbot(db, tarefas, remetente: str, telefone: str, evento: str,
                       recebido_em: datetime, mensagem: str | None) -> bool:
    canal = configuracao(remetente, telefone)
    somente_humano = canal is None and remetente in NUMEROS
    if somente_humano and os.getenv("LACA_LAURA_CAIXA_ATIVA") == "1":
        dados, _ = vinculo(remetente)
        if dados:
            canal = {**dados, "modo": "laura_multi", "ia": False}
    if canal is None:
        return False
    caixa = canal["modo"] in ("laura58", "laura_multi") and os.getenv("LACA_LAURA_CAIXA_ATIVA") == "1"
    if not mensagem and not caixa:
        return False
    entrada = (mensagem or "").strip()
    if not caixa:
        entrada = entrada.casefold()
    dados_de_validacao = bool(re.fullmatch(r"[0-9./ -]{6,18}", entrada)
                              and len(re.sub(r"\D", "", entrada)) in (6, 11, 14))
    if recebido_em <= agora_utc() - timedelta(minutes=10):
        return dados_de_validacao
    chave = (digest("verificacao-ccontrol", remetente, telefone)
             if canal["modo"] == "verificacao" else digest(remetente, telefone))
    if canal["modo"] == "laura58":
        chave = digest("laura58", remetente, telefone)
    if canal["modo"] == "laura_multi":
        chave = digest("laura_multi", remetente, telefone, canal["empresa"], canal["empreendimento"], canal["centro"])
    linhas = db.table(SESSOES).select("estado,revisao,expira_em,ocupado_ate").eq("id", chave).limit(1).execute().data
    sessao = linhas[0] if linhas else None
    if somente_humano:
        from laura_atendimento import HUMANOS
        if not sessao or sessao["estado"].get("atendimento", {}).get("status") not in HUMANOS:
            return False
    tarefas.add_task(tratar, db, chave, sessao, remetente, telefone, evento, entrada, canal)
    return True
