"""Assinatura XMLDSig da DPS.

Perfil usado pelo Sistema Nacional: enveloped, RSA-SHA256, digest SHA-256 e
C14N exclusivo **com comentários** nos dois pontos (SignedInfo e Reference).
O C14N inclusivo é rejeitado com E0714. A assinatura fica sem prefixo ``ds:``
(E1228) e referencia somente o ``infDPS``.
"""

from __future__ import annotations

from lxml import etree
from signxml import XMLSigner, XMLVerifier, methods
from signxml import namespaces as signxml_ns

C14N_EXCLUSIVO_COM_COMENTARIOS = "http://www.w3.org/2001/10/xml-exc-c14n#WithComments"


class AssinaturaError(ValueError):
    """Falha ao assinar ou ao verificar a assinatura gerada."""


def assinar_dps(dps: etree._Element, chave_privada, certificado) -> bytes:
    """Assina a DPS e devolve os bytes finais, já verificados localmente.

    A verificação acontece sobre a serialização que será enviada, não sobre
    uma árvore diferente em memória.
    """

    signer = XMLSigner(
        method=methods.enveloped,
        signature_algorithm="rsa-sha256",
        digest_algorithm="sha256",
        c14n_algorithm=C14N_EXCLUSIVO_COM_COMENTARIOS,
    )
    signer.namespaces = {None: signxml_ns.ds}
    # Serializa e relê para garantir que o que será assinado é exatamente o
    # que será validado e transmitido.
    doc = etree.fromstring(etree.tostring(dps, encoding="utf-8"))
    inf = doc.find(f"{{http://www.sped.fazenda.gov.br/nfse}}infDPS")
    if inf is None or not inf.get("Id"):
        raise AssinaturaError("DPS sem infDPS/Id: nada para assinar.")
    assinado = signer.sign(doc, key=chave_privada, cert=[certificado],
                           reference_uri=f"#{inf.get('Id')}")
    xml = etree.tostring(assinado, encoding="UTF-8", xml_declaration=True)
    try:
        XMLVerifier().verify(xml, x509_cert=certificado, ignore_ambiguous_key_info=True)
    except Exception as exc:  # signxml levanta exceções de vários tipos
        raise AssinaturaError(f"Assinatura gerada não passou na verificação local: {exc}") from exc
    return xml