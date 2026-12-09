#!/usr/bin/env python3
"""Bloqueia segredos, artefatos e dados reais antes de commit/push/CI.

Verifica:
- arquivos versionados com extensão .p12/.pfx/.pem ou .env;
- pastas de saída, estado, venv e XSDs baixados;
- ocorrências de CNPJ/CPF fora da lista de placeholders fictícios;
- e-mails fora de domínios reservados para exemplos;
- o nome do projeto interno que não pode vazar.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

EXTENSOES_PROIBIDAS = (".p12", ".pfx", ".pem", ".key", ".crt")
PASTAS_PROIBIDAS = {
    "saida", ".venv", "venv", "xsd", ".nfse-estado", "__pycache__",
    ".pytest_cache", ".tmp-xsd",
}
DOCUMENTOS_FICTICIOS = {
    "00000000000000", "00000000000", "11111111111111", "11111111111",
    "00.000.000/0000-00", "000.000.000-00",
}
DOMINIOS_PERMITIDOS = ("example.com", "example.org", "example.net", ".invalid", "localhost")

RE_CNPJ = re.compile(r"(?<!\d)\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}(?!\d)")
RE_CPF = re.compile(r"(?<!\d)\d{3}\.\d{3}\.\d{3}-\d{2}(?!\d)")
RE_DOCUMENTO = re.compile(r"(?<!\d)(?:\d{14}|\d{11})(?!\d)")
RE_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
RE_NOME_INTERNO = re.compile("ga" + "uss", re.IGNORECASE)


def _arquivos_versionados() -> list[str]:
    try:
        saida = subprocess.run(
            ["git", "ls-files", "-z"], capture_output=True, check=True
        ).stdout
        return [p for p in saida.decode("utf-8", errors="replace").split("\0") if p]
    except (subprocess.CalledProcessError, FileNotFoundError):
        return [
            str(p.relative_to(Path.cwd()))
            for p in Path.cwd().rglob("*")
            if p.is_file() and ".git" not in p.parts
        ]


def _permitido(valor: str) -> bool:
    return valor in DOCUMENTOS_FICTICIOS


def main() -> int:
    problemas: list[str] = []
    for nome in _arquivos_versionados():
        caminho = Path(nome)
        if caminho.name == ".env":
            problemas.append(f"{nome}: arquivo .env versionado")
        if caminho.suffix.lower() in EXTENSOES_PROIBIDAS:
            problemas.append(f"{nome}: certificado/chave versionado")
        if any(parte in PASTAS_PROIBIDAS or parte.startswith("saida-")
               for parte in caminho.parts[:-1]):
            problemas.append(f"{nome}: artefato de pasta proibida")
        if not caminho.is_file() or caminho.suffix.lower() in {".png", ".pdf", ".zip"}:
            continue
        try:
            texto = caminho.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for valor in RE_CNPJ.findall(texto) + RE_CPF.findall(texto) + RE_DOCUMENTO.findall(texto):
            if not _permitido(valor):
                problemas.append(f"{nome}: possível documento real: {valor}")
        for email in RE_EMAIL.findall(texto):
            dominio = email.rsplit("@", 1)[-1].lower()
            if not any(dominio == d or dominio.endswith(d) for d in DOMINIOS_PERMITIDOS):
                problemas.append(f"{nome}: possível e-mail real: {email}")
        if RE_NOME_INTERNO.search(texto):
            problemas.append(f"{nome}: nome de projeto interno encontrado")
    if problemas:
        print("Varredura bloqueou o envio:\n", file=sys.stderr)
        for problema in sorted(set(problemas)):
            print(f"- {problema}", file=sys.stderr)
        return 1
    print("Varredura OK: nenhum certificado, .env, artefato ou dado real encontrado.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())