"""Rotinas nativas de áudio (AppKit / NSSound) em Nível 2 para macOS."""

from __future__ import annotations

CODIGO_AUDIO_MACOS = """
função __som_tocar(inteiro_64 freq_hz, inteiro_64 dur_ms) devolve vazio:
    se freq_hz menor_ou_igual 0 ou dur_ms menor_ou_igual 0:
        devolver
    ponteiro got = __macos_tabela_global()
    inteiro_64 fn_msg = got[3]
    inteiro_64 n_am = (dur_ms * 8000) / 1000
    se n_am maior_que 1600:
        n_am = 1600
    se n_am menor_que 40:
        n_am = 40
    inteiro_64 tam_wav = 44 + n_am
    ponteiro wav = alocar_memória(tam_wav + 16)
    __gravar_byte(wav, 0, 82)
    __gravar_byte(wav, 1, 73)
    __gravar_byte(wav, 2, 70)
    __gravar_byte(wav, 3, 70)
    __macos_gravar_32(wav, 4, tam_wav - 8)
    __gravar_byte(wav, 8, 87)
    __gravar_byte(wav, 9, 65)
    __gravar_byte(wav, 10, 86)
    __gravar_byte(wav, 11, 69)
    __gravar_byte(wav, 12, 102)
    __gravar_byte(wav, 13, 109)
    __gravar_byte(wav, 14, 116)
    __gravar_byte(wav, 15, 32)
    __macos_gravar_32(wav, 16, 16)
    __macos_gravar_32(wav, 20, 65537)
    __macos_gravar_32(wav, 24, 8000)
    __macos_gravar_32(wav, 28, 8000)
    __macos_gravar_32(wav, 32, 524289)
    __gravar_byte(wav, 36, 100)
    __gravar_byte(wav, 37, 97)
    __gravar_byte(wav, 38, 116)
    __gravar_byte(wav, 39, 97)
    __macos_gravar_32(wav, 40, n_am)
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
        __gravar_byte(wav, 44 + i, amostra)
        i = i + 1
    ponteiro sbuf = alocar_memória(32)
    __gravar_byte(sbuf, 0, 78)
    __gravar_byte(sbuf, 1, 83)
    __gravar_byte(sbuf, 2, 68)
    __gravar_byte(sbuf, 3, 97)
    __gravar_byte(sbuf, 4, 116)
    __gravar_byte(sbuf, 5, 97)
    __gravar_byte(sbuf, 6, 0)
    inteiro_64 cls_data = __macos_obter_classe(sbuf)
    __gravar_byte(sbuf, 0, 100)
    __gravar_byte(sbuf, 1, 97)
    __gravar_byte(sbuf, 2, 116)
    __gravar_byte(sbuf, 3, 97)
    __gravar_byte(sbuf, 4, 87)
    __gravar_byte(sbuf, 5, 105)
    __gravar_byte(sbuf, 6, 116)
    __gravar_byte(sbuf, 7, 104)
    __gravar_byte(sbuf, 8, 66)
    __gravar_byte(sbuf, 9, 121)
    __gravar_byte(sbuf, 10, 116)
    __gravar_byte(sbuf, 11, 101)
    __gravar_byte(sbuf, 12, 115)
    __gravar_byte(sbuf, 13, 58)
    __gravar_byte(sbuf, 14, 108)
    __gravar_byte(sbuf, 15, 101)
    __gravar_byte(sbuf, 16, 110)
    __gravar_byte(sbuf, 17, 103)
    __gravar_byte(sbuf, 18, 116)
    __gravar_byte(sbuf, 19, 104)
    __gravar_byte(sbuf, 20, 58)
    __gravar_byte(sbuf, 21, 0)
    inteiro_64 nsdata = __macos_chamar_4(fn_msg, cls_data, __macos_obter_seletor(sbuf), __macos_endereco_numero(wav), tam_wav)
    se nsdata diferente 0:
        __gravar_byte(sbuf, 0, 78)
        __gravar_byte(sbuf, 1, 83)
        __gravar_byte(sbuf, 2, 83)
        __gravar_byte(sbuf, 3, 111)
        __gravar_byte(sbuf, 4, 117)
        __gravar_byte(sbuf, 5, 110)
        __gravar_byte(sbuf, 6, 100)
        __gravar_byte(sbuf, 7, 0)
        inteiro_64 cls_snd = __macos_obter_classe(sbuf)
        __gravar_byte(sbuf, 0, 97)
        __gravar_byte(sbuf, 1, 108)
        __gravar_byte(sbuf, 2, 108)
        __gravar_byte(sbuf, 3, 111)
        __gravar_byte(sbuf, 4, 99)
        __gravar_byte(sbuf, 5, 0)
        inteiro_64 snd_raw = __macos_chamar_2(fn_msg, cls_snd, __macos_obter_seletor(sbuf))
        __gravar_byte(sbuf, 0, 105)
        __gravar_byte(sbuf, 1, 110)
        __gravar_byte(sbuf, 2, 105)
        __gravar_byte(sbuf, 3, 116)
        __gravar_byte(sbuf, 4, 87)
        __gravar_byte(sbuf, 5, 105)
        __gravar_byte(sbuf, 6, 116)
        __gravar_byte(sbuf, 7, 104)
        __gravar_byte(sbuf, 8, 68)
        __gravar_byte(sbuf, 9, 97)
        __gravar_byte(sbuf, 10, 116)
        __gravar_byte(sbuf, 11, 97)
        __gravar_byte(sbuf, 12, 58)
        __gravar_byte(sbuf, 13, 0)
        inteiro_64 snd = __macos_chamar_3(fn_msg, snd_raw, __macos_obter_seletor(sbuf), nsdata)
        se snd diferente 0:
            __gravar_byte(sbuf, 0, 112)
            __gravar_byte(sbuf, 1, 108)
            __gravar_byte(sbuf, 2, 97)
            __gravar_byte(sbuf, 3, 121)
            __gravar_byte(sbuf, 4, 0)
            __macos_chamar_2(fn_msg, snd, __macos_obter_seletor(sbuf))
    libertar_memória(sbuf)
    libertar_memória(wav)
""".strip()
