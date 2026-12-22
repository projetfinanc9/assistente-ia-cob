"""Entrega à Zenvia uma segunda via com nome de arquivo próprio."""

from base64 import urlsafe_b64encode
from hashlib import sha256
from pathlib import Path
from tempfile import gettempdir
from threading import Timer
from time import time
from uuid import uuid4
import os
import re
from urllib.parse import urlsplit

from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, HTTPException, Response
import requests


router = APIRouter()
ROTA = "/zenvia/cobranca-manual/pdf"
NOME_BOLETO = re.compile(r"boleto_[1-9][0-9]{0,19}_[1-9][0-9]{0,19}\.pdf")
VALIDADE_SEGUNDOS = 30 * 60
LIMITE_PDF = 5 * 1024 * 1024


def criptografia() -> Fernet | None:
    chave = os.getenv("ZENVIA_PDF_KEY", "")
    return Fernet(urlsafe_b64encode(sha256(chave.encode()).digest())) if len(chave) >= 32 else None


def origem_autorizada(link: str) -> bool:
    origens = {host.strip().casefold() for host in os.getenv("ZENVIA_PDF_HOSTS", "").split(",")}
    try:
        partes = urlsplit(link)
        return bool(
            partes.scheme == "https" and partes.hostname and partes.hostname in origens
            and partes.username is None and partes.port in (None, 443) and not partes.fragment
        )
    except ValueError:
        return False


def link_com_nome(link: str, titulo: str, parcela: str) -> str:
    cifra = criptografia()
    base = os.getenv("RENDER_EXTERNAL_URL", "").rstrip("/")
    if not cifra or not base or not origem_autorizada(link):
        return link

    partes = urlsplit(base)
    if partes.scheme != "https" or not partes.hostname or partes.username is not None or partes.path or partes.query or partes.fragment:
        return link

    nome = f"boleto_{titulo}_{parcela}.pdf"
    token = cifra.encrypt(f"{nome}\n{link}".encode()).decode()
    return f"{base}{ROTA}/{nome}?ticket={token}"


# Arquivos avulsos da Central. O link não contém o nome do cliente.
TTL_ANEXO = 600


def _pasta():
    pasta = Path(gettempdir()) / "laca-pdf-atendimento"
    pasta.mkdir(mode=0o700, exist_ok=True)
    return pasta


def _cifra_anexo():
    segredo = os.getenv("LACA_CHATBOT_SEGREDO", "")
    if len(segredo) < 32:
        raise HTTPException(503, "Anexos indisponíveis neste canal.")
    return Fernet(urlsafe_b64encode(sha256(b"anexo-v1:" + segredo.encode()).digest()))


def publicar_anexo(pdf: bytes):
    base = os.getenv("RENDER_EXTERNAL_URL", "").rstrip("/")
    if not re.fullmatch(r"https://[a-zA-Z0-9.-]+", base):
        raise HTTPException(503, "Endereço do serviço de anexos indisponível.")
    cifra = _cifra_anexo()
    codigo = uuid4().hex
    ticket = cifra.encrypt(codigo.encode()).decode()
    try:
        pasta = _pasta()
        # Remove sobras de processos interrompidos antes do temporizador.
        for antigo in pasta.glob("*.bin"):
            try:
                if antigo.stat().st_mtime < time() - TTL_ANEXO:
                    antigo.unlink(missing_ok=True)
            except FileNotFoundError:
                continue
        arquivo = pasta / (codigo + ".bin")
        with arquivo.open("xb") as saida:
            saida.write(cifra.encrypt(pdf))
        limpeza = Timer(TTL_ANEXO, arquivo.unlink, kwargs={"missing_ok": True})
        limpeza.daemon = True
        limpeza.start()
    except OSError:
        raise HTTPException(503, "Não foi possível preparar o PDF.") from None
    return f"{base}{ROTA}/documento.pdf?ticket={ticket}"


def _anexo(ticket: str):
    try:
        cifra = _cifra_anexo()
        codigo = cifra.decrypt(ticket.encode(), ttl=TTL_ANEXO).decode()
        if not re.fullmatch("[a-f0-9]{32}", codigo):
            raise ValueError()
        dados = cifra.decrypt((_pasta() / (codigo + ".bin")).read_bytes(), ttl=TTL_ANEXO)
    except (InvalidToken, ValueError, OSError):
        raise HTTPException(404, "Documento indisponível.") from None
    return Response(dados, media_type="application/pdf", headers={
        "Content-Disposition": 'attachment; filename="documento.pdf"',
        "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
    })


@router.get("/pdf/{nome}", include_in_schema=False)
def entregar_boleto(nome: str, ticket: str):
    if nome == "documento.pdf" and len(ticket) <= 512:
        return _anexo(ticket)
    cifra = criptografia()
    if not cifra or not NOME_BOLETO.fullmatch(nome) or len(ticket) > 8192:
        raise HTTPException(404, "Boleto indisponível.")
    try:
        arquivo, link = cifra.decrypt(ticket.encode(), ttl=VALIDADE_SEGUNDOS).decode().split("\n", 1)
        if nome != arquivo or not origem_autorizada(link):
            raise ValueError("Boleto inválido")
    except (InvalidToken, ValueError):
        raise HTTPException(404, "Boleto indisponível.") from None

    try:
        with requests.get(link, timeout=(5, 12), stream=True, allow_redirects=False) as origem:
            if origem.status_code != 200:
                raise ValueError("PDF indisponível")
            dados = bytearray()
            for bloco in origem.iter_content(chunk_size=65536):
                dados.extend(bloco)
                if len(dados) > LIMITE_PDF:
                    raise ValueError("PDF excede o limite")
            if not dados.startswith(b"%PDF-"):
                raise ValueError("Conteúdo inválido")
    except (requests.RequestException, ValueError):
        raise HTTPException(502, "Não foi possível obter o boleto.") from None
    return Response(bytes(dados), media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="{nome}"',
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
    })
