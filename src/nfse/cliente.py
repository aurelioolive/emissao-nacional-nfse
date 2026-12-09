"""Cliente HTTP da API Sefin Nacional (mTLS, emissão e consulta)."""

from __future__ import annotations

import base64
import gzip
import time
from dataclasses import dataclass, field
from typing import Any

import requests

from .dps import id_dps

# A documentação oficial publica o Swagger da restrita em /API/SefinNacional;
# o endpoint de emissão usado em produção é /SefinNacional (sem /API).
BASES = {
    "restrita": "https://sefin.producaorestrita.nfse.gov.br/SefinNacional",
    "producao": "https://sefin.nfse.gov.br/SefinNacional",
}


class ClienteError(RuntimeError):
    """Erro de transporte ou resposta inesperada da API."""


@dataclass
class RespostaEmissao:
    http: int
    chave: str | None = None
    nfse_xml: bytes | None = None
    alertas: list[str] = field(default_factory=list)
    erros: list[dict[str, Any]] = field(default_factory=list)
    bruto: dict[str, Any] = field(default_factory=dict)

    @property
    def autorizada(self) -> bool:
        return self.http in (200, 201) and bool(self.chave)


class ClienteSefin:
    def __init__(
        self,
        sessao: requests.Session,
        ambiente: str,
        *,
        timeout: int = 60,
        tentativas_429: int = 4,
        dormir=time.sleep,
    ):
        if ambiente not in BASES:
            raise ClienteError(f"Ambiente desconhecido: {ambiente}")
        self.sessao = sessao
        self.ambiente = ambiente
        self.base = BASES[ambiente]
        self.timeout = timeout
        self.tentativas_429 = tentativas_429
        self._dormir = dormir

    @staticmethod
    def compactar(dps_xml: bytes) -> str:
        return base64.b64encode(gzip.compress(dps_xml)).decode("ascii")

    @staticmethod
    def descompactar(valor: str) -> bytes:
        return gzip.decompress(base64.b64decode(valor))

    def _espera_429(self, resposta: requests.Response, tentativa: int) -> float:
        retry_after = resposta.headers.get("Retry-After", "")
        try:
            segundos = float(retry_after)
        except ValueError:
            segundos = 0.0
        return max(segundos, float(2**tentativa))

    def emitir(self, dps_xml: bytes) -> RespostaEmissao:
        """POST /nfse com a DPS compactada em GZip e codificada em Base64."""

        corpo = {"dpsXmlGZipB64": self.compactar(dps_xml)}
        resposta = None
        for tentativa in range(self.tentativas_429):
            resposta = self.sessao.post(f"{self.base}/nfse", json=corpo, timeout=self.timeout)
            if resposta.status_code != 429:
                break
            if tentativa < self.tentativas_429 - 1:
                self._dormir(self._espera_429(resposta, tentativa))
        assert resposta is not None
        try:
            bruto = resposta.json()
        except ValueError:
            bruto = {"raw": resposta.text[:2000]}
        resultado = RespostaEmissao(http=resposta.status_code, bruto=bruto)
        if isinstance(bruto, dict):
            resultado.chave = bruto.get("chaveAcesso")
            resultado.alertas = [
                str(a.get("descricao", a)) for a in (bruto.get("alertas") or [])
            ]
            if bruto.get("nfseXmlGZipB64"):
                try:
                    resultado.nfse_xml = self.descompactar(bruto["nfseXmlGZipB64"])
                except Exception as exc:
                    raise ClienteError(f"nfseXmlGZipB64 inválido na resposta: {exc}") from exc
            erros = bruto.get("erros") or bruto.get("erro") or []
            if isinstance(erros, dict):
                erros = [erros]
            resultado.erros = [e if isinstance(e, dict) else {"descricao": str(e)} for e in erros]
        return resultado

    def consultar_dps_por_id(self, id_dps: str) -> tuple[int, dict[str, Any]]:
        r = self.sessao.get(f"{self.base}/dps/{id_dps}", timeout=self.timeout)
        return r.status_code, self._json(r)

    def dps_em_uso(self, id_dps: str) -> bool:
        """HEAD /dps/{id} (com fallback para GET) para pular números usados."""

        r = self.sessao.head(f"{self.base}/dps/{id_dps}", timeout=self.timeout)
        if r.status_code == 405:  # alguns ambientes não expõem HEAD
            r = self.sessao.get(f"{self.base}/dps/{id_dps}", timeout=self.timeout)
        if r.status_code == 200:
            return True
        if r.status_code == 404:
            return False
        raise ClienteError(f"Consulta da DPS {id_dps} retornou HTTP {r.status_code}.")

    def consultar_nfse(self, chave: str) -> tuple[int, dict[str, Any]]:
        r = self.sessao.get(f"{self.base}/nfse/{chave}", timeout=self.timeout)
        return r.status_code, self._json(r)

    @staticmethod
    def _json(resposta: requests.Response) -> dict[str, Any]:
        try:
            return resposta.json()
        except ValueError:
            return {"raw": resposta.text[:2000]}

    def id_dps(self, c_loc_emi: str, tipo_inscricao: str, inscricao: str,
               serie: str, n_dps: int) -> str:
        return id_dps(c_loc_emi, tipo_inscricao, inscricao, serie, n_dps)