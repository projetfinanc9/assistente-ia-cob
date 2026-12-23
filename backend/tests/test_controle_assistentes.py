import json
import os
import unittest
from unittest.mock import Mock, patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

import controle_assistentes as ctrl
import zenvia_chatbot as bot


class Controle(unittest.TestCase):
    def setUp(self):
        self.numero, self.outro = list(ctrl.NUMEROS)[:2]
        self.piloto = "5591000000001"
        self.cliente = "5591000000002"
        canais = {n: dict(ativo=True, piloto=self.piloto, empresa=i, centro=i, empreendimento=i)
                  for n, i in ctrl.NUMEROS.items()}
        env = patch.dict(os.environ, dict(LACA_LAURA_ATIVA="1", LACA_LAURA_CAIXA_ATIVA="1",
            LACA_LAURA_CANAIS=json.dumps(canais), ZENVIA_API_TOKEN="fake", ZENVIA_WEBHOOK_KEY="fake",
            LACA_LAURA_SEGUNDA_VIA="1", LACA_CHATBOT_SEGREDO="x"*32), clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.rows = []
        def banco(path, method="GET", **kw):
            if method == "POST":
                self.assertTrue(kw["append_only"])
                self.rows.insert(0, kw["json"])
            else:
                return self.rows
        mock = patch.object(ctrl, "supa", side_effect=banco)
        self.banco = mock.start()
        self.addCleanup(mock.stop)
        self.perfil = dict(email="admin@example.test", permissoes=["admin"])
        app = FastAPI()
        @app.middleware("http")
        async def perfil(request, call_next):
            request.state.perfil = self.perfil
            return await call_next(request)
        app.include_router(ctrl.router)
        self.http = TestClient(app)

    def mudar(self, alvo=53, modo="producao", **kw):
        dados = dict(alvo=alvo, modo=modo, revisao=len(self.rows), confirmar=True)
        return self.http.post("/assistentes", json={**dados, **kw}).status_code

    def test_piloto_e_liberdade(self):
        canais = self.http.get("/assistentes").json()["canais"]
        self.assertEqual(sum(c["modo"] == "teste" for c in canais), 3)
        self.assertEqual(self.mudar(87), 409)
        self.assertTrue(bot.configuracao(self.numero, self.piloto))
        self.assertIsNone(bot.configuracao(self.numero, self.cliente))

    @patch("laura_atendimento._validar_canal")
    def test_isolamento_historico_e_parada(self, validar):
        self.assertEqual(self.mudar(), 200)
        validar.assert_called_once()
        self.assertTrue(bot.configuracao(self.numero, self.cliente))
        self.assertIsNone(bot.configuracao(self.outro, self.cliente))
        self.assertEqual(self.mudar(0, "desativado"), 200)
        for n in ctrl.NUMEROS:
            self.assertIsNone(bot.configuracao(n, self.piloto))
        self.assertEqual(self.mudar(86, "teste"), 200)
        self.assertTrue(bot.configuracao(self.outro, self.piloto))
        self.assertIsNone(bot.configuracao(self.numero, self.cliente))
        self.assertEqual(self.rows[0]["autor"], self.perfil["email"])
        self.assertEqual(len(self.rows), 3)

    def test_chamado_humano_continua(self):
        self.assertEqual(self.mudar(0, "desativado"), 200)
        db, tarefas = Mock(), Mock()
        consulta = db.table().select().eq().limit().execute()
        for status, resultado in [("laura", False), ("em_atendimento", True)]:
            consulta.data = [{"estado":{"atendimento":{"status":status}}}]
            self.assertEqual(bot.encaminhar_chatbot(db, tarefas, self.numero, self.cliente,
                "id", bot.agora_utc(), "oi"), resultado)
        tarefas.add_task.assert_called_once()

    def test_admin(self):
        self.perfil["permissoes"] = ["envios"]
        self.assertEqual(self.http.get("/assistentes").status_code, 403)
        self.assertEqual(self.mudar(), 403)
        self.banco.assert_not_called()

    def test_conflito_e_confirmacao(self):
        self.assertEqual(self.mudar(revisao=2), 409)
        self.assertEqual(self.mudar(confirmar=False), 422)
        self.assertEqual(self.mudar(0), 422)
        self.assertFalse(self.rows)

    def test_indisponibilidade_nao_libera(self):
        self.banco.side_effect = HTTPException(503)
        self.assertIsNone(bot.configuracao(self.numero, self.piloto))

    @patch("laura_atendimento._validar_canal", side_effect=ValueError)
    def test_empresa_incorreta(self, validar):
        self.assertEqual(self.mudar(), 409)
        self.assertFalse(self.rows)
