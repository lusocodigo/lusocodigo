"""Empacotamento ZIP alinhado e assinatura/verificação de pacotes Android versão 2 (APK Signature Scheme v2)."""

from __future__ import annotations

import hashlib
import struct
import zipfile
import zlib

from lusocodigo.empacotadores.android.criptografia import (
    _ecdsa_assinar_sha256,
    _ecdsa_verificar_sha256,
    _ler_der_elemento,
    _spki_p256,
)
from lusocodigo.nucleo.erros import ErroEmpacotamento

# Constantes de assinatura APK Signature Scheme v2
_APK_SIG_BLOCK_MAGIC = b"APK Sig Block 42"
_APK_SIG_V2_BLOCK_ID = 0x7109871A
_APK_SIG_ALGO_ECDSA_SHA256 = 0x0201
_CHUNK_SIZE_1MB = 1024 * 1024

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
