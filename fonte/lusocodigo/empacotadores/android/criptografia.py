"""Primitivas criptográficas NIST P-256, ASN.1 DER, X.509 e PKCS#7 para APK Android."""

from __future__ import annotations

import hashlib
import secrets

from lusocodigo.nucleo.erros import ErroEmpacotamento

# Parâmetros da curva elíptica NIST P-256 (secp256r1 / prime256v1)
_P256_P = 0xFFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFF
_P256_A = _P256_P - 3
_P256_B = 0x5AC635D8AA3A93E7B3EBBD55769886BC651D06B0CC53B0F63BCE3C3E27D2604B
_P256_N = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
_P256_GX = 0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296
_P256_GY = 0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5

_PontoEC = tuple[int, int] | None

def _ec_somar(p1: _PontoEC, p2: _PontoEC) -> _PontoEC:
    """Soma dois pontos na curva elíptica P-256."""
    if p1 is None:
        return p2
    if p2 is None:
        return p1
    x1, y1 = p1
    x2, y2 = p2
    if x1 == x2:
        if (y1 + y2) % _P256_P == 0:
            return None
        lam = ((3 * x1 * x1 + _P256_A) * pow(2 * y1, _P256_P - 2, _P256_P)) % _P256_P
    else:
        lam = ((y2 - y1) * pow((x2 - x1) % _P256_P, _P256_P - 2, _P256_P)) % _P256_P
    x3 = (lam * lam - x1 - x2) % _P256_P
    y3 = (lam * (x1 - x3) - y1) % _P256_P
    return (x3, y3)


def _ec_multiplicar(k: int, ponto: _PontoEC) -> _PontoEC:
    """Multiplica um escalar por um ponto na curva P-256."""
    resultado: _PontoEC = None
    atual = ponto
    escalar = k % _P256_N
    while escalar > 0:
        if escalar & 1:
            resultado = _ec_somar(resultado, atual)
        atual = _ec_somar(atual, atual)
        escalar >>= 1
    return resultado


def _gerar_par_chaves_p256(chave_privada_int: int | None = None) -> tuple[int, bytes]:
    """Gera (ou valida) uma chave privada P-256 e devolve a chave pública não comprimida."""
    if chave_privada_int is None:
        d = 1 + secrets.randbelow(_P256_N - 1)
    else:
        if not (1 <= chave_privada_int < _P256_N):
            raise ErroEmpacotamento("Chave privada ECDSA P-256 fora do intervalo válido.")
        d = chave_privada_int
    pub = _ec_multiplicar(d, (_P256_GX, _P256_GY))
    if pub is None:
        raise ErroEmpacotamento("Falha ao derivar ponto público ECDSA P-256.")
    px, py = pub
    return d, b"\x04" + px.to_bytes(32, "big") + py.to_bytes(32, "big")


def _der_comprimento(n: int) -> bytes:
    """Codifica o comprimento de um elemento ASN.1 DER."""
    if n < 0x80:
        return bytes([n])
    tam_bytes = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(tam_bytes)]) + tam_bytes


def _der_tag(tag: int, conteudo: bytes) -> bytes:
    """Envolve um bloco de bytes numa etiqueta ASN.1 DER."""
    return bytes([tag]) + _der_comprimento(len(conteudo)) + conteudo


def _der_int(valor: int) -> bytes:
    """Codifica um inteiro positivo em ASN.1 INTEGER DER."""
    if valor == 0:
        return _der_tag(0x02, b"\x00")
    raw = valor.to_bytes((valor.bit_length() + 7) // 8, "big")
    if raw[0] & 0x80:
        raw = b"\x00" + raw
    return _der_tag(0x02, raw)


def _der_seq(*itens: bytes) -> bytes:
    """Constrói uma ASN.1 SEQUENCE DER."""
    return _der_tag(0x30, b"".join(itens))


def _der_set(*itens: bytes) -> bytes:
    """Constrói um ASN.1 SET DER."""
    return _der_tag(0x31, b"".join(itens))


def _der_oid(oid_str: str) -> bytes:
    """Codifica um Object Identifier ASN.1 DER a partir de texto com pontos."""
    partes = [int(p) for p in oid_str.split(".")]
    corpo = bytearray([40 * partes[0] + partes[1]])
    for comp in partes[2:]:
        if comp == 0:
            corpo.append(0)
            continue
        pilha: list[int] = []
        v = comp
        while v > 0:
            pilha.append(v & 0x7F)
            v >>= 7
        for i in range(len(pilha) - 1, -1, -1):
            b = pilha[i] | (0x80 if i > 0 else 0)
            corpo.append(b)
    return _der_tag(0x06, bytes(corpo))


def _der_bit_string(dados: bytes) -> bytes:
    """Codifica um ASN.1 BIT STRING DER sem bits não utilizados."""
    return _der_tag(0x03, b"\x00" + dados)


def _der_octet_string(dados: bytes) -> bytes:
    """Codifica um ASN.1 OCTET STRING DER."""
    return _der_tag(0x04, dados)


def _ecdsa_assinar_sha256(d: int, dados: bytes) -> bytes:
    """Assina dados com ECDSA P-256 + SHA-256 e devolve assinatura ASN.1 DER."""
    z = int.from_bytes(hashlib.sha256(dados).digest(), "big")
    while True:
        k = 1 + secrets.randbelow(_P256_N - 1)
        ponto = _ec_multiplicar(k, (_P256_GX, _P256_GY))
        if ponto is None:
            continue
        r = ponto[0] % _P256_N
        if r == 0:
            continue
        s = (pow(k, _P256_N - 2, _P256_N) * (z + r * d)) % _P256_N
        if s == 0:
            continue
        if s > _P256_N // 2:
            s = _P256_N - s
        return _der_seq(_der_int(r), _der_int(s))


def _ler_der_elemento(dados: bytes, pos: int) -> tuple[int, bytes, int]:
    """Lê um elemento TLV ASN.1 DER e devolve (tag, conteúdo, próxima_posição)."""
    if pos >= len(dados):
        raise ValueError("Fim inesperado de dados DER.")
    tag = dados[pos]
    pos += 1
    tam = dados[pos]
    pos += 1
    if tam & 0x80:
        n_bytes = tam & 0x7F
        tam = int.from_bytes(dados[pos : pos + n_bytes], "big")
        pos += n_bytes
    fim = pos + tam
    if fim > len(dados):
        raise ValueError("Comprimento DER excede o bloco.")
    return tag, dados[pos:fim], fim


def _ecdsa_verificar_sha256(pub_bytes: bytes, dados: bytes, assinatura_der: bytes) -> bool:
    """Verifica uma assinatura ECDSA P-256 + SHA-256 codificada em DER."""
    if len(pub_bytes) != 65 or pub_bytes[0] != 0x04:
        return False
    qx = int.from_bytes(pub_bytes[1:33], "big")
    qy = int.from_bytes(pub_bytes[33:65], "big")
    try:
        tag_seq, corpo_seq, fim = _ler_der_elemento(assinatura_der, 0)
        if tag_seq != 0x30 or fim != len(assinatura_der):
            return False
        t1, r_bytes, p2 = _ler_der_elemento(corpo_seq, 0)
        t2, s_bytes, p3 = _ler_der_elemento(corpo_seq, p2)
        if t1 != 0x02 or t2 != 0x02 or p3 != len(corpo_seq):
            return False
        r = int.from_bytes(r_bytes, "big")
        s = int.from_bytes(s_bytes, "big")
    except ValueError:
        return False
    if not (1 <= r < _P256_N and 1 <= s < _P256_N):
        return False
    z = int.from_bytes(hashlib.sha256(dados).digest(), "big")
    w = pow(s, _P256_N - 2, _P256_N)
    u1 = (z * w) % _P256_N
    u2 = (r * w) % _P256_N
    pt = _ec_somar(_ec_multiplicar(u1, (_P256_GX, _P256_GY)), _ec_multiplicar(u2, (qx, qy)))
    if pt is None:
        return False
    return (pt[0] % _P256_N) == r


def _spki_p256(pub_bytes: bytes) -> bytes:
    """Constrói SubjectPublicKeyInfo ASN.1 DER para uma chave pública P-256."""
    alg_id = _der_seq(_der_oid("1.2.840.10045.2.1"), _der_oid("1.2.840.10045.3.1.7"))
    return _der_seq(alg_id, _der_bit_string(pub_bytes))


def _construir_certificado_x509(d: int, pub_bytes: bytes) -> tuple[bytes, bytes, int]:
    """Constrói um certificado X.509 v3 autoassinado DER para assinatura de APK."""
    serial = 1 + secrets.randbelow((1 << 62) - 1)
    oid_ecdsa_sha256 = _der_seq(_der_oid("1.2.840.10045.4.3.2"))
    nome_rdn = _der_seq(
        _der_set(_der_seq(_der_oid("2.5.4.3"), _der_tag(0x0C, b"LusoCodigo")))
    )
    validade = _der_seq(
        _der_tag(0x17, b"250101000000Z"),
        _der_tag(0x17, b"500101000000Z"),
    )
    spki = _spki_p256(pub_bytes)
    tbs = _der_seq(
        _der_tag(0xA0, _der_int(2)),  # v3
        _der_int(serial),
        oid_ecdsa_sha256,
        nome_rdn,
        validade,
        nome_rdn,
        spki,
    )
    sig = _ecdsa_assinar_sha256(d, tbs)
    cert = _der_seq(tbs, oid_ecdsa_sha256, _der_bit_string(sig))
    return cert, nome_rdn, serial


def _construir_pkcs7_luso_ec(
    d: int,
    cert_der: bytes,
    issuer_der: bytes,
    serial: int,
    dados_sf: bytes,
) -> bytes:
    """Constrói o bloco PKCS#7 SignedData (`.EC`) para assinatura APK v1."""
    alg_sha256 = _der_seq(_der_oid("2.16.840.1.101.3.4.2.1"))
    alg_ecdsa_sha256 = _der_seq(_der_oid("1.2.840.10045.4.3.2"))
    content_info = _der_seq(_der_oid("1.2.840.113549.1.7.1"))
    assinatura = _ecdsa_assinar_sha256(d, dados_sf)
    signer_info = _der_seq(
        _der_int(1),
        _der_seq(issuer_der, _der_int(serial)),
        alg_sha256,
        alg_ecdsa_sha256,
        _der_octet_string(assinatura),
    )
    signed_data = _der_seq(
        _der_int(1),
        _der_set(alg_sha256),
        content_info,
        _der_tag(0xA0, cert_der),
        _der_set(signer_info),
    )
    return _der_seq(_der_oid("1.2.840.113549.1.7.2"), _der_tag(0xA0, signed_data))
