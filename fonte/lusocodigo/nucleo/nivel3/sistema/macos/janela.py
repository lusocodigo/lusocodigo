"""Rotinas nativas de janela gráfica 2D (AppKit e CoreGraphics) em Nível 2 para macOS."""

from __future__ import annotations

CODIGO_JANELA_MACOS = """
função __macos_gravar_32(ponteiro tampao, inteiro_64 deslocamento, inteiro_64 valor) devolve vazio:
    __gravar_byte(tampao, deslocamento, valor e_bit 255)
    __gravar_byte(tampao, deslocamento + 1, (valor deslocar_direita 8) e_bit 255)
    __gravar_byte(tampao, deslocamento + 2, (valor deslocar_direita 16) e_bit 255)
    __gravar_byte(tampao, deslocamento + 3, (valor deslocar_direita 24) e_bit 255)

função __macos_tabela_global devolve ponteiro:
    ponteiro base = 0
    montador_início:
        mover_valor 5499361742085686016 para acumulador
        guardar_memória acumulador em [ponteiro_base - 8]
    montador_fim
    devolver base

função __macos_endereco_numero(ponteiro p) devolve inteiro_64:
    inteiro_64 res = 0
    montador_início:
        carregar_memória [ponteiro_base - 8] para acumulador
        guardar_memória acumulador em [ponteiro_base - 16]
    montador_fim
    devolver res

função __macos_chamar_1(inteiro_64 fn_addr, inteiro_64 a1) devolve inteiro_64:
    inteiro_64 rsp_salvo = 0
    inteiro_64 res = 0
    montador_início:
        guardar_memória ponteiro_pilha em [ponteiro_base - 24]
        e_lógico -16 com ponteiro_pilha
        carregar_memória [ponteiro_base - 16] para índice_destino
        carregar_memória [ponteiro_base - 8] para acumulador
        chamar_endereço acumulador
        guardar_memória acumulador em [ponteiro_base - 32]
        carregar_memória [ponteiro_base - 24] para ponteiro_pilha
    montador_fim
    devolver res

função __macos_chamar_2(inteiro_64 fn_addr, inteiro_64 a1, inteiro_64 a2) devolve inteiro_64:
    inteiro_64 rsp_salvo = 0
    inteiro_64 res = 0
    montador_início:
        guardar_memória ponteiro_pilha em [ponteiro_base - 32]
        e_lógico -16 com ponteiro_pilha
        carregar_memória [ponteiro_base - 16] para índice_destino
        carregar_memória [ponteiro_base - 24] para índice_origem
        carregar_memória [ponteiro_base - 8] para acumulador
        chamar_endereço acumulador
        guardar_memória acumulador em [ponteiro_base - 40]
        carregar_memória [ponteiro_base - 32] para ponteiro_pilha
    montador_fim
    devolver res

função __macos_chamar_3(inteiro_64 fn_addr, inteiro_64 a1, inteiro_64 a2, inteiro_64 a3) devolve inteiro_64:
    inteiro_64 rsp_salvo = 0
    inteiro_64 res = 0
    montador_início:
        guardar_memória ponteiro_pilha em [ponteiro_base - 40]
        e_lógico -16 com ponteiro_pilha
        carregar_memória [ponteiro_base - 16] para índice_destino
        carregar_memória [ponteiro_base - 24] para índice_origem
        carregar_memória [ponteiro_base - 32] para dados
        carregar_memória [ponteiro_base - 8] para acumulador
        chamar_endereço acumulador
        guardar_memória acumulador em [ponteiro_base - 48]
        carregar_memória [ponteiro_base - 40] para ponteiro_pilha
    montador_fim
    devolver res

função __macos_chamar_4(inteiro_64 fn_addr, inteiro_64 a1, inteiro_64 a2, inteiro_64 a3, inteiro_64 a4) devolve inteiro_64:
    inteiro_64 rsp_salvo = 0
    inteiro_64 res = 0
    montador_início:
        guardar_memória ponteiro_pilha em [ponteiro_base - 48]
        e_lógico -16 com ponteiro_pilha
        carregar_memória [ponteiro_base - 16] para índice_destino
        carregar_memória [ponteiro_base - 24] para índice_origem
        carregar_memória [ponteiro_base - 32] para dados
        carregar_memória [ponteiro_base - 40] para contador
        carregar_memória [ponteiro_base - 8] para acumulador
        chamar_endereço acumulador
        guardar_memória acumulador em [ponteiro_base - 56]
        carregar_memória [ponteiro_base - 48] para ponteiro_pilha
    montador_fim
    devolver res

função __macos_chamar_5(inteiro_64 fn_addr, inteiro_64 a1, inteiro_64 a2, inteiro_64 a3, inteiro_64 a4, inteiro_64 a5) devolve inteiro_64:
    inteiro_64 rsp_salvo = 0
    inteiro_64 res = 0
    montador_início:
        guardar_memória ponteiro_pilha em [ponteiro_base - 56]
        e_lógico -16 com ponteiro_pilha
        carregar_memória [ponteiro_base - 16] para índice_destino
        carregar_memória [ponteiro_base - 24] para índice_origem
        carregar_memória [ponteiro_base - 32] para dados
        carregar_memória [ponteiro_base - 40] para contador
        carregar_memória [ponteiro_base - 48] para registo_geral_8_64
        carregar_memória [ponteiro_base - 8] para acumulador
        chamar_endereço acumulador
        guardar_memória acumulador em [ponteiro_base - 64]
        carregar_memória [ponteiro_base - 56] para ponteiro_pilha
    montador_fim
    devolver res

função __macos_criar_imagem(inteiro_64 fn_addr, inteiro_64 w, inteiro_64 h, inteiro_64 bpr, inteiro_64 cs, inteiro_64 prov) devolve inteiro_64:
    inteiro_64 rsp_salvo = 0
    inteiro_64 res = 0
    montador_início:
        guardar_memória ponteiro_pilha em [ponteiro_base - 56]
        subtrair 48 de ponteiro_pilha
        e_lógico -16 com ponteiro_pilha
        carregar_memória [ponteiro_base - 16] para índice_destino
        carregar_memória [ponteiro_base - 24] para índice_origem
        mover_valor 8 para dados
        mover_valor 32 para contador
        carregar_memória [ponteiro_base - 32] para registo_geral_8_64
        carregar_memória [ponteiro_base - 40] para registo_geral_9_64
        mover_valor 8194 para acumulador
        guardar_memória acumulador em [ponteiro_pilha + 0]
        carregar_memória [ponteiro_base - 48] para acumulador
        guardar_memória acumulador em [ponteiro_pilha + 8]
        mover_valor 0 para acumulador
        guardar_memória acumulador em [ponteiro_pilha + 16]
        guardar_memória acumulador em [ponteiro_pilha + 24]
        guardar_memória acumulador em [ponteiro_pilha + 32]
        carregar_memória [ponteiro_base - 8] para acumulador
        chamar_endereço acumulador
        guardar_memória acumulador em [ponteiro_base - 64]
        carregar_memória [ponteiro_base - 56] para ponteiro_pilha
    montador_fim
    devolver res

função __macos_obter_classe(ponteiro nome_c) devolve inteiro_64:
    ponteiro got = __macos_tabela_global()
    devolver __macos_chamar_1(got[1], __macos_endereco_numero(nome_c))

função __macos_obter_seletor(ponteiro nome_c) devolve inteiro_64:
    ponteiro got = __macos_tabela_global()
    devolver __macos_chamar_1(got[2], __macos_endereco_numero(nome_c))

função __janela_criar(ponteiro titulo_txt, inteiro_64 largura, inteiro_64 altura, inteiro_64 escala) devolve ponteiro:
    ponteiro got = __macos_tabela_global()
    inteiro_64 fn_msg = got[3]
    ponteiro buf = alocar_memória(64)

    __gravar_byte(buf, 0, 78)
    __gravar_byte(buf, 1, 83)
    __gravar_byte(buf, 2, 65)
    __gravar_byte(buf, 3, 112)
    __gravar_byte(buf, 4, 112)
    __gravar_byte(buf, 5, 108)
    __gravar_byte(buf, 6, 105)
    __gravar_byte(buf, 7, 99)
    __gravar_byte(buf, 8, 97)
    __gravar_byte(buf, 9, 116)
    __gravar_byte(buf, 10, 105)
    __gravar_byte(buf, 11, 111)
    __gravar_byte(buf, 12, 110)
    __gravar_byte(buf, 13, 0)
    inteiro_64 cls_app = __macos_obter_classe(buf)

    __gravar_byte(buf, 0, 115)
    __gravar_byte(buf, 1, 104)
    __gravar_byte(buf, 2, 97)
    __gravar_byte(buf, 3, 114)
    __gravar_byte(buf, 4, 101)
    __gravar_byte(buf, 5, 100)
    __gravar_byte(buf, 6, 65)
    __gravar_byte(buf, 7, 112)
    __gravar_byte(buf, 8, 112)
    __gravar_byte(buf, 9, 108)
    __gravar_byte(buf, 10, 105)
    __gravar_byte(buf, 11, 99)
    __gravar_byte(buf, 12, 97)
    __gravar_byte(buf, 13, 116)
    __gravar_byte(buf, 14, 105)
    __gravar_byte(buf, 15, 111)
    __gravar_byte(buf, 16, 110)
    __gravar_byte(buf, 17, 0)
    inteiro_64 sel_shared = __macos_obter_seletor(buf)
    inteiro_64 nsapp = __macos_chamar_2(fn_msg, cls_app, sel_shared)

    __gravar_byte(buf, 0, 115)
    __gravar_byte(buf, 1, 101)
    __gravar_byte(buf, 2, 116)
    __gravar_byte(buf, 3, 65)
    __gravar_byte(buf, 4, 99)
    __gravar_byte(buf, 5, 116)
    __gravar_byte(buf, 6, 105)
    __gravar_byte(buf, 7, 118)
    __gravar_byte(buf, 8, 97)
    __gravar_byte(buf, 9, 116)
    __gravar_byte(buf, 10, 105)
    __gravar_byte(buf, 11, 111)
    __gravar_byte(buf, 12, 110)
    __gravar_byte(buf, 13, 80)
    __gravar_byte(buf, 14, 111)
    __gravar_byte(buf, 15, 108)
    __gravar_byte(buf, 16, 105)
    __gravar_byte(buf, 17, 99)
    __gravar_byte(buf, 18, 121)
    __gravar_byte(buf, 19, 58)
    __gravar_byte(buf, 20, 0)
    __macos_chamar_3(fn_msg, nsapp, __macos_obter_seletor(buf), 0)

    ponteiro j = alocar_memória(64)
    ponteiro pixels = alocar_memória(largura * altura * 4 + 16)
    inteiro_64 cs = __macos_chamar_1(got[4], 0)
    j[0] = nsapp
    j[1] = largura
    j[2] = altura
    j[3] = escala
    j[4] = pixels
    j[5] = cs
    j[6] = 1
    libertar_memória(buf)
    devolver j

função __janela_ativa(ponteiro j) devolve booleano:
    se j igual 0:
        devolver falso
    devolver j[6] diferente 0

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
        __macos_gravar_32(pixels, (total - 1) * 4, cor32)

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
            __macos_gravar_32(pixels, idx * 4, cor32)
            idx = idx + 1
        inteiro_64 pares_fim = fim / 2
        inteiro_64 p64 = idx / 2
        enquanto p64 menor_que pares_fim:
            pixels[p64] = cor64
            p64 = p64 + 1
        se (fim e_bit 1) diferente 0 e (p64 * 2) menor_que fim:
            __macos_gravar_32(pixels, (fim - 1) * 4, cor32)
        py = py + 1

função __janela_apresentar(ponteiro j) devolve vazio:
    se j igual 0:
        devolver
    inteiro_64 view = j[7]
    se view igual 0:
        devolver
    ponteiro got = __macos_tabela_global()
    inteiro_64 larg = j[1]
    inteiro_64 alt = j[2]
    inteiro_64 tam = larg * alt * 4
    ponteiro pixels = __ler_ponteiro(j, 4)
    inteiro_64 prov = __macos_chamar_4(got[5], 0, __macos_endereco_numero(pixels), tam, 0)
    se prov igual 0:
        devolver
    inteiro_64 img = __macos_criar_imagem(got[6], larg, alt, larg * 4, j[5], prov)
    se img diferente 0:
        ponteiro sbuf = alocar_memória(32)
        __gravar_byte(sbuf, 0, 108)
        __gravar_byte(sbuf, 1, 97)
        __gravar_byte(sbuf, 2, 121)
        __gravar_byte(sbuf, 3, 101)
        __gravar_byte(sbuf, 4, 114)
        __gravar_byte(sbuf, 5, 0)
        inteiro_64 layer = __macos_chamar_2(got[3], view, __macos_obter_seletor(sbuf))
        se layer diferente 0:
            __gravar_byte(sbuf, 0, 115)
            __gravar_byte(sbuf, 1, 101)
            __gravar_byte(sbuf, 2, 116)
            __gravar_byte(sbuf, 3, 67)
            __gravar_byte(sbuf, 4, 111)
            __gravar_byte(sbuf, 5, 110)
            __gravar_byte(sbuf, 6, 116)
            __gravar_byte(sbuf, 7, 101)
            __gravar_byte(sbuf, 8, 110)
            __gravar_byte(sbuf, 9, 116)
            __gravar_byte(sbuf, 10, 115)
            __gravar_byte(sbuf, 11, 58)
            __gravar_byte(sbuf, 12, 0)
            __macos_chamar_3(got[3], layer, __macos_obter_seletor(sbuf), img)
        libertar_memória(sbuf)
        __macos_chamar_1(got[8], img)
    __macos_chamar_1(got[9], prov)

função __tecla_premida(inteiro_64 codigo) devolve booleano:
    se codigo menor_que 0 ou codigo maior_ou_igual 256:
        devolver falso
    ponteiro got = __macos_tabela_global()
    devolver __ler_byte(got, 128 + codigo) diferente 0

função __macos_tempo_atual_ms devolve inteiro_64:
    ponteiro got = __macos_tabela_global()
    ponteiro tv = alocar_memória(16)
    tv[0] = 0
    tv[1] = 0
    __macos_chamar_2(got[10], __macos_endereco_numero(tv), 0)
    inteiro_64 seg = tv[0]
    inteiro_64 useg = tv[1] e_bit 4294967295
    libertar_memória(tv)
    devolver seg * 1000 + useg / 1000

função __esperar_milissegundos(inteiro_64 ms) devolve vazio:
    se ms menor_ou_igual 0:
        devolver
    ponteiro got = __macos_tabela_global()
    inteiro_64 agora = __macos_tempo_atual_ms()
    inteiro_64 ultimo = got[15]
    inteiro_64 esperar = ms
    se ultimo diferente 0:
        inteiro_64 decorrido = agora - ultimo
        se decorrido menor_que ms e decorrido maior_ou_igual 0:
            esperar = ms - decorrido
        se_não:
            esperar = 0
    se esperar maior_que 0:
        __macos_chamar_1(got[0], esperar * 1000)
        agora = __macos_tempo_atual_ms()
    got[15] = agora
""".strip()
