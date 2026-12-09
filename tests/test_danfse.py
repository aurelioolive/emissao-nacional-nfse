from __future__ import annotations

from nfse.danfse import DanfseError, gerar_danfse
from nfse.dps import montar_dps
from tests.fabrica import nfse_fake


def test_gera_pdf_a_partir_da_nfse(config_exemplo, notas_exemplo):
    xml = nfse_fake(montar_dps(notas_exemplo[0], config_exemplo, 1, ambiente="restrita"))
    pdf = gerar_danfse(xml)
    assert pdf.startswith(b"%PDF-")
    assert len(pdf) > 2000


def test_gera_pdf_sem_tomador(config_exemplo, notas_exemplo):
    xml = nfse_fake(montar_dps(notas_exemplo[2], config_exemplo, 1, ambiente="restrita"))
    assert gerar_danfse(xml).startswith(b"%PDF-")


def test_rejeita_xml_de_dps(config_exemplo, notas_exemplo):
    from nfse.dps import serializar

    xml = serializar(montar_dps(notas_exemplo[0], config_exemplo, 1))
    try:
        gerar_danfse(xml)
    except DanfseError as exc:
        assert "infNFSe" in str(exc)
    else:
        raise AssertionError("deveria falhar para XML de DPS")