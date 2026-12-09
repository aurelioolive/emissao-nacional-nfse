"""DANFSe local no leiaute da NT 008.

A API oficial de geração do DANFSe foi desativada em 03/08/2026. Este módulo
gera um PDF multiplataforma a partir do XML da NFS-e, usando ReportLab para o
PDF e ``qrcode`` para o QR Code. Não há dependência de macOS, Chrome ou Swift.

O documento é uma representação auxiliar compacta dos campos da NT 008; confira
o leiaute oficial antes de usar em produção.
"""

from __future__ import annotations

import html
import io
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

import qrcode
from lxml import etree
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

NS = {"n": "http://www.sped.fazenda.gov.br/nfse"}


class DanfseError(ValueError):
    """XML de entrada não é uma NFS-e utilizável."""


def _t(el, caminho: str) -> str:
    if el is None:
        return ""
    achado = el.find(caminho, NS)
    return (achado.text or "").strip() if achado is not None and achado.text else ""


def _fmt_doc(valor: str) -> str:
    d = "".join(c for c in valor if c.isdigit())
    if len(d) == 14:
        return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}"
    if len(d) == 11:
        return f"{d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}"
    return valor or "-"


def _fmt_cep(valor: str) -> str:
    d = "".join(c for c in valor if c.isdigit()).zfill(8)
    return f"{d[:5]}-{d[5:]}" if d.strip("0") else "-"


def _fmt_data(valor: str, hora: bool = True) -> str:
    if not valor:
        return "-"
    try:
        dt = datetime.fromisoformat(valor[:19])
    except ValueError:
        return valor
    return dt.strftime("%d/%m/%Y %H:%M:%S" if hora else "%d/%m/%Y")


def _brl(valor: str | Decimal) -> str:
    if valor in ("", None):
        return "-"
    try:
        numero = Decimal(str(valor))
    except InvalidOperation:
        return str(valor)
    return "R$ " + f"{numero:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _endereco(*partes: str) -> str:
    return ", ".join(p for p in partes if p) or "-"


def _qr_png(url: str) -> bytes:
    qr = qrcode.QRCode(border=1, box_size=4)
    qr.add_data(url)
    qr.make(fit=True)
    imagem = qr.make_image(fill_color="black", back_color="white").convert("RGB")
    buffer = io.BytesIO()
    imagem.save(buffer, format="PNG")
    return buffer.getvalue()


def _estilos():
    return {
        "titulo": ParagraphStyle("titulo", fontName="Helvetica-Bold", fontSize=9,
                                 leading=11, alignment=1),
        "secao": ParagraphStyle("secao", fontName="Helvetica-Bold", fontSize=7,
                                leading=9, backColor=colors.lightgrey),
        "label": ParagraphStyle("label", fontName="Helvetica-Bold", fontSize=5.8,
                                leading=7),
        "valor": ParagraphStyle("valor", fontName="Helvetica", fontSize=7,
                                leading=8.5),
        "chave": ParagraphStyle("chave", fontName="Helvetica-Bold", fontSize=9,
                                leading=11),
        "info": ParagraphStyle("info", fontName="Helvetica", fontSize=7,
                               leading=9),
        "qrtexto": ParagraphStyle("qrtexto", fontName="Helvetica", fontSize=5.5,
                                  leading=7, alignment=1),
        "aviso": ParagraphStyle("aviso", fontName="Helvetica-Bold", fontSize=8,
                                leading=10, alignment=1, textColor=colors.red),
    }


def _celula(label: str, valor: str, estilos) -> list:
    return [
        Paragraph(html.escape(label), estilos["label"]),
        Paragraph(html.escape(valor or "-"), estilos["valor"]),
    ]


def _bloco(titulo: str, pares: list[tuple[str, str]], estilos) -> Table:
    linhas = []
    for i in range(0, len(pares), 2):
        esquerda = _celula(*pares[i], estilos)
        direita = _celula(*pares[i + 1], estilos) if i + 1 < len(pares) else ["", ""]
        linhas.append(esquerda + direita)
    tabela = Table(linhas, colWidths=[28 * mm, 62 * mm, 28 * mm, 62 * mm])
    tabela.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.5, colors.black),
        ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    return Table(
        [[Paragraph(html.escape(titulo.upper()), estilos["secao"])], [tabela]],
        colWidths=[180 * mm],
        style=TableStyle([
            ("BOX", (0, 0), (-1, -1), 0.5, colors.black),
            ("LEFTPADDING", (0, 0), (-1, 0), 3),
            ("BOTTOMPADDING", (0, 0), (-1, 0), 2),
            ("LEFTPADDING", (0, 1), (-1, 1), 0),
            ("RIGHTPADDING", (0, 1), (-1, 1), 0),
            ("TOPPADDING", (0, 1), (-1, 1), 0),
            ("BOTTOMPADDING", (0, 1), (-1, 1), 0),
        ]),
    )


def gerar_danfse(xml: bytes | str | Path) -> bytes:
    """Gera o PDF (bytes) a partir do XML da NFS-e ou do caminho do arquivo."""

    bruto = Path(xml).read_bytes() if isinstance(xml, (str, Path)) else xml
    parser = etree.XMLParser(resolve_entities=False, no_network=True)
    try:
        doc = etree.fromstring(bruto, parser=parser)
    except etree.XMLSyntaxError as exc:
        raise DanfseError(f"XML inválido: {exc}") from exc
    inf = doc.find("n:infNFSe", NS)
    if inf is None:
        raise DanfseError("XML não contém infNFSe; informe o XML da NFS-e, não o da DPS.")
    dps = inf.find("n:DPS/n:infDPS", NS)
    if dps is None:
        raise DanfseError("NFS-e sem DPS embutida; não é possível montar o DANFSe.")

    chave = (inf.get("Id") or "")[3:] or "-"
    tp_amb = _t(dps, "n:tpAmb") or "1"
    emit = inf.find("n:emit", NS)
    toma = dps.find("n:toma", NS)
    estilos = _estilos()
    story: list = []

    titulo = [
        Paragraph("NFS-e<br/><font size=6>Nota Fiscal de Serviço eletrônica</font>",
                  estilos["titulo"]),
        Paragraph("DANFSe v2.0<br/><font size=7>Documento Auxiliar da NFS-e</font>",
                  estilos["titulo"]),
        Paragraph(html.escape(_t(inf, "n:xLocEmi") or "-"),
                  ParagraphStyle("mun", parent=estilos["titulo"], fontSize=8)),
    ]
    if tp_amb == "2":
        story.append(Paragraph("NFS-e SEM VALIDADE JURÍDICA — PRODUÇÃO RESTRITA",
                               estilos["aviso"]))
    cabecalho = Table([titulo], colWidths=[45 * mm, 90 * mm, 45 * mm])
    cabecalho.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.5, colors.black),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(cabecalho)

    consulta = (
        "https://www.producaorestrita.nfse.gov.br/consultapublica"
        if tp_amb == "2"
        else "https://www.nfse.gov.br/ConsultaPublica/"
    )
    url_qr = f"{consulta}?tpc=1&chave={chave}"
    qr = Image(io.BytesIO(_qr_png(url_qr)), width=28 * mm, height=28 * mm)
    qr.hAlign = "CENTER"
    identificacao = Table(
        [[
            [Paragraph("Chave de Acesso da NFS-e", estilos["label"]),
             Paragraph(html.escape(chave), estilos["chave"]),
             Paragraph("A autenticidade pode ser verificada pela leitura do QR Code "
                       "ou pela consulta da chave no portal nacional da NFS-e.",
                       estilos["info"])],
            [qr, Paragraph("Consulta pela chave de acesso", estilos["qrtexto"])],
        ]],
        colWidths=[145 * mm, 35 * mm],
        style=TableStyle([
            ("BOX", (0, 0), (-1, -1), 0.5, colors.black),
            ("LINEBEFORE", (1, 0), (1, 0), 0.5, colors.black),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]),
    )
    story.append(identificacao)

    ident = [
        ("Número da NFS-e", _t(inf, "n:nNFSe")),
        ("Competência", _fmt_data(_t(dps, "n:dCompet"), hora=False)),
        ("Emissão da NFS-e", _fmt_data(_t(inf, "n:dhProc"))),
        ("Número/Série da DPS", f"{_t(dps, 'n:nDPS')} / {_t(dps, 'n:serie').lstrip('0')}"),
        ("Emissão da DPS", _fmt_data(_t(dps, "n:dhEmi"))),
        ("Situação", "NFS-e Gerada" if _t(inf, "n:cStat") == "100" else _t(inf, "n:cStat")),
    ]
    story.append(_bloco("Identificação", ident, estilos))

    doc_emit = _t(emit, "n:CNPJ") or _t(emit, "n:CPF") or _t(emit, "n:NIF")
    prestador = [
        ("CNPJ/CPF/NIF", _fmt_doc(doc_emit)),
        ("Inscrição Municipal", _t(emit, "n:IM")),
        ("Nome/Empresarial", _t(emit, "n:xNome")),
        ("E-mail", _t(emit, "n:email")),
        ("Endereço", _endereco(_t(emit, "n:enderNac/n:xLgr"),
                               _t(emit, "n:enderNac/n:nro"),
                               _t(emit, "n:enderNac/n:xCpl"),
                               _t(emit, "n:enderNac/n:xBairro"))),
        ("Município/IBGE/CEP", _endereco(_t(emit, "n:enderNac/n:cMun"),
                                          _fmt_cep(_t(emit, "n:enderNac/n:CEP")))),
    ]
    story.append(_bloco("Prestador / Fornecedor", prestador, estilos))

    if toma is None:
        story.append(_bloco("Tomador / Adquirente",
                            [("Identificação", "TOMADOR NÃO IDENTIFICADO NA NFS-e")], estilos))
    else:
        doc_toma = (_t(toma, "n:CNPJ") or _t(toma, "n:CPF") or _t(toma, "n:NIF")
                    or _t(toma, "n:cNaoNIF"))
        tomador = [
            ("CNPJ/CPF/NIF", _fmt_doc(doc_toma)),
            ("Inscrição Municipal", _t(toma, "n:IM")),
            ("Nome/Empresarial", _t(toma, "n:xNome")),
            ("E-mail", _t(toma, "n:email")),
            ("Endereço", _endereco(_t(toma, "n:end/n:xLgr"), _t(toma, "n:end/n:nro"),
                                   _t(toma, "n:end/n:xCpl"), _t(toma, "n:end/n:xBairro"))),
            ("Município/IBGE/CEP", _endereco(_t(toma, "n:end/n:endNac/n:cMun"),
                                              _fmt_cep(_t(toma, "n:end/n:endNac/n:CEP")))),
        ]
        story.append(_bloco("Tomador / Adquirente", tomador, estilos))

    servico = [
        ("Código de Tributação Nacional", _t(dps, "n:serv/n:cServ/n:cTribNac")),
        ("Código de Tributação Municipal", _t(dps, "n:serv/n:cServ/n:cTribMun")),
        ("Código NBS", _t(dps, "n:serv/n:cServ/n:cNBS")),
        ("Local da Prestação", _t(dps, "n:serv/n:locPrest/n:cLocPrestacao")),
        ("Descrição do Serviço", _t(dps, "n:serv/n:cServ/n:xDescServ")),
        ("Descrição NBS", _t(inf, "n:xNBS")),
    ]
    story.append(_bloco("Serviço Prestado", servico, estilos))

    trib_mun = [
        ("Tributação do ISSQN", _t(dps, "n:valores/n:trib/n:tribMun/n:tribISSQN")),
        ("Retenção do ISSQN", _t(dps, "n:valores/n:trib/n:tribMun/n:tpRetISSQN")),
        ("BC do ISSQN", _brl(_t(inf, "n:valores/n:vBC"))),
        ("Alíquota Aplicada", (_t(inf, "n:valores/n:pAliqAplic") + "%")
         if _t(inf, "n:valores/n:pAliqAplic") else "-"),
        ("ISSQN Apurado", _brl(_t(inf, "n:valores/n:vISSQN"))),
        ("Total das Retenções", _brl(_t(inf, "n:valores/n:vTotalRet") or "0")),
    ]
    story.append(_bloco("Tributação Municipal (ISSQN)", trib_mun, estilos))

    totais = [
        ("Valor do Serviço", _brl(_t(dps, "n:valores/n:vServPrest/n:vServ"))),
        ("Desconto Incondicionado", _brl(_t(dps, "n:valores/n:vDescCondIncond/n:vDescIncond"))),
        ("Desconto Condicionado", _brl(_t(dps, "n:valores/n:vDescCondIncond/n:vDescCond"))),
        ("Valor Líquido da NFS-e", _brl(_t(inf, "n:valores/n:vLiq"))),
    ]
    story.append(_bloco("Valor Total da NFS-e", totais, estilos))

    info = []
    p_tot = _t(dps, "n:valores/n:trib/n:totTrib/n:pTotTribSN")
    v_serv = _t(dps, "n:valores/n:vServPrest/n:vServ")
    if p_tot and v_serv:
        try:
            aprox = Decimal(v_serv) * Decimal(p_tot) / 100
            info.append(
                f"Totais aproximados dos tributos (Lei 12.741/2012): "
                f"{p_tot.replace('.', ',')}% do valor do serviço, {_brl(aprox)} "
                f"(Simples Nacional)."
            )
        except InvalidOperation:
            pass
    if _t(dps, "n:xInfComp"):
        info.append(_t(dps, "n:xInfComp"))
    story.append(Spacer(1, 2 * mm))
    story.append(_bloco("Informações Complementares", [("Observações", "\n".join(info) or "-")],
                        estilos))

    buffer = io.BytesIO()
    pdf = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=12 * mm,
        rightMargin=12 * mm,
        topMargin=10 * mm,
        bottomMargin=10 * mm,
        title=f"DANFSe {chave}",
        author="nfse-nacional-referencia",
    )
    pdf.build(story)
    return buffer.getvalue()