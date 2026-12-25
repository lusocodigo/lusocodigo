"""Rotinas nativas de áudio (WINMM.dll) em Nível 2 para Windows."""

from __future__ import annotations

CODIGO_AUDIO_WINDOWS = """
função __windows_estado_som devolve ponteiro:
    ponteiro valor = 0
    montador_início:
        mover_valor 5368713216 para acumulador
        guardar_memória acumulador em [ponteiro_base - 8]
    montador_fim
    devolver valor

função __windows_abrir_som(ponteiro estado) devolve inteiro_64:
    inteiro_64 rsp_salvo = 0
    inteiro_64 resultado = 1
    montador_início:
        guardar_memória ponteiro_pilha em [ponteiro_base - 16]
        subtrair 48 de ponteiro_pilha
        e_lógico -16 com ponteiro_pilha
        carregar_memória [ponteiro_base - 8] para argumento_1
        mover_valor -1 para argumento_2
        mover_valor 0 para argumento_3
        mover_valor 0 para argumento_4
        mover_valor 0 para acumulador
        guardar_memória acumulador em [ponteiro_pilha + 32]
        mover_valor 5368713424 para acumulador
        carregar_memória [acumulador] para acumulador
        chamar_endereço acumulador
        guardar_memória acumulador em [ponteiro_base - 24]
        carregar_memória [ponteiro_base - 16] para ponteiro_pilha
    montador_fim
    devolver resultado

função __windows_enviar_som(inteiro_64 identificador, inteiro_64 mensagem) devolve vazio:
    inteiro_64 rsp_salvo = 0
    montador_início:
        guardar_memória ponteiro_pilha em [ponteiro_base - 24]
        subtrair 48 de ponteiro_pilha
        e_lógico -16 com ponteiro_pilha
        carregar_memória [ponteiro_base - 8] para argumento_1
        carregar_memória [ponteiro_base - 16] para argumento_2
        mover_valor 5368713432 para acumulador
        carregar_memória [acumulador] para acumulador
        chamar_endereço acumulador
        carregar_memória [ponteiro_base - 24] para ponteiro_pilha
    montador_fim

função __windows_fechar_som(inteiro_64 identificador) devolve vazio:
    inteiro_64 rsp_salvo = 0
    montador_início:
        guardar_memória ponteiro_pilha em [ponteiro_base - 16]
        subtrair 48 de ponteiro_pilha
        e_lógico -16 com ponteiro_pilha
        carregar_memória [ponteiro_base - 8] para argumento_1
        mover_valor 5368713440 para acumulador
        carregar_memória [acumulador] para acumulador
        chamar_endereço acumulador
        carregar_memória [ponteiro_base - 16] para ponteiro_pilha
    montador_fim

função __windows_nota_som(inteiro_64 frequencia) devolve inteiro_64:
    inteiro_64 f = frequencia
    inteiro_64 oitava = 0
    enquanto f menor_que 440:
        f = f * 2
        oitava = oitava - 12
    enquanto f maior_ou_igual 880:
        f = f / 2
        oitava = oitava + 12
    inteiro_64 base = 69
    se f menor_que 453:
        base = 69
    se_não_se f menor_que 480:
        base = 70
    se_não_se f menor_que 508:
        base = 71
    se_não_se f menor_que 538:
        base = 72
    se_não_se f menor_que 570:
        base = 73
    se_não_se f menor_que 604:
        base = 74
    se_não_se f menor_que 640:
        base = 75
    se_não_se f menor_que 678:
        base = 76
    se_não_se f menor_que 719:
        base = 77
    se_não_se f menor_que 762:
        base = 78
    se_não_se f menor_que 807:
        base = 79
    se_não:
        base = 80
    inteiro_64 nota = base + oitava
    se nota menor_que 24:
        nota = 24
    se nota maior_que 108:
        nota = 108
    devolver nota

função __som_tocar(inteiro_64 freq_hz, inteiro_64 dur_ms) devolve vazio:
    ponteiro est = __windows_estado_som()
    se est[1] igual 0:
        est[1] = 1
        __windows_abrir_som(est)
        se est[0] diferente 0:
            __windows_enviar_som(est[0], 20672)
            __windows_enviar_som(est[0], 9921)
            __windows_enviar_som(est[0], 20674)
    inteiro_64 h = est[0]
    se h igual 0 ou freq_hz menor_ou_igual 0 ou dur_ms menor_ou_igual 0:
        devolver
    inteiro_64 canal = 0
    inteiro_64 idx_nota = 2
    inteiro_64 vel = 112
    se dur_ms igual 145 ou dur_ms igual 130 ou dur_ms igual 120:
        canal = 1
        idx_nota = 3
        vel = 120
    se_não_se dur_ms menor_que 110:
        canal = 2
        idx_nota = 4
        vel = 118
    inteiro_64 ant = est[idx_nota]
    se ant maior_que 0:
        __windows_enviar_som(h, 128 + canal + ant * 256)
    inteiro_64 nota = __windows_nota_som(freq_hz)
    __windows_enviar_som(h, 144 + canal + nota * 256 + vel * 65536)
    est[idx_nota] = nota
""".strip()
