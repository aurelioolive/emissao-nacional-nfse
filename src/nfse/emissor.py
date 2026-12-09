"""Fluxo de emissão: DPS → assinatura → validação XSD → envio → consulta."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .assinatura import assinar_dps
from .certificado import carregar_pkcs12, sessao_mtls
from .cliente import ClienteSefin
from .config import Config
from .dps import Nota, layout_do_ambiente, montar_dps
from .estado import Estado
from .validacao import validar_dps


class EmissaoCancelada(RuntimeError):
    """Operador não confirmou a emissão em produção."""


@dataclass
class ResultadoExecucao:
    emitidas: int = 0
    rejeitadas: int = 0
    puladas: int = 0
    validadas: int = 0
    arquivos: list[Path] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.rejeitadas == 0


def _nome_seguro(arquivo: str) -> str:
    nome = Path(arquivo).name
    limpo = "".join(c if (c.isalnum() or c in "._-") else "_" for c in nome)
    return limpo.strip(".") or "nota"


def _id_dps(config: Config, serie: str, n_dps: int) -> str:
    tag, doc = config.prestador.documento()
    if tag not in {"CNPJ", "CPF"}:
        raise ValueError("O idDPS exige CNPJ ou CPF do prestador.")
    tipo = "2" if tag == "CNPJ" else "1"
    c_loc = "".join(c for c in config.prestador.municipio_ibge if c.isdigit())
    return f"DPS{c_loc}{tipo}{doc.zfill(14)}{serie.zfill(5)}{str(n_dps).zfill(15)}"


def _salvar_json(caminho: Path, dados) -> None:
    caminho.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")


def emitir_notas(
    notas: list[Nota],
    config: Config,
    *,
    certificado: str | Path,
    senha_certificado: str | None = None,
    ambiente: str,
    serie: str,
    dry_run: bool,
    pasta_saida: str | Path = "saida",
    estado_dir: str | Path = ".nfse-estado",
    cliente: ClienteSefin | None = None,
    gerar_pdf: bool = True,
    confirmar: Callable[[str], str] = input,
) -> ResultadoExecucao:
    """Executa o fluxo para uma lista de notas.

    Em produção, sem ``dry_run``, o operador precisa digitar ``EMITIR`` antes
    de qualquer envio. A primeira rejeição interrompe o lote.
    """

    if ambiente not in {"restrita", "producao"}:
        raise ValueError(f"Ambiente inválido: {ambiente}")
    resultado = ResultadoExecucao()
    pasta = Path(pasta_saida) / ambiente
    pasta.mkdir(parents=True, exist_ok=True)
    estado = Estado.para(estado_dir, ambiente, serie)
    layout = layout_do_ambiente(ambiente, config.emissao.leiaute or None)

    pendentes = [n for n in notas if not estado.ja_emitida(n.arquivo)]
    resultado.puladas = len(notas) - len(pendentes)
    for nota in notas:
        chave = estado.ja_emitida(nota.arquivo)
        if chave:
            print(f"- {nota.arquivo}: já emitida ({chave}), pulando")

    if not dry_run and ambiente == "producao" and pendentes:
        total = sum((n.valor for n in pendentes), start=0)
        print(f"\nPRODUÇÃO: {len(pendentes)} nota(s) fiscal(is) de verdade, total R$ {total:.2f}")
        for nota in pendentes:
            nome = nota.tomador.nome if nota.tomador else "(sem tomador)"
            print(f"  {nota.arquivo}: {nome} R$ {nota.valor:.2f} competência {nota.competencia}")
        if confirmar("Digite EMITIR para confirmar: ").strip() != "EMITIR":
            raise EmissaoCancelada("Cancelado pelo operador.")

    chave_privada, cert = carregar_pkcs12(certificado, senha_certificado)
    contexto = None
    if not dry_run and cliente is None:
        contexto = sessao_mtls(chave_cert=(chave_privada, cert))
        sessao = contexto.__enter__()
        cliente = ClienteSefin(sessao, ambiente)

    n_local = estado.ultimo_n_dps
    resumo: list[dict] = []
    try:
        for nota in pendentes:
            n_dps = max(n_local, estado.ultimo_n_dps) + 1
            if not dry_run:
                assert cliente is not None
                while cliente.dps_em_uso(_id_dps(config, serie, n_dps)):
                    print(f"  série {int(serie)} nº {n_dps} já usada por outra NFS-e, pulando")
                    n_dps += 1
            dps = montar_dps(nota, config, n_dps, ambiente=ambiente, serie=serie, layout=layout)
            xml_assinado = assinar_dps(dps, chave_privada, cert)
            # Valida exatamente os bytes que serão enviados.
            validar_dps(xml_assinado, ambiente, versao=layout)
            nome_base = _nome_seguro(nota.arquivo)
            caminho_dps = pasta / f"{nome_base}-DPS.xml"
            caminho_dps.write_bytes(xml_assinado)
            resultado.arquivos.append(caminho_dps)

            if dry_run:
                resultado.validadas += 1
                n_local = n_dps
                print(f"- {nota.arquivo}: DPS montada, assinada e válida no XSD (não enviada)")
                continue

            assert cliente is not None
            # Reserva o número imediatamente antes do envio.
            estado.ultimo_n_dps = n_dps
            estado.salvar()
            resposta = cliente.emitir(xml_assinado)
            if resposta.autorizada:
                chave = resposta.chave or ""
                estado.registrar_emissao(nota.arquivo, chave)
                n_local = n_dps
                resultado.emitidas += 1
                caminho_nf = None
                if resposta.nfse_xml:
                    caminho_nf = pasta / f"{nome_base}-NF.xml"
                    caminho_nf.write_bytes(resposta.nfse_xml)
                    resultado.arquivos.append(caminho_nf)
                alertas = "; ".join(resposta.alertas)
                print(f"- {nota.arquivo}: EMITIDA chave {chave}"
                      + (f" | alertas: {alertas}" if alertas else ""))
                resumo.append({"arquivo": nota.arquivo, "chave": chave,
                               "valor": f"{nota.valor:.2f}"})
                if gerar_pdf and caminho_nf is not None:
                    try:
                        from .danfse import gerar_danfse

                        caminho_pdf = caminho_nf.with_suffix(".pdf")
                        caminho_pdf.write_bytes(gerar_danfse(caminho_nf.read_bytes()))
                        resultado.arquivos.append(caminho_pdf)
                        print(f"  DANFSe: {caminho_pdf}")
                    except Exception as exc:
                        print(f"  DANFSe falhou ({exc}); rode `nfse danfse` depois")
            else:
                resultado.rejeitadas += 1
                caminho_erro = pasta / f"{nome_base}-erro.json"
                _salvar_json(caminho_erro, resposta.bruto)
                resultado.arquivos.append(caminho_erro)
                erros = resposta.erros or resposta.bruto
                print(f"- {nota.arquivo}: REJEITADA HTTP {resposta.http}: "
                      f"{json.dumps(erros, ensure_ascii=False)}")
                break  # para na primeira rejeição para não queimar numeração
    finally:
        if contexto is not None:
            contexto.__exit__(None, None, None)

    if resumo:
        caminho_resumo = pasta / "resumo.json"
        _salvar_json(caminho_resumo, resumo)
        resultado.arquivos.append(caminho_resumo)
    print(f"Arquivos em {pasta}")
    return resultado