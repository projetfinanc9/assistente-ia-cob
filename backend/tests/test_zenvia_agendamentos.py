import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from fastapi import HTTPException

import zenvia_boleto_pdf as pdf
import zenvia_envios as envios


class TestAgendamentos(unittest.TestCase):
    def setUp(self):
        self.db = MagicMock()
        self.modelo = envios.Modelo(id="lembrete", nome="Lembrete", boleto_dias=3)
        self.hora = datetime.now(timezone.utc) + timedelta(days=1)
        self.vencimento = self.hora.astimezone(envios.FUSO_COBRANCA).date() + timedelta(days=3)
        self.lote = envios.Agendamento(
            id=uuid4(), centro_custo=135, inicio=self.vencimento, fim=self.vencimento,
            remetente="laca", modelo=self.modelo.id, agendado_em=self.hora,
            clientes=[{"id": "9", "versao": "a" * 64, "boleto": {"titulo": "465", "parcela": "2"}}],
        )

    def test_agenda_sem_consultar_sienge_e_retorna_o_mesmo_lote(self):
        consulta = self.db.table.return_value
        registro = {"agendado_em": self.hora.isoformat(), "status": "pendente",
                    "instancia": "teste", "lote": self.lote.model_dump(mode="json", exclude={"agendado_em"})}
        consulta.select.return_value.eq.return_value.execute.side_effect = [
            MagicMock(data=[]), MagicMock(data=[registro]), MagicMock(data=[registro]),
        ]
        with patch.object(envios, "contexto_envio", return_value=(self.db, self.modelo, "token")), \
             patch.object(envios, "agendamento_habilitado", return_value=True), \
             patch.object(envios, "instancia_sienge", return_value="teste"), \
             patch.object(envios, "verificar_chave_envio"), \
             patch.object(envios, "consultar_clientes_do_lote") as sienge:
            request = MagicMock()
            request.state.perfil = {"email":"operador@example.org"}
            self.assertEqual(envios.agendar(self.lote, request=request)["status"], "pendente")
            self.assertEqual(consulta.upsert.call_args.args[0]["criado_por"], "operador@example.org")
            self.assertEqual(envios.agendar(self.lote)["id"], str(self.lote.id))
            sienge.assert_not_called()
        consulta.upsert.assert_called_once()
        self.assertTrue(consulta.upsert.call_args.kwargs["ignore_duplicates"])

    def test_agendamento_rejeita_periodo_sem_o_dia_de_vencimento(self):
        self.lote.fim = self.vencimento + timedelta(days=1)
        self.lote.inicio = self.lote.fim
        with patch.object(envios, "contexto_envio", return_value=(self.db, self.modelo, "token")), \
             patch.object(envios, "agendamento_habilitado", return_value=True), \
             patch.object(envios, "verificar_chave_envio"):
            with self.assertRaises(HTTPException) as erro:
                envios.agendar(self.lote)
        self.assertEqual(erro.exception.status_code, 422)
        self.db.table.assert_not_called()

    def test_agendamento_expira_em_dia_diferente_sem_enviar(self):
        item = {"id": str(self.lote.id), "agendado_em": self.hora.isoformat(),
                "instancia": "teste", "lote": self.lote.model_dump(mode="json", exclude={"agendado_em"})}
        with patch.object(envios, "enviar_lote") as envio:
            envios.executar_agendamento(self.db, item)
        envio.assert_not_called()
        self.db.table.return_value.update.assert_called_once_with({"status": "expirado"})

    def test_agendamento_do_dia_reutiliza_rotina_de_envio(self):
        agora = datetime.now(timezone.utc)
        item = {"id": str(self.lote.id), "agendado_em": agora.isoformat(),
                "instancia": "teste", "lote": self.lote.model_dump(mode="json", exclude={"agendado_em"})}
        with patch.object(envios, "instancia_sienge", return_value="teste"), \
             patch.object(envios, "contexto_envio", return_value=(self.db, self.modelo, "token")), \
             patch.object(envios, "enviar_lote", return_value={"resultados": [{"status": "incerto"}]}) as envio:
            envios.executar_agendamento(self.db, item)
        self.assertEqual(envio.call_args.args[4], agora.astimezone(envios.FUSO_COBRANCA).date().isoformat())
        self.assertEqual(self.db.table.return_value.update.call_args.args[0]["status"], "conferir")


class TestNomeBoleto(unittest.TestCase):
    destino = "https://pdf.example.test/relatorio.pdf?token=original"

    @patch.dict(os.environ, {"ZENVIA_PDF_KEY": "k" * 40, "ZENVIA_PDF_HOSTS": "pdf.example.test",
                             "RENDER_EXTERNAL_URL": "https://app.example.test"}, clear=True)
    def test_documento_tem_nome_proprio_e_a_origem_fica_cifrada(self):
        url = pdf.link_com_nome(self.destino, "465", "2")
        self.assertTrue(urlsplit(url).path.endswith("/boleto_465_2.pdf"))
        self.assertNotIn(self.destino, url)
        ticket = parse_qs(urlsplit(url).query)["ticket"][0]
        with patch.object(pdf.requests, "get") as buscar:
            origem = buscar.return_value.__enter__.return_value
            origem.status_code = 200
            origem.iter_content.return_value = [b"%PDF-1.5", b" conteudo ficticio"]
            resposta = pdf.entregar_boleto("boleto_465_2.pdf", ticket)
        self.assertEqual(resposta.headers["content-disposition"], 'attachment; filename="boleto_465_2.pdf"')
        self.assertFalse(buscar.call_args.kwargs["allow_redirects"])
        with self.assertRaises(HTTPException) as erro:
            pdf.entregar_boleto("boleto_465_3.pdf", ticket)
        self.assertEqual(erro.exception.status_code, 404)

    @patch.dict(os.environ, {"ZENVIA_PDF_KEY": "k" * 40, "ZENVIA_PDF_HOSTS": "outra.example.test",
                             "RENDER_EXTERNAL_URL": "https://app.example.test"}, clear=True)
    def test_origem_desconhecida_preserva_link_existente(self):
        self.assertEqual(pdf.link_com_nome(self.destino, "465", "2"), self.destino)
