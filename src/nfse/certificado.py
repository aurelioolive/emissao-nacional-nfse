"""Certificado A1 (PKCS#12) e sessão mTLS.

A chave privada é descriptografada em memória. Para o handshake mTLS, o
``requests`` precisa de arquivos PEM: eles são criados em diretório temporário
com permissão 0700/0600 e apagados ao final do contexto. Nada é logado.
"""

from __future__ import annotations

import getpass
import os
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import requests
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.serialization import pkcs12


class CertificadoError(ValueError):
    """Certificado ausente, senha incorreta ou vencido."""


def senha_do_ambiente(environ: dict[str, str] | None = None) -> str | None:
    env = os.environ if environ is None else environ
    return env.get("NFSE_CERT_PASS") or None


def carregar_pkcs12(
    caminho: str | Path,
    senha: str | None = None,
    *,
    exigir_validade: bool = True,
):
    """Carrega chave e certificado de um .p12/.pfx.

    A senha vem do argumento, de ``NFSE_CERT_PASS`` ou de prompt sem eco.
    """

    path = Path(caminho).expanduser()
    if not path.is_file():
        raise CertificadoError(f"Certificado não encontrado: {path}")
    senha = senha or senha_do_ambiente() or getpass.getpass(f"Senha do certificado {path.name}: ")
    try:
        chave, cert, _cadeia = pkcs12.load_key_and_certificates(path.read_bytes(), senha.encode())
    except Exception as exc:
        raise CertificadoError("Não foi possível abrir o PKCS#12 (senha ou arquivo inválido).") from exc
    if chave is None or cert is None:
        raise CertificadoError("PKCS#12 não contém chave privada e certificado.")
    if exigir_validade and cert.not_valid_after_utc < datetime.now(timezone.utc):
        raise CertificadoError(
            f"Certificado vencido em {cert.not_valid_after_utc:%d/%m/%Y}. Renove o e-CNPJ A1."
        )
    return chave, cert


@contextmanager
def sessao_mtls(
    caminho: str | Path | None = None,
    senha: str | None = None,
    *,
    chave_cert: tuple | None = None,
):
    """Cria ``requests.Session`` com mTLS e remove os PEMs ao sair.

    ``chave_cert`` permite reutilizar chave/certificado já carregados, evitando
    pedir a senha duas vezes no mesmo fluxo.
    """

    if chave_cert is None:
        if caminho is None:
            raise CertificadoError("Informe o caminho do certificado.")
        chave, cert = carregar_pkcs12(caminho, senha)
    else:
        chave, cert = chave_cert
    with tempfile.TemporaryDirectory(prefix="nfse-mtls-") as tmp:
        os.chmod(tmp, 0o700)
        cert_file = Path(tmp, "cert.pem")
        key_file = Path(tmp, "key.pem")
        cert_file.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        key_file.write_bytes(
            chave.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
        os.chmod(cert_file, 0o600)
        os.chmod(key_file, 0o600)
        sessao = requests.Session()
        sessao.cert = (str(cert_file), str(key_file))
        try:
            yield sessao
        finally:
            sessao.close()