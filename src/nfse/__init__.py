"""Implementação de referência para NFS-e do Sistema Nacional (Sefin)."""

from .config import Config
from .dps import Nota, Tomador, montar_dps
from .emissor import emitir_notas

__all__ = ["Config", "Nota", "Tomador", "montar_dps", "emitir_notas"]
__version__ = "0.1.0"