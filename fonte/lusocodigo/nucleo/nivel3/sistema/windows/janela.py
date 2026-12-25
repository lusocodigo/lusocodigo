"""Rotinas nativas de janela gráfica 2D e teclado (PE32+) em Nível 2 para Windows."""

from __future__ import annotations

CODIGO_JANELA_WINDOWS = """
função __windows_gravar_32(ponteiro tampao, inteiro_64 deslocamento, inteiro_64 valor) devolve vazio:
    __gravar_byte(tampao, deslocamento, valor e_bit 255)
    __gravar_byte(tampao, deslocamento + 1, (valor deslocar_direita 8) e_bit 255)
    __gravar_byte(tampao, deslocamento + 2, (valor deslocar_direita 16) e_bit 255)
    __gravar_byte(tampao, deslocamento + 3, (valor deslocar_direita 24) e_bit 255)

função __windows_criar_janela(ponteiro titulo_c, inteiro_64 larg_px, inteiro_64 alt_px) devolve ponteiro:
    inteiro_64 rsp_salvo = 0
    ponteiro hwnd = 0
    ponteiro cls = alocar_memória(16)
    __gravar_byte(cls, 0, 76)
    __gravar_byte(cls, 1, 117)
    __gravar_byte(cls, 2, 115)
    __gravar_byte(cls, 3, 111)
    __gravar_byte(cls, 4, 50)
    __gravar_byte(cls, 5, 68)
    __gravar_byte(cls, 6, 0)
    ponteiro wc = alocar_memória(88)
    inteiro_64 k = 0
    enquanto k menor_que 10:
        wc[k] = 0
        k = k + 1
    __windows_gravar_32(wc, 0, 80)
    wc[8] = cls
    montador_início:
        guardar_memória ponteiro_pilha em [ponteiro_base - 32]
        subtrair 128 de ponteiro_pilha
        e_lógico -16 com ponteiro_pilha
        mover_valor 5368713392 para acumulador
        carregar_memória [acumulador] para acumulador
        carregar_memória [ponteiro_base - 56] para contador
        guardar_memória acumulador em [contador + 8]
        mover_registo contador para argumento_1
        mover_valor 5368713384 para acumulador
        carregar_memória [acumulador] para acumulador
        chamar_endereço acumulador
        mover_valor 0 para argumento_1
        carregar_memória [ponteiro_base - 48] para argumento_2
        carregar_memória [ponteiro_base - 8] para argumento_3
        mover_valor 282001408 para argumento_4
        mover_valor -2147483648 para acumulador
        guardar_memória acumulador em [ponteiro_pilha + 32]
        guardar_memória acumulador em [ponteiro_pilha + 40]
        carregar_memória [ponteiro_base - 16] para acumulador
        guardar_memória acumulador em [ponteiro_pilha + 48]
        carregar_memória [ponteiro_base - 24] para acumulador
        guardar_memória acumulador em [ponteiro_pilha + 56]
        mover_valor 0 para acumulador
        guardar_memória acumulador em [ponteiro_pilha + 64]
        guardar_memória acumulador em [ponteiro_pilha + 72]
        guardar_memória acumulador em [ponteiro_pilha + 80]
        guardar_memória acumulador em [ponteiro_pilha + 88]
        mover_valor 5368713320 para acumulador
        carregar_memória [acumulador] para acumulador
        chamar_endereço acumulador
        guardar_memória acumulador em [ponteiro_base - 40]
        carregar_memória [ponteiro_base - 32] para ponteiro_pilha
    montador_fim
    libertar_memória(wc)
    libertar_memória(cls)
    devolver hwnd

função __janela_criar(ponteiro titulo_txt, inteiro_64 largura, inteiro_64 altura, inteiro_64 escala) devolve ponteiro:
    inteiro_64 comp = 0
    se titulo_txt diferente 0:
        comp = titulo_txt[2]
    ponteiro titulo_c = alocar_memória(comp + 8)
    inteiro_64 i = 0
    inteiro_64 j_c = 0
    enquanto i menor_que comp:
        inteiro_64 b1 = __ler_byte(titulo_txt, 24 + i)
        se b1 igual 195 e i + 1 menor_que comp:
            inteiro_64 b2 = __ler_byte(titulo_txt, 24 + i + 1)
            __gravar_byte(titulo_c, j_c, b2 + 64)
            i = i + 2
        se_não_se b1 igual 194 e i + 1 menor_que comp:
            inteiro_64 b2 = __ler_byte(titulo_txt, 24 + i + 1)
            __gravar_byte(titulo_c, j_c, b2)
            i = i + 2
        se_não:
            __gravar_byte(titulo_c, j_c, b1)
            i = i + 1
        j_c = j_c + 1
    __gravar_byte(titulo_c, j_c, 0)

    inteiro_64 larg_px = largura * escala + 16
    inteiro_64 alt_px = altura * escala + 39
    ponteiro hwnd = __windows_criar_janela(titulo_c, larg_px, alt_px)
    libertar_memória(titulo_c)

    ponteiro j = alocar_memória(64)
    ponteiro pixels = alocar_memória(largura * altura * 4 + 16)
    ponteiro bmi = alocar_memória(48)
    ponteiro msg = alocar_memória(64)

    __windows_gravar_32(bmi, 0, 40)
    __windows_gravar_32(bmi, 4, largura)
    __windows_gravar_32(bmi, 8, 0 - altura)
    __windows_gravar_32(bmi, 12, 2097153)
    __windows_gravar_32(bmi, 16, 0)
    __windows_gravar_32(bmi, 20, 0)

    j[0] = hwnd
    j[1] = largura
    j[2] = altura
    j[3] = escala
    j[4] = pixels
    j[5] = bmi
    j[6] = msg
    devolver j

função __janela_ativa(ponteiro j) devolve booleano:
    se j igual 0:
        devolver falso
    ponteiro hwnd = __ler_ponteiro(j, 0)
    ponteiro msg = __ler_ponteiro(j, 6)
    inteiro_64 rsp_salvo = 0
    inteiro_64 tem_msg = 1
    inteiro_64 ativa = 0
    enquanto tem_msg diferente 0:
        montador_início:
            guardar_memória ponteiro_pilha em [ponteiro_base - 32]
            subtrair 64 de ponteiro_pilha
            e_lógico -16 com ponteiro_pilha
            carregar_memória [ponteiro_base - 24] para argumento_1
            mover_valor 0 para argumento_2
            mover_valor 0 para argumento_3
            mover_valor 0 para argumento_4
            mover_valor 1 para acumulador
            guardar_memória acumulador em [ponteiro_pilha + 32]
            mover_valor 5368713328 para acumulador
            carregar_memória [acumulador] para acumulador
            chamar_endereço acumulador
            guardar_memória acumulador em [ponteiro_base - 40]
            carregar_memória [ponteiro_base - 32] para ponteiro_pilha
        montador_fim
        se tem_msg diferente 0:
            montador_início:
                guardar_memória ponteiro_pilha em [ponteiro_base - 32]
                subtrair 48 de ponteiro_pilha
                e_lógico -16 com ponteiro_pilha
                carregar_memória [ponteiro_base - 24] para argumento_1
                mover_valor 5368713336 para acumulador
                carregar_memória [acumulador] para acumulador
                chamar_endereço acumulador
                carregar_memória [ponteiro_base - 24] para argumento_1
                mover_valor 5368713344 para acumulador
                carregar_memória [acumulador] para acumulador
                chamar_endereço acumulador
                carregar_memória [ponteiro_base - 32] para ponteiro_pilha
            montador_fim
    montador_início:
        guardar_memória ponteiro_pilha em [ponteiro_base - 32]
        subtrair 48 de ponteiro_pilha
        e_lógico -16 com ponteiro_pilha
        carregar_memória [ponteiro_base - 16] para argumento_1
        mover_valor 5368713352 para acumulador
        carregar_memória [acumulador] para acumulador
        chamar_endereço acumulador
        guardar_memória acumulador em [ponteiro_base - 48]
        carregar_memória [ponteiro_base - 32] para ponteiro_pilha
    montador_fim
    se ativa igual 0:
        __windows_fechar_todos_sons()
    se_não:
        __windows_atualizar_sons()
    devolver ativa diferente 0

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
        __windows_gravar_32(pixels, (total - 1) * 4, cor32)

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
            __windows_gravar_32(pixels, idx * 4, cor32)
            idx = idx + 1
        inteiro_64 pares_fim = fim / 2
        inteiro_64 p64 = idx / 2
        enquanto p64 menor_que pares_fim:
            pixels[p64] = cor64
            p64 = p64 + 1
        se (fim e_bit 1) diferente 0 e (p64 * 2) menor_que fim:
            __windows_gravar_32(pixels, (fim - 1) * 4, cor32)
        py = py + 1

função __windows_desenhar_quadro(ponteiro hwnd, inteiro_64 larg, inteiro_64 alt, inteiro_64 escala, ponteiro pixels, ponteiro bmi) devolve vazio:
    inteiro_64 rsp_salvo = 0
    inteiro_64 hdc = 0
    inteiro_64 larg_dest = larg * escala
    inteiro_64 alt_dest = alt * escala
    montador_início:
        guardar_memória ponteiro_pilha em [ponteiro_base - 56]
        subtrair 128 de ponteiro_pilha
        e_lógico -16 com ponteiro_pilha
        carregar_memória [ponteiro_base - 8] para argumento_1
        mover_valor 5368713360 para acumulador
        carregar_memória [acumulador] para acumulador
        chamar_endereço acumulador
        guardar_memória acumulador em [ponteiro_base - 64]
        mover_registo acumulador para argumento_1
        mover_valor 0 para argumento_2
        mover_valor 0 para argumento_3
        carregar_memória [ponteiro_base - 72] para argumento_4
        carregar_memória [ponteiro_base - 80] para acumulador
        guardar_memória acumulador em [ponteiro_pilha + 32]
        mover_valor 0 para acumulador
        guardar_memória acumulador em [ponteiro_pilha + 40]
        guardar_memória acumulador em [ponteiro_pilha + 48]
        carregar_memória [ponteiro_base - 16] para acumulador
        guardar_memória acumulador em [ponteiro_pilha + 56]
        carregar_memória [ponteiro_base - 24] para acumulador
        guardar_memória acumulador em [ponteiro_pilha + 64]
        carregar_memória [ponteiro_base - 40] para acumulador
        guardar_memória acumulador em [ponteiro_pilha + 72]
        carregar_memória [ponteiro_base - 48] para acumulador
        guardar_memória acumulador em [ponteiro_pilha + 80]
        mover_valor 0 para acumulador
        guardar_memória acumulador em [ponteiro_pilha + 88]
        mover_valor 13369376 para acumulador
        guardar_memória acumulador em [ponteiro_pilha + 96]
        mover_valor 5368713408 para acumulador
        carregar_memória [acumulador] para acumulador
        chamar_endereço acumulador
        carregar_memória [ponteiro_base - 8] para argumento_1
        carregar_memória [ponteiro_base - 64] para argumento_2
        mover_valor 5368713368 para acumulador
        carregar_memória [acumulador] para acumulador
        chamar_endereço acumulador
        carregar_memória [ponteiro_base - 56] para ponteiro_pilha
    montador_fim

função __janela_apresentar(ponteiro j) devolve vazio:
    se j igual 0:
        devolver
    __windows_desenhar_quadro(__ler_ponteiro(j, 0), j[1], j[2], j[3], __ler_ponteiro(j, 4), __ler_ponteiro(j, 5))

função __tecla_premida(inteiro_64 codigo) devolve booleano:
    inteiro_64 rsp_salvo = 0
    inteiro_64 estado = 0
    montador_início:
        guardar_memória ponteiro_pilha em [ponteiro_base - 16]
        subtrair 48 de ponteiro_pilha
        e_lógico -16 com ponteiro_pilha
        carregar_memória [ponteiro_base - 8] para argumento_1
        mover_valor 5368713376 para acumulador
        carregar_memória [acumulador] para acumulador
        chamar_endereço acumulador
        guardar_memória acumulador em [ponteiro_base - 24]
        carregar_memória [ponteiro_base - 16] para ponteiro_pilha
    montador_fim
    devolver (estado e_bit 32768) diferente 0

função __windows_ativar_relogio_1ms devolve vazio:
    inteiro_64 rsp_salvo = 0
    montador_início:
        guardar_memória ponteiro_pilha em [ponteiro_base - 8]
        subtrair 48 de ponteiro_pilha
        e_lógico -16 com ponteiro_pilha
        mover_valor 1 para argumento_1
        mover_valor 5368713456 para acumulador
        carregar_memória [acumulador] para acumulador
        chamar_endereço acumulador
        carregar_memória [ponteiro_base - 8] para ponteiro_pilha
    montador_fim

função __windows_tempo_atual_ms devolve inteiro_64:
    inteiro_64 rsp_salvo = 0
    inteiro_64 t = 0
    montador_início:
        guardar_memória ponteiro_pilha em [ponteiro_base - 8]
        subtrair 48 de ponteiro_pilha
        e_lógico -16 com ponteiro_pilha
        mover_valor 5368713464 para acumulador
        carregar_memória [acumulador] para acumulador
        chamar_endereço acumulador
        guardar_memória acumulador em [ponteiro_base - 16]
        carregar_memória [ponteiro_base - 8] para ponteiro_pilha
    montador_fim
    devolver t e_bit 4294967295

função __windows_dormir_ms(inteiro_64 ms) devolve vazio:
    inteiro_64 rsp_salvo = 0
    montador_início:
        guardar_memória ponteiro_pilha em [ponteiro_base - 16]
        subtrair 48 de ponteiro_pilha
        e_lógico -16 com ponteiro_pilha
        carregar_memória [ponteiro_base - 8] para argumento_1
        mover_valor 5368713304 para acumulador
        carregar_memória [acumulador] para acumulador
        chamar_endereço acumulador
        carregar_memória [ponteiro_base - 16] para ponteiro_pilha
    montador_fim

função __esperar_milissegundos(inteiro_64 ms) devolve vazio:
    se ms menor_ou_igual 0:
        devolver
    ponteiro est = __windows_estado_som()
    se est[3] igual 0:
        est[3] = 1
        __windows_ativar_relogio_1ms()
    inteiro_64 agora = __windows_tempo_atual_ms()
    inteiro_64 ultimo = est[2]
    se ultimo diferente 0:
        inteiro_64 decorrido = (agora - ultimo) e_bit 4294967295
        se decorrido menor_que ms:
            __windows_dormir_ms(ms - decorrido)
            agora = __windows_tempo_atual_ms()
    se_não:
        __windows_dormir_ms(ms)
        agora = __windows_tempo_atual_ms()
    est[2] = agora
    __windows_atualizar_sons()
""".strip()
