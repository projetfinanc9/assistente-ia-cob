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
        self.enterContext(patch("bloqueios.ativos", return_value=[]))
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

    def receber(self, mensagem, *, id_evento=None, telefone=CLIENTE, chave="webhook-ficticio", remetente=REMETENTE):
        self.sequencia += 1
        return self.http.post("/webhook/respostas", headers={"X-Constru-Webhook-Key": chave}, json={
            "type": "MESSAGE",
            "message": {
                "id": id_evento or f"mensagem-{self.sequencia}",
                "direction": "IN", "channel": "whatsapp", "from": telefone, "to": remetente,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "contents": [{"type": "text", "text": mensagem}],
            },
        }).status_code

    def conteudo(self):
        return self.zenvia.call_args.kwargs["json"]["contents"][0]

    def test_laura_piloto_independente_e_validacao_unica(self):
        canal = {"empresa": 1, "empreendimento": 53, "centro": 53, "ativo": True, "piloto": CLIENTE}
        os.environ.update(LACA_LAURA_ATIVA="1", LACA_LAURA_CANAIS=json.dumps({REMETENTE: canal}),
                          LACA_CHATBOT_ATIVO="0", LACA_CHATBOT_TELEFONES_PILOTO="")
        with patch("laura_piloto.consultar_ia", return_value=("inicio","Olá")) as ia:
            respostas.verificar_piloto_laura()
            respostas.verificar_piloto_laura()
            ia.assert_called_once()
        self.zenvia.assert_not_called()
        self.assertIsNone(chatbot.configuracao(REMETENTE, "5591000000002"))
        self.assertIsNone(chatbot.configuracao("5591000000002", CLIENTE))
        self.assertEqual(self.receber("oi"), 204)
        self.zenvia.assert_called_once()
        os.environ["LACA_LAURA_ATIVA"] = "0"
        self.assertIsNone(chatbot.configuracao(REMETENTE, CLIENTE))

    def test_laura_multicanal_mesmo_cliente_sessoes_distintas(self):
        canais = {f"559100000001{i}": {"empresa": 20+i, "empreendimento": 30+i, "centro": 40+i,
                  "ativo": True, "piloto": CLIENTE} for i in range(5)}
        os.environ.update(LACA_LAURA_ATIVA="1", LACA_LAURA_CANAIS=json.dumps(canais))
        for i, numero in enumerate(canais):
            self.assertEqual(chatbot.configuracao(numero, CLIENTE)["empresa"], 20+i)
            self.receber("sair" if not i else "oi", remetente=numero)
            self.assertEqual(self.zenvia.call_args.kwargs["json"]["from"], numero)
        self.assertEqual(len(self.db.tabelas[chatbot.SESSOES]), 5)
        self.assertEqual(self.zenvia.call_count, 5)
        self.receber("oi", remetente=next(iter(canais)))
        self.assertEqual(self.zenvia.call_count, 5)
        self.sienge.assert_not_called()

    def test_laura_bloqueia_duplicidade_e_canal_inativo(self):
        a, b = "5591000000010", "5591000000011"
        item = {"empresa": 22, "empreendimento": 33, "centro": 44, "ativo": True, "piloto": CLIENTE}
        os.environ["LACA_LAURA_ATIVA"] = "1"
        for override in [{"empresa": 23}, {"empreendimento": 34}, {"empresa": 23, "empreendimento": 34, "centro": 0}]:
            os.environ["LACA_LAURA_CANAIS"] = json.dumps({a:item,b:{**item,**override}})
            self.assertIsNone(chatbot.configuracao(a, CLIENTE))
        os.environ["LACA_LAURA_CANAIS"] = json.dumps({a:{**item, "ativo":False}})
        self.assertIsNone(chatbot.configuracao(a, CLIENTE))
        self.assertIsNone(chatbot.configuracao(b, CLIENTE))

    def ativar_laura(self):
        os.environ.update(LACA_CHATBOT_MODO="laura58", LACA_LAURA_ATIVA="1",
                          LACA_LAURA_REMETENTE=REMETENTE,
                          LACA_CHATBOT_CANAIS=json.dumps({REMETENTE: {"empresa": 58}}))

    def test_laura_fluxo_sem_creditos(self):
        self.ativar_laura()
        for pergunta, trecho in [("Quanto está em atraso?", "850,00"), ("E a outra?", "920,00"),
                                  ("Quantas parcelas em aberto?", "1.770,00"),
                                  ("segunda via", "desativada"), ("Já paguei", "conferir"),
                                  ("Quero negociar", "avaliar"), ("sair", "encerrar")]:
            self.assertEqual(self.receber(pergunta), 204)
            payload = self.zenvia.call_args.kwargs["json"]
            self.assertEqual(payload["to"], CLIENTE)
            self.assertIn(trecho, payload["contents"][0]["text"])
        self.receber("oi")
        self.assertEqual(self.zenvia.call_count, 7)
        self.sienge.assert_not_called()
        self.smtp.assert_not_called()

    def test_laura_nao_duplica_e_exige_escopo(self):
        self.ativar_laura()
        self.receber("Olá", id_evento="unico")
        self.receber("Olá", id_evento="unico")
        self.assertEqual(self.zenvia.call_count, 1)
        for alteracao in [dict(LACA_LAURA_ATIVA="0"), dict(LACA_LAURA_REMETENTE="outro"),
                          dict(LACA_CHATBOT_CANAIS=json.dumps({REMETENTE: {"empresa": 7}})),
                          dict(LACA_CHATBOT_TELEFONES_PILOTO=CLIENTE+",5591000000002")]:
            with patch.dict(os.environ, alteracao):
                self.assertIsNone(chatbot.configuracao(REMETENTE, CLIENTE))

    def test_laura_preserva_registro_de_resposta_fora_do_piloto(self):
        self.ativar_laura()
        outro = "5591000000002"
        self.db.tabelas[respostas.ENVIOS] = {"a": {
            "status": "aceito", "remetente": REMETENTE, "dados_mensagem->>telefone": outro,
            "lote_id": "lote", "cliente_id": "outro", "resposta_automatica": False}}
        self.assertEqual(self.receber("Recebi o lembrete", telefone=outro), 204)
        self.assertEqual(self.db.tabelas[respostas.RESPOSTAS]["mensagem-1"]["texto"], "Recebi o lembrete")
        self.zenvia.assert_not_called()

    def test_laura_ia_simulada(self):
        self.ativar_laura()
        os.environ["LACA_LAURA_OPENAI_KEY"] = "teste"
        with patch("laura_piloto.requests.get") as obter, patch("laura_piloto.requests.post") as api, patch.object(chatbot, "responder") as enviar:
            obter.return_value.json.return_value = {"model": "gpt-5.4-mini", "instructions": "Laura"}
            api.return_value.json.return_value = {"output": [{"content": [{"type": "output_text",
                "text": json.dumps({"assunto": "vencidas", "texto": "valor inventado"})}]}]}
            self.receber("tem algo pendente por aí?")
            self.assertIn("850,00", enviar.call_args.args[-1]["text"])
            self.assertNotIn(CLIENTE, str(api.call_args))
            self.receber(CPF)
            api.assert_called_once()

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
