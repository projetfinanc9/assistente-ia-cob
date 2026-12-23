import os
import unittest
from unittest.mock import patch
from fastapi import Response
import laura_atendimento as caixa
import laura_canais as canais
import zenvia_chatbot as bot


class Assistentes(unittest.TestCase):
    def test_canais(self):
        self.enterContext(patch("bloqueios.ativos", return_value=[]))
        for codigo, nome in [(53, "Flor"), (86, "Rosa"), (135, "Flora")]:
            empreendimento, numero = canais.VINCULOS_EMPREENDIMENTOS[codigo]
            canal = dict(modo="laura_multi", empresa=1, centro=codigo, empreendimento=codigo)
            with patch.dict(os.environ, {"LACA_LAURA_SEGUNDA_VIA": "1", "LACA_CHATBOT_SEGREDO": "teste"}), \
                    patch.object(bot, "configuracao", return_value=canal), \
                    patch.object(caixa, "_validar_canal", return_value=empreendimento), \
                    patch.object(bot, "responder", return_value=True) as enviar:
                for entrada in ("Oi", "BOLETO", "Renegociar"):
                    a = caixa.tratar_conversa({}, numero, "teste", "evento", entrada, canal)["atendimento"]
                    fala = enviar.call_args.args[-1]["text"]
                    self.assertIn(f"Sou a {nome}, assistente virtual da {empreendimento}.", fala)
                    self.assertEqual(fala.count("Sou a "), 1)
                    self.assertEqual(a["mensagens"][-1]["autor"], nome)
                    self.assertEqual(a["assistente"], nome)
                    self.assertNotIn("Laura", fala)
                    self.assertEqual(a["status"], "laura")
                    if entrada != "Oi":
                        self.assertIn("CPF", fala)
            self.assertFalse(canais.identidade(canal, "outro"))

    def test_liberdade_sem_numero(self):
        dados = caixa.configuracao_caixa(Response())["assistentes"]
        self.assertIn(dict(nome="Aurora", empreendimento="Quinta da Liberdade", com_numero=False), dados)
        self.assertFalse(canais.identidade(dict(modo="laura_multi", centro=87, empreendimento=87), ""))
