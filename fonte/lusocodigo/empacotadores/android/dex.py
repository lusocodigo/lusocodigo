"""Gerador de ficheiros de código executável Dalvik (`classes.dex`) para pacotes Android."""

from __future__ import annotations

import hashlib
import struct
import zlib

from lusocodigo.empacotadores.android.recursos_binarios import _alinhar4
from lusocodigo.empacotadores.comum import codificar_uleb128 as _uleb128

def _preencher_cabecalho_e_protos_dex(
    *,
    dados: bytearray,
    file_size: int,
    data_off: int,
    map_off: int,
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
    """Preenche as tabelas de tipos, protótipos, métodos, definição de classe e o cabeçalho Dalvik (DEX 035) com assinatura SHA-1 e soma Adler-32."""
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
