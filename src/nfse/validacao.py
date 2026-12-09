"""Validação do XML final da DPS contra os XSDs oficiais.

Os XSDs não são redistribuídos neste repositório. Rode
``python scripts/baixar_xsds.py`` para baixá-los do portal oficial.
A validação acontece sobre os bytes serializados que serão enviados.

Alguns pacotes oficiais usam âncoras ``^`` e ``$`` nas expressões regulares
(recurso de XSD 1.1). O libxml2, usado pelo lxml, implementa XSD 1.0 e trata
essas âncoras como caracteres literais, rejeitando qualquer valor. Para esses
pacotes, a validação usa uma cópia temporária dos XSDs sem as âncoras; como o
``xs:pattern`` do XSD 1.0 já casa o valor inteiro, a semântica é a mesma.
"""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path

from lxml import etree

RAIZ = Path(__file__).resolve().parents[2]
DIR_XSD = RAIZ / "xsd"


def _dir_xsd() -> Path:
    return Path(os.environ.get("NFSE_XSD_DIR", str(DIR_XSD)))

_ANCORAS = re.compile(r'(<xs:pattern\b[^>]*\bvalue=")\^([^"^]*?)\$(")')


class ValidacaoError(ValueError):
    """XML não aderente ao esquema ou XSD indisponível."""


def diretorio_xsd(ambiente: str, raiz: Path | None = None, versao: str | None = None) -> Path:
    base = (raiz or _dir_xsd()) / ambiente
    if not base.is_dir():
        raise ValidacaoError(
            f"XSDs não encontrados em {base}. Rode: python scripts/baixar_xsds.py"
        )
    if versao:
        pasta = base / versao
        if not (pasta / f"DPS_v{versao}.xsd").is_file():
            raise ValidacaoError(
                f"XSD do leiaute {versao} não encontrado em {pasta}. "
                "Rode: python scripts/baixar_xsds.py"
                + (" --incluir-producao-1.02" if versao == "1.02" and ambiente == "producao" else "")
            )
        return pasta
    candidatos = sorted(
        (p for p in base.iterdir() if p.is_dir() and (p / f"DPS_v{p.name}.xsd").exists()),
        key=lambda p: p.name,
        reverse=True,
    )
    if not candidatos:
        raise ValidacaoError(
            f"Nenhum DPS_v*.xsd em {base}. Rode: python scripts/baixar_xsds.py"
        )
    return candidatos[0]


def versao_xsd(ambiente: str, raiz: Path | None = None) -> str:
    return diretorio_xsd(ambiente, raiz).name


def _compilar_schema(pasta: Path) -> etree.XMLSchema:
    xsd = pasta / f"DPS_v{pasta.name}.xsd"
    textos = {p.name: p.read_text(encoding="utf-8") for p in pasta.glob("*.xsd")}
    if not any(_ANCORAS.search(texto) for texto in textos.values()):
        return etree.XMLSchema(etree.parse(str(xsd)))
    with tempfile.TemporaryDirectory(prefix="nfse-xsd-") as tmp:
        for nome, texto in textos.items():
            (Path(tmp) / nome).write_text(_ANCORAS.sub(r"\1\2\3", texto), encoding="utf-8")
        return etree.XMLSchema(etree.parse(str(Path(tmp) / xsd.name)))


def validar_dps(
    xml: bytes,
    ambiente: str,
    raiz: Path | None = None,
    versao: str | None = None,
) -> None:
    """Valida os bytes finais da DPS; levanta ``ValidacaoError`` em caso de erro."""

    pasta = diretorio_xsd(ambiente, raiz, versao)
    try:
        schema = _compilar_schema(pasta)
    except etree.XMLSchemaError as exc:
        raise ValidacaoError(f"Não foi possível compilar os XSDs de {pasta}: {exc}") from exc
    try:
        doc = etree.fromstring(xml)
    except etree.XMLSyntaxError as exc:
        raise ValidacaoError(f"XML da DPS malformado: {exc}") from exc
    if not schema.validate(doc):
        erros = "; ".join(f"linha {e.line}: {e.message}" for e in schema.error_log)
        raise ValidacaoError(f"DPS inválida no XSD DPS_v{pasta.name}.xsd: {erros}")