import json
import os
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

import laura_atendimento as laura
import zenvia_chatbot as bot
import zenvia_piloto as piloto


class Negociacao(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("bloqueios.ativos", return_value=[]))
        self.canal = dict(modo="laura_multi", empresa=7, empreendimento=5, centro=5)
        self.estado = {}
        self.dados = [{"id": "3", "nome": "Teste", "parcelas": [
            {"vencimento": "2026-01-01", "saldo": "10.01"},
            {"vencimento": "2026-01-02", "saldo": "1200.09"},
            {"vencimento": "2026-01-05", "saldo": "200.00"},
            {"vencimento": "2026-01-06", "saldo": "300.00"},
        ]}, {"id": "4", "nome": "Outra pessoa", "parcelas": []}]
        self.enviar = self.enterContext(patch.object(bot, "responder", return_value=True))
        self.consulta = self.enterContext(patch.object(piloto, "listar_clientes_inadimplencia", return_value=self.dados))
        self.titular = self.enterContext(patch.object(bot, "confirmar_titular", return_value=(3, {})))
        self.enterContext(patch.object(laura, "_validar_canal", return_value="Flores"))
        self.enterContext(patch.object(bot, "agora_utc", return_value=datetime(2026,1,5,12,tzinfo=timezone.utc)))
        self.enterContext(patch.object(bot, "configuracao", return_value=self.canal))
        self.enterContext(patch.dict(os.environ, {"LACA_LAURA_SEGUNDA_VIA": "1"}))

    def msg(self, entrada):
        self.estado = laura.tratar_conversa(self.estado, "empresa", "fone", "evento", entrada, self.canal)
        return self.estado["atendimento"]

    def iniciar(self):
        self.msg("RENEGOCIAÇÃO")
        return self.msg("000.000.000-00")

    def test_bloqueio_transfere_sem_expor_motivo(self):
        with patch("bloqueios.restrito", return_value=True):
            a = self.msg("renegociar")
            self.assertEqual(a["status"], "aguardando")
            self.assertTrue(a["chamado_id"])
            self.enviar.assert_not_called()
            self.titular.assert_not_called()

    def test_fluxo(self):
        a = self.iniciar()
        self.titular.assert_called_once_with("00000000000", "fone")
        self.consulta.assert_called_once_with(7, 5)
        self.assertNotIn("000.000", json.dumps(a))
        self.assertEqual(a["negociacao"]["total"], "R$ 1.210,10")
        self.assertEqual(len(a["negociacao"]["parcelas"]), 2)
        self.msg("500 de entrada e 5 vezes")
        self.msg("30/01/2026")
        self.msg("corrigir")
        self.msg("À vista")
        self.msg("amanhã")
        a = self.msg("Sim!")
        self.assertEqual(a["status"], "aguardando")
        self.assertEqual(a["negociacao"]["proposta"], "À vista")
        self.assertTrue(a["negociacao"]["confirmada"])
        self.assertNotIn("negociacao", self.estado)
        self.enviar.reset_mock()
        self.assertEqual(self.msg("Oi")["chamado_id"], a["chamado_id"])
        self.enviar.assert_not_called()

    def test_sem_identificacao(self):
        self.titular.return_value = None
        a = self.iniciar()
        self.consulta.assert_not_called()
        self.assertEqual(a["status"], "aguardando")
        self.assertNotIn("negociacao", a)

    def test_sem_atraso(self):
        self.consulta.return_value = []
        self.assertEqual(self.iniciar()["status"], "aguardando")

    def test_erro(self):
        self.consulta.side_effect = ValueError("privado")
        a = self.iniciar()
        self.assertEqual(a["status"], "aguardando")
        self.assertNotIn("privado", json.dumps(a))

    def test_cancelar(self):
        self.iniciar()
        self.assertEqual(self.msg("cancelar")["status"], "resolvida")

    def test_atendente(self):
        self.msg("Quero renegociar")
        self.assertEqual(self.msg("atendente")["status"], "aguardando")
        self.consulta.assert_not_called()

    def test_entrega_falhou(self):
        self.enviar.return_value = False
        self.assertEqual(self.msg("Renegociar")["status"], "aguardando")
        self.assertNotIn("negociacao", self.estado)
