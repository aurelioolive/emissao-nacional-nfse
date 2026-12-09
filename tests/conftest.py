from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID

from nfse.validacao import DIR_XSD

RAIZ = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session")
def par_certificado():
    """Certificado autoassinado fictício, gerado em memória na hora."""

    chave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    nome = x509.Name([
        x509.NameAttribute(NameOID.COMMON_NAME, "EMPRESA FICTICIA LTDA:00000000000000"),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Empresa Ficticia Ltda"),
    ])
    agora = datetime.now(timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(nome)
        .issuer_name(nome)
        .public_key(chave.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(agora - timedelta(days=1))
        .not_valid_after(agora + timedelta(days=30))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .sign(chave, hashes.SHA256())
    )
    return chave, cert


@pytest.fixture
def certificado_p12(tmp_path, par_certificado, monkeypatch):
    chave, cert = par_certificado
    senha = "senha-de-teste"
    conteudo = pkcs12.serialize_key_and_certificates(
        name=b"certificado-de-teste",
        key=chave,
        cert=cert,
        cas=None,
        encryption_algorithm=serialization.BestAvailableEncryption(senha.encode()),
    )
    caminho = tmp_path / "certificado-teste.p12"
    caminho.write_bytes(conteudo)
    monkeypatch.setenv("NFSE_CERT_PASS", senha)
    return caminho


@pytest.fixture
def config_exemplo():
    from nfse.config import Config

    return Config.carregar(RAIZ / "examples" / "nfse.toml")


@pytest.fixture
def notas_exemplo():
    from nfse.dps import ler_csv

    return ler_csv(RAIZ / "examples" / "notas.csv")


def _xsds_existem() -> bool:
    try:
        return (DIR_XSD / "producao").is_dir() and (DIR_XSD / "restrita").is_dir()
    except OSError:
        return False


@pytest.fixture
def xsd_disponivel():
    if not _xsds_existem():
        pytest.skip("XSDs oficiais não baixados; rode python scripts/baixar_xsds.py")
    return DIR_XSD


@pytest.fixture
def ambiente_sem_cert(monkeypatch):
    monkeypatch.delenv("NFSE_CERT_PASS", raising=False)
    monkeypatch.delenv("NFSE_CERT_PATH", raising=False)
    return os.environ