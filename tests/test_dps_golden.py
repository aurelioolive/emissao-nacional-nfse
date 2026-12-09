from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from lxml import etree

from nfse.dps import NS, id_dps, montar_dps, serializar

FIXO = datetime(2026, 12, 1, 12, 0, 0, tzinfo=timezone(timedelta(hours=-3)))
GOLDEN = Path(__file__).parent / "golden"


def _canonico(dps) -> bytes:
    return etree.tostring(dps, method="c14n")


@pytest.mark.parametrize(
    ("arquivo", "nota_idx", "ambiente", "layout"),
    [
        ("dps_b2b_1.01.xml", 0, "producao", "1.01"),
        ("dps_b2c_cpf_1.01.xml", 1, "producao", "1.01"),
        ("dps_b2c_sem_tomador_1.01.xml", 2, "producao", "1.01"),
        ("dps_b2b_1.02.xml", 0, "restrita", "1.02"),
    ],
)
def test_xml_golden(config_exemplo, notas_exemplo, arquivo, nota_idx, ambiente, layout):
    dps = montar_dps(
        notas_exemplo[nota_idx], config_exemplo, 7,
        ambiente=ambiente, serie="3", layout=layout, agora=FIXO,
    )
    esperado = (GOLDEN / arquivo).read_bytes()
    assert _canonico(dps) == esperado


def test_id_dps_tem_45_posicoes():
    valor = id_dps("3550308", "2", "00000000000000", "00003", 7)
    assert len(valor) == 45
    assert valor.startswith("DPS35503082")
    assert valor.endswith("00003" + "7".zfill(15))


def test_b2c_cpf_e_sem_tomador(config_exemplo, notas_exemplo):
    cpf = serializar(montar_dps(notas_exemplo[1], config_exemplo, 1,
                                ambiente="producao", agora=FIXO))
    assert b"<CPF>00000000000</CPF>" in cpf
    assert b"<CNPJ>11111111111111</CNPJ>" not in cpf

    sem = serializar(montar_dps(notas_exemplo[2], config_exemplo, 2,
                                ambiente="producao", agora=FIXO))
    assert b"<toma>" not in sem


def test_diferencas_1_01_1_02(config_exemplo, notas_exemplo):
    v101 = etree.fromstring(serializar(montar_dps(
        notas_exemplo[0], config_exemplo, 1, ambiente="producao", layout="1.01", agora=FIXO)))
    v102 = etree.fromstring(serializar(montar_dps(
        notas_exemplo[0], config_exemplo, 1, ambiente="restrita", layout="1.02", agora=FIXO)))
    ns = {"n": NS}
    assert v101.find("n:infDPS/n:finNFSe", ns) is None
    assert v102.find("n:infDPS/n:finNFSe", ns).text == "0"
    assert v102.find("n:infDPS/n:indDest", ns).text == "0"
    filhos_101 = [etree.QName(e).localname for e in v101.find("n:infDPS/n:serv/n:cServ", ns)]
    filhos_102 = [etree.QName(e).localname for e in v102.find("n:infDPS/n:serv/n:cServ", ns)]
    assert filhos_101.index("xDescServ") < filhos_101.index("cNBS")
    assert filhos_102.index("cNBS") < filhos_102.index("xDescServ")


def test_restrita_1_01_legado_usa_fin_nfse_e_ordem_nova(config_exemplo, notas_exemplo):
    """O pacote 1.01 da restrita já exigia finNFSe e cNBS antes da descrição."""

    doc = etree.fromstring(serializar(montar_dps(
        notas_exemplo[0], config_exemplo, 1,
        ambiente="restrita", layout="1.01", agora=FIXO,
    )))
    ns = {"n": NS}
    assert doc.find("n:infDPS/n:finNFSe", ns).text == "0"
    assert doc.find("n:infDPS/n:indDest", ns) is None
    filhos = [etree.QName(e).localname for e in doc.find("n:infDPS/n:serv/n:cServ", ns)]
    assert filhos.index("cNBS") < filhos.index("xDescServ")