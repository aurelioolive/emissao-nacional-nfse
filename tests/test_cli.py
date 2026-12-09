from __future__ import annotations

import pytest

from nfse.cli import main


@pytest.mark.xsd
def test_cli_dry_run_exemplo(certificado_p12, tmp_path, xsd_disponivel):
    codigo = main([
        "emitir", "examples/notas.csv",
        "--config", "examples/nfse.toml",
        "--ambiente", "restrita",
        "--cert", str(certificado_p12),
        "--dry-run",
        "--saida", str(tmp_path / "saida"),
        "--estado-dir", str(tmp_path / "estado"),
    ])
    assert codigo == 0
    assert len(list((tmp_path / "saida" / "restrita").glob("*-DPS.xml"))) == 3


def test_cli_sem_certificado_falha(monkeypatch, tmp_path):
    monkeypatch.delenv("NFSE_CERT_PATH", raising=False)
    monkeypatch.delenv("NFSE_CERT_PASS", raising=False)
    codigo = main([
        "emitir", "examples/notas.csv", "--config", "examples/nfse.toml",
        "--dry-run", "--saida", str(tmp_path),
    ])
    assert codigo == 2