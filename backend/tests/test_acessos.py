from unittest import TestCase
from unittest.mock import patch
from fastapi import FastAPI, Depends
from fastapi.testclient import TestClient
from acessos import proteger, router, CAIXA
from laura_atendimento import tratar_conversa


class TestAcesso(TestCase):
    def setUp(self):
        app = FastAPI(dependencies=[Depends(proteger)])
        app.include_router(router)
        app.get(CAIXA)(lambda: {})
        app.post(CAIXA + "/{identificador}")(lambda: {})
        self.client = TestClient(app)
        self.client.headers["Authorization"] = "Bearer teste"

    def perfil(self, permissoes):
        usuario = {"email":"teste@example.org", "id":"1", "email_confirmed_at":"ontem"}
        return patch("acessos.supa", side_effect=[usuario,[{**usuario, "permissoes":permissoes}]])

    def test_sem_sessao(self):
        self.client.headers.clear()
        self.assertEqual(self.client.get("/equipe").status_code,401)

    def test_suspenso(self):
        with self.perfil([]):
            self.assertEqual(self.client.get("/equipe/eu").status_code,403)

    def test_atendente(self):
        for path, code in [("/equipe",403),(CAIXA+"?status=aguardando",200),
                           (CAIXA+"?status=resolvida",403),(CAIXA,403)]:
            with self.perfil(["atendimento"]):
                self.assertEqual(self.client.get(path).status_code,code)

    def test_chatbot(self):
        with self.perfil(["chatbot"]):
            self.assertEqual(self.client.get(CAIXA+"?status=resolvida").status_code,200)
        with self.perfil(["chatbot"]):
            self.assertEqual(self.client.post(CAIXA+"/1").status_code,403)

    def test_sem_escalacao(self):
        with self.perfil(["atendimento"]):
            self.assertEqual(self.client.post("/equipe",json={"email":"a@example.org","permissoes":["admin"]}).status_code,403)

    def test_indicadores(self):
        for area, status in [("atendimento",200),("inicio",200),("envios",403)]:
            app = FastAPI(dependencies=[Depends(proteger)])
            app.get(CAIXA+"/indicadores")(lambda: {})
            with self.perfil([area]):
                res = TestClient(app).get(CAIXA+"/indicadores", headers={"Authorization":"Bearer teste"})
                self.assertEqual(res.status_code,status)

    def test_encaminhamento(self):
        self.enterContext(patch("bloqueios.ativos", return_value=[]))
        canal = {"empresa":58,"ia":False}
        def tratar(estado, pergunta):
            return tratar_conversa(estado,"1","2","3",pergunta,canal)
        with patch("zenvia_chatbot.configuracao",return_value=canal), patch("zenvia_chatbot.responder",return_value=True) as enviar:
            estado = tratar({}, "Quanto devo?")
            self.assertEqual(estado["atendimento"]["status"],"resolvida")
            estado = tratar(estado, "Quero um acordo")
            self.assertEqual(estado["atendimento"]["status"],"aguardando")
            self.assertEqual(len(estado["atendimento"]["mensagens"]),2)
            chamado = estado["atendimento"]["chamado_id"]
            transferencia = estado["atendimento"]["transferido_em"]
            tratar(estado,"Quando vence?")
            self.assertEqual(estado["atendimento"]["chamado_id"], chamado)
            self.assertEqual(estado["atendimento"]["transferido_em"], transferencia)
            self.assertEqual(enviar.call_count,2)
            enviar.return_value=False
            self.assertEqual(tratar({},"Quanto devo?")["atendimento"]["status"],"aguardando")
