from __future__ import annotations

import base64
import gzip
import json

from nfse.cliente import ClienteSefin


class RespostaFake:
    def __init__(self, status, corpo=None, headers=None, texto=""):
        self.status_code = status
        self._corpo = corpo
        self.headers = headers or {}
        self.text = texto

    def json(self):
        if self._corpo is None:
            raise ValueError("sem json")
        return self._corpo


class SessaoFake:
    def __init__(self, respostas):
        self.respostas = list(respostas)
        self.posts = []
        self.heads = []
        self.gets = []

    def post(self, url, json, timeout):
        self.posts.append((url, json))
        return self.respostas.pop(0)

    def head(self, url, timeout):
        self.heads.append(url)
        return self.respostas.pop(0)

    def get(self, url, timeout):
        self.gets.append(url)
        return self.respostas.pop(0)


def test_emitir_compacta_gzip_base64():
    nfse = b"<NFSe/>"
    corpo = {
        "chaveAcesso": "0" * 50,
        "nfseXmlGZipB64": base64.b64encode(gzip.compress(nfse)).decode(),
        "alertas": [{"descricao": "alerta fictício"}],
    }
    sessao = SessaoFake([RespostaFake(201, corpo)])
    cliente = ClienteSefin(sessao, "restrita")
    resultado = cliente.emitir(b"<DPS/>")
    assert resultado.autorizada
    assert resultado.nfse_xml == nfse
    assert resultado.alertas == ["alerta fictício"]
    enviado = sessao.posts[0][1]["dpsXmlGZipB64"]
    assert gzip.decompress(base64.b64decode(enviado)) == b"<DPS/>"


def test_retry_429_com_backoff():
    nfse = b"<NFSe/>"
    sessao = SessaoFake([
        RespostaFake(429, {}, headers={"Retry-After": "7"}),
        RespostaFake(201, {"chaveAcesso": "1" * 50,
                           "nfseXmlGZipB64": base64.b64encode(gzip.compress(nfse)).decode()}),
    ])
    esperas = []
    cliente = ClienteSefin(sessao, "producao", dormir=esperas.append)
    resultado = cliente.emitir(b"<DPS/>")
    assert resultado.autorizada
    assert esperas == [7.0]
    assert len(sessao.posts) == 2


def test_dps_em_uso_head_e_fallback_get():
    sessao = SessaoFake([RespostaFake(200), RespostaFake(404)])
    cliente = ClienteSefin(sessao, "restrita")
    assert cliente.dps_em_uso("DPS1") is True
    assert cliente.dps_em_uso("DPS2") is False
    assert len(sessao.heads) == 2


def test_rejeicao_parseia_erros():
    corpo = {"erros": [{"Codigo": "E0014", "Descricao": "duplicidade"}]}
    sessao = SessaoFake([RespostaFake(400, corpo)])
    cliente = ClienteSefin(sessao, "restrita")
    resultado = cliente.emitir(b"<DPS/>")
    assert not resultado.autorizada
    assert resultado.erros == corpo["erros"]
    assert json.dumps(resultado.bruto)