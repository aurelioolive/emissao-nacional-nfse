"""Estado local da numeração da DPS.

O número é reservado e persistido **antes** do envio, para evitar E0014
(duplicidade de série/número). O estado também registra as notas já emitidas,
permitindo retomar um CSV sem duplicar notas.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path


class Estado:
    def __init__(self, caminho: str | Path):
        self.caminho = Path(caminho)
        self.ultimo_n_dps = 0
        self.emitidas: dict[str, str] = {}
        if self.caminho.is_file():
            dados = json.loads(self.caminho.read_text(encoding="utf-8"))
            self.ultimo_n_dps = int(dados.get("ultimo_nDPS", 0))
            self.emitidas = dict(dados.get("emitidas", {}))

    @classmethod
    def para(cls, diretorio: str | Path, ambiente: str, serie: str) -> "Estado":
        return cls(Path(diretorio) / f"estado-{ambiente}-serie{int(serie)}.json")

    def ja_emitida(self, arquivo: str) -> str | None:
        return self.emitidas.get(arquivo)

    def reservar_proximo(self) -> int:
        self.ultimo_n_dps += 1
        self.salvar()
        return self.ultimo_n_dps

    def registrar_emissao(self, arquivo: str, chave: str) -> None:
        self.emitidas[arquivo] = chave
        self.salvar()

    def salvar(self) -> None:
        self.caminho.parent.mkdir(parents=True, exist_ok=True)
        conteudo = json.dumps(
            {"ultimo_nDPS": self.ultimo_n_dps, "emitidas": self.emitidas},
            ensure_ascii=False,
            indent=1,
        )
        # Escrita atômica: um crash não deixa o estado truncado.
        fd, tmp = tempfile.mkstemp(dir=self.caminho.parent, prefix=".estado-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(conteudo)
            os.replace(tmp, self.caminho)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise