import json
import os
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

import zenvia_chatbot as chatbot

REMETENTE = "5591000000000"
CLIENTE = "5591000000001"
CPF = "00000000000"
PDF = "https://arquivos.example.test/documento.pdf"
ESCOPO = {"customerId": 42, "companyId": 7, "jointVentureId": 53}

class SegundaViaLaura(unittest.TestCase):
    def setUp(self):
        import laura_atendimento as laura
        self.canal = dict(empresa=7, empreendimento=1, centro=53)
        self.cadastro = dict(cpf=CPF, phones=[dict(number=CLIENTE)])
        self.agora = datetime.now(timezone.utc)
        self.chamar = lambda estado, entrada: laura._segunda_via(
            {"segunda_via": estado}, entrada, self.canal,
            dict(telefone=CLIENTE, remetente=REMETENTE), self.agora)
        for contexto in (
            patch.dict(os.environ, {"LACA_CHATBOT_SEGREDO": "teste"}),
            patch.object(laura, "_validar_canal"),
            patch.object(chatbot, "enviar_codigo", side_effect=AssertionError("email")),
            patch.object(chatbot, "obter_sienge", side_effect=self.consultar),
        ):
            contexto.start()
            self.addCleanup(contexto.stop)
        self.inicio, _ = self.chamar(None, "boleto")

    def consultar(self, rota, params=None):
        if rota == "customers":
            self.assertEqual(params["cpf"], CPF)
            return {"results": [{"id": 42}]}
        if rota == "customers/42":
            return self.cadastro
        if rota == "customer-financial-statements":
            self.assertEqual(params, ESCOPO)
            return {"results": [{"billsReceivable": [{"billReceivableId": 1,
                "installments": [{"installmentId": 2, "generatedBillet": True,
                                  "currentBalance": 100}]}]}]}
        if rota == "payment-slip-notification":
            return {"results": [{"urlReport": PDF}]}
        self.fail(rota)

    def test_sem_email(self):
        for cpf in (CPF, "000.000.000-00"):
            escolha, _ = self.chamar(self.inicio, cpf)
            self.assertEqual(escolha["etapa"], "escolha")
            self.assertNotIn(CPF, json.dumps(escolha))
            with patch("zenvia_boleto_pdf.origem_autorizada", return_value=True), \
                 patch("zenvia_boleto_pdf.link_com_nome", return_value="https://example.test/arquivo"):
                _, resposta = self.chamar(escolha, "1")
                self.assertEqual(resposta["type"], "file")

    def test_numero_divergente(self):
        self.cadastro["phones"] = []
        with self.assertRaises(ValueError):
            self.chamar(self.inicio, CPF)

    def test_revalida_antes_do_pdf(self):
        escolha, _ = self.chamar(self.inicio, CPF)
        for campo, valor in [("cpf", "11111111111"), ("phones", [])]:
            with patch.dict(self.cadastro, {campo: valor}), self.assertRaises(ValueError):
                self.chamar(escolha, "1")

    def test_formato_incorreto(self):
        estado = self.inicio
        for _ in range(2):
            estado, _ = self.chamar(estado, "123")
            self.assertEqual(estado["etapa"], "documento")
        with self.assertRaises(ValueError):
            self.chamar(estado, "123")
