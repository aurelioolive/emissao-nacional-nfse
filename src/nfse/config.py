"""Configuração da emissão: prestador, regime tributário, município e serviço.

A configuração pode vir de um arquivo TOML (``--config``), de variáveis de
ambiente ou dos dois. Variáveis de ambiente têm precedência sobre o arquivo.
Nenhum dado real deve ser versionado: use ``examples/nfse.toml`` apenas como
modelo e mantenha a cópia com dados reais fora do Git.
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field, replace
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Mapping

AMBIENTES = ("restrita", "producao")


class ConfigError(ValueError):
    """Configuração ausente ou inválida."""


def _digitos(valor: object) -> str:
    return "".join(c for c in str(valor or "") if c.isdigit())


def _env(environ: Mapping[str, str], *nomes: str) -> str | None:
    for nome in nomes:
        valor = environ.get(nome)
        if valor is not None and valor.strip() != "":
            return valor.strip()
    return None


@dataclass(frozen=True)
class Prestador:
    """Emitente da DPS. Informe um entre CNPJ, CPF, NIF ou motivo de não NIF."""

    cnpj: str = ""
    cpf: str = ""
    nif: str = ""
    c_nao_nif: str = ""
    nome: str = ""
    inscricao_municipal: str = ""
    municipio_ibge: str = ""

    def documento(self) -> tuple[str, str]:
        if self.cnpj:
            return "CNPJ", _digitos(self.cnpj).zfill(14)
        if self.cpf:
            return "CPF", _digitos(self.cpf).zfill(11)
        if self.nif:
            return "NIF", self.nif.strip()
        if self.c_nao_nif:
            return "cNaoNIF", self.c_nao_nif.strip()
        raise ConfigError("Informe o documento do prestador (CNPJ, CPF, NIF ou cNaoNIF).")

    def validar(self) -> None:
        tag, valor = self.documento()
        if tag in {"CNPJ", "CPF"} and len(valor) not in {11, 14}:
            raise ConfigError(f"{tag} do prestador deve ter 11 ou 14 dígitos.")
        if tag == "CNPJ" and len(valor) != 14:
            raise ConfigError("CNPJ do prestador deve ter 14 dígitos.")
        if tag == "CPF" and len(valor) != 11:
            raise ConfigError("CPF do prestador deve ter 11 dígitos.")
        if not _digitos(self.municipio_ibge) or len(_digitos(self.municipio_ibge)) != 7:
            raise ConfigError("Município do prestador: informe o código IBGE com 7 dígitos.")


@dataclass(frozen=True)
class Regime:
    """Regime tributário do prestador (grupo ``regTrib`` da DPS)."""

    op_simp_nac: str = "3"  # 1=não optante, 2=MEI, 3=ME/EPP
    reg_ap_trib_sn: str = "1"
    reg_esp_trib: str = "0"


@dataclass(frozen=True)
class Servico:
    """Código de serviço e descrição usados por padrão nas notas."""

    codigo_tributacao_nacional: str = ""
    codigo_nbs: str = ""
    descricao: str = ""


@dataclass(frozen=True)
class Tributos:
    """Totais aproximados de tributos (Lei 12.741/2012).

    Para ME/EPP do Simples, ``p_tot_trib_sn`` é a opção usual (E0712 impede
    ``indTotTrib``). Para não optante, use os percentuais federal/estadual/
    municipal ou o indicador ``ind_tot_trib=0``.
    """

    p_tot_trib_sn: str = ""
    p_tot_trib_fed: str = ""
    p_tot_trib_est: str = ""
    p_tot_trib_mun: str = ""
    ind_tot_trib: str = ""

    def validar(self) -> None:
        opcoes = sum(
            bool(v)
            for v in (
                self.p_tot_trib_sn,
                self.ind_tot_trib,
                self.p_tot_trib_fed or self.p_tot_trib_est or self.p_tot_trib_mun,
            )
        )
        if opcoes != 1:
            raise ConfigError(
                "Configure exatamente uma forma de totais de tributos: "
                "p_tot_trib_sn, ind_tot_trib ou p_tot_trib_fed/est/mun."
            )


@dataclass(frozen=True)
class Emissao:
    ambiente: str = "restrita"
    serie: str = "1"
    ver_aplic: str = "nfse-referencia-1.0"
    incluir_ibscbs: bool = False
    ind_final: str = "0"
    c_ind_op: str = ""
    cst_ibscbs: str = "000"
    c_class_trib: str = "000001"
    leiaute: str = ""  # vazio = padrão do ambiente (1.01 produção, 1.02 restrita)

    def validar(self) -> None:
        if self.ambiente not in AMBIENTES:
            raise ConfigError(f"Ambiente inválido: {self.ambiente!r}. Use restrita ou producao.")
        if not self.serie.isdigit() or not 0 <= int(self.serie) <= 89999:
            raise ConfigError("Série da DPS deve ser numérica, entre 0 e 89999.")
        if self.leiaute and self.leiaute not in {"1.01", "1.02"}:
            raise ConfigError("Leiaute deve ser 1.01 ou 1.02.")


@dataclass(frozen=True)
class Config:
    prestador: Prestador = field(default_factory=Prestador)
    regime: Regime = field(default_factory=Regime)
    servico: Servico = field(default_factory=Servico)
    tributos: Tributos = field(default_factory=Tributos)
    emissao: Emissao = field(default_factory=Emissao)

    def validar(self) -> None:
        self.prestador.validar()
        self.tributos.validar()
        self.emissao.validar()
        if not self.servico.codigo_tributacao_nacional:
            raise ConfigError("Informe o código de tributação nacional do serviço.")

    @classmethod
    def carregar(
        cls,
        caminho: str | Path | None = None,
        environ: Mapping[str, str] | None = None,
    ) -> "Config":
        env = dict(os.environ if environ is None else environ)
        dados: dict = {}
        if caminho:
            arquivo = Path(caminho).expanduser()
            if not arquivo.is_file():
                raise ConfigError(f"Arquivo de configuração não encontrado: {arquivo}")
            with arquivo.open("rb") as fh:
                dados = tomllib.load(fh)
        cfg = cls(
            prestador=Prestador(**dados.get("prestador", {})),
            regime=Regime(**dados.get("regime", {})),
            servico=Servico(**dados.get("servico", {})),
            tributos=Tributos(**dados.get("tributos", {})),
            emissao=Emissao(**dados.get("emissao", {})),
        )
        return cfg.com_ambiente(env)

    def com_ambiente(self, env: Mapping[str, str]) -> "Config":
        """Aplica overrides de variáveis de ambiente."""

        prestador = replace(
            self.prestador,
            cnpj=_env(env, "NFSE_PRESTADOR_CNPJ") or self.prestador.cnpj,
            cpf=_env(env, "NFSE_PRESTADOR_CPF") or self.prestador.cpf,
            nif=_env(env, "NFSE_PRESTADOR_NIF") or self.prestador.nif,
            c_nao_nif=_env(env, "NFSE_PRESTADOR_C_NAO_NIF") or self.prestador.c_nao_nif,
            nome=_env(env, "NFSE_PRESTADOR_NOME") or self.prestador.nome,
            inscricao_municipal=env.get("NFSE_PRESTADOR_IM", self.prestador.inscricao_municipal),
            municipio_ibge=_env(env, "NFSE_MUNICIPIO_IBGE") or self.prestador.municipio_ibge,
        )
        regime = replace(
            self.regime,
            op_simp_nac=_env(env, "NFSE_OP_SIMP_NAC") or self.regime.op_simp_nac,
            reg_ap_trib_sn=_env(env, "NFSE_REG_AP_TRIB_SN") or self.regime.reg_ap_trib_sn,
            reg_esp_trib=_env(env, "NFSE_REG_ESP_TRIB") or self.regime.reg_esp_trib,
        )
        servico = replace(
            self.servico,
            codigo_tributacao_nacional=_env(env, "NFSE_CODIGO_TRIBUTACAO_NACIONAL")
            or self.servico.codigo_tributacao_nacional,
            codigo_nbs=_env(env, "NFSE_CODIGO_NBS") or self.servico.codigo_nbs,
            descricao=_env(env, "NFSE_DESCRICAO_SERVICO") or self.servico.descricao,
        )
        tributos = replace(
            self.tributos,
            p_tot_trib_sn=_env(env, "NFSE_P_TOT_TRIB_SN") or self.tributos.p_tot_trib_sn,
            p_tot_trib_fed=_env(env, "NFSE_P_TOT_TRIB_FED") or self.tributos.p_tot_trib_fed,
            p_tot_trib_est=_env(env, "NFSE_P_TOT_TRIB_EST") or self.tributos.p_tot_trib_est,
            p_tot_trib_mun=_env(env, "NFSE_P_TOT_TRIB_MUN") or self.tributos.p_tot_trib_mun,
            ind_tot_trib=_env(env, "NFSE_IND_TOT_TRIB") or self.tributos.ind_tot_trib,
        )
        incluir_ibscbs_env = _env(env, "NFSE_INCLUIR_IBSCBS")
        emissao = replace(
            self.emissao,
            ambiente=_env(env, "NFSE_AMBIENTE") or self.emissao.ambiente,
            serie=_env(env, "NFSE_SERIE") or self.emissao.serie,
            ver_aplic=_env(env, "NFSE_VER_APLIC") or self.emissao.ver_aplic,
            incluir_ibscbs=(
                incluir_ibscbs_env.lower() in {"1", "true", "sim", "yes"}
                if incluir_ibscbs_env is not None
                else self.emissao.incluir_ibscbs
            ),
            ind_final=_env(env, "NFSE_IND_FINAL") or self.emissao.ind_final,
            c_ind_op=_env(env, "NFSE_C_IND_OP") or self.emissao.c_ind_op,
            cst_ibscbs=_env(env, "NFSE_CST_IBSCBS") or self.emissao.cst_ibscbs,
            c_class_trib=_env(env, "NFSE_C_CLASS_TRIB") or self.emissao.c_class_trib,
            leiaute=_env(env, "NFSE_LEIAUTE") or self.emissao.leiaute,
        )
        return replace(self, prestador=prestador, regime=regime, servico=servico,
                       tributos=tributos, emissao=emissao)


def dec(valor: str | Decimal) -> Decimal:
    """Converte valor monetário aceitando vírgula decimal."""

    if isinstance(valor, Decimal):
        return valor
    try:
        return Decimal(str(valor).strip().replace(",", "."))
    except InvalidOperation as exc:
        raise ConfigError(f"Valor monetário inválido: {valor!r}") from exc