FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    NFSE_XSD_DIR=/data/xsd

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
COPY scripts ./scripts
COPY examples ./examples
RUN pip install --no-cache-dir . \
    && useradd --create-home --uid 10001 nfse \
    && mkdir -p /data \
    && chown -R nfse:nfse /data

USER nfse
WORKDIR /data

# Monte um volume em /data com notas.csv, nfse.toml, certificado e xsd/.
# Para baixar os XSDs: docker run --entrypoint python <imagem> \
#   /app/scripts/baixar_xsds.py --destino /data/xsd
ENTRYPOINT ["nfse"]
CMD ["--help"]