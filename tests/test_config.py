from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

import pytest

from nfse.config import Config, ConfigError, Emissao
from nfse.dps import ler_csv


def test_carrega_config_de_arquivo(config_exemplo):
    config_exemplo.validar()
    assert config_exemplo.prestador.documento() == ("CNPJ", "00000000000000")
    assert config_exemplo.prestador.municipio_ibge == "3550308"
    assert config_exemplo.servico.codigo_tributacao_nacional == "010101"


def test_env_sobrescreve_arquivo(monkeypatch, config_exemplo):
    monkeypatch.setenv("NFSE_AMBIENTE", "producao")
    monkeypatch.setenv("NFSE_SERIE", "9")
    monkeypatch.setenv("NFSE_PRESTADOR_IM", "12345")
    cfg = Config.carregar("examples/nfse.toml")
    assert cfg.emissao.ambiente == "producao"
    assert cfg.emissao.serie == "9"
    assert cfg.prestador.inscricao_municipal == "12345"


def test_tributos_exigem_uma_forma(config_exemplo):
    invalido = replace(config_exemplo, tributos=replace(config_exemplo.tributos, p_tot_trib_sn=""))
    with pytest.raises(ConfigError):
        invalido.validar()


def test_csv_tem_b2b_b2c_cpf_e_sem_tomador(notas_exemplo):
    assert [n.arquivo for n in notas_exemplo] == [
        "exemplo-b2b", "exemplo-b2c-cpf", "exemplo-b2c-sem-tomador"
    ]
    assert notas_exemplo[0].tomador.tag_documento() == ("CNPJ", "11111111111111")
    assert notas_exemplo[1].tomador.tag_documento() == ("CPF", "00000000000")
    assert notas_exemplo[2].tomador is None
    assert notas_exemplo[0].valor == Decimal("1500.00")
    assert notas_exemplo[2].valor == Decimal("75.50")


def test_csv_sem_cabecalho_falha(tmp_path):
    arquivo = tmp_path / "ruim.csv"
    arquivo.write_text("", encoding="utf-8")
    with pytest.raises(ConfigError):
        ler_csv(arquivo)


def test_ambiente_invalido():
    with pytest.raises(ConfigError):
        Emissao(ambiente="homologacao").validar()