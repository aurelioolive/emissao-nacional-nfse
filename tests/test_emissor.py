from __future__ import annotations

import json

import pytest

from nfse.cliente import RespostaEmissao
from nfse.emissor import EmissaoCancelada, emitir_notas


class ClienteFake:
    def __init__(self, respostas, ao_emitir=None):
        self.respostas = list(respostas)
        self.ao_emitir = ao_emitir
        self.chamadas = 0

    def dps_em_uso(self, id_dps):
        return False

    def emitir(self, xml):
        self.chamadas += 1
        if self.ao_emitir:
            self.ao_emitir(self.chamadas)
        return self.respostas.pop(0)


def _sucesso(nfse_xml=b"<NFSe/>"):
    return RespostaEmissao(http=201, chave="0" * 50, nfse_xml=nfse_xml,
                           bruto={"chaveAcesso": "0" * 50})


def test_dry_run_assina_valida_sem_enviar(
    config_exemplo, notas_exemplo, certificado_p12, tmp_path, xsd_disponivel
):
    resultado = emitir_notas(
        notas_exemplo, config_exemplo, certificado=certificado_p12,
        ambiente="restrita", serie="1", dry_run=True,
        pasta_saida=tmp_path / "saida", estado_dir=tmp_path / "estado",
        gerar_pdf=False,
    )
    assert resultado.validadas == 3
    assert resultado.emitidas == 0
    assert not (tmp_path / "estado").exists()
    assert len(list((tmp_path / "saida" / "restrita").glob("*-DPS.xml"))) == 3


def test_reserva_numero_antes_de_enviar(
    config_exemplo, notas_exemplo, certificado_p12, tmp_path, xsd_disponivel
):
    estado_dir = tmp_path / "estado"

    def conferir(_):
        arquivos = list(estado_dir.glob("estado-*.json"))
        assert arquivos, "estado não foi persistido antes do envio"
        dados = json.loads(arquivos[0].read_text())
        assert dados["ultimo_nDPS"] == 1

    cliente = ClienteFake([_sucesso()], ao_emitir=conferir)
    resultado = emitir_notas(
        notas_exemplo[:1], config_exemplo, certificado=certificado_p12,
        ambiente="restrita", serie="1", dry_run=False,
        pasta_saida=tmp_path / "saida", estado_dir=estado_dir,
        cliente=cliente, gerar_pdf=False,
    )
    assert resultado.emitidas == 1
    assert resultado.ok


def test_para_na_primeira_rejeicao(
    config_exemplo, notas_exemplo, certificado_p12, tmp_path, xsd_disponivel
):
    rejeicao = RespostaEmissao(
        http=400,
        erros=[{"Codigo": "E0014", "Descricao": "duplicidade"}],
        bruto={"erros": [{"Codigo": "E0014", "Descricao": "duplicidade"}]},
    )
    cliente = ClienteFake([rejeicao, _sucesso()])
    resultado = emitir_notas(
        notas_exemplo[:2], config_exemplo, certificado=certificado_p12,
        ambiente="restrita", serie="1", dry_run=False,
        pasta_saida=tmp_path / "saida", estado_dir=tmp_path / "estado",
        cliente=cliente, gerar_pdf=False,
    )
    assert resultado.rejeitadas == 1
    assert cliente.chamadas == 1
    assert not resultado.ok
    assert (tmp_path / "saida" / "restrita" / "exemplo-b2b-erro.json").is_file()


def test_producao_exige_confirmacao(
    config_exemplo, notas_exemplo, certificado_p12, tmp_path
):
    with pytest.raises(EmissaoCancelada):
        emitir_notas(
            notas_exemplo[:1], config_exemplo, certificado=certificado_p12,
            ambiente="producao", serie="1", dry_run=False,
            pasta_saida=tmp_path / "saida", estado_dir=tmp_path / "estado",
            cliente=ClienteFake([_sucesso()]), confirmar=lambda _: "NAO",
            gerar_pdf=False,
        )