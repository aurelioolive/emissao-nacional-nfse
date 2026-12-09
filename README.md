# Emissão Nacional NFS-e — referência em Python

Implementação de referência, pequena e sem dados de empresa, para emitir **NFS-e de serviço** pela API do Sistema Nacional NFS-e (Sefin Nacional). Cobre DPS, assinatura XMLDSig, validação no XSD, envio com mTLS, consulta, estado da numeração e DANFSe local.

Não é um ERP, não calcula tributos e não substitui contador. O objetivo é ser um ponto de partida legível para quem integra direto com a API nacional.

## O que é a NFS-e Nacional

A NFS-e é a nota fiscal de serviço eletrônica. No padrão nacional, o prestador envia uma **DPS** (Declaração de Prestação de Serviços) e o Sistema Nacional gera a NFS-e. A API da Sefin Nacional:

- recebe **uma DPS por chamada**, em `POST /nfse`, de forma síncrona (não há lote);
- exige o XML da DPS assinado, compactado em GZip e codificado em Base64 dentro de um JSON (`dpsXmlGZipB64`);
- devolve a chave de acesso e o XML da NFS-e quando autoriza;
- permite consultar uma DPS por `GET /dps/{id}` e uma NFS-e por `GET /nfse/{chave}`.

Este projeto trata somente de **serviço**. NF-e, NFC-e, eventos de cancelamento/substituição, distribuição de DF-e e parâmetros municipais ficam de fora.

## Pré-requisitos

- Python 3.12 (`/usr/local/bin/python3.12` no macOS do autor) e `venv`.
- CNPJ habilitado para emissão no Sistema Nacional e município com convênio/parametrização compatível.
- Certificado **e-CNPJ A1 ICP-Brasil**, em PKCS#12 (`.p12` ou `.pfx`), do prestador. Alternativamente, procuração eletrônica válida para os serviços da NFS-e — o portal passou a oferecer alternância de perfis/procurações em 31/10/2026. Esta referência não implementa os campos específicos de procuração na API; valide esse cenário antes de usar.
- Acesso HTTPS aos endpoints da Sefin Nacional.
- Para a produção restrita: dados de teste e ciência de que as notas **não têm validade jurídica**.

## Instalação

```bash
cd /caminho/do/repositorio
/usr/local/bin/python3.12 -m venv .venv
. .venv/bin/activate
pip install -e '.[dev]'
python scripts/baixar_xsds.py
```

O `.venv/` já está no `.gitignore`. Os XSDs oficiais **não** são redistribuídos aqui: o script baixa os pacotes do portal gov.br para `xsd/` (também ignorado pelo Git). Se os endereços mudarem, confira a [documentação técnica](https://www.gov.br/nfse/pt-br/biblioteca/documentacao-tecnica) e use `--url-producao`, `--url-restrita` e `--versao-*`.

Para validar também o Ambiente 2 de produção (leiaute 1.02):

```bash
python scripts/baixar_xsds.py --incluir-producao-1.02
```

Em containers ou instalações fora do diretório do projeto, aponte `NFSE_XSD_DIR` para a pasta que contém `producao/` e `restrita/`.

## Certificado: como exportar e guardar sem vazar

1. Exporte o e-CNPJ A1 como **PKCS#12 (`.p12`/`.pfx`)** pelo aplicativo da certificadora ou pelo repositório de certificados do sistema operacional. Defina uma senha forte na exportação e não reutilize a senha do e-mail ou do portal.
2. Guarde o arquivo fora do repositório, em uma pasta com permissão restrita e fora de sincronização automática (nuvem/backup compartilhado). Exemplo:

   ```bash
   mkdir -p "$HOME/certificados"
   chmod 700 "$HOME/certificados"
   chmod 600 "$HOME/certificados/empresa-a1.p12"
   export NFSE_CERT_PATH="$HOME/certificados/empresa-a1.p12"
   ```

3. Não é preciso converter para PEM: a biblioteca lê o PKCS#12 em memória. Para o handshake mTLS, ela grava temporariamente o certificado e a chave em um diretório `0700`, com arquivos `0600`, e apaga tudo ao final. A chave nunca é impressa em log.
4. A senha pode vir de `NFSE_CERT_PASS` ou ser digitada no prompt sem eco. Em máquinas compartilhadas, prefira o prompt. Não coloque a senha em `.env` versionado, em histórico de shell ou em scripts.
5. Se precisar inspecionar o certificado, use ferramentas que não deixem cópias da chave:

   ```bash
   openssl pkcs12 -in "$NFSE_CERT_PATH" -nokeys -info
   ```

O `.gitignore`, o pre-commit e o CI bloqueiam `.p12`, `.pfx`, `.pem`, `.env` e as pastas de saída. Nenhum certificado real é usado nos testes: eles geram um certificado autoassinado fictício em memória.

## Configuração

Copie o exemplo para um arquivo local ignorado pelo Git e preencha com os dados orientados pelo seu contador:

```bash
cp examples/nfse.toml nfse.toml
cp examples/notas.csv notas.csv
```

`nfse.toml` e `notas.csv` ficam fora do Git. O arquivo de configuração tem cinco blocos:

| Bloco | Campos principais | Observação |
|---|---|---|
| `prestador` | `cnpj`, `nome`, `inscricao_municipal`, `municipio_ibge` | Também aceita CPF, NIF ou `c_nao_nif`. O CNPJ/CPF entra no `idDPS`. |
| `regime` | `op_simp_nac`, `reg_ap_trib_sn`, `reg_esp_trib` | Ex.: ME/EPP do Simples usa `3`; confira o cadastro na competência. |
| `servico` | `codigo_tributacao_nacional`, `codigo_nbs`, `descricao` | Código nacional (LC 116) e NBS, sem pontuação. |
| `tributos` | `p_tot_trib_sn` ou `ind_tot_trib` ou `p_tot_trib_fed/est/mun` | Escolha exatamente uma forma. ME/EPP normalmente usa `p_tot_trib_sn`. |
| `emissao` | `ambiente`, `serie`, `ver_aplic`, `leiaute`, `incluir_ibscbs` | `leiaute` vazio usa o padrão do ambiente. |

Todas as opções podem ser sobrescritas por variáveis de ambiente: `NFSE_AMBIENTE`, `NFSE_SERIE`, `NFSE_LEIAUTE`, `NFSE_VER_APLIC`, `NFSE_PRESTADOR_CNPJ`, `NFSE_PRESTADOR_CPF`, `NFSE_PRESTADOR_IM`, `NFSE_PRESTADOR_NOME`, `NFSE_MUNICIPIO_IBGE`, `NFSE_OP_SIMP_NAC`, `NFSE_REG_AP_TRIB_SN`, `NFSE_REG_ESP_TRIB`, `NFSE_CODIGO_TRIBUTACAO_NACIONAL`, `NFSE_CODIGO_NBS`, `NFSE_DESCRICAO_SERVICO`, `NFSE_P_TOT_TRIB_SN`, `NFSE_IND_TOT_TRIB`, `NFSE_P_TOT_TRIB_FED`, `NFSE_P_TOT_TRIB_EST`, `NFSE_P_TOT_TRIB_MUN`, `NFSE_INCLUIR_IBSCBS`, `NFSE_IND_FINAL`, `NFSE_C_IND_OP`, `NFSE_CST_IBSCBS`, `NFSE_C_CLASS_TRIB`, `NFSE_CERT_PATH` e `NFSE_CERT_PASS`.

Veja `examples/.env.example` e `examples/nfse.toml`.

### CSV de notas

Uma linha por nota, UTF-8, com cabeçalho. Colunas obrigatórias: `arquivo`, `valor`, `competencia` (`AAAA-MM-DD`) e `descricao`.

| Coluna | Uso |
|---|---|
| `arquivo` | Nome-base dos arquivos gerados; precisa ser único no lote. |
| `documento` | CNPJ/CPF/NIF do tomador. Vazio = tomador não informado. |
| `tipo_documento` | Opcional: `CNPJ`, `CPF`, `NIF` ou `cNaoNIF`. Sem isso, o tipo é inferido pelos dígitos. |
| `nome`, `email`, `inscricao_municipal` | Dados opcionais do tomador. |
| `cep`, `cmun`, `logradouro`, `numero`, `complemento`, `bairro` | Endereço opcional; o grupo só é emitido quando os campos obrigatórios estão completos. |
| `valor`, `competencia`, `descricao` | Valor do serviço, competência e descrição. |
| `codigo_tributacao_municipal` | Opcional; alguns municípios exigem. |
| `codigo_nbs` | Sobrescreve o NBS padrão do `nfse.toml`. |
| `informacoes_complementares` | Texto livre opcional (`xInfComp`). |
| `c_ind_op`, `cst_ibscbs`, `c_class_trib`, `ind_final` | Opcionais para o leiaute 1.02/IBS/CBS. |

B2B usa CNPJ; B2C pode usar CPF ou omitir o tomador. **B2C com CPF ou sem tomador deve ser validado na produção restrita antes de ir para produção.**

## Passo a passo até a primeira nota na restrita

1. Baixe os XSDs e rode os testes:

   ```bash
   python scripts/baixar_xsds.py
   pytest -q
   ```

   Os testes geram um certificado autoassinado fictício e executam o dry-run do CSV de exemplo. Nenhum dado real é necessário.

2. Faça um dry-run com o seu certificado A1. Ele monta, assina e valida o XML final no XSD, mas **não envia nada** e não altera o estado da numeração:

   ```bash
   nfse emitir examples/notas.csv \
     --config examples/nfse.toml \
     --ambiente restrita \
     --cert "$NFSE_CERT_PATH" \
     --dry-run
   ```

   Mesmo com dados fictícios, isso testa certificado, assinatura e schema. Para emitir de verdade, use sua cópia local de `nfse.toml` e `notas.csv`.

3. Revise os XMLs em `saida/restrita/`. Depois envie para a produção restrita:

   ```bash
   nfse emitir notas.csv --config nfse.toml --ambiente restrita
   ```

4. Consulte o que foi gerado:

   ```bash
   nfse consultar --ambiente restrita --config nfse.toml --serie 1 --numeros 1-3
   nfse consultar --ambiente restrita --config nfse.toml --chave <50 dígitos> --saida saida/restrita
   ```

5. Gere o DANFSe localmente a partir do XML autorizado:

   ```bash
   nfse danfse saida/restrita/exemplo-b2b-NF.xml
   ```

6. Só depois de validar dados, tributos e PDF, use produção:

   ```bash
   nfse emitir notas.csv --config nfse.toml --ambiente producao
   ```

   Em produção, sem `--dry-run`, o programa mostra o total e exige que você digite `EMITIR` antes do primeiro envio.

## Fluxo de uma nota

```text
CSV/TOML → monta DPS → assina (XMLDSig) → serializa → valida no XSD
         → reserva nDPS no estado local → gzip+Base64 → POST /nfse (mTLS)
         → grava NFS-e e resumo → DANFSe local (NT 008)
```

Detalhes que evitam os erros mais comuns:

- O `idDPS` tem 45 posições: `DPS` + município IBGE (7) + tipo de inscrição (1) + inscrição federal com zeros à esquerda (14) + série (5) + número (15).
- A assinatura é **enveloped**, RSA-SHA256, digest SHA-256, **C14N exclusivo com comentários** (`http://www.w3.org/2001/10/xml-exc-c14n#WithComments`) nos dois lugares. A referência usa `Reference URI="#<Id do infDPS>"`, sem prefixo `ds:`.
- A validação XSD acontece sobre os bytes finais serializados, não apenas sobre a árvore em memória. O XML não é reformatado depois de assinado.
- Antes de enviar, o número da DPS é consultado com `HEAD /dps/{id}` (com fallback para `GET`) e números já usados são pulados. O número é reservado no estado local **antes** do `POST`, evitando E0014.
- Respostas HTTP 429 recebem retry com backoff, respeitando `Retry-After`. A primeira rejeição interrompe o lote para não queimar numeração.
- `estado-<ambiente>-serie<N>.json` guarda o último número e as chaves por `arquivo`. Não apague nem versione esse diretório.
- A resposta autorizada é descompactada e salva como `<arquivo>-NF.xml`; o resumo vai para `saida/<ambiente>/resumo.json`. Rejeições são salvas como `<arquivo>-erro.json`.

## Erros reais e como resolver

A lista completa está no Anexo I da documentação oficial. Esta tabela reúne os casos mais úteis para depurar uma integração.

| Código | O que significa | Como resolver |
|---|---|---|
| **E0714** | Assinatura inválida. | Use C14N exclusivo com comentários e RSA-SHA256; assine só `infDPS`; não altere o XML depois; remova caracteres de controle (CR/LF inesperado em `xDescServ` também pode derrubar a validação). Verifique localmente antes de enviar. |
| **E0014** | Série/número/município/inscrição já geraram NFS-e. | Não reenvie. Consulte `/dps/{id}`, preserve o estado local e pule o número. Se o estado foi perdido, reconstrua a partir da consulta pública/portal. |
| **E0116** | Inscrição municipal exigida pelo cadastro municipal. | Configure `inscricao_municipal` no prestador (ou no CSV do tomador, quando aplicável). |
| **E0160** | Opção pelo Simples diverge do cadastro na competência. | Revise `op_simp_nac`/`reg_ap_trib_sn` com o contador; a competência precisa refletir o enquadramento correto. |
| **E0004** | `Id` da DPS não confere com os campos. | Refaça o `idDPS` a partir dos mesmos município, documento, série e número gravados no XML. |
| **E0015** | Competência posterior à emissão. | Ajuste `dCompet` ou a data de emissão. |
| **E0310** | Código de tributação nacional inexistente. | Confira `cTribNac` na lista nacional de serviços. |
| **E0710** | MEI não pode informar `pTotTribSN`. | Use a forma de totais de tributos apropriada ao MEI. |
| **E0712** | ME/EPP não pode informar `indTotTrib`. | Configure `p_tot_trib_sn` em `[tributos]`. |
| **E0713** | Não optante não pode informar `indTotTrib`/`pTotTribSN`. | Use `p_tot_trib_fed`, `p_tot_trib_est` e `p_tot_trib_mun`. |
| **E0715 / E0716** | Certificado da assinatura inválido ou fora do padrão. | Use e-CNPJ A1 ICP-Brasil válido, do emitente, com cadeia e validade corretas. |
| **E0717** | Assinatura obrigatória. | Não envie a DPS sem o bloco `Signature`. |
| **E0718** | Certificado não é do emitente da DPS. | Assine com o certificado do prestador (ou do representante com procuração válida). |
| **E1200** | Certificado da transmissão inválido (código atual). | Revise certificado, cadeia e mTLS. Em 24/04/2026, o antigo E6152 passou a E1200. |
| **E1634** | Certificado digital fora do padrão estabelecido (código atual). | Revise o formato/tipo do certificado. O antigo E6151 passou a E1634. |
| **E1225** | Falha ao descompactar o XML. | Confira GZip e Base64 do campo `dpsXmlGZipB64`. O antigo E6157 passou a E1225. |
| **E1228** | XML declarado com prefixo de namespace. | Remova prefixos (`ns0:`, `ds:`, etc.) dos elementos da DPS; a assinatura também vai sem `ds:`. |
| **E1229** | XML não está em UTF-8. | Serialize com declaração e encoding UTF-8. O antigo E6154 passou a E1229. |
| **E1235** | Falha de schema XML. | Valide os bytes finais no XSD do ambiente/leiaute correto. O antigo RNG6110 passou a E1235. |
| **E1000** | Erro devolvido pela Calculadora RTC/IBS/CBS. | Leia a mensagem detalhada retornada; revise CST, `cClassTrib`, `cIndOp` e demais campos do grupo IBSCBS. |
| **HTTP 429** | Limite de requisições. | Aguarde o `Retry-After`; o cliente já faz retry com backoff. Não paralelize o lote. |

Os códigos E1200/E1634/E1225/E1228/E1229/E1235 e a regra E1000 foram conferidos na página oficial [Atualizações e Implantações](https://www.gov.br/nfse/pt-br/biblioteca/documentacao-tecnica/atualizacoes-e-implantacoes). E0116, E0160 e o caso E0714/C14N vêm da experiência prática usada como referência deste projeto.

## Leiaute 1.01 x 1.02, NT 009 e IBS/CBS

**Situação oficial em 09/12/2026:** a página de produção informa dois ambientes em paralelo — Ambiente 1 com Sefin/ADN v1.01 e Ambiente 2 com v1.02. Os Releases 1, 2 e 3 da NT 009 foram implantados em produção em 08/12/2026. A produção restrita já usa 1.02. Versões de layout e endpoints podem mudar; confira a documentação antes de emitir.

| Aspecto | 1.01 | 1.02 |
|---|---|---|
| Finalidade `finNFSe` | Não existe no `infDPS` (na 1.01 atual, o campo aparece dentro do grupo IBSCBS opcional). | Obrigatória no `infDPS`, antes de `cLocEmi`. |
| Destinatário | Sem `indDest` no `infDPS`. | `indDest` obrigatório; `dest` pode ser informado quando o destinatário não é o tomador. |
| Ordem em `cServ` | `cTribNac`, `cTribMun`, `xDescServ`, `cNBS`, `cIntContrib`. | `cTribNac`, `cTribMun`, `cNBS`, `cIntContrib`, `xDescServ`. |
| IBS/CBS | Grupo opcional no XSD atual; sem os novos campos de destaque na DPS. | Grupo com `CST`, `cClassTrib`, `cIndOp`, `indFinal` e demais campos da reforma. |

Nesta referência, o padrão é **produção = 1.01** e **restrita = 1.02**. Para usar o Ambiente 2 de produção, baixe os XSDs com `--incluir-producao-1.02` e configure `leiaute = "1.02"` em `[emissao]` (ou `NFSE_LEIAUTE=1.02`).

**IBS/CBS:** a NT 009 e os anexos de `cIndOp` implementam a reforma tributária do consumo. CST, classificação tributária, indicador de operação, uso/consumo pessoal e destinatário não são escolhas “técnicas”: dependem da operação e das regras vigentes. Em 2026 a produção restrita já trabalha com esses grupos; a CBS começa a vigorar em 01/01/2027. O campo `verCalcIBSCBS` identifica a versão da calculadora usada pela Sefin. Preencha `incluir_ibscbs`, `c_ind_op`, `cst_ibscbs`, `c_class_trib` e `ind_final` somente com orientação fiscal. Este projeto não calcula IBS/CBS e não valida a coerência tributária dos códigos.

## DANFSe

A API oficial do DANFSe do ADN foi **desativada em 03/08/2026** (confirmado na página oficial de atualizações). O PDF é gerado localmente, a partir do XML autorizado, com **ReportLab** e **qrcode**, sem depender de macOS, Chrome ou Swift.

O gerador segue a estrutura da NT 008: identificação, prestador, tomador, serviço, tributação municipal, totais, QR Code de consulta e aviso de ambiente sem validade jurídica. É uma representação auxiliar compacta; confira o leiaute oficial se você precisa de paridade visual completa, incluindo os novos blocos de IBS/CBS.

## Docker

A imagem não contém certificado, dados ou XSDs.

```bash
docker build -t nfse-referencia .
docker run --rm -v "$PWD/dados:/data" nfse-referencia --help

# Baixar os XSDs para o volume:
docker run --rm -v "$PWD/dados:/data" --entrypoint python \
  nfse-referencia /app/scripts/baixar_xsds.py --destino /data/xsd

# Dry-run (dados, config, certificado e xsd/ dentro de ./dados):
docker run --rm -v "$PWD/dados:/data" nfse-referencia \
  emitir notas.csv --config nfse.toml --ambiente restrita --dry-run
```

## Testes, pre-commit e CI

```bash
pytest -q                 # inclui dry-run com certificado autoassinado fictício
python scripts/verificar_vazamento.py
```

Os testes de esquema usam os XSDs baixados e são pulados se eles não estiverem presentes. O GitHub Actions instala o projeto, roda a varredura de vazamento, baixa os XSDs e executa os testes. O pre-commit bloqueia arquivos sensíveis em todo commit e roda os testes no pre-push:

```bash
pip install pre-commit
pre-commit install
pre-commit install --hook-type pre-push
```

## O que este projeto não cobre

- NF-e e NFC-e.
- Cancelamento, substituição, manifestação, eventos e distribuição de DF-e.
- Lote assíncrono (a API nacional não tem lote para este endpoint).
- Procuração eletrônica, alternância de perfis e emissão por decisão judicial/administrativa.
- Comércio exterior, obra, atividade de evento, intermediário, deduções/reduções, reembolsos e bens móveis/imóveis da NT 009.
- Cálculo de ISSQN, retenções federais, IBS/CBS ou validação de regras municipais.
- Emissão por CNPJ alfanumérico e todos os detalhes de cadastro do CNC.
- DANFSe com paridade visual integral da NT 008 e dos blocos IBS/CBS.
- Conciliação contábil, armazenamento seguro de certificados em nuvem e agendamento.

## Comparação curta com outras implementações

Existem projetos mais completos. Esta referência prioriza ser curta, MIT e fácil de auditar.

| Projeto | Linguagem/licença | Foco | Quando olhar |
|---|---|---|---|
| **este repositório** | Python 3.12, MIT | Referência enxuta: emissão de serviço, consulta, estado e DANFSe local. | Quando você quer entender/adaptar o fluxo sem herdar uma arquitetura grande. |
| [pynfse-nacional](https://github.com/roberto-mello/pynfse-nacional) | Python, AGPL-3.0 | Biblioteca com modelos de DPS/IBSCBS, validação, emissão, consulta, cancelamento e PDF. | Quando precisa de cobertura funcional maior em Python e pode cumprir a AGPL. **Nenhum código dele foi copiado aqui.** |
| [php-nfse-nacional](https://github.com/mendesalexandre/php-nfse-nacional) | PHP, MIT | SDK framework-agnostic com ciclo de vida amplo, eventos, DANFSe NT 008 e distribuição DF-e. | Quando sua stack é PHP. Há outros projetos PHP com nomes parecidos; confira licença e escopo de cada um. |
| [corvo-nfse](https://github.com/corvo-technology/corvo-nfse) | Servidor Node.js/TypeScript (AGPL) e SDKs (MIT) | Plataforma/API com cadastro, certificados, cálculo, filas, webhooks e auto-hospedagem. | Quando você quer uma plataforma pronta em vez de uma biblioteca. |

Licenças e funcionalidades mudam; confira os repositórios antes de decidir.

## Aviso

**Isto não é consultoria fiscal.** Regras de incidência, alíquotas, códigos de serviço/NBS, Simples Nacional, retenções e IBS/CBS dependem do seu caso e do município. Valide a configuração com um contador e teste na produção restrita antes de emitir qualquer nota com validade jurídica. O software é fornecido "como está", sem garantias (veja a licença MIT).

## Licença

MIT. Veja [LICENSE](LICENSE).