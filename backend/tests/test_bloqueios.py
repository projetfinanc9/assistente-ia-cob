import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from fastapi import HTTPException
import bloqueios as b
from acessos import areas


class Bloqueios(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {"LACA_CHATBOT_SEGREDO":"a"*32}))
        self.admin = SimpleNamespace(state=SimpleNamespace(perfil={"email":"adm@example.test","permissoes":["admin"]}))
        self.cadastro = {"name":"Titular", "id":42, "cpf":"000.000.000-00",
                         "phones":[{"number":"(91) 99999-0000"}]}
        self.alteracao = b.Alteracao(cliente=42,ativo=True,revisao=0,motivo="Processo judicial",observacao="")
        with patch.object(b,"cadastro",return_value=self.cadastro), patch.object(b,"supa",return_value=[]) as banco:
            b.alterar(self.alteracao,self.admin)
            self.row = banco.call_args.kwargs["json"]
        self.enterContext(patch.object(b,"ativos",return_value=[self.row]))

    def test_codigo_e_documento_independentes_do_telefone(self):
        self.assertTrue(b.restrito("42","5511999991111"))
        self.assertTrue(b.restrito(777,"5511999991111","00000000000"))
        self.assertTrue(b.restrito(numero="5591999990000"))
        self.assertFalse(b.restrito(12,"5511999991111","12345678901"))
        self.assertNotIn("00000000000",str(self.row))
        self.assertNotIn("999990000",str(self.row))

    def test_documento_em_segundo_cadastro(self):
        with patch.object(b,"cadastro",return_value=self.cadastro):
            self.assertTrue(b.restrito(777,"5511999991111"))

    def test_indisponivel(self):
        with patch.object(b,"ativos",side_effect=HTTPException(503)):
            self.assertTrue(b.restrito(777,"5511999991111"))

    def test_autorizacao(self):
        for rota in ("","/buscar","/total"):
            self.assertEqual(areas("/bloqueios"+rota,None),{"admin"})
        self.admin.state.perfil["permissoes"]=["envios"]
        with self.assertRaises(HTTPException) as erro:
            b.alterar(self.alteracao,self.admin)
        self.assertEqual(erro.exception.status_code,403)

    def test_liberacao_com_historico(self):
        a = self.alteracao.model_copy(update={"ativo":False,"observacao":"Liberado pela direção"})
        with patch.object(b,"supa",return_value=[self.row]) as banco:
            with self.assertRaises(HTTPException) as erro:
                b.alterar(a,self.admin)
            self.assertEqual(erro.exception.status_code,409)
            a.revisao=1
            b.alterar(a,self.admin)
            liberado=banco.call_args.kwargs["json"]
            self.assertFalse(liberado["ativo"])
            self.assertEqual(liberado["revisao"],2)
            self.assertTrue(banco.call_args.kwargs["append_only"])


class ListaBloqueios(unittest.TestCase):
    def test_ambas_as_listas_sem_expor_motivos(self):
        from datetime import date
        from fastapi import Response
        import zenvia_piloto as z
        clientes = [{"id": "398"}, {"id": "3980"}]
        with patch.object(b, "ativos", return_value=[{"cliente":398,"motivo":"interno"}]), \
             patch.object(z, "listar_clientes_cobranca", return_value=clientes), \
             patch.object(z, "listar_clientes_inadimplencia", return_value=clientes):
            for lista in (z.clientes_cobranca(Response(), 53, date.today(), date.today()),
                          z.clientes_inadimplencia(Response(), 1, 86)):
                self.assertEqual(lista, [{"id":"398","bloqueado":True},{"id":"3980","bloqueado":False}])

    def test_falha_impede_selecao(self):
        from zenvia_piloto import marcar_bloqueios
        with patch.object(b,"ativos",side_effect=HTTPException(503)), self.assertRaises(HTTPException):
            marcar_bloqueios([{"id":"398"}])
