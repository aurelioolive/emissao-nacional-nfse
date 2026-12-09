"""Interface de linha de comando da referência de NFS-e Nacional."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .certificado import CertificadoError, sessao_mtls
from .cliente import ClienteError, ClienteSefin
from .config import AMBIENTES, Config, ConfigError, Emissao
from .danfse import DanfseError, gerar_danfse
from .dps import id_dps as _id_dps
from .dps import ler_csv
from .emissor import EmissaoCancelada, emitir_notas
from .validacao import ValidacaoError


def _config(caminho: str | None, ambiente: str | None, serie: str | None) -> Config:
    cfg = Config.carregar(caminho)
    emissao = cfg.emissao
    if ambiente:
        emissao = Emissao(**{**emissao.__dict__, "ambiente": ambiente})
    if serie:
        emissao = Emissao(**{**emissao.__dict__, "serie": serie})
    return Config(
        prestador=cfg.prestador,
        regime=cfg.regime,
        servico=cfg.servico,
        tributos=cfg.tributos,
        emissao=emissao,
    )


def _certificado(args) -> str:
    cert = args.cert or os.environ.get("NFSE_CERT_PATH")
    if not cert:
        raise ConfigError("Informe --cert ou defina NFSE_CERT_PATH.")
    return cert


def _cmd_emitir(args) -> int:
    cfg = _config(args.config, args.ambiente, args.serie)
    cfg.validar()
    notas = ler_csv(args.csv)
    ambiente = cfg.emissao.ambiente
    resultado = emitir_notas(
        notas,
        cfg,
        certificado=_certificado(args),
        ambiente=ambiente,
        serie=cfg.emissao.serie,
        dry_run=args.dry_run,
        pasta_saida=args.saida,
        estado_dir=args.estado_dir,
        gerar_pdf=not args.sem_danfse,
    )
    return 0 if resultado.ok else 1


def _id_dps_config(cfg: Config, serie: str, n_dps: int) -> str:
    tag, doc = cfg.prestador.documento()
    if tag not in {"CNPJ", "CPF"}:
        raise ConfigError("O idDPS exige CNPJ ou CPF do prestador.")
    tipo = "2" if tag == "CNPJ" else "1"
    c_loc = "".join(c for c in cfg.prestador.municipio_ibge if c.isdigit())
    return _id_dps(c_loc, tipo, doc, serie, n_dps)


def _cmd_consultar(args) -> int:
    cfg = _config(args.config, args.ambiente, args.serie)
    cfg.validar()
    with sessao_mtls(_certificado(args)) as sessao:
        cliente = ClienteSefin(sessao, cfg.emissao.ambiente)
        if args.chave:
            http, corpo = cliente.consultar_nfse(args.chave)
            print(f"HTTP {http} {json.dumps(corpo, ensure_ascii=False)}")
            if args.saida and corpo.get("nfseXmlGZipB64"):
                destino = Path(args.saida)
                destino.mkdir(parents=True, exist_ok=True)
                xml = cliente.descompactar(corpo["nfseXmlGZipB64"])
                (destino / f"{args.chave}-NF.xml").write_bytes(xml)
                print(f"XML salvo em {destino / f'{args.chave}-NF.xml'}")
            return 0 if http == 200 else 1
        ids = []
        if args.id_dps:
            ids = [args.id_dps]
        else:
            inicio, _, fim = args.numeros.partition("-")
            for numero in range(int(inicio), int(fim or inicio) + 1):
                ids.append(_id_dps_config(cfg, cfg.emissao.serie, numero))
        falhas = 0
        for id_dps in ids:
            http, corpo = cliente.consultar_dps_por_id(id_dps)
            if http == 404:
                print(f"{id_dps}: livre (HTTP 404)")
                continue
            chave = corpo.get("chaveAcesso") if isinstance(corpo, dict) else None
            print(f"{id_dps}: HTTP {http} chave {chave or '-'} "
                  f"{'' if chave else json.dumps(corpo, ensure_ascii=False)}")
            if http not in (200, 404):
                falhas += 1
        return 1 if falhas else 0


def _cmd_danfse(args) -> int:
    falhas = 0
    for item in args.xml:
        origem = Path(item)
        try:
            pdf = gerar_danfse(origem)
        except (DanfseError, OSError) as exc:
            print(f"{origem}: falhou ({exc})")
            falhas += 1
            continue
        destino = Path(args.saida) / f"{origem.stem}.pdf" if args.saida else origem.with_suffix(".pdf")
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(pdf)
        print(f"PDF: {destino}")
    return 1 if falhas else 0


def construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nfse",
        description="Referência aberta para emissão de NFS-e pelo Sistema Nacional (Sefin).",
    )
    sub = parser.add_subparsers(dest="comando", required=True)

    emitir = sub.add_parser("emitir", help="monta, assina, valida e (opcionalmente) envia DPS")
    emitir.add_argument("csv", help="CSV com uma nota por linha")
    emitir.add_argument("--ambiente", choices=AMBIENTES)
    emitir.add_argument("--config", help="arquivo TOML de configuração")
    emitir.add_argument("--cert", help="caminho do e-CNPJ A1 em .p12/.pfx")
    emitir.add_argument("--serie", help="série da DPS (padrão: config/env)")
    emitir.add_argument("--dry-run", action="store_true",
                        help="assina e valida no XSD sem enviar nada")
    emitir.add_argument("--saida", default="saida", help="pasta dos artefatos (padrão: saida)")
    emitir.add_argument("--estado-dir", default=".nfse-estado",
                        help="pasta do estado da numeração")
    emitir.add_argument("--sem-danfse", action="store_true",
                        help="não gera o PDF depois da autorização")
    emitir.set_defaults(func=_cmd_emitir)

    consultar = sub.add_parser("consultar", help="consulta DPS ou NFS-e (somente leitura)")
    consultar.add_argument("--ambiente", choices=AMBIENTES)
    consultar.add_argument("--config")
    consultar.add_argument("--cert")
    consultar.add_argument("--serie")
    consultar.add_argument("--id-dps", help="identificador completo de 45 posições")
    consultar.add_argument("--chave", help="chave de acesso da NFS-e (50 dígitos)")
    consultar.add_argument("--numeros", default="1", help="faixa de números, ex.: 1-5")
    consultar.add_argument("--saida", help="pasta para salvar o XML da NFS-e consultada")
    consultar.set_defaults(func=_cmd_consultar)

    danfse = sub.add_parser("danfse", help="gera o DANFSe em PDF a partir do XML da NFS-e")
    danfse.add_argument("xml", nargs="+", help="arquivo(s) XML da NFS-e")
    danfse.add_argument("--saida", help="pasta de destino dos PDFs")
    danfse.set_defaults(func=_cmd_danfse)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = construir_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except EmissaoCancelada as exc:
        print(str(exc))
        return 130
    except (ConfigError, CertificadoError, ValidacaoError, ClienteError) as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("interrompido", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())