"""Construtores binários AXML (Manifesto e ícones) e ARSC (resources.arsc) para APK Android."""

from __future__ import annotations

import struct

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
