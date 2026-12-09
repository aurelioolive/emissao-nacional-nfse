"""Montagem da DPS (Declaração de Prestação de Serviços).

O XML gerado segue o leiaute 1.01 (produção, Ambiente 1) ou 1.02 (produção
restrita e Ambiente 2 de produção). As diferenças de ordem e de campos entre
as versões ficam concentradas aqui, não espalhadas pelo restante do código.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from lxml import etree

from .config import Config, ConfigError, dec

NS = "http://www.sped.fazenda.gov.br/nfse"
NS_DS = "http://www.w3.org/2000/09/xmldsig#"
BRT = timezone(timedelta(hours=-3))
LAYOUTS = ("1.01", "1.02")


@dataclass(frozen=True)
class Endereco:
    cmun: str = ""
    cep: str = ""
    logradouro: str = ""
    numero: str = ""
    complemento: str = ""
    bairro: str = ""

    def completo(self) -> bool:
        return all((self.cmun, self.cep, self.logradouro, self.numero, self.bairro))


@dataclass(frozen=True)
class Tomador:
    """Tomador opcional: CNPJ, CPF, NIF, cNaoNIF ou nenhum documento.

    Quando ``documento`` está vazio, o grupo ``toma`` é omitido (B2C sem
    identificação). Para informar NIF use ``tipo='NIF'``; para exterior,
    ``tipo='cNaoNIF'`` e o motivo em ``documento``.
    """

    documento: str = ""
    tipo: str = ""  # CNPJ, CPF, NIF ou cNaoNIF; vazio = inferir pelos dígitos
    nome: str = ""
    email: str = ""
    inscricao_municipal: str = ""
    endereco: Endereco = field(default_factory=Endereco)

    def tag_documento(self) -> tuple[str, str] | None:
        valor = self.documento.strip()
        if not valor:
            return None
        tipo = self.tipo.strip().upper()
        if tipo == "C_NAO_NIF":
            tipo = "CNAONIF"
        if tipo in {"CNPJ", "CPF", "NIF", "CNAONIF"}:
            tag = {"CNAONIF": "cNaoNIF"}.get(tipo, tipo)
            return tag, ("".join(c for c in valor if c.isdigit()) if tag != "NIF" else valor)
        digitos = "".join(c for c in valor if c.isdigit())
        if len(digitos) == 14:
            return "CNPJ", digitos
        if len(digitos) == 11:
            return "CPF", digitos
        if not valor.isdigit():
            return "NIF", valor
        raise ConfigError(f"Documento do tomador inválido: {self.documento!r}")


@dataclass(frozen=True)
class Nota:
    """Uma linha do CSV de notas."""

    arquivo: str
    valor: Decimal
    competencia: str
    descricao: str
    tomador: Tomador | None = None
    codigo_tributacao_municipal: str = ""
    informacoes_complementares: str = ""
    codigo_nbs: str = ""
    c_ind_op: str = ""
    cst_ibscbs: str = ""
    c_class_trib: str = ""
    ind_final: str = ""


COLUNAS_OBRIGATORIAS = ("arquivo", "valor", "competencia", "descricao")
COLUNAS = COLUNAS_OBRIGATORIAS + (
    "documento", "tipo_documento", "nome", "email", "inscricao_municipal",
    "cep", "cmun", "logradouro", "numero", "complemento", "bairro",
    "codigo_tributacao_municipal", "informacoes_complementares", "codigo_nbs",
    "c_ind_op", "cst_ibscbs", "c_class_trib", "ind_final",
)


def _linha_para_nota(linha: dict[str, str], numero: int) -> Nota:
    faltando = [c for c in COLUNAS_OBRIGATORIAS if not (linha.get(c) or "").strip()]
    if faltando:
        raise ConfigError(f"Linha {numero}: colunas obrigatórias vazias: {', '.join(faltando)}")
    competencia = linha["competencia"].strip()
    try:
        datetime.strptime(competencia, "%Y-%m-%d")
    except ValueError as exc:
        raise ConfigError(f"Linha {numero}: competência deve ser AAAA-MM-DD.") from exc
    documento = (linha.get("documento") or "").strip()
    tipo = (linha.get("tipo_documento") or "").strip()
    tem_tomador = any(
        (linha.get(c) or "").strip()
        for c in ("documento", "tipo_documento", "nome", "email", "inscricao_municipal",
                  "cep", "cmun", "logradouro", "numero", "bairro")
    )
    tomador = None
    if tem_tomador:
        tomador = Tomador(
            documento=documento,
            tipo=tipo,
            nome=(linha.get("nome") or "").strip(),
            email=(linha.get("email") or "").strip(),
            inscricao_municipal=(linha.get("inscricao_municipal") or "").strip(),
            endereco=Endereco(
                cmun=(linha.get("cmun") or "").strip(),
                cep="".join(c for c in (linha.get("cep") or "") if c.isdigit()),
                logradouro=(linha.get("logradouro") or "").strip(),
                numero=(linha.get("numero") or "").strip(),
                complemento=(linha.get("complemento") or "").strip(),
                bairro=(linha.get("bairro") or "").strip(),
            ),
        )
        if tomador.tag_documento() is None and (documento or tipo):
            raise ConfigError(f"Linha {numero}: documento do tomador não reconhecido.")
    return Nota(
        arquivo=linha["arquivo"].strip(),
        valor=dec(linha["valor"]),
        competencia=competencia,
        descricao=linha["descricao"].strip(),
        tomador=tomador,
        codigo_tributacao_municipal=(linha.get("codigo_tributacao_municipal") or "").strip(),
        informacoes_complementares=(linha.get("informacoes_complementares") or "").strip(),
        codigo_nbs=(linha.get("codigo_nbs") or "").strip(),
        c_ind_op=(linha.get("c_ind_op") or "").strip(),
        cst_ibscbs=(linha.get("cst_ibscbs") or "").strip(),
        c_class_trib=(linha.get("c_class_trib") or "").strip(),
        ind_final=(linha.get("ind_final") or "").strip(),
    )


def ler_csv(caminho: str | Path) -> list[Nota]:
    """Lê um CSV UTF-8 com cabeçalho e devolve as notas."""

    with Path(caminho).open(encoding="utf-8-sig", newline="") as fh:
        leitor = csv.DictReader(fh)
        if not leitor.fieldnames:
            raise ConfigError("CSV sem cabeçalho.")
        desconhecidas = [c for c in leitor.fieldnames if c not in COLUNAS]
        if desconhecidas:
            raise ConfigError(f"Colunas desconhecidas no CSV: {', '.join(desconhecidas)}")
        notas = [_linha_para_nota(linha, i) for i, linha in enumerate(leitor, start=2)]
    if not notas:
        raise ConfigError("CSV sem notas.")
    return notas


def _sub(parent: etree._Element, tag: str, texto: object | None = None) -> etree._Element:
    el = etree.SubElement(parent, f"{{{NS}}}{tag}")
    if texto is not None:
        el.text = str(texto)
    return el


def id_dps(c_loc_emi: str, tipo_inscricao: str, inscricao: str, serie: str, n_dps: int) -> str:
    """Monta o identificador de 45 posições: DPS + 42 dígitos."""

    return (
        f"DPS{c_loc_emi}{tipo_inscricao}{inscricao.zfill(14)}"
        f"{serie.zfill(5)}{str(n_dps).zfill(15)}"
    )


def layout_do_ambiente(ambiente: str, versao_xsd: str | None = None) -> str:
    """Produção usa 1.01; a restrita atual usa 1.02.

    ``versao_xsd`` permite fixar explicitamente (útil quando o conjunto de
    XSDs baixado é mais antigo).
    """

    if versao_xsd:
        if versao_xsd not in LAYOUTS:
            raise ConfigError(f"Leiaute não suportado: {versao_xsd}")
        return versao_xsd
    return "1.02" if ambiente == "restrita" else "1.01"


def _dh_emi(agora: datetime | None) -> str:
    momento = agora or (datetime.now(BRT) - timedelta(minutes=2))
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=BRT)
    return momento.isoformat(timespec="seconds")


def _montar_prestador(inf: etree._Element, config: Config) -> None:
    prest = _sub(inf, "prest")
    tag, valor = config.prestador.documento()
    _sub(prest, tag, valor)
    if config.prestador.inscricao_municipal:
        _sub(prest, "IM", config.prestador.inscricao_municipal)
    if config.prestador.nome:
        _sub(prest, "xNome", config.prestador.nome[:300])
    reg = _sub(prest, "regTrib")
    _sub(reg, "opSimpNac", config.regime.op_simp_nac)
    if config.regime.reg_ap_trib_sn:
        _sub(reg, "regApTribSN", config.regime.reg_ap_trib_sn)
    _sub(reg, "regEspTrib", config.regime.reg_esp_trib)


def _montar_tomador(inf: etree._Element, tomador: Tomador) -> None:
    # B2C (CPF ou sem tomador): validar na produção restrita antes de produção.
    toma = _sub(inf, "toma")
    identificacao = tomador.tag_documento()
    if identificacao:
        _sub(toma, *identificacao)
    else:
        # Tomador identificado sem documento: motivo de não informação do NIF.
        _sub(toma, "cNaoNIF", "1")
    if tomador.inscricao_municipal:
        _sub(toma, "IM", tomador.inscricao_municipal)
    if tomador.nome:
        _sub(toma, "xNome", tomador.nome[:300])
    end = tomador.endereco
    if end.completo():
        el_end = _sub(toma, "end")
        end_nac = _sub(el_end, "endNac")
        _sub(end_nac, "cMun", "".join(c for c in end.cmun if c.isdigit()))
        _sub(end_nac, "CEP", "".join(c for c in end.cep if c.isdigit()))
        _sub(el_end, "xLgr", end.logradouro)
        _sub(el_end, "nro", end.numero)
        if end.complemento:
            _sub(el_end, "xCpl", end.complemento)
        _sub(el_end, "xBairro", end.bairro)
    if tomador.email:
        _sub(toma, "email", tomador.email)


def _montar_servico(
    inf: etree._Element,
    nota: Nota,
    config: Config,
    nbs_antes_da_descricao: bool,
) -> None:
    serv = _sub(inf, "serv")
    _sub(_sub(serv, "locPrest"), "cLocPrestacao", config.prestador.municipio_ibge)
    cserv = _sub(serv, "cServ")
    _sub(cserv, "cTribNac", config.servico.codigo_tributacao_nacional)
    if nota.codigo_tributacao_municipal:
        _sub(cserv, "cTribMun", nota.codigo_tributacao_municipal)
    nbs = nota.codigo_nbs or config.servico.codigo_nbs
    if nbs_antes_da_descricao:
        if nbs:
            _sub(cserv, "cNBS", nbs)
        _sub(cserv, "xDescServ", nota.descricao)
    else:
        _sub(cserv, "xDescServ", nota.descricao)
        if nbs:
            _sub(cserv, "cNBS", nbs)
    if nota.informacoes_complementares:
        info = _sub(serv, "infoCompl")
        _sub(info, "xInfComp", nota.informacoes_complementares)


def _montar_valores(inf: etree._Element, nota: Nota, config: Config) -> None:
    valores = _sub(inf, "valores")
    _sub(_sub(valores, "vServPrest"), "vServ", f"{nota.valor:.2f}")
    trib = _sub(valores, "trib")
    trib_mun = _sub(trib, "tribMun")
    _sub(trib_mun, "tribISSQN", "1")
    _sub(trib_mun, "tpRetISSQN", "1")
    tot = _sub(trib, "totTrib")
    if config.tributos.p_tot_trib_sn:
        _sub(tot, "pTotTribSN", f"{dec(config.tributos.p_tot_trib_sn):.2f}")
    elif config.tributos.ind_tot_trib:
        _sub(tot, "indTotTrib", config.tributos.ind_tot_trib)
    else:
        percent = _sub(tot, "pTotTrib")
        _sub(percent, "pTotTribFed", f"{dec(config.tributos.p_tot_trib_fed or '0'):.2f}")
        _sub(percent, "pTotTribEst", f"{dec(config.tributos.p_tot_trib_est or '0'):.2f}")
        _sub(percent, "pTotTribMun", f"{dec(config.tributos.p_tot_trib_mun or '0'):.2f}")


def _montar_ibscbs(
    inf: etree._Element,
    nota: Nota,
    config: Config,
    layout: str,
) -> None:
    if layout != "1.02" or not config.emissao.incluir_ibscbs:
        return
    grupo = _sub(inf, "IBSCBS")
    ind_final = nota.ind_final or config.emissao.ind_final
    if ind_final:
        _sub(grupo, "indFinal", ind_final)
    c_ind_op = nota.c_ind_op or config.emissao.c_ind_op
    if c_ind_op:
        _sub(grupo, "cIndOp", c_ind_op)
    valores = _sub(grupo, "valores")
    trib = _sub(valores, "trib")
    _sub(trib, "CST", nota.cst_ibscbs or config.emissao.cst_ibscbs)
    _sub(trib, "cClassTrib", nota.c_class_trib or config.emissao.c_class_trib)


def montar_dps(
    nota: Nota,
    config: Config,
    n_dps: int,
    *,
    ambiente: str | None = None,
    serie: str | None = None,
    layout: str | None = None,
    agora: datetime | None = None,
) -> etree._Element:
    """Monta a árvore da DPS (ainda sem assinatura)."""

    ambiente = ambiente or config.emissao.ambiente
    serie = (serie or config.emissao.serie).zfill(5)
    versao = layout or layout_do_ambiente(ambiente)
    config.prestador.validar()
    tag_doc, doc = config.prestador.documento()
    tipo_inscricao = "2" if tag_doc == "CNPJ" else "1"
    if tag_doc not in {"CNPJ", "CPF"}:
        raise ConfigError("O idDPS exige CNPJ ou CPF do prestador.")
    c_loc = "".join(c for c in config.prestador.municipio_ibge if c.isdigit())
    dps = etree.Element(f"{{{NS}}}DPS", nsmap={None: NS}, versao=versao)
    inf = _sub(dps, "infDPS")
    inf.set("Id", id_dps(c_loc, tipo_inscricao, doc, serie, n_dps))
    _sub(inf, "tpAmb", "2" if ambiente == "restrita" else "1")
    _sub(inf, "dhEmi", _dh_emi(agora))
    _sub(inf, "verAplic", config.emissao.ver_aplic[:20])
    _sub(inf, "serie", serie)
    _sub(inf, "nDPS", str(n_dps))
    _sub(inf, "dCompet", nota.competencia)
    _sub(inf, "tpEmit", "1")
    # A restrita 1.01 (pacote antigo) e a 1.02 exigem finNFSe no infDPS e
    # cNBS antes de xDescServ; a produção 1.01 não.
    exige_fin_nfse = versao == "1.02" or ambiente == "restrita"
    nbs_antes_da_descricao = exige_fin_nfse
    if exige_fin_nfse:
        _sub(inf, "finNFSe", "0")
    _sub(inf, "cLocEmi", c_loc)
    _montar_prestador(inf, config)
    if nota.tomador is not None:
        _montar_tomador(inf, nota.tomador)
    if versao == "1.02":
        # Nesta referência o destinatário é sempre o próprio tomador.
        _sub(inf, "indDest", "0")
    _montar_servico(inf, nota, config, nbs_antes_da_descricao)
    _montar_valores(inf, nota, config)
    _montar_ibscbs(inf, nota, config, versao)
    return dps


def serializar(dps: etree._Element) -> bytes:
    return etree.tostring(dps, encoding="UTF-8", xml_declaration=True)


def xml_texto(dps: etree._Element) -> str:
    return serializar(dps).decode("utf-8")