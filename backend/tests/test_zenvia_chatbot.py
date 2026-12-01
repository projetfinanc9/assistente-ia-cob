import json
import os
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

import zenvia_chatbot as chatbot
import zenvia_respostas as respostas


REMETENTE = "5591000000000"
CLIENTE = "5591000000001"
CPF = "00000000000"
EMAIL = "cliente@example.test"
PDF = "https://arquivos.example.test/documento.pdf"
ESCOPO = {"customerId": 42, "companyId": 7, "jointVentureId": 53}
AMBIENTE = {
    "LACA_CHATBOT_ATIVO": "1",
    "LACA_CHATBOT_CANAIS": json.dumps({REMETENTE: {"empresa": 7, "centro": 53}}),
    "LACA_CHATBOT_TELEFONES_PILOTO": CLIENTE,
    "LACA_CHATBOT_PDF_HOSTS": "arquivos.example.test",
    "LACA_CHATBOT_SEGREDO": "segredo-ficticio-usado-apenas-no-teste",
    "LACA_CHATBOT_SMTP_HOST": "smtp.example.test",
    "LACA_CHATBOT_SMTP_USUARIO": "financeiro@example.test",
    "LACA_CHATBOT_SMTP_SENHA": "senha-ficticia",
    "ZENVIA_API_TOKEN": "token-ficticio",
    "ZENVIA_WEBHOOK_KEY": "webhook-ficticio",
}


class BancoFalso:
    def __init__(self):
        self.consultadas = []
        self.tabelas = {}

    def table(self, nome):
        self.consultadas.append(nome)
        return Consulta(self.tabelas.setdefault(nome, {}))


class Consulta:
    def __init__(self, linhas):
        self.linhas = linhas
        self.filtros = {}
        self.tipo = "select"
        self.valores = {}

    def select(self, colunas):
        return self

    def eq(self, campo, valor):
        self.filtros[campo] = valor
        return self

    def gte(self, campo, valor):
        return self

    def lte(self, campo, valor):
        return self

    def order(self, campo, **opcoes):
        return self

    def limit(self, limite):
        return self

    def update(self, valores):
        self.tipo = "update"
        self.valores = valores
        return self

    def upsert(self, valores, **opcoes):
        self.tipo = "upsert"
        self.valores = valores
        return self

    def execute(self):
        if self.tipo == "upsert":
            chave = self.valores["id"]
            if chave in self.linhas:
                return SimpleNamespace(data=[])
            self.linhas[chave] = dict(self.valores)
            return SimpleNamespace(data=[dict(self.valores)])
        resultados = []
        for linha in self.linhas.values():
            if all(linha.get(k) == v for k, v in self.filtros.items()):
                if self.tipo == "update":
                    linha.update(self.valores)
                resultados.append(dict(linha))
        return SimpleNamespace(data=resultados)


class ChatbotTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, AMBIENTE, clear=True))
        self.db = BancoFalso()
        app = FastAPI()
        app.include_router(respostas.router)
        self.http = TestClient(app)
        self.enterContext(patch.object(respostas, "banco", return_value=self.db))
        self.sienge = self.enterContext(patch.object(chatbot, "obter_sienge", side_effect=self.dados_sienge))
        self.smtp = self.enterContext(patch.object(chatbot, "enviar_codigo"))
        self.zenvia = self.enterContext(patch.object(
            chatbot.requests, "post", return_value=SimpleNamespace(status_code=202),
        ))
        self.enterContext(patch.object(chatbot, "randbelow", return_value=123456))
        self.sequencia = 0

    def dados_sienge(self, caminho, params=None):
        if caminho == "customers":
            return {"results": [{"id": 42}]}
        if caminho == "customers/42":
            return {"cpf": CPF, "email": EMAIL, "phones": [{"number": CLIENTE[2:]}]}
        if caminho == "customer-financial-statements":
            return {"results": [{"billsReceivable": {
                "billReceivableId": 303,
                "installments": [
                    {"installmentId": 1, "currentBalance": 72.10, "generatedBillet": True, "dueDate": "2026-12-10"},
                    {"installmentId": 2, "currentBalance": 72.10, "generatedBillet": False},
                ],
            }}]}
        if caminho == "payment-slip-notification":
            return {"results": [{"urlReport": PDF}]}
        if caminho in ("customer-financial-statements/pdf", "current-debit-balance/pdf"):
            return {"urlReport": PDF}
        raise AssertionError(caminho)

    def receber(self, mensagem, *, id_evento=None, telefone=CLIENTE, chave="webhook-ficticio"):
        self.sequencia += 1
        return self.http.post("/webhook/respostas", headers={"X-Constru-Webhook-Key": chave}, json={
            "type": "MESSAGE",
            "message": {
                "id": id_evento or f"mensagem-{self.sequencia}",
                "direction": "IN", "channel": "whatsapp", "from": telefone, "to": REMETENTE,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "contents": [{"type": "text", "text": mensagem}],
            },
        }).status_code

    def conteudo(self):
        return self.zenvia.call_args.kwargs["json"]["contents"][0]

    def test_standby_preserva_webhook_de_cobranca(self):
        del os.environ["LACA_CHATBOT_ATIVO"]
        self.assertEqual(self.receber("menu"), 204)
        self.assertEqual(self.db.consultadas, [respostas.ENVIOS])
        self.sienge.assert_not_called()
        self.smtp.assert_not_called()
        self.zenvia.assert_not_called()

    def test_webhook_exige_chave_e_piloto_restringe_telefones(self):
        self.assertEqual(self.receber("menu", chave="invalida"), 401)
        self.assertFalse(self.db.consultadas)
        for piloto in ("", "5591000000002"):
            os.environ["LACA_CHATBOT_TELEFONES_PILOTO"] = piloto
            self.assertEqual(self.receber("menu"), 204)
        self.assertEqual(self.db.consultadas, [respostas.ENVIOS, respostas.ENVIOS])
        self.zenvia.assert_not_called()

    def test_primeiro_texto_abre_menu_piloto_sem_sienge_ou_smtp(self):
        os.environ.update(LACA_CHATBOT_MODO="menu", LACA_CHATBOT_CANAIS=json.dumps({REMETENTE: {}}))
        del os.environ["LACA_CHATBOT_SMTP_HOST"]
        del os.environ["LACA_CHATBOT_PDF_HOSTS"]
        self.assertEqual(self.receber("Oi, preciso de ajuda", id_evento="ola"), 204)
        self.assertIn("Estamos testando", self.conteudo()["text"])
        self.assertEqual(self.receber("Oi, preciso de ajuda", id_evento="ola"), 204)
        self.zenvia.assert_called_once()
        self.assertEqual(self.receber("1"), 204)
        self.assertIn("Opção recebida", self.conteudo()["text"])
        self.sienge.assert_not_called()
        self.smtp.assert_not_called()

    def test_texto_depois_da_expiracao_reabre_o_menu(self):
        self.assertEqual(self.receber("Bom dia"), 204)
        self.assertEqual(self.receber("1"), 204)
        sessao = next(iter(self.db.tabelas[chatbot.SESSOES].values()))
        sessao["expira_em"] = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
        self.assertEqual(self.receber("Voltei"), 204)
        self.assertEqual(self.conteudo(), chatbot.texto(chatbot.MENU))
        self.sienge.assert_not_called()
        self.smtp.assert_not_called()

    def configurar_piloto_email(self, email=EMAIL, dominio="cctcontrol"):
        os.environ.update(
            LACA_CHATBOT_MODO="verificacao",
            LACA_CHATBOT_EMAIL_PILOTO=email,
            LACA_CHATBOT_RESEND_API_KEY="chave-simulada",
            LACA_CHATBOT_EMAIL_REMETENTE="onboarding@resend.dev",
            SIENGE_SUBDOMAIN=dominio,
        )
        del os.environ["LACA_CHATBOT_PDF_HOSTS"]

    def test_piloto_confirma_codigo_sem_consultar_titulos(self):
        self.configurar_piloto_email()
        for mensagem in ("Oi", "1", CPF):
            self.assertEqual(self.receber(mensagem), 204)
        self.smtp.assert_called_once_with(EMAIL, "123456")
        self.assertEqual(self.receber("123456"), 204)
        self.assertIn("Código confirmado", self.conteudo()["text"])
        self.assertEqual(self.sienge.call_count, 2)
        self.assertNotIn(EMAIL, json.dumps(self.db.tabelas))

    def test_piloto_nao_envia_para_email_fora_do_teste(self):
        self.configurar_piloto_email(email="outro@example.test")
        for mensagem in ("Oi", "1", CPF):
            self.assertEqual(self.receber(mensagem), 204)
        self.smtp.assert_not_called()
        self.assertEqual(self.conteudo(), chatbot.texto(chatbot.FALHA_IDENTIDADE))

    def test_piloto_de_email_fica_inativo_fora_da_ccontrol(self):
        self.configurar_piloto_email(dominio="lacaengenharia")
        self.assertEqual(self.receber("Oi"), 204)
        self.zenvia.assert_not_called()
        self.smtp.assert_not_called()
        self.sienge.assert_not_called()

    def autenticar(self, opcao):
        for mensagem in (" MENU ", opcao, CPF):
            self.assertEqual(self.receber(mensagem), 204)
        self.smtp.assert_called_once_with(EMAIL, "123456")
        self.assertNotIn(CPF, json.dumps(self.db.tabelas))
        self.assertNotIn(EMAIL, json.dumps(self.db.tabelas))
        self.assertNotIn("123456", json.dumps(self.db.tabelas))
        self.assertEqual(self.receber("123456"), 204)
        self.sienge.assert_called_with("customer-financial-statements", ESCOPO)

    def verificar_documento(self, opcao, caminho, filtros):
        self.autenticar(opcao)
        self.assertEqual(self.receber("1", id_evento="pedir-pdf"), 204)
        self.sienge.assert_called_with(caminho, filtros)
        self.assertEqual(self.conteudo(), {
            "type": "file", "fileUrl": PDF, "fileMimeType": "application/pdf",
            "fileName": chatbot.DOCUMENTOS[opcao],
        })
        chamadas = self.zenvia.call_count
        self.assertEqual(self.receber("1", id_evento="pedir-pdf"), 204)
        self.assertEqual(self.zenvia.call_count, chamadas)

    def test_segunda_via_usa_exclusivamente_parcela_com_boleto(self):
        self.verificar_documento("1", "payment-slip-notification", {"billReceivableId": 303, "installmentId": 1})

    def test_extrato_filtrado_por_cliente_empresa_e_empreendimento(self):
        self.verificar_documento("2", "customer-financial-statements/pdf", {**ESCOPO, "billReceivableId": 303})

    def test_saldo_filtrado_por_cliente_titulo_e_centro_de_custo(self):
        self.verificar_documento("3", "current-debit-balance/pdf", {
            "customerId": 42, "numberTitle": 303, "costCenterIdIn": 53,
        })

    def test_codigo_incorreto_bloqueia_apos_tres_tentativas(self):
        for mensagem in ("menu", "1", CPF, "100000", "100000", "100000", "123456"):
            self.assertEqual(self.receber(mensagem), 204)
        self.assertEqual(self.sienge.call_count, 2)
        self.assertIn("bloqueada", self.conteudo()["text"])

    def test_numero_diferente_do_cadastro_nao_recebe_codigo(self):
        telefone = "5591000000002"
        os.environ["LACA_CHATBOT_TELEFONES_PILOTO"] = telefone
        for mensagem in ("menu", "1", CPF):
            self.assertEqual(self.receber(mensagem, telefone=telefone), 204)
        self.smtp.assert_not_called()
        self.assertEqual(self.conteudo(), chatbot.texto(chatbot.FALHA_IDENTIDADE))

    def test_pdf_fora_do_dominio_autorizado_nao_e_enviado(self):
        self.autenticar("1")
        self.sienge.side_effect = None
        self.sienge.return_value = {"results": [{"urlReport": "https://outro.example.test/boleto.pdf"}]}
        self.assertEqual(self.receber("1"), 204)
        self.assertEqual(self.conteudo(), chatbot.texto(chatbot.FALHA_DOCUMENTO))


class ResendTest(unittest.TestCase):
    def test_resend_recebe_codigo_por_https(self):
        with patch.dict(os.environ, {
            "LACA_CHATBOT_RESEND_API_KEY": "chave-simulada",
            "LACA_CHATBOT_EMAIL_REMETENTE": "onboarding@resend.dev",
        }, clear=True), patch.object(chatbot.requests, "post", return_value=SimpleNamespace(
            status_code=200, json=lambda: {"id": "email-simulado"},
        )) as envio:
            chatbot.enviar_codigo(EMAIL, "123456")
        self.assertEqual(envio.call_args.args, ("https://api.resend.com/emails",))
        self.assertEqual(envio.call_args.kwargs["headers"], {"Authorization": "Bearer chave-simulada"})
        self.assertEqual(envio.call_args.kwargs["json"]["to"], [EMAIL])
        self.assertIn("123456", envio.call_args.kwargs["json"]["text"])
        self.assertFalse(envio.call_args.kwargs["allow_redirects"])
