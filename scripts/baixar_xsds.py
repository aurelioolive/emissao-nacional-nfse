#!/usr/bin/env python3
"""Baixa os XSDs oficiais da NFS-e Nacional do portal gov.br.

Os esquemas não são versionados aqui: o portal publica o conteúdo sob
CC BY-ND e os pacotes mudam com as notas técnicas. Este script baixa os ZIPs
oficiais e extrai apenas os arquivos .xsd para ``xsd/``.

Uso:
    python scripts/baixar_xsds.py
    python scripts/baixar_xsds.py --apenas restrita
    python scripts/baixar_xsds.py --url-restrita https://.../outro-pacote.zip --versao-restrita 1.01
"""

from __future__ import annotations

import argparse
import io
import ssl
import sys
import urllib.request
import zipfile
from pathlib import Path


def _contexto_ssl():
    """Usa o bundle do certifi quando disponível (Python do macOS não traz CAs)."""

    try:
        import certifi
    except ImportError:
        return None
    return ssl.create_default_context(cafile=certifi.where())

RAIZ = Path(__file__).resolve().parents[1]

URL_PRODUCAO = (
    "https://www.gov.br/nfse/pt-br/biblioteca/documentacao-tecnica/"
    "documentacao-atual/esquemas-xsd-v1.01-20260209.zip"
)
URL_RESTRITA = (
    "https://www.gov.br/nfse/pt-br/biblioteca/documentacao-tecnica/"
    "producao-restrita/esquemas-xsd-producao-restrita-20261208.zip"
)
URL_PRODUCAO_102 = (
    "https://www.gov.br/nfse/pt-br/biblioteca/documentacao-tecnica/"
    "documentacao-atual/esquemas-xsd-v1.02-20261208.zip"
)


def _baixar(url: str) -> bytes:
    print(f"Baixando {url}")
    requisicao = urllib.request.Request(url, headers={"User-Agent": "nfse-referencia/0.1"})
    with urllib.request.urlopen(
        requisicao, timeout=120, context=_contexto_ssl()
    ) as resposta:
        return resposta.read()



def _extrair_diretorio(zip_bytes: bytes, diretorio: str, destino: Path) -> int:
    destino.mkdir(parents=True, exist_ok=True)
    prefixo = tuple(Path(diretorio).parts)
    total = 0
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as pacote:
        for nome in pacote.namelist():
            partes = Path(nome).parts
            if len(partes) != len(prefixo) + 1 or partes[: len(prefixo)] != prefixo:
                continue
            if not nome.endswith(".xsd"):
                continue
            (destino / partes[-1]).write_bytes(pacote.read(nome))
            total += 1
    if total == 0:
        raise RuntimeError(f"Nenhum XSD encontrado em {diretorio} no pacote.")
    return total


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apenas", choices=("producao", "restrita"))
    parser.add_argument("--destino", default=str(RAIZ / "xsd"))
    parser.add_argument("--url-producao", default=URL_PRODUCAO)
    parser.add_argument("--url-restrita", default=URL_RESTRITA)
    parser.add_argument("--versao-producao", default="1.01")
    parser.add_argument("--versao-restrita", default="1.02")
    parser.add_argument(
        "--incluir-producao-1.02",
        dest="incluir_producao_102",
        action="store_true",
        help="baixa também o Ambiente 2 de produção (leiaute 1.02/NT 009)",
    )
    args = parser.parse_args(argv)

    base = Path(args.destino)
    try:
        if args.apenas != "restrita":
            total = _extrair_diretorio(
                _baixar(args.url_producao),
                f"Schemas/{args.versao_producao}",
                base / "producao" / args.versao_producao,
            )
            print(f"Produção: {total} XSDs em {base / 'producao' / args.versao_producao}")
        if args.incluir_producao_102:
            total = _extrair_diretorio(
                _baixar(URL_PRODUCAO_102), "1.02",
                base / "producao" / "1.02",
            )
            print(f"Produção 1.02: {total} XSDs em {base / 'producao' / '1.02'}")
        if args.apenas != "producao":
            total = _extrair_diretorio(
                _baixar(args.url_restrita),
                args.versao_restrita,
                base / "restrita" / args.versao_restrita,
            )
            print(f"Restrita: {total} XSDs em {base / 'restrita' / args.versao_restrita}")
    except Exception as exc:
        print(f"erro ao baixar XSDs: {exc}", file=sys.stderr)
        print(
            "Confira os links em https://www.gov.br/nfse/pt-br/biblioteca/"
            "documentacao-tecnica e use --url-producao/--url-restrita.",
            file=sys.stderr,
        )
        return 1
    print("Pronto. Os XSDs ficam fora do Git (xsd/ está no .gitignore).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())