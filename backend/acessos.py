"""Autorização por área para as rotas do painel."""
import os
import re
import requests
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

router = APIRouter()
BASE = "/zenvia/cobranca-manual"
CAIXA = BASE + "/laura/atendimentos"
AREAS = {"inicio", "envios", "historico", "atendimento", "chatbot", "admin"}
PUBLICAS = {"/", BASE + "/webhook/respostas", BASE + "/agendamentos/processar",
            BASE + "/pdf/{nome}", "/privacy-policy"}


def supa(path, method="GET", token=None, append_only=False, **kwargs):
    key = os.getenv("SUPABASE_SERVICE_ROLE_KEY")
    url = os.getenv("SUPABASE_URL", "").rstrip("/")
    if not key or not url.startswith("https://"):
        raise HTTPException(503, "Configure o Supabase no servidor.")
    try:
        r = requests.request(method, url + path, headers={
            "apikey": key, "Authorization": "Bearer " + (token or key),
            "Prefer": "return=minimal" if append_only else "resolution=merge-duplicates,return=minimal",
        }, timeout=8, allow_redirects=False, **kwargs)
        if append_only and r.status_code == 409:
            raise HTTPException(409, "O painel mudou. Atualize antes de confirmar.")
        if token and r.status_code in (401, 403):
            raise HTTPException(401, "Sessão inválida.")
        if path == "/rest/v1/laca_assistentes_log" and not 200 <= r.status_code < 300:
            raise HTTPException(503, "Falha no histórico das assistentes. Atualize o painel.")
        if path == "/auth/v1/admin/users" and r.status_code in (422, 400):
            raise HTTPException(409, "Confira o e-mail. Se já existe no Auth, vincule o ID na tabela de equipe.")
        if not 200 <= r.status_code < 300:
            raise HTTPException(503, "Falha ao consultar o cadastro da equipe.")
        return r.json() if r.content else None
    except (requests.RequestException, ValueError):
        raise HTTPException(503, "Serviço de acesso indisponível.")


def areas(path, status):
    if path in (BASE + "/dashboard", BASE + "/dashboard/atividade"):
        return {"inicio"}
    if path.startswith(BASE + "/historico"):
        return {"historico"}
    if path == CAIXA + "/indicadores":
        return {"inicio", "atendimento"}
    if path == CAIXA + "/configuracao":
        return {"chatbot", "atendimento"}
    if path == CAIXA:
        if status == "resolvida":
            return {"chatbot"}
        if status in ("aguardando", "em_atendimento", "encerrada"):
            return {"atendimento"}
        return set()
    if path == CAIXA + "/{identificador}":
        return {"atendimento"}
    if path.startswith(BASE + "/") or path == "/zenvia/previa":
        return {"envios"}
    return {"admin"}


def proteger(request: Request):
    path = request.scope["route"].path
    if path in PUBLICAS or hasattr(request.state, "perfil"):
        return
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, "Entre com seu e-mail.")
    user = supa("/auth/v1/user", token=token)
    if not user.get("email_confirmed_at"):
        raise HTTPException(403, "Confirme seu e-mail.")
    rows = supa("/rest/v1/laca_equipe", params={"id": "eq." + user["id"]})
    if not rows or rows[0]["email"].lower() != user["email"].lower() or not rows[0]["permissoes"]:
        raise HTTPException(403, "Solicite acesso ao administrador.")
    perfil = request.state.perfil = rows[0]
    permissoes = set(perfil["permissoes"])
    if path != "/equipe/eu" and "admin" not in permissoes and not permissoes.intersection(
        areas(path, request.query_params.get("status"))
    ):
        raise HTTPException(403, "Acesso restrito.")


@router.get("/equipe/eu")
def eu(request: Request):
    return request.state.perfil


@router.get("/equipe")
def equipe():
    return supa("/rest/v1/laca_equipe", params={"order": "email.asc"})


class Cadastro(BaseModel):
    email: str
    permissoes: list[str]


@router.post("/equipe")
def salvar(dados: Cadastro, request: Request):
    email = dados.email.strip().lower()
    if len(email) > 254 or not re.fullmatch(r"[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}", email):
        raise HTTPException(422, "Confira o e-mail.")
    if email == request.state.perfil["email"].lower() or set(dados.permissoes) - AREAS:
        raise HTTPException(403, "Não é possível alterar esse acesso.")
    rows = supa("/rest/v1/laca_equipe", params={"email": "eq." + email})
    if not rows and not dados.permissoes:
        raise HTTPException(422, "Escolha ao menos uma área.")
    user = rows[0] if rows else supa("/auth/v1/admin/users", "POST", json={"email": email})
    supa("/rest/v1/laca_equipe", "POST", json={
        "id": user["id"], "email": email, "permissoes": sorted(set(dados.permissoes))
    })
    return {"ok": True}
