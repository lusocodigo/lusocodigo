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

função __windows_abrir_som(ponteiro destino_handle) devolve inteiro_64:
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

função __windows_reiniciar_som(inteiro_64 identificador) devolve vazio:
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

função __windows_fechar_som(inteiro_64 identificador) devolve vazio:
    inteiro_64 rsp_salvo = 0
    montador_início:
        guardar_memória ponteiro_pilha em [ponteiro_base - 16]
        subtrair 48 de ponteiro_pilha
        e_lógico -16 com ponteiro_pilha
        carregar_memória [ponteiro_base - 8] para argumento_1
        mover_valor 5368713448 para acumulador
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

função __windows_atualizar_sons devolve vazio:
    ponteiro est = __windows_estado_som()
    ponteiro bloco = __ler_ponteiro(est, 0)
    se bloco igual 0:
        devolver
    inteiro_64 h = bloco[0]
    se h igual 0:
        devolver
    inteiro_64 agora = __windows_tempo_atual_ms()
    inteiro_64 c = 0
    enquanto c menor_que 3:
        inteiro_64 nota = bloco[2 + c]
        inteiro_64 expira = bloco[5 + c]
        se nota maior_que 0 e expira maior_que 0:
            inteiro_64 diff = (agora - expira) e_bit 4294967295
            se diff menor_que 2147483648:
                __windows_enviar_som(h, 128 + c + nota * 256)
                bloco[2 + c] = 0
                bloco[5 + c] = 0
        c = c + 1

função __windows_fechar_todos_sons devolve vazio:
    ponteiro est = __windows_estado_som()
    ponteiro bloco = __ler_ponteiro(est, 0)
    se bloco igual 0:
        devolver
    inteiro_64 h = bloco[0]
    se h igual 0:
        devolver
    inteiro_64 c = 0
    enquanto c menor_que 3:
        inteiro_64 nota = bloco[2 + c]
        se nota maior_que 0:
            __windows_enviar_som(h, 128 + c + nota * 256)
            bloco[2 + c] = 0
            bloco[5 + c] = 0
        __windows_enviar_som(h, 176 + c + 123 * 256)
        c = c + 1
    __windows_reiniciar_som(h)
    __windows_fechar_som(h)
    bloco[0] = 0

função __som_tocar(inteiro_64 freq_hz, inteiro_64 dur_ms) devolve vazio:
    ponteiro est = __windows_estado_som()
    se est[1] igual 0:
        est[1] = 1
        ponteiro bloco = alocar_memória(64)
        inteiro_64 k = 0
        enquanto k menor_que 8:
            bloco[k] = 0
            k = k + 1
        ponteiro slot = alocar_memória(8)
        slot[0] = 0
        inteiro_64 rc = __windows_abrir_som(slot)
        inteiro_64 h_lido = slot[0]
        libertar_memória(slot)
        se rc igual 0 e h_lido diferente 0:
            inteiro_64 h_novo = h_lido
            bloco[0] = h_novo
            __windows_enviar_som(h_novo, 448)
            __windows_enviar_som(h_novo, 6817712)
            __windows_enviar_som(h_novo, 8641)
            __windows_enviar_som(h_novo, 6031281)
            __windows_enviar_som(h_novo, 3266)
            __windows_enviar_som(h_novo, 4851634)
        est[0] = bloco

    ponteiro bloco_som = __ler_ponteiro(est, 0)
    se bloco_som igual 0:
        devolver
    inteiro_64 h = bloco_som[0]
    se h igual 0:
        devolver
    se freq_hz menor_ou_igual 0 ou dur_ms menor_ou_igual 0:
        inteiro_64 c_sil = 0
        enquanto c_sil menor_que 3:
            inteiro_64 n_sil = bloco_som[2 + c_sil]
            se n_sil maior_que 0:
                __windows_enviar_som(h, 128 + c_sil + n_sil * 256)
                bloco_som[2 + c_sil] = 0
                bloco_som[5 + c_sil] = 0
            __windows_enviar_som(h, 176 + c_sil + 123 * 256)
            c_sil = c_sil + 1
        __windows_reiniciar_som(h)
        devolver

    inteiro_64 canal = 0
    inteiro_64 vel = 96
    se dur_ms maior_ou_igual 110 e freq_hz menor_que 360:
        canal = 1
        vel = 86
    se_não_se dur_ms menor_que 110:
        canal = 2
        vel = 74

    se dur_ms igual 93:
        __windows_enviar_som(h, 153 + 38 * 256 + 104 * 65536)
        devolver
    se dur_ms igual 98:
        __windows_enviar_som(h, 153 + 49 * 256 + 96 * 65536)
        devolver

    se canal igual 0:
        inteiro_64 timbre = dur_ms resto 10
        se timbre diferente bloco_som[1]:
            bloco_som[1] = timbre
            inteiro_64 prog = 80
            se timbre igual 2:
                prog = 12
            se_não_se timbre igual 3:
                prog = 87
            se_não_se timbre igual 4:
                prog = 8
            se_não_se timbre igual 5:
                prog = 6
            se_não_se timbre igual 6:
                prog = 9
            se_não_se timbre igual 7:
                prog = 19
            se_não_se timbre igual 8:
                prog = 68
            se_não_se timbre igual 9:
                prog = 61
            __windows_enviar_som(h, 192 + prog * 256)

    inteiro_64 ant = bloco_som[2 + canal]
    se ant maior_que 0:
        __windows_enviar_som(h, 128 + canal + ant * 256)
    inteiro_64 nota = __windows_nota_som(freq_hz)
    __windows_enviar_som(h, 144 + canal + nota * 256 + vel * 65536)
    bloco_som[2 + canal] = nota
    bloco_som[5 + canal] = (__windows_tempo_atual_ms() + dur_ms) e_bit 4294967295
""".strip()
