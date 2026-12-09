from __future__ import annotations

from lxml import etree
from signxml import XMLVerifier

from nfse.assinatura import C14N_EXCLUSIVO_COM_COMENTARIOS, assinar_dps
from nfse.dps import NS, montar_dps

NSMAP = {"n": NS, "ds": "http://www.w3.org/2000/09/xmldsig#"}


def test_assinatura_enveloped_rsa_sha256_sem_prefixo(config_exemplo, notas_exemplo, par_certificado):
    chave, cert = par_certificado
    xml = assinar_dps(montar_dps(notas_exemplo[0], config_exemplo, 1,
                                 ambiente="producao"), chave, cert)
    assert b"ds:" not in xml
    doc = etree.fromstring(xml)
    assinatura = doc.find("ds:Signature", NSMAP)
    assert assinatura is not None
    c14n = assinatura.find("ds:SignedInfo/ds:CanonicalizationMethod", NSMAP)
    assert c14n.get("Algorithm") == C14N_EXCLUSIVO_COM_COMENTARIOS
    metodo = assinatura.find("ds:SignedInfo/ds:SignatureMethod", NSMAP)
    assert metodo.get("Algorithm").endswith("rsa-sha256")
    referencia = assinatura.find("ds:SignedInfo/ds:Reference", NSMAP)
    id_dps = doc.find("n:infDPS", NSMAP).get("Id")
    assert referencia.get("URI") == f"#{id_dps}"
    XMLVerifier().verify(xml, x509_cert=cert, ignore_ambiguous_key_info=True)


def test_assinatura_final_valida_no_xsd(
    config_exemplo, notas_exemplo, par_certificado, xsd_disponivel
):
    from nfse.validacao import validar_dps

    chave, cert = par_certificado
    for ambiente, layout in (("producao", "1.01"), ("restrita", "1.02")):
        xml = assinar_dps(montar_dps(notas_exemplo[0], config_exemplo, 1,
                                     ambiente=ambiente, layout=layout), chave, cert)
        validar_dps(xml, ambiente, versao=layout)