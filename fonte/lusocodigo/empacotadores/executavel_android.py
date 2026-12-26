"""Empacotador nativo Android (`.apk` assinado v1 e v2) do LusoCódigo."""

from __future__ import annotations

import base64
import hashlib
import io
import re
import secrets
import struct
import zipfile
import zlib
from pathlib import Path

from lusocodigo.empacotadores.executavel_web import empacotar_html_web
from lusocodigo.nucleo.erros import ErroEmpacotamento

# Parâmetros da curva elíptica NIST P-256 (secp256r1 / prime256v1)
_P256_P = 0xFFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFF
_P256_A = _P256_P - 3
_P256_B = 0x5AC635D8AA3A93E7B3EBBD55769886BC651D06B0CC53B0F63BCE3C3E27D2604B
_P256_N = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
_P256_GX = 0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296
_P256_GY = 0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5

_PontoEC = tuple[int, int] | None

# Constantes de cabeçalho AXML / recursos Android
_RES_STRING_POOL_TYPE = 0x0001
_RES_TABLE_TYPE = 0x0002
_RES_XML_TYPE = 0x0003
_RES_XML_START_NAMESPACE_TYPE = 0x0100
_RES_XML_END_NAMESPACE_TYPE = 0x0101
_RES_XML_START_ELEMENT_TYPE = 0x0102
_RES_XML_END_ELEMENT_TYPE = 0x0103
_RES_XML_RESOURCE_MAP_TYPE = 0x0180
_RES_TABLE_PACKAGE_TYPE = 0x0200
_RES_TABLE_TYPE_TYPE = 0x0201
_RES_TABLE_TYPE_SPEC_TYPE = 0x0202

_TYPE_REFERENCE = 0x01
_TYPE_STRING = 0x03
_TYPE_INT_DEC = 0x10
_TYPE_INT_HEX = 0x11
_TYPE_INT_BOOLEAN = 0x12

_NS_ANDROID = "http://schemas.android.com/apk/res/android"

# IDs oficiais de android.R.attr ordenados por valor numérico
_ATTR_RES_IDS: dict[str, int] = {
    "theme": 0x01010000,
    "label": 0x01010001,
    "icon": 0x01010002,
    "name": 0x01010003,
    "exported": 0x01010010,
    "screenOrientation": 0x0101001E,
    "configChanges": 0x0101001F,
    "minSdkVersion": 0x0101020C,
    "versionCode": 0x0101021B,
    "versionName": 0x0101021C,
    "targetSdkVersion": 0x01010270,
    "hardwareAccelerated": 0x010102D3,
}

# Constantes de assinatura APK Signature Scheme v2
_APK_SIG_BLOCK_MAGIC = b"APK Sig Block 42"
_APK_SIG_V2_BLOCK_ID = 0x7109871A
_APK_SIG_ALGO_ECDSA_SHA256 = 0x0201
_CHUNK_SIZE_1MB = 1024 * 1024


# ---------------------------------------------------------------------------
# Utilitários criptográficos: ECDSA P-256 + ASN.1 DER + X.509 v3 + PKCS#7
# ---------------------------------------------------------------------------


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


# ---------------------------------------------------------------------------
# Utilitários AXML e resources.arsc
# ---------------------------------------------------------------------------


def _alinhar4(buf: bytearray) -> None:
    """Preenche com zeros até o comprimento ser múltiplo de 4 bytes."""
    resto = len(buf) % 4
    if resto:
        buf.extend(b"\x00" * (4 - resto))


def _construir_string_pool_utf16(strings: list[str]) -> bytes:
    """Constrói um chunk RES_STRING_POOL_TYPE codificado em UTF-16LE."""
    offsets: list[int] = []
    dados_str = bytearray()
    for s in strings:
        offsets.append(len(dados_str))
        u16 = s.encode("utf-16-le")
        n_chars = len(u16) // 2
        if n_chars < 0x8000:
            dados_str.extend(struct.pack("<H", n_chars))
        else:
            dados_str.extend(struct.pack("<HH", 0x8000 | (n_chars >> 16), n_chars & 0xFFFF))
        dados_str.extend(u16)
        dados_str.extend(b"\x00\x00")
    _alinhar4(dados_str)

    header_size = 28
    strings_start = header_size + 4 * len(strings)
    chunk_size = strings_start + len(dados_str)
    cabecalho = struct.pack(
        "<HHIIIIII",
        _RES_STRING_POOL_TYPE,
        header_size,
        chunk_size,
        len(strings),
        0,  # styleCount
        0,  # flags (UTF-16)
        strings_start,
        0,  # stylesStart
    )
    tabela_offsets = b"".join(struct.pack("<I", off) for off in offsets)
    return cabecalho + tabela_offsets + bytes(dados_str)


def _construir_manifest_axml(
    pacote: str,
    titulo: str,
    tem_icone: bool,
    permitir_internet: bool = False,
) -> bytes:
    """Gera `AndroidManifest.xml` em formato binário AXML pronto para instalação Android."""
    # Construção do pool de cadeias de texto com ordem previsível:
    # 1) Nomes de atributos com resourceId entram primeiro na mesma ordem de _ATTR_RES_IDS.
    pool: list[str] = []
    mapa_str: dict[str, int] = {}

    def reg(s: str) -> int:
        if s not in mapa_str:
            mapa_str[s] = len(pool)
            pool.append(s)
        return mapa_str[s]

    nomes_attrs_ordenados = sorted(_ATTR_RES_IDS.keys(), key=lambda k: _ATTR_RES_IDS[k])
    res_ids: list[int] = []
    for nome_attr in nomes_attrs_ordenados:
        if nome_attr == "icon" and not tem_icone:
            continue
        reg(nome_attr)
        res_ids.append(_ATTR_RES_IDS[nome_attr])

    # Demais textos do manifesto
    idx_ns_prefix = reg("android")
    idx_ns_uri = reg(_NS_ANDROID)
    for termo in (
        "manifest",
        "package",
        pacote,
        "1.0",
        "uses-sdk",
        "uses-permission",
        "android.permission.INTERNET",
        "application",
        titulo,
        "activity",
        "org.lusocodigo.app.AtividadePrincipal",
        "intent-filter",
        "action",
        "android.intent.action.MAIN",
        "category",
        "android.intent.category.LAUNCHER",
    ):
        reg(termo)

    corpo_xml = bytearray()

    def chunk_xml(tipo: int, payload: bytes) -> bytes:
        return struct.pack("<HHIII", tipo, 16, 16 + len(payload), 1, 0xFFFFFFFF) + payload

    corpo_xml.extend(
        chunk_xml(_RES_XML_START_NAMESPACE_TYPE, struct.pack("<II", idx_ns_prefix, idx_ns_uri))
    )

    # Cada atributo: (ns_idx, name_idx, raw_value_idx, data_type, data_val, sort_key)
    AttrTuple = tuple[int, int, int, int, int, int]

    def abrir_el(nome: str, attrs: list[AttrTuple]) -> None:
        attrs_ord = sorted(attrs, key=lambda a: a[5])
        buf = bytearray(
            struct.pack(
                "<IIHHHHHH",
                0xFFFFFFFF,
                reg(nome),
                0x0014,
                0x0014,
                len(attrs_ord),
                0,
                0,
                0,
            )
        )
        for ns_i, name_i, raw_i, dtype, dval, _ in attrs_ord:
            buf.extend(
                struct.pack(
                    "<IIIHBBI",
                    ns_i,
                    name_i,
                    raw_i,
                    8,
                    0,
                    dtype,
                    dval,
                )
            )
        corpo_xml.extend(chunk_xml(_RES_XML_START_ELEMENT_TYPE, bytes(buf)))

    def fechar_el(nome: str) -> None:
        corpo_xml.extend(
            chunk_xml(_RES_XML_END_ELEMENT_TYPE, struct.pack("<II", 0xFFFFFFFF, reg(nome)))
        )

    abrir_el(
        "manifest",
        [
            (idx_ns_uri, reg("versionCode"), 0xFFFFFFFF, _TYPE_INT_DEC, 1, _ATTR_RES_IDS["versionCode"]),
            (idx_ns_uri, reg("versionName"), reg("1.0"), _TYPE_STRING, reg("1.0"), _ATTR_RES_IDS["versionName"]),
            (0xFFFFFFFF, reg("package"), reg(pacote), _TYPE_STRING, reg(pacote), 0x7FFFFFFF),
        ],
    )
    abrir_el(
        "uses-sdk",
        [
            (idx_ns_uri, reg("minSdkVersion"), 0xFFFFFFFF, _TYPE_INT_DEC, 24, _ATTR_RES_IDS["minSdkVersion"]),
            (idx_ns_uri, reg("targetSdkVersion"), 0xFFFFFFFF, _TYPE_INT_DEC, 34, _ATTR_RES_IDS["targetSdkVersion"]),
        ],
    )
    fechar_el("uses-sdk")

    if permitir_internet:
        abrir_el(
            "uses-permission",
            [
                (
                    idx_ns_uri,
                    reg("name"),
                    reg("android.permission.INTERNET"),
                    _TYPE_STRING,
                    reg("android.permission.INTERNET"),
                    _ATTR_RES_IDS["name"],
                )
            ],
        )
        fechar_el("uses-permission")

    attrs_app: list[AttrTuple] = [
        (
            idx_ns_uri,
            reg("theme"),
            0xFFFFFFFF,
            _TYPE_REFERENCE,
            0x0103000A,  # @android:style/Theme.Black.NoTitleBar.Fullscreen
            _ATTR_RES_IDS["theme"],
        ),
        (idx_ns_uri, reg("label"), reg(titulo), _TYPE_STRING, reg(titulo), _ATTR_RES_IDS["label"]),
        (
            idx_ns_uri,
            reg("hardwareAccelerated"),
            0xFFFFFFFF,
            _TYPE_INT_BOOLEAN,
            0xFFFFFFFF,
            _ATTR_RES_IDS["hardwareAccelerated"],
        ),
    ]
    if tem_icone:
        attrs_app.append(
            (idx_ns_uri, reg("icon"), 0xFFFFFFFF, _TYPE_REFERENCE, 0x7F010000, _ATTR_RES_IDS["icon"])
        )

    abrir_el("application", attrs_app)
    abrir_el(
        "activity",
        [
            (
                idx_ns_uri,
                reg("name"),
                reg("org.lusocodigo.app.AtividadePrincipal"),
                _TYPE_STRING,
                reg("org.lusocodigo.app.AtividadePrincipal"),
                _ATTR_RES_IDS["name"],
            ),
            (idx_ns_uri, reg("exported"), 0xFFFFFFFF, _TYPE_INT_BOOLEAN, 0xFFFFFFFF, _ATTR_RES_IDS["exported"]),
            (idx_ns_uri, reg("screenOrientation"), 0xFFFFFFFF, _TYPE_INT_DEC, 4, _ATTR_RES_IDS["screenOrientation"]),
            (idx_ns_uri, reg("configChanges"), 0xFFFFFFFF, _TYPE_INT_HEX, 0x0DA0, _ATTR_RES_IDS["configChanges"]),
        ],
    )
    abrir_el("intent-filter", [])
    abrir_el(
        "action",
        [
            (
                idx_ns_uri,
                reg("name"),
                reg("android.intent.action.MAIN"),
                _TYPE_STRING,
                reg("android.intent.action.MAIN"),
                _ATTR_RES_IDS["name"],
            )
        ],
    )
    fechar_el("action")
    abrir_el(
        "category",
        [
            (
                idx_ns_uri,
                reg("name"),
                reg("android.intent.category.LAUNCHER"),
                _TYPE_STRING,
                reg("android.intent.category.LAUNCHER"),
                _ATTR_RES_IDS["name"],
            )
        ],
    )
    fechar_el("category")
    fechar_el("intent-filter")
    fechar_el("activity")
    fechar_el("application")
    fechar_el("manifest")

    corpo_xml.extend(
        chunk_xml(_RES_XML_END_NAMESPACE_TYPE, struct.pack("<II", idx_ns_prefix, idx_ns_uri))
    )

    pool_bytes = _construir_string_pool_utf16(pool)
    res_map_payload = b"".join(struct.pack("<I", rid) for rid in res_ids)
    res_map_chunk = struct.pack("<HHI", _RES_XML_RESOURCE_MAP_TYPE, 8, 8 + len(res_map_payload)) + res_map_payload

    total_xml = 8 + len(pool_bytes) + len(res_map_chunk) + len(corpo_xml)
    return struct.pack("<HHI", _RES_XML_TYPE, 8, total_xml) + pool_bytes + res_map_chunk + bytes(corpo_xml)


def _construir_adaptive_icon_axml() -> bytes:
    """Gera `res/drawable-v26/ic_launcher.xml` em formato binário AXML."""
    attr_drawable = 0x01010199
    pool = [
        "drawable",
        "android",
        _NS_ANDROID,
        "adaptive-icon",
        "background",
        "foreground",
    ]
    idx = {s: i for i, s in enumerate(pool)}
    corpo = bytearray()

    def chunk_xml(tipo: int, payload: bytes) -> bytes:
        return struct.pack("<HHIII", tipo, 16, 16 + len(payload), 1, 0xFFFFFFFF) + payload

    corpo.extend(
        chunk_xml(_RES_XML_START_NAMESPACE_TYPE, struct.pack("<II", idx["android"], idx[_NS_ANDROID]))
    )
    corpo.extend(
        chunk_xml(
            _RES_XML_START_ELEMENT_TYPE,
            struct.pack("<IIHHHHHH", 0xFFFFFFFF, idx["adaptive-icon"], 0x0014, 0x0014, 0, 0, 0, 0),
        )
    )
    for tag_nome, ref_id in (("background", 0x7F010001), ("foreground", 0x7F010002)):
        attr_bytes = struct.pack(
            "<IIIHBBI",
            idx[_NS_ANDROID],
            idx["drawable"],
            0xFFFFFFFF,
            8,
            0,
            _TYPE_REFERENCE,
            ref_id,
        )
        corpo.extend(
            chunk_xml(
                _RES_XML_START_ELEMENT_TYPE,
                struct.pack("<IIHHHHHH", 0xFFFFFFFF, idx[tag_nome], 0x0014, 0x0014, 1, 0, 0, 0) + attr_bytes,
            )
        )
        corpo.extend(
            chunk_xml(_RES_XML_END_ELEMENT_TYPE, struct.pack("<II", 0xFFFFFFFF, idx[tag_nome]))
        )
    corpo.extend(
        chunk_xml(_RES_XML_END_ELEMENT_TYPE, struct.pack("<II", 0xFFFFFFFF, idx["adaptive-icon"]))
    )
    corpo.extend(
        chunk_xml(_RES_XML_END_NAMESPACE_TYPE, struct.pack("<II", idx["android"], idx[_NS_ANDROID]))
    )

    pool_bytes = _construir_string_pool_utf16(pool)
    res_map = struct.pack("<HHII", _RES_XML_RESOURCE_MAP_TYPE, 8, 12, attr_drawable)
    total = 8 + len(pool_bytes) + len(res_map) + len(corpo)
    return struct.pack("<HHI", _RES_XML_TYPE, 8, total) + pool_bytes + res_map + bytes(corpo)


def _construir_resources_arsc(pacote: str, adaptativo: bool = False) -> bytes:
    """Gera `resources.arsc` com o ícone base e, opcionalmente, o ícone adaptativo v26."""
    if adaptativo:
        global_pool = _construir_string_pool_utf16(
            [
                "res/drawable/ic_launcher.png",
                "res/drawable/ic_launcher_bg.png",
                "res/drawable/ic_launcher_fg.png",
                "res/drawable-v26/ic_launcher.xml",
            ]
        )
        keys = ["ic_launcher", "ic_launcher_bg", "ic_launcher_fg"]
    else:
        global_pool = _construir_string_pool_utf16(["res/drawable/ic_launcher.png"])
        keys = ["ic_launcher"]

    type_pool = _construir_string_pool_utf16(["drawable"])
    key_pool = _construir_string_pool_utf16(keys)
    n_entries = len(keys)

    # RES_TABLE_TYPE_SPEC_TYPE (id=1)
    type_spec_size = 16 + 4 * n_entries
    type_spec_header = struct.pack("<HHIBBBB", _RES_TABLE_TYPE_SPEC_TYPE, 16, type_spec_size, 1, 0, 0, 0)
    type_spec_chunk = type_spec_header + struct.pack("<I", n_entries) + (b"\x00\x00\x00\x00" * n_entries)

    # RES_TABLE_TYPE_TYPE padrão (sdkVersion = 0)
    res_cfg_default = struct.pack("<I", 64) + (b"\x00" * 60)
    entries_start = 84 + 4 * n_entries
    offsets_default = b"".join(struct.pack("<I", 16 * i) for i in range(n_entries))
    entries_default = b"".join(
        struct.pack("<HHIHBBI", 8, 0, i, 8, 0, _TYPE_STRING, i) for i in range(n_entries)
    )
    type_default_size = entries_start + len(entries_default)
    type_default = (
        struct.pack(
            "<HHIBBBBII",
            _RES_TABLE_TYPE_TYPE,
            84,
            type_default_size,
            1,
            0,
            0,
            0,
            n_entries,
            entries_start,
        )
        + res_cfg_default
        + offsets_default
        + entries_default
    )

    type_chunks = type_default
    if adaptativo:
        res_cfg_v26 = bytearray(res_cfg_default)
        struct.pack_into("<H", res_cfg_v26, 24, 26)  # sdkVersion = 26
        offsets_v26 = struct.pack("<III", 0, 0xFFFFFFFF, 0xFFFFFFFF)
        entry_v26 = struct.pack("<HHIHBBI", 8, 0, 0, 8, 0, _TYPE_STRING, 3)
        type_v26_size = entries_start + len(entry_v26)
        type_v26 = (
            struct.pack(
                "<HHIBBBBII",
                _RES_TABLE_TYPE_TYPE,
                84,
                type_v26_size,
                1,
                0,
                0,
                0,
                n_entries,
                entries_start,
            )
            + bytes(res_cfg_v26)
            + offsets_v26
            + entry_v26
        )
        type_chunks += type_v26

    # RES_TABLE_PACKAGE_TYPE (headerSize=288)
    nome_pkg_u16 = pacote.encode("utf-16-le")[:254]
    nome_pkg_fixo = nome_pkg_u16.ljust(256, b"\x00")
    type_strings_off = 288
    key_strings_off = type_strings_off + len(type_pool)
    pkg_corpo = type_pool + key_pool + type_spec_chunk + type_chunks
    pkg_size = 288 + len(pkg_corpo)
    pkg_header = (
        struct.pack("<HHII", _RES_TABLE_PACKAGE_TYPE, 288, pkg_size, 0x7F)
        + nome_pkg_fixo
        + struct.pack("<IIIII", type_strings_off, 1, key_strings_off, 1, 0)
    )
    pkg_chunk = pkg_header + pkg_corpo

    table_size = 12 + len(global_pool) + len(pkg_chunk)
    return struct.pack("<HHII", _RES_TABLE_TYPE, 12, table_size, 1) + global_pool + pkg_chunk


# ---------------------------------------------------------------------------
# Gerador de classes.dex (DEX 035) em Python puro
# ---------------------------------------------------------------------------


def _uleb128(n: int) -> bytes:
    """Codifica um inteiro não negativo em ULEB128."""
    out = bytearray()
    v = n
    while True:
        b = v & 0x7F
        v >>= 7
        if v:
            out.append(b | 0x80)
        else:
            out.append(b)
            break
    return bytes(out)


def _preencher_cabecalho_e_protos_dex(
    *,
    dados: bytearray,
    file_size: int,
    data_off: int,
    map_off: int,
    strings: list[str],
    str_idx: dict[str, int],
    types: list[str],
    type_idx: dict[str, int],
    protos: list[tuple[str, tuple[str, ...]]],
    proto_param_offs: dict[tuple[str, ...], int],
    metodos: list[tuple[str, str, tuple[str, tuple[str, ...]]]],
    proto_idx: dict[tuple[str, tuple[str, ...]], int],
    class_data_off: int,
    string_ids_off: int,
    type_ids_off: int,
    proto_ids_off: int,
    method_ids_off: int,
    class_defs_off: int,
) -> bytes:
    """Preenche as tabelas de índices e o cabeçalho DEX 035 com assinatura SHA-1 e Adler-32."""
    # string_ids e type_ids já têm os offsets conhecidos pelos dados; aqui recalculamos pelo varrimento linear
    pos = data_off
    for _, params in protos:
        if params:
            pass
    # Atualiza apenas os campos já calculados fora (este helper é chamado com `dados` completo)
    # Recalcular offsets de string_data_item no final antes de map_list:
    cursor = data_off
    # Pular proto_param_offs e os 2 code_items usando map_off / class_data_off não é preciso;
    # localizar string_data_offs exatamente procurando os blocos após code_oncreate_off:
    # Mais limpo: passar string_data_offs diretamente ou reconstruir sem ambiguidade.
    _ = cursor
    _ = strings
    for i, t in enumerate(types):
        struct.pack_into("<I", dados, type_ids_off + 4 * i, str_idx[t])
    for i, (ret, params) in enumerate(protos):
        shorty = ("L" if ret.startswith(("L", "[")) else ret) + "".join(
            "L" if p.startswith(("L", "[")) else p for p in params
        )
        p_off = proto_param_offs.get(params, 0)
        struct.pack_into("<III", dados, proto_ids_off + 12 * i, str_idx[shorty], type_idx[ret], p_off)
    for i, (cls, nome, proto) in enumerate(metodos):
        struct.pack_into("<HHI", dados, method_ids_off + 8 * i, type_idx[cls], proto_idx[proto], str_idx[nome])

    # class_def_item único
    struct.pack_into(
        "<IIIIIIII",
        dados,
        class_defs_off,
        type_idx["Lorg/lusocodigo/app/AtividadePrincipal;"],
        0x0001,  # ACC_PUBLIC
        type_idx["Landroid/app/Activity;"],
        0,  # interfaces_off
        0xFFFFFFFF,  # NO_INDEX source_file
        0,  # annotations_off
        class_data_off,
        0,  # static_values_off
    )

    # Cabeçalho DEX 035
    dados[0:8] = b"dex\n035\x00"
    struct.pack_into("<II", dados, 32, file_size, 0x70)
    struct.pack_into("<I", dados, 40, 0x12345678)  # ENDIAN_CONSTANT
    struct.pack_into("<II", dados, 52, map_off, len(str_idx))
    struct.pack_into("<II", dados, 60, string_ids_off, len(types))
    struct.pack_into("<II", dados, 68, type_ids_off, len(protos))
    struct.pack_into("<II", dados, 76, proto_ids_off, 0)  # 0 field_ids
    struct.pack_into("<II", dados, 84, 0, len(metodos))
    struct.pack_into("<II", dados, 92, method_ids_off, 1)  # 1 class_def
    struct.pack_into("<III", dados, 100, class_defs_off, file_size - data_off, data_off)

    sig_sha1 = hashlib.sha1(dados[32:]).digest()
    dados[12:32] = sig_sha1
    checksum = zlib.adler32(dados[12:]) & 0xFFFFFFFF
    struct.pack_into("<I", dados, 8, checksum)
    return bytes(dados)


def _gerar_classes_dex(url_base: str = "https://lusocodigo.local/") -> bytes:
    """Gera `classes.dex` completo carregando `assets/index.html` com origem HTTPS via `loadDataWithBaseURL`."""
    base_strings = sorted(
        {
            "<init>",
            "I",
            "IL",
            "L",
            "LL",
            "Landroid/app/Activity;",
            "Landroid/content/Context;",
            "Landroid/content/res/AssetManager;",
            "Landroid/os/Bundle;",
            "Landroid/view/View;",
            "Landroid/webkit/WebSettings;",
            "Landroid/webkit/WebView;",
            "Ljava/io/ByteArrayOutputStream;",
            "Ljava/io/InputStream;",
            "Ljava/lang/String;",
            "Lorg/lusocodigo/app/AtividadePrincipal;",
            "UTF-8",
            "V",
            "VL",
            "VLII",
            "VLL",
            "VLLLLL",
            "VZ",
            "Z",
            "[B",
            "close",
            "getAssets",
            "getSettings",
            "index.html",
            "loadDataWithBaseURL",
            "onCreate",
            "open",
            "read",
            "setAllowFileAccess",
            "setAllowUniversalAccessFromFileURLs",
            "setContentView",
            "setDomStorageEnabled",
            "setJavaScriptEnabled",
            "setMediaPlaybackRequiresUserGesture",
            "text/html",
            "toByteArray",
            "write",
            url_base,
        },
        key=lambda s: s.encode("utf-8"),
    )
    str_idx = {s: i for i, s in enumerate(base_strings)}
    types = sorted(
        [
            "I",
            "Landroid/app/Activity;",
            "Landroid/content/Context;",
            "Landroid/content/res/AssetManager;",
            "Landroid/os/Bundle;",
            "Landroid/view/View;",
            "Landroid/webkit/WebSettings;",
            "Landroid/webkit/WebView;",
            "Ljava/io/ByteArrayOutputStream;",
            "Ljava/io/InputStream;",
            "Ljava/lang/String;",
            "Lorg/lusocodigo/app/AtividadePrincipal;",
            "V",
            "Z",
            "[B",
        ],
        key=lambda t: str_idx[t],
    )
    type_idx = {t: i for i, t in enumerate(types)}
    protos: list[tuple[str, tuple[str, ...]]] = sorted(
        [
            ("V", ()),
            ("V", ("Landroid/content/Context;",)),
            ("V", ("Landroid/os/Bundle;",)),
            ("V", ("Landroid/view/View;",)),
            ("V", ("Z",)),
            ("V", ("[B", "I", "I")),
            ("V", ("[B", "Ljava/lang/String;")),
            (
                "V",
                (
                    "Ljava/lang/String;",
                    "Ljava/lang/String;",
                    "Ljava/lang/String;",
                    "Ljava/lang/String;",
                    "Ljava/lang/String;",
                ),
            ),
            ("I", ("[B",)),
            ("[B", ()),
            ("Landroid/content/res/AssetManager;", ()),
            ("Landroid/webkit/WebSettings;", ()),
            ("Ljava/io/InputStream;", ("Ljava/lang/String;",)),
        ],
        key=lambda p: (type_idx[p[0]], tuple(type_idx[x] for x in p[1])),
    )
    proto_idx = {p: i for i, p in enumerate(protos)}
    metodos = sorted(
        [
            ("Landroid/app/Activity;", "<init>", ("V", ())),
            ("Landroid/app/Activity;", "getAssets", ("Landroid/content/res/AssetManager;", ())),
            ("Landroid/app/Activity;", "onCreate", ("V", ("Landroid/os/Bundle;",))),
            ("Landroid/app/Activity;", "setContentView", ("V", ("Landroid/view/View;",))),
            ("Landroid/content/res/AssetManager;", "open", ("Ljava/io/InputStream;", ("Ljava/lang/String;",))),
            ("Landroid/webkit/WebSettings;", "setAllowFileAccess", ("V", ("Z",))),
            ("Landroid/webkit/WebSettings;", "setAllowUniversalAccessFromFileURLs", ("V", ("Z",))),
            ("Landroid/webkit/WebSettings;", "setDomStorageEnabled", ("V", ("Z",))),
            ("Landroid/webkit/WebSettings;", "setJavaScriptEnabled", ("V", ("Z",))),
            ("Landroid/webkit/WebSettings;", "setMediaPlaybackRequiresUserGesture", ("V", ("Z",))),
            ("Landroid/webkit/WebView;", "<init>", ("V", ("Landroid/content/Context;",))),
            ("Landroid/webkit/WebView;", "getSettings", ("Landroid/webkit/WebSettings;", ())),
            (
                "Landroid/webkit/WebView;",
                "loadDataWithBaseURL",
                (
                    "V",
                    (
                        "Ljava/lang/String;",
                        "Ljava/lang/String;",
                        "Ljava/lang/String;",
                        "Ljava/lang/String;",
                        "Ljava/lang/String;",
                    ),
                ),
            ),
            ("Ljava/io/ByteArrayOutputStream;", "<init>", ("V", ())),
            ("Ljava/io/ByteArrayOutputStream;", "toByteArray", ("[B", ())),
            ("Ljava/io/ByteArrayOutputStream;", "write", ("V", ("[B", "I", "I"))),
            ("Ljava/io/InputStream;", "close", ("V", ())),
            ("Ljava/io/InputStream;", "read", ("I", ("[B",))),
            ("Ljava/lang/String;", "<init>", ("V", ("[B", "Ljava/lang/String;"))),
            ("Lorg/lusocodigo/app/AtividadePrincipal;", "<init>", ("V", ())),
            ("Lorg/lusocodigo/app/AtividadePrincipal;", "onCreate", ("V", ("Landroid/os/Bundle;",))),
        ],
        key=lambda m: (type_idx[m[0]], str_idx[m[1]], proto_idx[m[2]]),
    )
    meth_idx = {m: i for i, m in enumerate(metodos)}

    insns_init = [
        0x1070,
        meth_idx[("Landroid/app/Activity;", "<init>", ("V", ()))],
        0x0000,
        0x000E,
    ]

    # registers_size=8 (v0..v5 locais, v6=this, v7=savedInstanceState), ins=2, outs=6
    insns_oncreate: list[int] = [
        0x206F,
        meth_idx[("Landroid/app/Activity;", "onCreate", ("V", ("Landroid/os/Bundle;",)))],
        0x0076,  # invoke-super {v6, v7}, Activity.onCreate(Bundle)
        0x0022,
        type_idx["Landroid/webkit/WebView;"],  # new-instance v0, WebView
        0x2070,
        meth_idx[("Landroid/webkit/WebView;", "<init>", ("V", ("Landroid/content/Context;",)))],
        0x0060,  # invoke-direct {v0, v6}, WebView.<init>(Context)
        0x106E,
        meth_idx[("Landroid/webkit/WebView;", "getSettings", ("Landroid/webkit/WebSettings;", ()))],
        0x0000,  # invoke-virtual {v0}, WebView.getSettings()
        0x010C,  # move-result-object v1
        0x1212,  # const/4 v2, 1
        0x206E,
        meth_idx[("Landroid/webkit/WebSettings;", "setJavaScriptEnabled", ("V", ("Z",)))],
        0x0021,
        0x206E,
        meth_idx[("Landroid/webkit/WebSettings;", "setDomStorageEnabled", ("V", ("Z",)))],
        0x0021,
        0x206E,
        meth_idx[("Landroid/webkit/WebSettings;", "setAllowFileAccess", ("V", ("Z",)))],
        0x0021,
        0x206E,
        meth_idx[("Landroid/webkit/WebSettings;", "setAllowUniversalAccessFromFileURLs", ("V", ("Z",)))],
        0x0021,
        0x0212,  # const/4 v2, 0
        0x206E,
        meth_idx[("Landroid/webkit/WebSettings;", "setMediaPlaybackRequiresUserGesture", ("V", ("Z",)))],
        0x0021,
        0x206E,
        meth_idx[("Landroid/app/Activity;", "setContentView", ("V", ("Landroid/view/View;",)))],
        0x0006,  # invoke-virtual {v6, v0}, Activity.setContentView(WebView)
        0x106E,
        meth_idx[("Landroid/app/Activity;", "getAssets", ("Landroid/content/res/AssetManager;", ()))],
        0x0006,  # invoke-virtual {v6}, Activity.getAssets()
        0x010C,  # move-result-object v1
        0x021A,
        str_idx["index.html"],  # const-string v2, "index.html"
        0x206E,
        meth_idx[("Landroid/content/res/AssetManager;", "open", ("Ljava/io/InputStream;", ("Ljava/lang/String;",)))],
        0x0021,  # invoke-virtual {v1, v2}, AssetManager.open("index.html")
        0x010C,  # move-result-object v1 (InputStream)
        0x0222,
        type_idx["Ljava/io/ByteArrayOutputStream;"],  # new-instance v2, ByteArrayOutputStream
        0x1070,
        meth_idx[("Ljava/io/ByteArrayOutputStream;", "<init>", ("V", ()))],
        0x0002,  # invoke-direct {v2}, ByteArrayOutputStream.<init>()
        0x0413,
        8192,  # const/16 v4, 8192
        0x4323,
        type_idx["[B"],  # new-array v3, v4, [B
    ]
    loop_start = len(insns_oncreate)
    insns_oncreate.extend(
        [
            0x206E,
            meth_idx[("Ljava/io/InputStream;", "read", ("I", ("[B",)))],
            0x0031,  # invoke-virtual {v1, v3}, InputStream.read(buf)
            0x050A,  # move-result v5
        ]
    )
    if_lez_pos = len(insns_oncreate)
    insns_oncreate.extend([0x053D, 0])  # if-lez v5, +loop_end
    insns_oncreate.extend(
        [
            0x0412,  # const/4 v4, 0
            0x406E,
            meth_idx[("Ljava/io/ByteArrayOutputStream;", "write", ("V", ("[B", "I", "I")))],
            0x5432,  # invoke-virtual {v2, v3, v4, v5}, ByteArrayOutputStream.write(buf, 0, n)
        ]
    )
    goto_pos = len(insns_oncreate)
    insns_oncreate.append(0x0028 | (((loop_start - goto_pos) & 0xFF) << 8))
    loop_end = len(insns_oncreate)
    insns_oncreate[if_lez_pos + 1] = (loop_end - if_lez_pos) & 0xFFFF

    insns_oncreate.extend(
        [
            0x106E,
            meth_idx[("Ljava/io/InputStream;", "close", ("V", ()))],
            0x0001,  # invoke-virtual {v1}, InputStream.close()
            0x106E,
            meth_idx[("Ljava/io/ByteArrayOutputStream;", "toByteArray", ("[B", ()))],
            0x0002,  # invoke-virtual {v2}, ByteArrayOutputStream.toByteArray()
            0x030C,  # move-result-object v3
            0x0222,
            type_idx["Ljava/lang/String;"],  # new-instance v2, String
            0x041A,
            str_idx["UTF-8"],  # const-string v4, "UTF-8"
            0x3070,
            meth_idx[("Ljava/lang/String;", "<init>", ("V", ("[B", "Ljava/lang/String;")))],
            0x0432,  # invoke-direct {v2, v3, v4}, String.<init>(bytes, "UTF-8")
            0x011A,
            str_idx[url_base],  # const-string v1, url_base
            0x031A,
            str_idx["text/html"],  # const-string v3, "text/html"
            0x0512,  # const/4 v5, 0 (null)
            0x0674,
            meth_idx[
                (
                    "Landroid/webkit/WebView;",
                    "loadDataWithBaseURL",
                    (
                        "V",
                        (
                            "Ljava/lang/String;",
                            "Ljava/lang/String;",
                            "Ljava/lang/String;",
                            "Ljava/lang/String;",
                            "Ljava/lang/String;",
                        ),
                    ),
                )
            ],
            0x0000,  # invoke-virtual/range {v0..v5}, WebView.loadDataWithBaseURL(...)
            0x000E,  # return-void
        ]
    )

    header_size = 0x70
    string_ids_off = header_size
    type_ids_off = string_ids_off + 4 * len(base_strings)
    proto_ids_off = type_ids_off + 4 * len(types)
    method_ids_off = proto_ids_off + 12 * len(protos)
    class_defs_off = method_ids_off + 8 * len(metodos)
    data_off = class_defs_off + 32

    dados = bytearray(data_off)

    proto_param_offs: dict[tuple[str, ...], int] = {}
    for _, params in protos:
        if params and params not in proto_param_offs:
            _alinhar4(dados)
            proto_param_offs[params] = len(dados)
            dados.extend(struct.pack("<I", len(params)))
            for p in params:
                dados.extend(struct.pack("<H", type_idx[p]))

    _alinhar4(dados)
    code_init_off = len(dados)
    dados.extend(struct.pack("<HHHHII", 1, 1, 1, 0, 0, len(insns_init)))
    for insn in insns_init:
        dados.extend(struct.pack("<H", insn))

    _alinhar4(dados)
    code_oncreate_off = len(dados)
    dados.extend(struct.pack("<HHHHII", 8, 2, 6, 0, 0, len(insns_oncreate)))
    for insn in insns_oncreate:
        dados.extend(struct.pack("<H", insn))

    string_data_offs: list[int] = []
    for s in base_strings:
        string_data_offs.append(len(dados))
        dados.extend(_uleb128(len(s)))
        dados.extend(s.encode("utf-8"))
        dados.append(0)

    class_data_off = len(dados)
    idx_m_init = meth_idx[("Lorg/lusocodigo/app/AtividadePrincipal;", "<init>", ("V", ()))]
    idx_m_oncreate = meth_idx[
        ("Lorg/lusocodigo/app/AtividadePrincipal;", "onCreate", ("V", ("Landroid/os/Bundle;",)))
    ]
    dados.extend(_uleb128(0))
    dados.extend(_uleb128(0))
    dados.extend(_uleb128(1))
    dados.extend(_uleb128(1))
    dados.extend(_uleb128(idx_m_init))
    dados.extend(_uleb128(0x10001))
    dados.extend(_uleb128(code_init_off))
    dados.extend(_uleb128(idx_m_oncreate))
    dados.extend(_uleb128(0x0004))
    dados.extend(_uleb128(code_oncreate_off))

    _alinhar4(dados)
    map_off = len(dados)
    mapa_entradas = [
        (0x0000, 1, 0),
        (0x0001, len(base_strings), string_ids_off),
        (0x0002, len(types), type_ids_off),
        (0x0003, len(protos), proto_ids_off),
        (0x0005, len(metodos), method_ids_off),
        (0x0006, 1, class_defs_off),
        (0x1001, len(proto_param_offs), min(proto_param_offs.values())),
        (0x2001, 2, code_init_off),
        (0x2002, len(base_strings), string_data_offs[0]),
        (0x2000, 1, class_data_off),
        (0x1000, 1, map_off),
    ]
    dados.extend(struct.pack("<I", len(mapa_entradas)))
    for tipo_item, qtd, off_item in mapa_entradas:
        dados.extend(struct.pack("<HHII", tipo_item, 0, qtd, off_item))

    for i, s_off in enumerate(string_data_offs):
        struct.pack_into("<I", dados, string_ids_off + 4 * i, s_off)

    return _preencher_cabecalho_e_protos_dex(
        dados=dados,
        file_size=len(dados),
        data_off=data_off,
        map_off=map_off,
        strings=base_strings,
        str_idx=str_idx,
        types=types,
        type_idx=type_idx,
        protos=protos,
        proto_param_offs=proto_param_offs,
        metodos=metodos,
        proto_idx=proto_idx,
        class_data_off=class_data_off,
        string_ids_off=string_ids_off,
        type_ids_off=type_ids_off,
        proto_ids_off=proto_ids_off,
        method_ids_off=method_ids_off,
        class_defs_off=class_defs_off,
    )


# ---------------------------------------------------------------------------
# Empacotamento ZIP, alinhamento 4 bytes e APK Signature Scheme v2
# ---------------------------------------------------------------------------


def _construir_zip_alinhado(entradas: list[tuple[str, bytes, int]]) -> bytes:
    """Constrói um arquivo ZIP alinhando a 4 bytes o início dos dados das entradas não comprimidas."""
    buf = bytearray()
    central_dir = bytearray()
    n_entradas = len(entradas)

    for nome, conteudo, metodo in entradas:
        nome_bytes = nome.encode("utf-8")
        crc = zlib.crc32(conteudo) & 0xFFFFFFFF
        if metodo == zipfile.ZIP_DEFLATED:
            comp = zlib.compressobj(level=9, wbits=-15)
            dados_arm = comp.compress(conteudo) + comp.flush()
            extra = b""
        else:
            dados_arm = conteudo
            cab_base = 30 + len(nome_bytes)
            pos_dados = len(buf) + cab_base
            pad = (4 - (pos_dados % 4)) % 4
            extra = b"\x00" * pad

        offset_local = len(buf)
        local_hdr = struct.pack(
            "<IHHHHHIIIHH",
            0x04034B50,
            20,
            0x0800,  # UTF-8
            metodo,
            0,
            0,
            crc,
            len(dados_arm),
            len(conteudo),
            len(nome_bytes),
            len(extra),
        )
        buf.extend(local_hdr)
        buf.extend(nome_bytes)
        buf.extend(extra)
        buf.extend(dados_arm)

        cd_hdr = struct.pack(
            "<IHHHHHHIIIHHHHHII",
            0x02014B50,
            20,
            20,
            0x0800,
            metodo,
            0,
            0,
            crc,
            len(dados_arm),
            len(conteudo),
            len(nome_bytes),
            0,
            0,
            0,
            0,
            0,
            offset_local,
        )
        central_dir.extend(cd_hdr)
        central_dir.extend(nome_bytes)

    cd_offset = len(buf)
    cd_size = len(central_dir)
    buf.extend(central_dir)
    eocd = struct.pack(
        "<IHHHHIIH",
        0x06054B50,
        0,
        0,
        n_entradas,
        n_entradas,
        cd_size,
        cd_offset,
        0,
    )
    buf.extend(eocd)
    return bytes(buf)


def _encontrar_eocd(apk_bytes: bytes) -> int:
    """Localiza o deslocamento do registo End of Central Directory (EOCD) no ZIP."""
    limite_min = max(0, len(apk_bytes) - 65557)
    pos = apk_bytes.rfind(b"PK\x05\x06", limite_min)
    if pos < 0:
        raise ErroEmpacotamento("Registo EOCD não encontrado no arquivo APK.")
    return pos


def _digest_merkle_apk_v2(seccoes: tuple[bytes, bytes, bytes]) -> bytes:
    """Calcula o resumo criptográfico SHA-256 em árvore Merkle de 1 MB segundo a especificação APK v2."""
    digests_blocos: list[bytes] = []
    for sec in seccoes:
        inicio = 0
        tam = len(sec)
        while inicio < tam:
            fim = min(inicio + _CHUNK_SIZE_1MB, tam)
            bloco = sec[inicio:fim]
            h = hashlib.sha256()
            h.update(b"\xa5")
            h.update(struct.pack("<I", len(bloco)))
            h.update(bloco)
            digests_blocos.append(h.digest())
            inicio = fim
    raiz = hashlib.sha256()
    raiz.update(b"\x5a")
    raiz.update(struct.pack("<I", len(digests_blocos)))
    for d in digests_blocos:
        raiz.update(d)
    return raiz.digest()


def _len_prefixado_u32(dados: bytes) -> bytes:
    """Prefixa um bloco de bytes com o respetivo comprimento em uint32 little-endian."""
    return struct.pack("<I", len(dados)) + dados


def _aplicar_assinatura_apk_v2(
    zip_bytes: bytes,
    d: int,
    pub_bytes: bytes,
    cert_der: bytes,
) -> bytes:
    """Insere o bloco APK Signature Scheme v2 assinado com ECDSA P-256 antes do Central Directory."""
    eocd_off = _encontrar_eocd(zip_bytes)
    cd_size, cd_offset = struct.unpack_from("<II", zip_bytes, eocd_off + 12)
    sec1 = zip_bytes[:cd_offset]
    sec3 = zip_bytes[cd_offset : cd_offset + cd_size]
    sec4 = zip_bytes[eocd_off:]

    digest_v2 = _digest_merkle_apk_v2((sec1, sec3, sec4))

    digests_seq = _len_prefixado_u32(
        struct.pack("<I", _APK_SIG_ALGO_ECDSA_SHA256) + _len_prefixado_u32(digest_v2)
    )
    certs_seq = _len_prefixado_u32(cert_der)
    attrs_seq = b""
    signed_data = (
        _len_prefixado_u32(digests_seq)
        + _len_prefixado_u32(certs_seq)
        + _len_prefixado_u32(attrs_seq)
        + struct.pack("<I", 0)
    )

    assinatura = _ecdsa_assinar_sha256(d, signed_data)
    signatures_seq = _len_prefixado_u32(
        struct.pack("<I", _APK_SIG_ALGO_ECDSA_SHA256) + _len_prefixado_u32(assinatura)
    )
    spki = _spki_p256(pub_bytes)
    signer = (
        _len_prefixado_u32(signed_data)
        + _len_prefixado_u32(signatures_seq)
        + _len_prefixado_u32(spki)
    )
    signers_seq = _len_prefixado_u32(signer)
    v2_valor = _len_prefixado_u32(signers_seq)

    par_v2 = struct.pack("<QI", 4 + len(v2_valor), _APK_SIG_V2_BLOCK_ID) + v2_valor
    corpo_pares = par_v2
    # Tamanho total do APK Signing Block após o uint64 inicial: pares + uint64 final + magic (16 bytes)
    tam_bloco = len(corpo_pares) + 8 + 16
    apk_sig_block = (
        struct.pack("<Q", tam_bloco)
        + corpo_pares
        + struct.pack("<Q", tam_bloco)
        + _APK_SIG_BLOCK_MAGIC
    )

    novo_eocd = bytearray(sec4)
    struct.pack_into("<I", novo_eocd, 16, cd_offset + len(apk_sig_block))
    return sec1 + apk_sig_block + sec3 + bytes(novo_eocd)


def verificar_assinatura_apk_v2(apk_bytes: bytes) -> bool:
    """Verifica a integridade e a assinatura ECDSA P-256 do bloco APK Signature Scheme v2."""
    try:
        eocd_off = _encontrar_eocd(apk_bytes)
        cd_size, cd_offset = struct.unpack_from("<II", apk_bytes, eocd_off + 12)
        if cd_offset < 32:
            return False
        if apk_bytes[cd_offset - 16 : cd_offset] != _APK_SIG_BLOCK_MAGIC:
            return False
        tam_bloco_fim = struct.unpack_from("<Q", apk_bytes, cd_offset - 24)[0]
        bloco_inicio = cd_offset - 8 - tam_bloco_fim
        if bloco_inicio < 0:
            return False
        tam_bloco_ini = struct.unpack_from("<Q", apk_bytes, bloco_inicio)[0]
        if tam_bloco_ini != tam_bloco_fim:
            return False

        pos = bloco_inicio + 8
        fim_pares = cd_offset - 24
        v2_valor: bytes | None = None
        while pos < fim_pares:
            tam_par = struct.unpack_from("<Q", apk_bytes, pos)[0]
            pos += 8
            par_id = struct.unpack_from("<I", apk_bytes, pos)[0]
            valor = apk_bytes[pos + 4 : pos + tam_par]
            pos += tam_par
            if par_id == _APK_SIG_V2_BLOCK_ID:
                v2_valor = valor
                break
        if v2_valor is None:
            return False

        # Reconstruir secções originais (EOCD com cd_offset original antes do bloco)
        sec1 = apk_bytes[:bloco_inicio]
        sec3 = apk_bytes[cd_offset : cd_offset + cd_size]
        eocd_orig = bytearray(apk_bytes[eocd_off:])
        struct.pack_into("<I", eocd_orig, 16, bloco_inicio)
        digest_esperado = _digest_merkle_apk_v2((sec1, sec3, bytes(eocd_orig)))

        # Ler primeiro signer
        p = 0
        tam_signers = struct.unpack_from("<I", v2_valor, p)[0]
        p += 4
        _ = tam_signers
        tam_signer = struct.unpack_from("<I", v2_valor, p)[0]
        signer = v2_valor[p + 4 : p + 4 + tam_signer]

        sp = 0
        tam_sd = struct.unpack_from("<I", signer, sp)[0]
        signed_data = signer[sp + 4 : sp + 4 + tam_sd]
        sp += 4 + tam_sd
        tam_sigs = struct.unpack_from("<I", signer, sp)[0]
        sigs = signer[sp + 4 : sp + 4 + tam_sigs]
        sp += 4 + tam_sigs
        tam_spki = struct.unpack_from("<I", signer, sp)[0]
        spki = signer[sp + 4 : sp + 4 + tam_spki]

        # Extrair chave pública (BIT STRING dentro da sequência SPKI)
        _, spki_body, _ = _ler_der_elemento(spki, 0)
        _, _, pos_bs = _ler_der_elemento(spki_body, 0)
        tag_bs, bs_bytes, _ = _ler_der_elemento(spki_body, pos_bs)
        if tag_bs != 0x03 or not bs_bytes or bs_bytes[0] != 0:
            return False
        pub_bytes = bs_bytes[1:]

        # Extrair primeiro digest de signed_data
        tam_digs = struct.unpack_from("<I", signed_data, 0)[0]
        digs = signed_data[4 : 4 + tam_digs]
        tam_d_item = struct.unpack_from("<I", digs, 0)[0]
        d_item = digs[4 : 4 + tam_d_item]
        algo_d = struct.unpack_from("<I", d_item, 0)[0]
        tam_hash = struct.unpack_from("<I", d_item, 4)[0]
        hash_lido = d_item[8 : 8 + tam_hash]
        if algo_d != _APK_SIG_ALGO_ECDSA_SHA256 or hash_lido != digest_esperado:
            return False

        # Extrair primeira assinatura de sigs
        tam_s_item = struct.unpack_from("<I", sigs, 0)[0]
        s_item = sigs[4 : 4 + tam_s_item]
        algo_s = struct.unpack_from("<I", s_item, 0)[0]
        tam_sig_bytes = struct.unpack_from("<I", s_item, 4)[0]
        sig_der = s_item[8 : 8 + tam_sig_bytes]
        if algo_s != _APK_SIG_ALGO_ECDSA_SHA256:
            return False

        return _ecdsa_verificar_sha256(pub_bytes, signed_data, sig_der)
    except (ErroEmpacotamento, ValueError, struct.error, IndexError):
        return False


# ---------------------------------------------------------------------------
# API pública do empacotador Android
# ---------------------------------------------------------------------------


def _normalizar_nome_pacote(titulo: str, pacote: str | None) -> str:
    """Deriva um identificador de pacote Android válido (`org.lusocodigo.app.<slug>`)."""
    if pacote is not None:
        if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]*(\.[a-zA-Z][a-zA-Z0-9_]*)+", pacote):
            raise ErroEmpacotamento(f"Nome de pacote Android inválido: '{pacote}'.")
        return pacote
    slug = re.sub(r"[^a-z0-9]+", "_", titulo.lower()).strip("_") or "programa"
    if slug[0].isdigit():
        slug = f"app_{slug}"
    return f"org.lusocodigo.app.{slug}"


def _construir_manifest_mf_e_sf(entradas: list[tuple[str, bytes, int]]) -> tuple[bytes, bytes]:
    """Gera os ficheiros `META-INF/MANIFEST.MF` e `META-INF/LUSO.SF` com resumos SHA-256."""
    mf_linhas = ["Manifest-Version: 1.0", "Created-By: LusoCodigo", ""]
    sf_entradas: list[str] = []

    for nome, conteudo, _ in entradas:
        digest_b64 = base64.b64encode(hashlib.sha256(conteudo).digest()).decode("ascii")
        bloco_mf = f"Name: {nome}\r\nSHA-256-Digest: {digest_b64}\r\n\r\n"
        mf_linhas.append(bloco_mf.rstrip("\r\n"))
        bloco_hash_b64 = base64.b64encode(
            hashlib.sha256(bloco_mf.encode("utf-8")).digest()
        ).decode("ascii")
        sf_entradas.append(f"Name: {nome}\r\nSHA-256-Digest: {bloco_hash_b64}\r\n\r\n")

    mf_bytes = ("\r\n".join(mf_linhas) + "\r\n").encode("utf-8")
    mf_digest_b64 = base64.b64encode(hashlib.sha256(mf_bytes).digest()).decode("ascii")
    sf_cabecalho = (
        "Signature-Version: 1.0\r\n"
        "Created-By: LusoCodigo\r\n"
        "X-Android-APK-Signed: 2\r\n"
        f"SHA-256-Digest-Manifest: {mf_digest_b64}\r\n\r\n"
    )
    sf_bytes = (sf_cabecalho + "".join(sf_entradas)).encode("utf-8")
    return mf_bytes, sf_bytes


def empacotar_apk_android(
    wasm_bytes: bytes,
    titulo: str = "LusoCódigo Android",
    pacote: str | None = None,
    caminho_icone: Path | None = None,
    chave_privada_int: int | None = None,
    caminho_icone_fundo: Path | None = None,
    caminho_icone_frente: Path | None = None,
    url_atualizacao: str = "",
) -> bytes:
    """Empacota um módulo WebAssembly num ficheiro `.apk` Android assinado (v1 e v2)."""
    if not wasm_bytes.startswith(b"\x00asm"):
        raise ErroEmpacotamento("Os octetos fornecidos não formam um módulo WebAssembly válido.")

    pacote_norm = _normalizar_nome_pacote(titulo, pacote)
    icone_bytes: bytes | None = None
    if caminho_icone is not None and caminho_icone.is_file():
        icone_bytes = caminho_icone.read_bytes()

    fundo_bytes: bytes | None = None
    frente_bytes: bytes | None = None
    if (
        caminho_icone_fundo is not None
        and caminho_icone_fundo.is_file()
        and caminho_icone_frente is not None
        and caminho_icone_frente.is_file()
    ):
        fundo_bytes = caminho_icone_fundo.read_bytes()
        frente_bytes = caminho_icone_frente.read_bytes()
    adaptativo = icone_bytes is not None and fundo_bytes is not None and frente_bytes is not None

    html_str = empacotar_html_web(
        wasm_bytes,
        titulo=titulo,
        url_atualizacao=url_atualizacao,
    ).replace(
        '<html lang="pt">',
        '<html lang="pt" class="modo-app-android">',
        1,
    )
    html_web = html_str.encode("utf-8")
    manifest_axml = _construir_manifest_axml(
        pacote_norm,
        titulo,
        tem_icone=icone_bytes is not None,
        permitir_internet=bool(url_atualizacao.strip()),
    )
    url_base = url_atualizacao.strip() or "https://lusocodigo.local/"
    if not url_base.endswith("/"):
        url_base += "/"
    classes_dex = _gerar_classes_dex(url_base=url_base)

    entradas: list[tuple[str, bytes, int]] = [
        ("AndroidManifest.xml", manifest_axml, zipfile.ZIP_DEFLATED),
        ("classes.dex", classes_dex, zipfile.ZIP_DEFLATED),
        ("assets/index.html", html_web, zipfile.ZIP_DEFLATED),
    ]
    if icone_bytes is not None:
        entradas.append(("res/drawable/ic_launcher.png", icone_bytes, zipfile.ZIP_STORED))
        if adaptativo and fundo_bytes is not None and frente_bytes is not None:
            entradas.append(("res/drawable/ic_launcher_bg.png", fundo_bytes, zipfile.ZIP_STORED))
            entradas.append(("res/drawable/ic_launcher_fg.png", frente_bytes, zipfile.ZIP_STORED))
            entradas.append(
                ("res/drawable-v26/ic_launcher.xml", _construir_adaptive_icon_axml(), zipfile.ZIP_DEFLATED)
            )
        entradas.append(
            ("resources.arsc", _construir_resources_arsc(pacote_norm, adaptativo=adaptativo), zipfile.ZIP_STORED)
        )

    d, pub_bytes = _gerar_par_chaves_p256(chave_privada_int)
    cert_der, issuer_der, serial = _construir_certificado_x509(d, pub_bytes)
    mf_bytes, sf_bytes = _construir_manifest_mf_e_sf(entradas)
    ec_bytes = _construir_pkcs7_luso_ec(d, cert_der, issuer_der, serial, sf_bytes)

    todas_entradas = entradas + [
        ("META-INF/MANIFEST.MF", mf_bytes, zipfile.ZIP_DEFLATED),
        ("META-INF/LUSO.SF", sf_bytes, zipfile.ZIP_DEFLATED),
        ("META-INF/LUSO.EC", ec_bytes, zipfile.ZIP_DEFLATED),
    ]
    zip_alinhado = _construir_zip_alinhado(todas_entradas)
    return _aplicar_assinatura_apk_v2(zip_alinhado, d, pub_bytes, cert_der)


def gravar_executavel_android(
    wasm_bytes: bytes,
    caminho_saida: Path,
    titulo: str = "LusoCódigo Android",
    pacote: str | None = None,
    caminho_icone: Path | None = None,
    chave_privada_int: int | None = None,
    caminho_icone_fundo: Path | None = None,
    caminho_icone_frente: Path | None = None,
    url_atualizacao: str = "",
) -> Path:
    """Grava o pacote Android `.apk` assinado em disco."""
    apk_bytes = empacotar_apk_android(
        wasm_bytes,
        titulo=titulo,
        pacote=pacote,
        caminho_icone=caminho_icone,
        chave_privada_int=chave_privada_int,
        caminho_icone_fundo=caminho_icone_fundo,
        caminho_icone_frente=caminho_icone_frente,
        url_atualizacao=url_atualizacao,
    )
    caminho_saida.parent.mkdir(parents=True, exist_ok=True)
    caminho_saida.write_bytes(apk_bytes)
    return caminho_saida


__all__ = [
    "empacotar_apk_android",
    "gravar_executavel_android",
    "verificar_assinatura_apk_v2",
]
