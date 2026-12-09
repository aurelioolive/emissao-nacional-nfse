from __future__ import annotations

from nfse.estado import Estado


def test_estado_reserva_e_persiste(tmp_path):
    estado = Estado.para(tmp_path, "restrita", "1")
    assert estado.ultimo_n_dps == 0
    assert estado.reservar_proximo() == 1
    estado.registrar_emissao("nota.csv", "0" * 50)

    recarregado = Estado.para(tmp_path, "restrita", "1")
    assert recarregado.ultimo_n_dps == 1
    assert recarregado.ja_emitida("nota.csv") == "0" * 50
    assert recarregado.ja_emitida("outra.csv") is None


def test_estado_por_ambiente_e_serie(tmp_path):
    Estado.para(tmp_path, "restrita", "1").reservar_proximo()
    assert Estado.para(tmp_path, "producao", "1").ultimo_n_dps == 0
    assert Estado.para(tmp_path, "restrita", "2").ultimo_n_dps == 0
    assert Estado.para(tmp_path, "restrita", "1").ultimo_n_dps == 1