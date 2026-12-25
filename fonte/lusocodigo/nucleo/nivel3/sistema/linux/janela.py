"""Rotinas nativas de janela gráfica 2D (X11 por chamadas ao sistema) em Nível 2 para Linux."""

from __future__ import annotations

CODIGO_JANELA_LINUX = """
função __linux_gravar_16(ponteiro tampao, inteiro_64 deslocamento, inteiro_64 valor) devolve vazio:
    __gravar_byte(tampao, deslocamento, valor e_bit 255)
    __gravar_byte(tampao, deslocamento + 1, (valor deslocar_direita 8) e_bit 255)

função __linux_gravar_32(ponteiro tampao, inteiro_64 deslocamento, inteiro_64 valor) devolve vazio:
    __gravar_byte(tampao, deslocamento, valor e_bit 255)
    __gravar_byte(tampao, deslocamento + 1, (valor deslocar_direita 8) e_bit 255)
    __gravar_byte(tampao, deslocamento + 2, (valor deslocar_direita 16) e_bit 255)
    __gravar_byte(tampao, deslocamento + 3, (valor deslocar_direita 24) e_bit 255)

função __linux_ler_32(ponteiro tampao, inteiro_64 deslocamento) devolve inteiro_64:
    inteiro_64 b0 = __ler_byte(tampao, deslocamento)
    inteiro_64 b1 = __ler_byte(tampao, deslocamento + 1)
    inteiro_64 b2 = __ler_byte(tampao, deslocamento + 2)
    inteiro_64 b3 = __ler_byte(tampao, deslocamento + 3)
    devolver b0 ou_bit (b1 deslocar_esquerda 8) ou_bit (b2 deslocar_esquerda 16) ou_bit (b3 deslocar_esquerda 24)

função __linux_chamada_3(inteiro_64 numero, inteiro_64 a1, inteiro_64 a2, inteiro_64 a3) devolve inteiro_64:
    inteiro_64 res = 0
    montador_início:
        carregar_memória [ponteiro_base - 8] para acumulador
        carregar_memória [ponteiro_base - 16] para índice_destino
        carregar_memória [ponteiro_base - 24] para índice_origem
        carregar_memória [ponteiro_base - 32] para dados
        chamada_sistema
        guardar_memória acumulador em [ponteiro_base - 40]
    montador_fim
    devolver res

função __linux_deslocar_endereco(ponteiro p, inteiro_64 deslocamento) devolve inteiro_64:
    inteiro_64 res = 0
    montador_início:
        carregar_memória [ponteiro_base - 8] para acumulador
        carregar_memória [ponteiro_base - 16] para dados
        somar dados em acumulador
        guardar_memória acumulador em [ponteiro_base - 24]
    montador_fim
    devolver res

função __linux_numero_endereco(inteiro_64 v) devolve ponteiro:
    ponteiro res = 0
    montador_início:
        carregar_memória [ponteiro_base - 8] para acumulador
        guardar_memória acumulador em [ponteiro_base - 16]
    montador_fim
    devolver res

função __linux_escrever_tudo(inteiro_64 fd, ponteiro tampao, inteiro_64 tam) devolve vazio:
    inteiro_64 enviado = 0
    enquanto enviado menor_que tam:
        inteiro_64 r = __linux_chamada_3(1, fd, __linux_deslocar_endereco(tampao, enviado), tam - enviado)
        se r menor_ou_igual 0:
            quebrar
        enviado = enviado + r

função __linux_ler_tudo(inteiro_64 fd, ponteiro tampao, inteiro_64 tam) devolve inteiro_64:
    inteiro_64 lido = 0
    enquanto lido menor_que tam:
        inteiro_64 r = __linux_chamada_3(0, fd, __linux_deslocar_endereco(tampao, lido), tam - lido)
        se r menor_ou_igual 0:
            devolver 0
        lido = lido + r
    devolver 1

função __linux_tecla_virtual(inteiro_64 kc) devolve inteiro_64:
    se kc igual 113:
        devolver 37
    se kc igual 114:
        devolver 39
    se kc igual 111:
        devolver 38
    se kc igual 116:
        devolver 40
    se kc igual 65:
        devolver 32
    se kc igual 9:
        devolver 27
    se kc igual 38:
        devolver 65
    se kc igual 40:
        devolver 68
    se kc igual 25:
        devolver 87
    se kc igual 27:
        devolver 82
    se kc igual 50 ou kc igual 62:
        devolver 16
    se kc igual 39:
        devolver 83
    se kc igual 58:
        devolver 77
    se kc igual 10:
        devolver 49
    se kc igual 11:
        devolver 50
    se kc igual 59:
        devolver 188
    se kc igual 60:
        devolver 190
    se kc igual 36:
        devolver 13
    devolver 0

função __janela_criar(ponteiro titulo_txt, inteiro_64 largura, inteiro_64 altura, inteiro_64 escala) devolve ponteiro:
    inteiro_64 fd = __linux_chamada_3(41, 1, 1, 0)
    se fd menor_que 0:
        devolver 0

    ponteiro addr = alocar_memória(112)
    inteiro_64 k = 0
    enquanto k menor_que 112:
        __gravar_byte(addr, k, 0)
        k = k + 1
    __linux_gravar_16(addr, 0, 1)
    __gravar_byte(addr, 2, 47)
    __gravar_byte(addr, 3, 116)
    __gravar_byte(addr, 4, 109)
    __gravar_byte(addr, 5, 112)
    __gravar_byte(addr, 6, 47)
    __gravar_byte(addr, 7, 46)
    __gravar_byte(addr, 8, 88)
    __gravar_byte(addr, 9, 49)
    __gravar_byte(addr, 10, 49)
    __gravar_byte(addr, 11, 45)
    __gravar_byte(addr, 12, 117)
    __gravar_byte(addr, 13, 110)
    __gravar_byte(addr, 14, 105)
    __gravar_byte(addr, 15, 120)
    __gravar_byte(addr, 16, 47)
    __gravar_byte(addr, 17, 88)
    __gravar_byte(addr, 18, 48)

    inteiro_64 rc = __linux_chamada_3(42, fd, __linux_deslocar_endereco(addr, 0), 19)
    libertar_memória(addr)
    se rc menor_que 0:
        __linux_chamada_3(3, fd, 0, 0)
        devolver 0

    ponteiro hs = alocar_memória(16)
    k = 0
    enquanto k menor_que 16:
        __gravar_byte(hs, k, 0)
        k = k + 1
    __gravar_byte(hs, 0, 108)
    __linux_gravar_16(hs, 2, 11)
    __linux_escrever_tudo(fd, hs, 12)
    libertar_memória(hs)

    ponteiro hdr = alocar_memória(16)
    se __linux_ler_tudo(fd, hdr, 8) igual 0 ou __ler_byte(hdr, 0) diferente 1:
        libertar_memória(hdr)
        __linux_chamada_3(3, fd, 0, 0)
        devolver 0

    inteiro_64 extra_words = __ler_byte(hdr, 6) ou_bit (__ler_byte(hdr, 7) deslocar_esquerda 8)
    libertar_memória(hdr)
    inteiro_64 extra_bytes = extra_words * 4
    ponteiro setup = alocar_memória(extra_bytes + 16)
    se __linux_ler_tudo(fd, setup, extra_bytes) igual 0:
        libertar_memória(setup)
        __linux_chamada_3(3, fd, 0, 0)
        devolver 0

    inteiro_64 rid_base = __linux_ler_32(setup, 4)
    inteiro_64 vendor_len = __ler_byte(setup, 16) ou_bit (__ler_byte(setup, 17) deslocar_esquerda 8)
    inteiro_64 num_formats = __ler_byte(setup, 21)
    inteiro_64 vendor_pad = (vendor_len + 3) e_bit -4
    inteiro_64 scr_off = 32 + vendor_pad + num_formats * 8
    inteiro_64 root_win = __linux_ler_32(setup, scr_off)
    inteiro_64 root_vis = __linux_ler_32(setup, scr_off + 32)
    libertar_memória(setup)

    inteiro_64 wid = rid_base + 1
    inteiro_64 gcid = rid_base + 2
    inteiro_64 larg_px = largura * escala
    inteiro_64 alt_px = altura * escala

    ponteiro req = alocar_memória(64)
    k = 0
    enquanto k menor_que 64:
        __gravar_byte(req, k, 0)
        k = k + 1
    __gravar_byte(req, 0, 1)
    __gravar_byte(req, 1, 24)
    __linux_gravar_16(req, 2, 9)
    __linux_gravar_32(req, 4, wid)
    __linux_gravar_32(req, 8, root_win)
    __linux_gravar_16(req, 12, 100)
    __linux_gravar_16(req, 14, 100)
    __linux_gravar_16(req, 16, larg_px)
    __linux_gravar_16(req, 18, alt_px)
    __linux_gravar_16(req, 22, 1)
    __linux_gravar_32(req, 24, root_vis)
    __linux_gravar_32(req, 28, 2048)
    __linux_gravar_32(req, 32, 131075)
    __linux_escrever_tudo(fd, req, 36)

    __gravar_byte(req, 0, 55)
    __gravar_byte(req, 1, 0)
    __linux_gravar_16(req, 2, 4)
    __linux_gravar_32(req, 4, gcid)
    __linux_gravar_32(req, 8, wid)
    __linux_gravar_32(req, 12, 0)
    __linux_escrever_tudo(fd, req, 16)

    se titulo_txt diferente 0:
        inteiro_64 tlen = titulo_txt[2]
        se tlen maior_que 64:
            tlen = 64
        inteiro_64 tpad = (tlen + 3) e_bit -4
        ponteiro prop = alocar_memória(24 + tpad + 8)
        k = 0
        enquanto k menor_que 24 + tpad:
            __gravar_byte(prop, k, 0)
            k = k + 1
        __gravar_byte(prop, 0, 18)
        __gravar_byte(prop, 1, 0)
        __linux_gravar_16(prop, 2, 6 + tpad / 4)
        __linux_gravar_32(prop, 4, wid)
        __linux_gravar_32(prop, 8, 39)
        __linux_gravar_32(prop, 12, 31)
        __gravar_byte(prop, 16, 8)
        __linux_gravar_32(prop, 20, tlen)
        k = 0
        enquanto k menor_que tlen:
            __gravar_byte(prop, 24 + k, __ler_byte(titulo_txt, 24 + k))
            k = k + 1
        __linux_escrever_tudo(fd, prop, 24 + tpad)
        libertar_memória(prop)

    __gravar_byte(req, 0, 8)
    __gravar_byte(req, 1, 0)
    __linux_gravar_16(req, 2, 2)
    __linux_gravar_32(req, 4, wid)
    __linux_escrever_tudo(fd, req, 8)
    libertar_memória(req)

    __linux_chamada_3(72, fd, 4, 2048)

    ponteiro j = alocar_memória(80)
    ponteiro pixels = alocar_memória(largura * altura * 4 + 16)
    ponteiro faixa = alocar_memória(larg_px * escala * 4 + 32)
    ponteiro ev = alocar_memória(32)
    j[0] = fd
    j[1] = largura
    j[2] = altura
    j[3] = escala
    j[4] = pixels
    j[5] = wid
    j[6] = gcid
    j[7] = 1
    j[8] = faixa
    j[9] = ev
    devolver j

função __janela_ativa(ponteiro j) devolve booleano:
    se j igual 0:
        devolver falso
    inteiro_64 fd = j[0]
    ponteiro ev = __ler_ponteiro(j, 9)
    ponteiro teclas_base = __linux_numero_endereco(6291456)
    enquanto verdadeiro:
        inteiro_64 r = __linux_chamada_3(0, fd, __linux_deslocar_endereco(ev, 0), 32)
        se r menor_que 32:
            quebrar
        inteiro_64 tipo = __ler_byte(ev, 0) e_bit 127
        se tipo igual 2 ou tipo igual 3:
            inteiro_64 kc = __ler_byte(ev, 1)
            inteiro_64 vk = __linux_tecla_virtual(kc)
            se vk diferente 0:
                inteiro_64 estado_t = 0
                se tipo igual 2:
                    estado_t = 1
                __gravar_byte(teclas_base, vk, estado_t)
        se_não_se tipo igual 17 ou tipo igual 33:
            j[7] = 0
    se j[7] igual 0:
        __linux_fechar_som()
    devolver j[7] diferente 0

função __janela_limpar(ponteiro j, inteiro_64 cor) devolve vazio:
    se j igual 0:
        devolver
    ponteiro pixels = __ler_ponteiro(j, 4)
    inteiro_64 total = j[1] * j[2]
    inteiro_64 cor32 = cor e_bit 4294967295
    inteiro_64 cor64 = cor32 ou_bit (cor32 deslocar_esquerda 32)
    inteiro_64 pares = total / 2
    inteiro_64 i = 0
    enquanto i menor_que pares:
        pixels[i] = cor64
        i = i + 1
    se (total e_bit 1) diferente 0:
        __linux_gravar_32(pixels, (total - 1) * 4, cor32)

função __janela_retangulo(ponteiro j, inteiro_64 x, inteiro_64 y, inteiro_64 w, inteiro_64 h, inteiro_64 cor) devolve vazio:
    se j igual 0:
        devolver
    inteiro_64 larg = j[1]
    inteiro_64 alt = j[2]
    inteiro_64 x0 = x
    inteiro_64 y0 = y
    inteiro_64 x1 = x + w
    inteiro_64 y1 = y + h
    se x0 menor_que 0:
        x0 = 0
    se y0 menor_que 0:
        y0 = 0
    se x1 maior_que larg:
        x1 = larg
    se y1 maior_que alt:
        y1 = alt
    se x0 maior_ou_igual x1 ou y0 maior_ou_igual y1:
        devolver
    ponteiro pixels = __ler_ponteiro(j, 4)
    inteiro_64 cor32 = cor e_bit 4294967295
    inteiro_64 cor64 = cor32 ou_bit (cor32 deslocar_esquerda 32)
    inteiro_64 py = y0
    enquanto py menor_que y1:
        inteiro_64 idx = py * larg + x0
        inteiro_64 fim = py * larg + x1
        se (idx e_bit 1) diferente 0:
            __linux_gravar_32(pixels, idx * 4, cor32)
            idx = idx + 1
        inteiro_64 pares_fim = fim / 2
        inteiro_64 p64 = idx / 2
        enquanto p64 menor_que pares_fim:
            pixels[p64] = cor64
            p64 = p64 + 1
        se (fim e_bit 1) diferente 0 e (p64 * 2) menor_que fim:
            __linux_gravar_32(pixels, (fim - 1) * 4, cor32)
        py = py + 1

função __janela_apresentar(ponteiro j) devolve vazio:
    se j igual 0:
        devolver
    inteiro_64 fd = j[0]
    inteiro_64 larg = j[1]
    inteiro_64 alt = j[2]
    inteiro_64 esc = j[3]
    ponteiro pixels = __ler_ponteiro(j, 4)
    inteiro_64 wid = j[5]
    inteiro_64 gcid = j[6]
    ponteiro faixa = __ler_ponteiro(j, 8)
    inteiro_64 larg_px = larg * esc
    inteiro_64 tam_faixa = 24 + larg_px * esc * 4
    __gravar_byte(faixa, 0, 72)
    __gravar_byte(faixa, 1, 2)
    __linux_gravar_16(faixa, 2, tam_faixa / 4)
    __linux_gravar_32(faixa, 4, wid)
    __linux_gravar_32(faixa, 8, gcid)
    __linux_gravar_16(faixa, 12, larg_px)
    __linux_gravar_16(faixa, 14, esc)
    __linux_gravar_16(faixa, 16, 0)
    __gravar_byte(faixa, 20, 0)
    __gravar_byte(faixa, 21, 24)
    __linux_gravar_16(faixa, 22, 0)

    inteiro_64 y = 0
    enquanto y menor_que alt:
        __linux_gravar_16(faixa, 18, y * esc)
        inteiro_64 sy = 0
        enquanto sy menor_que esc:
            inteiro_64 dst_off = 24 + sy * larg_px * 4
            inteiro_64 x = 0
            enquanto x menor_que larg:
                inteiro_64 cor = __linux_ler_32(pixels, (y * larg + x) * 4)
                inteiro_64 sx = 0
                enquanto sx menor_que esc:
                    __linux_gravar_32(faixa, dst_off, cor)
                    dst_off = dst_off + 4
                    sx = sx + 1
                x = x + 1
            sy = sy + 1
        __linux_escrever_tudo(fd, faixa, tam_faixa)
        y = y + 1

função __tecla_premida(inteiro_64 codigo) devolve booleano:
    se codigo menor_que 0 ou codigo maior_ou_igual 256:
        devolver falso
    ponteiro teclas_base = __linux_numero_endereco(6291456)
    devolver __ler_byte(teclas_base, codigo) diferente 0

função __linux_tempo_atual_ms devolve inteiro_64:
    ponteiro ts = alocar_memória(16)
    ts[0] = 0
    ts[1] = 0
    __linux_chamada_3(228, 1, __linux_deslocar_endereco(ts, 0), 0)
    inteiro_64 ms = ts[0] * 1000 + ts[1] / 1000000
    libertar_memória(ts)
    devolver ms

função __esperar_milissegundos(inteiro_64 ms) devolve vazio:
    se ms menor_ou_igual 0:
        devolver
    ponteiro est = __linux_numero_endereco(6291712)
    inteiro_64 agora = __linux_tempo_atual_ms()
    inteiro_64 ultimo = est[3]
    inteiro_64 esperar = ms
    se ultimo diferente 0:
        inteiro_64 decorrido = agora - ultimo
        se decorrido menor_que ms e decorrido maior_ou_igual 0:
            esperar = ms - decorrido
        se_não:
            esperar = 0
    se esperar maior_que 0:
        ponteiro ts = alocar_memória(16)
        ts[0] = esperar / 1000
        ts[1] = (esperar resto 1000) * 1000000
        __linux_chamada_3(35, __linux_deslocar_endereco(ts, 0), 0, 0)
        libertar_memória(ts)
        agora = __linux_tempo_atual_ms()
    est[3] = agora
""".strip()
