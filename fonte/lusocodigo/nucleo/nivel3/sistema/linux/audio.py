"""Rotinas nativas de áudio (canal PCM por chamadas ao sistema) em Nível 2 para Linux."""

from __future__ import annotations

CODIGO_AUDIO_LINUX = """
função __linux_iniciar_som devolve inteiro_64:
    ponteiro est = __linux_numero_endereco(6291712)
    se est[1] diferente 0:
        devolver est[0]
    est[1] = 1
    ponteiro fds = alocar_memória(16)
    fds[0] = 0
    fds[1] = 0
    se __linux_chamada_3(22, __linux_deslocar_endereco(fds, 0), 0, 0) diferente 0:
        libertar_memória(fds)
        est[0] = -1
        devolver -1
    inteiro_64 fd_r = __linux_ler_32(fds, 0)
    inteiro_64 fd_w = __linux_ler_32(fds, 4)
    libertar_memória(fds)
    inteiro_64 pid = __linux_chamada_3(57, 0, 0, 0)
    se pid igual 0:
        __linux_chamada_3(33, fd_r, 0, 0)
        __linux_chamada_3(3, fd_r, 0, 0)
        __linux_chamada_3(3, fd_w, 0, 0)
        ponteiro mem = alocar_memória(256)
        __gravar_byte(mem, 0, 47)
        __gravar_byte(mem, 1, 117)
        __gravar_byte(mem, 2, 115)
        __gravar_byte(mem, 3, 114)
        __gravar_byte(mem, 4, 47)
        __gravar_byte(mem, 5, 98)
        __gravar_byte(mem, 6, 105)
        __gravar_byte(mem, 7, 110)
        __gravar_byte(mem, 8, 47)
        __gravar_byte(mem, 9, 112)
        __gravar_byte(mem, 10, 97)
        __gravar_byte(mem, 11, 112)
        __gravar_byte(mem, 12, 108)
        __gravar_byte(mem, 13, 97)
        __gravar_byte(mem, 14, 121)
        __gravar_byte(mem, 15, 0)
        __gravar_byte(mem, 16, 45)
        __gravar_byte(mem, 17, 45)
        __gravar_byte(mem, 18, 114)
        __gravar_byte(mem, 19, 97)
        __gravar_byte(mem, 20, 119)
        __gravar_byte(mem, 21, 0)
        __gravar_byte(mem, 24, 45)
        __gravar_byte(mem, 25, 45)
        __gravar_byte(mem, 26, 114)
        __gravar_byte(mem, 27, 97)
        __gravar_byte(mem, 28, 116)
        __gravar_byte(mem, 29, 101)
        __gravar_byte(mem, 30, 61)
        __gravar_byte(mem, 31, 56)
        __gravar_byte(mem, 32, 48)
        __gravar_byte(mem, 33, 48)
        __gravar_byte(mem, 34, 48)
        __gravar_byte(mem, 35, 0)
        __gravar_byte(mem, 40, 45)
        __gravar_byte(mem, 41, 45)
        __gravar_byte(mem, 42, 102)
        __gravar_byte(mem, 43, 111)
        __gravar_byte(mem, 44, 114)
        __gravar_byte(mem, 45, 109)
        __gravar_byte(mem, 46, 97)
        __gravar_byte(mem, 47, 116)
        __gravar_byte(mem, 48, 61)
        __gravar_byte(mem, 49, 117)
        __gravar_byte(mem, 50, 56)
        __gravar_byte(mem, 51, 0)
        __gravar_byte(mem, 56, 45)
        __gravar_byte(mem, 57, 45)
        __gravar_byte(mem, 58, 99)
        __gravar_byte(mem, 59, 104)
        __gravar_byte(mem, 60, 97)
        __gravar_byte(mem, 61, 110)
        __gravar_byte(mem, 62, 110)
        __gravar_byte(mem, 63, 101)
        __gravar_byte(mem, 64, 108)
        __gravar_byte(mem, 65, 115)
        __gravar_byte(mem, 66, 61)
        __gravar_byte(mem, 67, 49)
        __gravar_byte(mem, 68, 0)
        mem[16] = __linux_deslocar_endereco(mem, 0)
        mem[17] = __linux_deslocar_endereco(mem, 16)
        mem[18] = __linux_deslocar_endereco(mem, 24)
        mem[19] = __linux_deslocar_endereco(mem, 40)
        mem[20] = __linux_deslocar_endereco(mem, 56)
        mem[21] = 0
        __linux_chamada_3(59, __linux_deslocar_endereco(mem, 0), __linux_deslocar_endereco(mem, 128), 0)
        __gravar_byte(mem, 9, 97)
        __gravar_byte(mem, 10, 112)
        __gravar_byte(mem, 11, 108)
        __gravar_byte(mem, 12, 97)
        __gravar_byte(mem, 13, 121)
        __gravar_byte(mem, 14, 0)
        __gravar_byte(mem, 16, 45)
        __gravar_byte(mem, 17, 113)
        __gravar_byte(mem, 18, 0)
        mem[18] = 0
        __linux_chamada_3(59, __linux_deslocar_endereco(mem, 0), __linux_deslocar_endereco(mem, 128), 0)
        __linux_chamada_3(60, 1, 0, 0)
    __linux_chamada_3(3, fd_r, 0, 0)
    __linux_chamada_3(72, fd_w, 4, 2048)
    est[0] = fd_w
    est[2] = pid
    devolver fd_w

função __linux_fechar_som devolve vazio:
    ponteiro est = __linux_numero_endereco(6291712)
    se est[0] maior_que 0:
        __linux_chamada_3(3, est[0], 0, 0)
    est[0] = -1
    est[1] = 0
    est[2] = 0

função __som_tocar(inteiro_64 freq_hz, inteiro_64 dur_ms) devolve vazio:
    se freq_hz menor_ou_igual 0 ou dur_ms menor_ou_igual 0:
        __linux_fechar_som()
        devolver
    inteiro_64 fd = __linux_iniciar_som()
    se fd menor_ou_igual 0:
        devolver
    inteiro_64 n_am = (dur_ms * 8000) / 1000
    se n_am maior_que 1600:
        n_am = 1600
    se n_am menor_que 40:
        n_am = 40
    ponteiro pcm = __linux_numero_endereco(6291968)
    inteiro_64 eh_musica = 0
    se dur_ms maior_ou_igual 110:
        eh_musica = 1
    inteiro_64 timbre = dur_ms resto 10
    inteiro_64 modo_onda = 0
    se dur_ms igual 93 ou dur_ms igual 98:
        modo_onda = 4
    se_não_se eh_musica igual 1:
        se freq_hz menor_que 360 ou timbre igual 2 ou timbre igual 4 ou timbre igual 6:
            modo_onda = 1
        se_não_se timbre igual 5 ou timbre igual 7 ou timbre igual 8:
            modo_onda = 2
        se_não_se timbre igual 3:
            modo_onda = 3
    se_não_se dur_ms igual 94:
        modo_onda = 1

    inteiro_64 semente = 13579 + freq_hz * 17 + dur_ms * 31
    inteiro_64 fase_acc = 0
    inteiro_64 i = 0
    enquanto i menor_que n_am:
        inteiro_64 amostra = 128
        se modo_onda igual 4:
            semente = (semente * 11035 + 12345) resto 65536
            inteiro_64 amp_r = (48 * (n_am - i)) / n_am
            se (semente resto 2) igual 0:
                amostra = 128 + amp_r
            se_não:
                amostra = 128 - amp_r
        se_não:
            inteiro_64 f_atual = freq_hz
            se dur_ms igual 91 ou dur_ms igual 92:
                f_atual = freq_hz + (freq_hz * i) / n_am
            se_não_se dur_ms igual 94:
                f_atual = freq_hz - ((freq_hz - 60) * i) / n_am
            se_não_se dur_ms igual 95 ou dur_ms igual 96:
                se i menor_que n_am / 2:
                    f_atual = freq_hz - (freq_hz * i) / n_am
                se_não:
                    f_atual = freq_hz / 2 + (freq_hz * (i - n_am / 2)) / n_am
            se f_atual menor_que 55:
                f_atual = 55
            fase_acc = (fase_acc + f_atual) resto 8000
            inteiro_64 pos = (fase_acc * 100) / 8000
            inteiro_64 amp = 40
            se eh_musica igual 1 e i maior_que n_am / 2:
                amp = (40 * (n_am - i)) / (n_am / 2)
            se modo_onda igual 1:
                se pos menor_que 50:
                    amostra = 128 - amp + (amp * 2 * pos) / 50
                se_não:
                    amostra = 128 + amp - (amp * 2 * (pos - 50)) / 50
            se_não_se modo_onda igual 2:
                amostra = 128 - amp + (amp * 2 * pos) / 100
            se_não_se modo_onda igual 3:
                se pos menor_que 25:
                    amostra = 128 + amp
                se_não:
                    amostra = 128 - amp
            se_não:
                se pos menor_que 50:
                    amostra = 128 + amp
                se_não:
                    amostra = 128 - amp
        __gravar_byte(pcm, i, amostra)
        i = i + 1
    __linux_chamada_3(1, fd, __linux_deslocar_endereco(pcm, 0), n_am)
""".strip()
