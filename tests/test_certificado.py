from __future__ import annotations

import stat

import pytest

from nfse.certificado import CertificadoError, carregar_pkcs12, sessao_mtls


def test_carrega_p12_de_teste(certificado_p12):
    chave, cert = carregar_pkcs12(certificado_p12)
    assert chave is not None
    assert "EMPRESA FICTICIA" in cert.subject.rfc4514_string()


def test_senha_errada_falha(certificado_p12, monkeypatch):
    monkeypatch.delenv("NFSE_CERT_PASS", raising=False)
    with pytest.raises(CertificadoError):
        carregar_pkcs12(certificado_p12, "senha-errada")


def test_mtls_pem_temporario_0600_e_removido(certificado_p12):
    with sessao_mtls(certificado_p12) as sessao:
        cert_path, key_path = sessao.cert
        assert stat.S_IMODE(__import__("os").stat(cert_path).st_mode) == 0o600
        assert stat.S_IMODE(__import__("os").stat(key_path).st_mode) == 0o600
        assert "BEGIN PRIVATE KEY" in open(key_path).read()
        pasta = __import__("pathlib").Path(cert_path).parent
    assert not pasta.exists()
    assert not __import__("pathlib").Path(cert_path).exists()


def test_mtls_com_par_ja_carregado(certificado_p12):
    chave, cert = carregar_pkcs12(certificado_p12)
    with sessao_mtls(chave_cert=(chave, cert)) as sessao:
        assert sessao.cert[0].endswith("cert.pem")
        assert sessao.cert[1].endswith("key.pem")