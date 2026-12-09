"""Fábrica de NFS-e sintética para testes (nenhum dado real)."""

from __future__ import annotations

from lxml import etree

from nfse.dps import NS


def nfse_fake(dps) -> bytes:
    inf = etree.Element(f"{{{NS}}}infNFSe", nsmap={None: NS})
    inf.set("Id", "NFS" + "0" * 50)

    def sub(parent, tag, texto=None):
        el = etree.SubElement(parent, f"{{{NS}}}{tag}")
        if texto is not None:
            el.text = str(texto)
        return el

    sub(inf, "nNFSe", "1")
    sub(inf, "cStat", "100")
    sub(inf, "dhProc", "2026-12-01T12:05:00-03:00")
    sub(inf, "xLocEmi", "Município Fictício - SP")
    emit = sub(inf, "emit")
    sub(emit, "CNPJ", "00000000000000")
    sub(emit, "xNome", "Empresa Fictícia Ltda")
    sub(emit, "IM", "0000000")
    sub(emit, "email", "fiscal@example.com")
    end = sub(emit, "enderNac")
    sub(end, "xLgr", "Rua Fictícia")
    sub(end, "nro", "1")
    sub(end, "xBairro", "Centro")
    sub(end, "cMun", "3550308")
    sub(end, "CEP", "00000000")
    sub(inf, "xTribNac", "Serviços fictícios de teste")
    sub(inf, "xNBS", "NBS fictícia")
    inf.append(dps)
    valores = sub(inf, "valores")
    sub(valores, "vBC", "1500.00")
    sub(valores, "pAliqAplic", "2.00")
    sub(valores, "vISSQN", "30.00")
    sub(valores, "vTotalRet", "0.00")
    sub(valores, "vLiq", "1500.00")
    raiz = etree.Element(f"{{{NS}}}NFSe", nsmap={None: NS}, versao="1.02")
    raiz.append(inf)
    return etree.tostring(raiz, xml_declaration=True, encoding="UTF-8")