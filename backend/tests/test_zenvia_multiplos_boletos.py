import unittest
from datetime import date, datetime, timedelta, timezone
from unittest.mock import MagicMock, patch
from uuid import uuid4

from fastapi import HTTPException, Response

import zenvia_envios as envios


class MultiplosBoletosTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("bloqueios.ativos", return_value=[]))
        self.parcelas = [
            {"titulo": "465", "parcela": "2", "vencimento": "2026-12-05", "saldo": "100.00"},
            {"titulo": "812", "parcela": "4", "vencimento": "2026-12-05", "saldo": "150.00"},
        ]
        self.cliente = {"id": "481", "versao": "a" * 64, "nome": "Cliente teste",
                        "saldo": "250.00", "parcelas": self.parcelas}
        self.modelo = envios.Modelo(id="id-modelo", nome="Lembrete", boleto_dias=3,
                                    campos={"nome": "cliente", "valor": "saldo"})
        self.lote = envios.Lote(
            id=uuid4(), centro_custo=135, inicio=date(2026, 12, 5), fim=date(2026, 12, 5),
            remetente="numero", modelo=self.modelo.id,
            clientes=[{**self.cliente, "boletos": self.parcelas}],
        )
        self.catalogo = envios.Catalogo(remetentes=[
            envios.Remetente(id=self.lote.remetente, nome="Teste", modelos=[self.modelo]),
        ])

    def test_bloqueio_geral_antes_de_preparar_ou_enviar(self):
        db = MagicMock()
        db.table().select().eq().eq().execute().data = []
        with patch.object(envios, "consultar_clientes_do_lote", return_value={"481": self.cliente}), \
             patch.object(envios, "consultar_texto_template", return_value=None), \
             patch.object(envios, "telefone_sienge", return_value="5591999999999"), \
             patch.object(envios, "preparar_boleto") as pdf, \
             patch.object(envios, "enviar_template") as enviar, \
             patch("bloqueios.restrito", return_value=True):
            for centro, agendado in [(53, False), (135, True)]:
                lote = self.lote.model_copy(update={"centro_custo": centro})
                resultados = envios.enviar_lote(db, lote, self.modelo, "token", "2026-12-02",
                                                agendado=agendado)["resultados"]
                self.assertEqual([x["status"] for x in resultados], ["ignorado", "ignorado"])
            enviar.assert_not_called()
            pdf.assert_not_called()
            db.table().insert.assert_not_called()

    def test_bloqueio_inserido_durante_preparacao(self):
        db = MagicMock()
        db.table().select().eq().eq().execute().data = []
        with patch.object(envios, "consultar_clientes_do_lote", return_value={"481": self.cliente}), \
             patch.object(envios, "consultar_texto_template", return_value=None), \
             patch.object(envios, "telefone_sienge", return_value="5591999999999"), \
             patch.object(envios, "preparar_boleto", return_value=(self.parcelas[0],"https://example.test/test.pdf")), \
             patch.object(envios, "enviar_template") as enviar, \
             patch("bloqueios.restrito", side_effect=[False,True,True]):
            resultados = envios.enviar_lote(db, self.lote, self.modelo, "token", "2026-12-02")["resultados"]
            self.assertEqual([x["status"] for x in resultados], ["recusado","ignorado"])
            enviar.assert_not_called()

    def test_envia_dois_boletos_com_valores_e_reservas_distintas(self):
        db = MagicMock()
        tabela = db.table.return_value
        tabela.select.return_value.eq.return_value.eq.return_value.execute.return_value.data = []

        def pdf(destino, cliente, dias, dia):
            parcela = envios.selecionar_parcela_boleto(destino, cliente, dias, dia)
            return parcela, f"https://pdf.example.test/boleto_{parcela['titulo']}.pdf"

        with patch.object(envios, "consultar_clientes_do_lote", return_value={"481": self.cliente}) as consultar, \
             patch.object(envios, "consultar_texto_template", return_value=None), \
             patch.object(envios, "telefone_sienge", return_value="5591999999999") as telefone, \
             patch.object(envios, "preparar_boleto", side_effect=pdf), \
             patch.object(envios, "enviar_template", side_effect=["msg-1", "msg-2"]) as enviar:
            resultados = envios.enviar_lote(db, self.lote, self.modelo, "token", "2026-12-02")["resultados"]
        self.assertEqual([x["boleto"]["titulo"] for x in resultados], ["465", "812"])
        self.assertEqual([x["status"] for x in resultados], ["aceito", "aceito"])
        self.assertEqual([c.args[-1]["valor"] for c in enviar.call_args_list], ["R$ 100,00", "R$ 150,00"])
        self.assertEqual(len({c.args[0]["lote_id"] for c in tabela.insert.call_args_list}), 2)
        self.assertEqual(len({c.args[0]["versao"] for c in tabela.insert.call_args_list}), 2)
        telefone.assert_called_once_with("481")
        consultar.assert_called_once_with(self.lote)

    def test_retentativa_preserva_identidade_de_cada_parcela(self):
        primeiro, segundo = [lote.id for lote, _, _ in envios.destinos_por_parcela(self.lote)]
        destino = self.lote.clientes[0]
        parcial = self.lote.model_copy(update={"clientes": [destino.model_copy(update={"boletos": [destino.boletos[1]]})]})
        self.assertEqual([lote.id for lote, _, _ in envios.destinos_por_parcela(parcial)], [segundo])
        self.assertNotEqual(primeiro, segundo)

    def test_rejeita_parcela_repetida(self):
        destino = self.lote.clientes[0]
        destino.boletos.append(destino.boletos[0])
        with self.assertRaises(HTTPException) as erro:
            envios.selecionar_modelo(self.lote, self.catalogo)
        self.assertEqual(erro.exception.status_code, 422)

    def test_valida_cada_boleto_separadamente(self):
        with patch.object(envios, "ler_catalogo", return_value=self.catalogo), \
             patch.object(envios, "consultar_clientes_do_lote", return_value={"481": self.cliente}), \
             patch.object(envios, "preparar_boleto", side_effect=[None, envios.BoletoIndisponivel("Sem PDF")]):
            resultados = envios.validar_boletos(self.lote, Response())["resultados"]
        self.assertEqual([(x["boleto"]["titulo"], x["status"]) for x in resultados],
                         [("465", "disponivel"), ("812", "ignorado")])

    def test_agenda_os_dois_boletos_sem_chamar_sienge_ou_zenvia(self):
        horario = datetime.now(timezone.utc) + timedelta(days=1)
        vencimento = horario.astimezone(envios.FUSO_COBRANCA).date() + timedelta(days=3)
        lote = envios.Agendamento(**{
            **self.lote.model_dump(), "inicio": vencimento, "fim": vencimento, "agendado_em": horario,
        })
        db = MagicMock()
        tabela = db.table.return_value
        dados = {"lote": lote.model_dump(mode="json", exclude={"agendado_em"}),
                 "instancia": "teste", "status": "pendente", "agendado_em": horario.isoformat()}
        tabela.select.return_value.eq.return_value.execute.side_effect = [
            MagicMock(data=[]), MagicMock(data=[dados]),
        ]
        with patch.object(envios, "agendamento_habilitado", return_value=True), \
             patch.object(envios, "verificar_chave_envio"), \
             patch.object(envios, "contexto_envio", return_value=(db, self.modelo, "token")), \
             patch.object(envios, "instancia_sienge", return_value="teste"), \
             patch.object(envios, "consultar_clientes_do_lote") as consultar, \
             patch.object(envios, "enviar_template") as enviar:
            self.assertEqual(envios.agendar(lote)["status"], "pendente")
        gravado = tabela.upsert.call_args.args[0]
        self.assertEqual(gravado["quantidade"], 2)
        self.assertEqual(len(gravado["lote"]["clientes"][0]["boletos"]), 2)
        consultar.assert_not_called()
        enviar.assert_not_called()

    def test_envio_antigo_mantem_lote_original(self):
        destino = self.lote.clientes[0]
        destino.boleto, destino.boletos = destino.boletos[0], None
        (lote, item, identificacao), = envios.destinos_por_parcela(self.lote)
        self.assertEqual((lote.id, item.boleto.titulo, identificacao), (self.lote.id, "465", {}))
