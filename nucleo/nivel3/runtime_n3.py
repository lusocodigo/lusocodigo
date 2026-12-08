"""Código-fonte de runtime ARC, DECIMAL, coleção e E/S para o Nível 3."""

from __future__ import annotations

_RUNTIME_ARC_E_STDLIB_N2 = """
FUNÇÃO __arc_reter(PONTEIRO obj) -> PONTEIRO:
    SE obj != 0:
        obj[0] = obj[0] + 1
    DEVOLVER obj

FUNÇÃO __ler_ponteiro(PONTEIRO obj, INTEIRO_64 idx) -> PONTEIRO:
    PONTEIRO res = 0
    MONTADOR_INÍCIO:
        CARREGAR_MEMÓRIA(CONTADOR, [PONTEIRO_BASE - 8])
        CARREGAR_MEMÓRIA(DADOS, [PONTEIRO_BASE - 16])
        MOVER_VALOR(ACUMULADOR, 8)
        MULTIPLICAR(DADOS, ACUMULADOR)
        SOMAR(CONTADOR, DADOS)
        CARREGAR_MEMÓRIA(ACUMULADOR, [CONTADOR])
        GUARDAR_MEMÓRIA([PONTEIRO_BASE - 24], ACUMULADOR)
    MONTADOR_FIM
    DEVOLVER res

FUNÇÃO __ler_decimal(PONTEIRO obj, INTEIRO_64 idx) -> DECIMAL:
    DECIMAL res = 0.0
    MONTADOR_INÍCIO:
        CARREGAR_MEMÓRIA(CONTADOR, [PONTEIRO_BASE - 8])
        CARREGAR_MEMÓRIA(DADOS, [PONTEIRO_BASE - 16])
        MOVER_VALOR(ACUMULADOR, 8)
        MULTIPLICAR(DADOS, ACUMULADOR)
        SOMAR(CONTADOR, DADOS)
        CARREGAR_MEMÓRIA(ACUMULADOR, [CONTADOR])
        GUARDAR_MEMÓRIA([PONTEIRO_BASE - 24], ACUMULADOR)
    MONTADOR_FIM
    DEVOLVER res

FUNÇÃO __ler_byte(PONTEIRO buf, INTEIRO_64 idx) -> INTEIRO_64:
    INTEIRO_64 res = 0
    MONTADOR_INÍCIO("x86_64"):
        CARREGAR_MEMÓRIA(CONTADOR, [PONTEIRO_BASE - 8])
        CARREGAR_MEMÓRIA(DADOS, [PONTEIRO_BASE - 16])
        SOMAR(CONTADOR, DADOS)
        CARREGAR_BYTE_SEM_SINAL(ACUMULADOR, [CONTADOR])
        GUARDAR_MEMÓRIA([PONTEIRO_BASE - 24], ACUMULADOR)
    MONTADOR_FIM
    MONTADOR_INÍCIO("arm64"):
        CARREGAR_MEMÓRIA(CONTADOR, [PONTEIRO_BASE - 8])
        CARREGAR_MEMÓRIA(DADOS, [PONTEIRO_BASE - 16])
        SOMAR(CONTADOR, DADOS)
        CARREGAR_BYTE_SEM_SINAL(ACUMULADOR, [CONTADOR])
        GUARDAR_MEMÓRIA([PONTEIRO_BASE - 24], ACUMULADOR)
    MONTADOR_FIM
    MONTADOR_INÍCIO("riscv64"):
        CARREGAR_MEMÓRIA(CONTADOR, [PONTEIRO_BASE - 8])
        CARREGAR_MEMÓRIA(DADOS, [PONTEIRO_BASE - 16])
        SOMAR(CONTADOR, DADOS)
        MOVER_VALOR(ACUMULADOR, 7)
        E_LÓGICO(ACUMULADOR, CONTADOR)
        MOVER_VALOR(ÍNDICE_ORIGEM, -8)
        E_LÓGICO(CONTADOR, ÍNDICE_ORIGEM)
        CARREGAR_MEMÓRIA(DADOS, [CONTADOR])
    __ler_byte_rv_loop:
        SALTAR_SE_IGUAL(ACUMULADOR, REGISTO_X0_64, __ler_byte_rv_fim)
        DESLOCAR_DIREITA_LÓGICO(DADOS, 8)
        SOMAR(ACUMULADOR, -1)
        SALTAR(__ler_byte_rv_loop)
    __ler_byte_rv_fim:
        MOVER_VALOR(ACUMULADOR, 255)
        E_LÓGICO(DADOS, ACUMULADOR)
        GUARDAR_MEMÓRIA([PONTEIRO_BASE - 24], DADOS)
    MONTADOR_FIM
    DEVOLVER res

FUNÇÃO __gravar_byte(PONTEIRO buf, INTEIRO_64 idx, INTEIRO_64 valor) -> VAZIO:
    MONTADOR_INÍCIO("x86_64"):
        CARREGAR_MEMÓRIA(CONTADOR, [PONTEIRO_BASE - 8])
        CARREGAR_MEMÓRIA(DADOS, [PONTEIRO_BASE - 16])
        SOMAR(CONTADOR, DADOS)
        CARREGAR_MEMÓRIA(ACUMULADOR, [PONTEIRO_BASE - 24])
        GUARDAR_BYTE([CONTADOR], ACUMULADOR)
    MONTADOR_FIM
    MONTADOR_INÍCIO("arm64"):
        CARREGAR_MEMÓRIA(CONTADOR, [PONTEIRO_BASE - 8])
        CARREGAR_MEMÓRIA(DADOS, [PONTEIRO_BASE - 16])
        SOMAR(CONTADOR, DADOS)
        CARREGAR_MEMÓRIA(ACUMULADOR, [PONTEIRO_BASE - 24])
        GUARDAR_BYTE([CONTADOR], ACUMULADOR)
    MONTADOR_FIM
    MONTADOR_INÍCIO("riscv64"):
        CARREGAR_MEMÓRIA(ÍNDICE_DESTINO, [PONTEIRO_BASE - 24])
        MOVER_VALOR(ACUMULADOR, 255)
        E_LÓGICO(ÍNDICE_DESTINO, ACUMULADOR)
        MOVER_VALOR(ÍNDICE_ORIGEM, 255)
        CARREGAR_MEMÓRIA(CONTADOR, [PONTEIRO_BASE - 8])
        CARREGAR_MEMÓRIA(DADOS, [PONTEIRO_BASE - 16])
        SOMAR(CONTADOR, DADOS)
        MOVER_VALOR(ACUMULADOR, 7)
        E_LÓGICO(ACUMULADOR, CONTADOR)
        MOVER_VALOR(DADOS, -8)
        E_LÓGICO(CONTADOR, DADOS)
        CARREGAR_MEMÓRIA(DADOS, [CONTADOR])
    __gravar_byte_rv_loop:
        SALTAR_SE_IGUAL(ACUMULADOR, REGISTO_X0_64, __gravar_byte_rv_fim)
        DESLOCAR_ESQUERDA(ÍNDICE_ORIGEM, 8)
        DESLOCAR_ESQUERDA(ÍNDICE_DESTINO, 8)
        SOMAR(ACUMULADOR, -1)
        SALTAR(__gravar_byte_rv_loop)
    __gravar_byte_rv_fim:
        MOVER_VALOR(ACUMULADOR, -1)
        OU_EXCLUSIVO(ÍNDICE_ORIGEM, ACUMULADOR)
        E_LÓGICO(DADOS, ÍNDICE_ORIGEM)
        OU_LÓGICO(DADOS, ÍNDICE_DESTINO)
        GUARDAR_MEMÓRIA([CONTADOR], DADOS)
    MONTADOR_FIM

FUNÇÃO __contagem_referencias(PONTEIRO obj) -> INTEIRO_64:
    SE obj == 0:
        DEVOLVER 0
    DEVOLVER obj[0]

FUNÇÃO __comprimento(PONTEIRO obj) -> INTEIRO_64:
    SE obj == 0:
        DEVOLVER 0
    SE obj[1] == 1:
        INTEIRO_64 nbytes = obj[2]
        INTEIRO_64 chars = 0
        INTEIRO_64 i = 0
        ENQUANTO i < nbytes:
            INTEIRO_64 b = __ler_byte(obj, 24 + i)
            SE b < 128 OU b >= 192:
                chars = chars + 1
            i = i + 1
        DEVOLVER chars
    DEVOLVER obj[2]

FUNÇÃO __comprimento_bytes(PONTEIRO t) -> INTEIRO_64:
    SE t == 0:
        DEVOLVER 0
    DEVOLVER t[2]

FUNÇÃO __caractere_em(PONTEIRO t, INTEIRO_64 idx) -> CARACTERE:
    SE t == 0 OU idx < 0:
        DEVOLVER 0
    INTEIRO_64 nbytes = t[2]
    INTEIRO_64 pos = 0
    INTEIRO_64 atual = 0
    ENQUANTO pos < nbytes:
        INTEIRO_64 b = __ler_byte(t, 24 + pos)
        SE b < 128 OU b >= 192:
            SE atual == idx:
                SE b < 128:
                    DEVOLVER b
                SE b < 224 E pos + 1 < nbytes:
                    INTEIRO_64 b1 = __ler_byte(t, 24 + pos + 1)
                    DEVOLVER ((b & 31) << 6) | (b1 & 63)
                SE b < 240 E pos + 2 < nbytes:
                    INTEIRO_64 b1 = __ler_byte(t, 24 + pos + 1)
                    INTEIRO_64 b2 = __ler_byte(t, 24 + pos + 2)
                    DEVOLVER ((b & 15) << 12) | ((b1 & 63) << 6) | (b2 & 63)
                SE pos + 3 < nbytes:
                    INTEIRO_64 b1 = __ler_byte(t, 24 + pos + 1)
                    INTEIRO_64 b2 = __ler_byte(t, 24 + pos + 2)
                    INTEIRO_64 b3 = __ler_byte(t, 24 + pos + 3)
                    DEVOLVER ((b & 7) << 18) | ((b1 & 63) << 12) | ((b2 & 63) << 6) | (b3 & 63)
                DEVOLVER b
            atual = atual + 1
        pos = pos + 1
    DEVOLVER 0

FUNÇÃO __concatenar(PONTEIRO a, PONTEIRO b) -> PONTEIRO:
    SE a == 0 OU b == 0:
        DEVOLVER 0
    INTEIRO_64 ca = a[2]
    INTEIRO_64 cb = b[2]
    INTEIRO_64 total = ca + cb
    PONTEIRO res = ALOCAR_MEMÓRIA(24 + total)
    SE res == 0:
        DEVOLVER 0
    res[0] = 1
    res[1] = 1
    res[2] = total
    INTEIRO_64 i = 0
    ENQUANTO i < ca:
        __gravar_byte(res, 24 + i, __ler_byte(a, 24 + i))
        i = i + 1
    INTEIRO_64 j = 0
    ENQUANTO j < cb:
        __gravar_byte(res, 24 + ca + j, __ler_byte(b, 24 + j))
        j = j + 1
    DEVOLVER res

FUNÇÃO __textos_iguais(PONTEIRO a, PONTEIRO b) -> INTEIRO_64:
    SE a == 0 OU b == 0:
        DEVOLVER a == b
    INTEIRO_64 ca = a[2]
    INTEIRO_64 cb = b[2]
    SE ca != cb:
        DEVOLVER 0
    INTEIRO_64 i = 0
    ENQUANTO i < ca:
        SE __ler_byte(a, 24 + i) != __ler_byte(b, 24 + i):
            DEVOLVER 0
        i = i + 1
    DEVOLVER 1

FUNÇÃO __hash_texto(PONTEIRO t) -> INTEIRO_64:
    SE t == 0:
        DEVOLVER 0
    INTEIRO_64 h = 5381
    INTEIRO_64 comp = t[2]
    INTEIRO_64 i = 0
    ENQUANTO i < comp:
        h = h * 33 + __ler_byte(t, 24 + i)
        i = i + 1
    DEVOLVER h

FUNÇÃO __lista_nova(INTEIRO_64 cap) -> PONTEIRO:
    SE cap < 8:
        cap = 8
    PONTEIRO lst = ALOCAR_MEMÓRIA(40)
    SE lst == 0:
        DEVOLVER 0
    PONTEIRO dados = ALOCAR_MEMÓRIA(cap * 8)
    SE dados == 0:
        LIBERTAR_MEMÓRIA(lst)
        DEVOLVER 0
    lst[0] = 1
    lst[1] = 2
    lst[2] = 0
    lst[3] = cap
    lst[4] = dados
    DEVOLVER lst

FUNÇÃO __lista_adicionar(PONTEIRO lst, INTEIRO_64 val) -> VAZIO:
    SE lst == 0:
        DEVOLVER
    INTEIRO_64 comp = lst[2]
    INTEIRO_64 cap = lst[3]
    PONTEIRO dados = __ler_ponteiro(lst, 4)
    SE comp >= cap:
        INTEIRO_64 nova_cap = cap * 2
        PONTEIRO novos = ALOCAR_MEMÓRIA(nova_cap * 8)
        SE novos == 0:
            DEVOLVER
        INTEIRO_64 i = 0
        ENQUANTO i < comp:
            novos[i] = dados[i]
            i = i + 1
        LIBERTAR_MEMÓRIA(dados)
        lst[3] = nova_cap
        lst[4] = novos
        dados = novos
    dados[comp] = val
    lst[2] = comp + 1

FUNÇÃO __lista_obter(PONTEIRO lst, INTEIRO_64 i) -> INTEIRO_64:
    SE lst == 0:
        DEVOLVER 0
    SE i < 0 OU i >= lst[2]:
        DEVOLVER 0
    PONTEIRO dados = __ler_ponteiro(lst, 4)
    DEVOLVER dados[i]

FUNÇÃO __lista_definir(PONTEIRO lst, INTEIRO_64 i, INTEIRO_64 val) -> VAZIO:
    SE lst == 0:
        DEVOLVER
    SE i < 0 OU i >= lst[2]:
        DEVOLVER
    PONTEIRO dados = __ler_ponteiro(lst, 4)
    dados[i] = val

FUNÇÃO __lista_remover_ultimo(PONTEIRO lst) -> INTEIRO_64:
    SE lst == 0:
        DEVOLVER 0
    INTEIRO_64 comp = lst[2]
    SE comp <= 0:
        DEVOLVER 0
    comp = comp - 1
    lst[2] = comp
    PONTEIRO dados = __ler_ponteiro(lst, 4)
    DEVOLVER dados[comp]

FUNÇÃO __lista_somar(PONTEIRO lst) -> INTEIRO_64:
    SE lst == 0:
        DEVOLVER 0
    INTEIRO_64 comp = lst[2]
    PONTEIRO dados = __ler_ponteiro(lst, 4)
    INTEIRO_64 s = 0
    INTEIRO_64 i = 0
    ENQUANTO i < comp:
        s = s + dados[i]
        i = i + 1
    DEVOLVER s

FUNÇÃO __dic_novo(INTEIRO_64 cap) -> PONTEIRO:
    SE cap < 8:
        cap = 8
    PONTEIRO d = ALOCAR_MEMÓRIA(40)
    SE d == 0:
        DEVOLVER 0
    PONTEIRO entradas = ALOCAR_MEMÓRIA(cap * 32)
    SE entradas == 0:
        LIBERTAR_MEMÓRIA(d)
        DEVOLVER 0
    d[0] = 1
    d[1] = 3
    d[2] = 0
    d[3] = cap
    d[4] = entradas
    DEVOLVER d

FUNÇÃO __dic_crescer(PONTEIRO d) -> PONTEIRO:
    SE d == 0:
        DEVOLVER 0
    INTEIRO_64 comp = d[2]
    INTEIRO_64 nova_cap = d[3] * 2
    PONTEIRO antigas = __ler_ponteiro(d, 4)
    PONTEIRO novas = ALOCAR_MEMÓRIA(nova_cap * 32)
    SE novas == 0:
        DEVOLVER antigas
    INTEIRO_64 i = 0
    INTEIRO_64 total_words = comp * 4
    ENQUANTO i < total_words:
        novas[i] = antigas[i]
        i = i + 1
    LIBERTAR_MEMÓRIA(antigas)
    d[3] = nova_cap
    d[4] = novas
    DEVOLVER novas

FUNÇÃO __dic_inserir_int(PONTEIRO d, INTEIRO_64 chave, INTEIRO_64 val) -> VAZIO:
    SE d == 0:
        DEVOLVER
    INTEIRO_64 comp = d[2]
    PONTEIRO ent = __ler_ponteiro(d, 4)
    INTEIRO_64 i = 0
    ENQUANTO i < comp:
        INTEIRO_64 base = i * 4
        SE ent[base] == 0 E ent[base + 1] == chave:
            ent[base + 3] = val
            DEVOLVER
        i = i + 1
    SE comp >= d[3]:
        ent = __dic_crescer(d)
        SE comp >= d[3]:
            DEVOLVER
    INTEIRO_64 pos = comp * 4
    ent[pos] = 0
    ent[pos + 1] = chave
    ent[pos + 2] = chave
    ent[pos + 3] = val
    d[2] = comp + 1

FUNÇÃO __dic_obter_int(PONTEIRO d, INTEIRO_64 chave) -> INTEIRO_64:
    SE d == 0:
        DEVOLVER 0
    INTEIRO_64 comp = d[2]
    PONTEIRO ent = __ler_ponteiro(d, 4)
    INTEIRO_64 i = 0
    ENQUANTO i < comp:
        INTEIRO_64 base = i * 4
        SE ent[base] == 0 E ent[base + 1] == chave:
            DEVOLVER ent[base + 3]
        i = i + 1
    DEVOLVER 0

FUNÇÃO __dic_contem_int(PONTEIRO d, INTEIRO_64 chave) -> INTEIRO_64:
    SE d == 0:
        DEVOLVER 0
    INTEIRO_64 comp = d[2]
    PONTEIRO ent = __ler_ponteiro(d, 4)
    INTEIRO_64 i = 0
    ENQUANTO i < comp:
        INTEIRO_64 base = i * 4
        SE ent[base] == 0 E ent[base + 1] == chave:
            DEVOLVER 1
        i = i + 1
    DEVOLVER 0

FUNÇÃO __dic_inserir_texto(PONTEIRO d, PONTEIRO chave_t, INTEIRO_64 val) -> VAZIO:
    SE d == 0 OU chave_t == 0:
        DEVOLVER
    INTEIRO_64 h = __hash_texto(chave_t)
    INTEIRO_64 comp = d[2]
    PONTEIRO ent = __ler_ponteiro(d, 4)
    INTEIRO_64 i = 0
    ENQUANTO i < comp:
        INTEIRO_64 base = i * 4
        SE ent[base] == 1 E ent[base + 2] == h:
            SE __textos_iguais(__ler_ponteiro(ent, base + 1), chave_t):
                ent[base + 3] = val
                DEVOLVER
        i = i + 1
    SE comp >= d[3]:
        ent = __dic_crescer(d)
        SE comp >= d[3]:
            DEVOLVER
    INTEIRO_64 pos = comp * 4
    ent[pos] = 1
    ent[pos + 1] = __arc_reter(chave_t)
    ent[pos + 2] = h
    ent[pos + 3] = val
    d[2] = comp + 1

FUNÇÃO __dic_obter_texto(PONTEIRO d, PONTEIRO chave_t) -> INTEIRO_64:
    SE d == 0 OU chave_t == 0:
        DEVOLVER 0
    INTEIRO_64 h = __hash_texto(chave_t)
    INTEIRO_64 comp = d[2]
    PONTEIRO ent = __ler_ponteiro(d, 4)
    INTEIRO_64 i = 0
    ENQUANTO i < comp:
        INTEIRO_64 base = i * 4
        SE ent[base] == 1 E ent[base + 2] == h:
            SE __textos_iguais(__ler_ponteiro(ent, base + 1), chave_t):
                DEVOLVER ent[base + 3]
        i = i + 1
    DEVOLVER 0

FUNÇÃO __dic_contem_texto(PONTEIRO d, PONTEIRO chave_t) -> INTEIRO_64:
    SE d == 0 OU chave_t == 0:
        DEVOLVER 0
    INTEIRO_64 h = __hash_texto(chave_t)
    INTEIRO_64 comp = d[2]
    PONTEIRO ent = __ler_ponteiro(d, 4)
    INTEIRO_64 i = 0
    ENQUANTO i < comp:
        INTEIRO_64 base = i * 4
        SE ent[base] == 1 E ent[base + 2] == h:
            SE __textos_iguais(__ler_ponteiro(ent, base + 1), chave_t):
                DEVOLVER 1
        i = i + 1
    DEVOLVER 0

FUNÇÃO __dic_destruir_entradas(PONTEIRO d) -> VAZIO:
    SE d == 0:
        DEVOLVER
    INTEIRO_64 comp = d[2]
    PONTEIRO ent = __ler_ponteiro(d, 4)
    INTEIRO_64 i = 0
    ENQUANTO i < comp:
        INTEIRO_64 base = i * 4
        SE ent[base] == 1:
            __arc_libertar(__ler_ponteiro(ent, base + 1))
        i = i + 1
    LIBERTAR_MEMÓRIA(ent)

FUNÇÃO __maximo(INTEIRO_64 a, INTEIRO_64 b) -> INTEIRO_64:
    SE a >= b:
        DEVOLVER a
    DEVOLVER b

FUNÇÃO __minimo(INTEIRO_64 a, INTEIRO_64 b) -> INTEIRO_64:
    SE a <= b:
        DEVOLVER a
    DEVOLVER b

FUNÇÃO __valor_absoluto(INTEIRO_64 x) -> INTEIRO_64:
    SE x < 0:
        DEVOLVER -x
    DEVOLVER x

FUNÇÃO __inteiro_para_texto(INTEIRO_64 n) -> PONTEIRO:
    SE n == 0:
        PONTEIRO z = ALOCAR_MEMÓRIA(25)
        SE z == 0:
            DEVOLVER 0
        z[0] = 1
        z[1] = 1
        z[2] = 1
        __gravar_byte(z, 24, 48)
        DEVOLVER z
    INTEIRO_64 negativo = 0
    INTEIRO_64 min_int = -9223372036854775807 - 1
    SE n == min_int:
        PONTEIRO m = ALOCAR_MEMÓRIA(44)
        SE m == 0:
            DEVOLVER 0
        m[0] = 1
        m[1] = 1
        m[2] = 20
        __gravar_byte(m, 24, 45)
        __gravar_byte(m, 25, 57)
        __gravar_byte(m, 26, 50)
        __gravar_byte(m, 27, 50)
        __gravar_byte(m, 28, 51)
        __gravar_byte(m, 29, 51)
        __gravar_byte(m, 30, 55)
        __gravar_byte(m, 31, 50)
        __gravar_byte(m, 32, 48)
        __gravar_byte(m, 33, 51)
        __gravar_byte(m, 34, 54)
        __gravar_byte(m, 35, 56)
        __gravar_byte(m, 36, 53)
        __gravar_byte(m, 37, 52)
        __gravar_byte(m, 38, 55)
        __gravar_byte(m, 39, 55)
        __gravar_byte(m, 40, 53)
        __gravar_byte(m, 41, 56)
        __gravar_byte(m, 42, 48)
        __gravar_byte(m, 43, 56)
        DEVOLVER m
    SE n < 0:
        negativo = 1
        n = -n
    PONTEIRO tmp = ALOCAR_MEMÓRIA(32)
    SE tmp == 0:
        DEVOLVER 0
    INTEIRO_64 qtd = 0
    ENQUANTO n > 0:
        INTEIRO_64 dig = n % 10
        __gravar_byte(tmp, qtd, 48 + dig)
        qtd = qtd + 1
        n = n / 10
    INTEIRO_64 total = qtd + negativo
    PONTEIRO res = ALOCAR_MEMÓRIA(24 + total)
    SE res == 0:
        LIBERTAR_MEMÓRIA(tmp)
        DEVOLVER 0
    res[0] = 1
    res[1] = 1
    res[2] = total
    INTEIRO_64 pos = 0
    SE negativo:
        __gravar_byte(res, 24, 45)
        pos = 1
    INTEIRO_64 i = 0
    ENQUANTO i < qtd:
        __gravar_byte(res, 24 + pos + i, __ler_byte(tmp, qtd - 1 - i))
        i = i + 1
    LIBERTAR_MEMÓRIA(tmp)
    DEVOLVER res
""".strip()


_RUNTIME_DECIMAL_N2 = """
FUNÇÃO __decimal_para_texto(DECIMAL x) -> PONTEIRO:
    SE x != x:
        PONTEIRO t_nan = ALOCAR_MEMÓRIA(27)
        SE t_nan == 0:
            DEVOLVER 0
        t_nan[0] = 1
        t_nan[1] = 1
        t_nan[2] = 3
        __gravar_byte(t_nan, 24, 78)
        __gravar_byte(t_nan, 25, 97)
        __gravar_byte(t_nan, 26, 78)
        DEVOLVER t_nan
    DECIMAL z = 0.0
    DECIMAL pinf = 1.0 / z
    DECIMAL ninf = -1.0 / z
    SE x == pinf:
        PONTEIRO t_pinf = ALOCAR_MEMÓRIA(28)
        SE t_pinf == 0:
            DEVOLVER 0
        t_pinf[0] = 1
        t_pinf[1] = 1
        t_pinf[2] = 4
        __gravar_byte(t_pinf, 24, 43)
        __gravar_byte(t_pinf, 25, 73)
        __gravar_byte(t_pinf, 26, 110)
        __gravar_byte(t_pinf, 27, 102)
        DEVOLVER t_pinf
    SE x == ninf:
        PONTEIRO t_ninf = ALOCAR_MEMÓRIA(28)
        SE t_ninf == 0:
            DEVOLVER 0
        t_ninf[0] = 1
        t_ninf[1] = 1
        t_ninf[2] = 4
        __gravar_byte(t_ninf, 24, 45)
        __gravar_byte(t_ninf, 25, 73)
        __gravar_byte(t_ninf, 26, 110)
        __gravar_byte(t_ninf, 27, 102)
        DEVOLVER t_ninf
    INTEIRO_64 neg = 0
    SE x < 0.0:
        neg = 1
        x = -x
    INTEIRO_64 exp = 0
    SE x >= 1000000000000000.0:
        ENQUANTO x >= 10.0:
            x = x / 10.0
            exp = exp + 1
    SE_NÃO_SE x > 0.0 E x < 0.0001:
        ENQUANTO x < 1.0:
            x = x * 10.0
            exp = exp - 1
    INTEIRO_64 p_int = para_inteiro(x)
    DECIMAL resto = x - para_decimal(p_int)
    INTEIRO_64 frac = para_inteiro(resto * 10000.0 + 0.5)
    SE frac >= 10000:
        p_int = p_int + 1
        frac = frac - 10000
    SE exp != 0 E p_int >= 10:
        p_int = 1
        frac = 0
        exp = exp + 1
    PONTEIRO t_int = __inteiro_para_texto(p_int)
    SE t_int == 0:
        DEVOLVER 0
    INTEIRO_64 c_int = t_int[2]
    PONTEIRO buf_f = ALOCAR_MEMÓRIA(8)
    SE buf_f == 0:
        LIBERTAR_MEMÓRIA(t_int)
        DEVOLVER 0
    INTEIRO_64 d3 = frac % 10
    frac = frac / 10
    INTEIRO_64 d2 = frac % 10
    frac = frac / 10
    INTEIRO_64 d1 = frac % 10
    INTEIRO_64 d0 = frac / 10
    __gravar_byte(buf_f, 0, 48 + d0)
    __gravar_byte(buf_f, 1, 48 + d1)
    __gravar_byte(buf_f, 2, 48 + d2)
    __gravar_byte(buf_f, 3, 48 + d3)
    INTEIRO_64 c_frac = 4
    ENQUANTO c_frac > 1 E __ler_byte(buf_f, c_frac - 1) == 48:
        c_frac = c_frac - 1
    PONTEIRO t_exp = 0
    INTEIRO_64 c_exp = 0
    INTEIRO_64 extra_exp = 0
    INTEIRO_64 exp_abs = exp
    SE exp < 0:
        exp_abs = -exp
    SE exp != 0:
        t_exp = __inteiro_para_texto(exp_abs)
        SE t_exp == 0:
            LIBERTAR_MEMÓRIA(t_int)
            LIBERTAR_MEMÓRIA(buf_f)
            DEVOLVER 0
        c_exp = t_exp[2]
        extra_exp = 2 + c_exp
    INTEIRO_64 total = neg + c_int + 1 + c_frac + extra_exp
    PONTEIRO res = ALOCAR_MEMÓRIA(24 + total)
    SE res == 0:
        LIBERTAR_MEMÓRIA(t_int)
        LIBERTAR_MEMÓRIA(buf_f)
        SE t_exp != 0:
            LIBERTAR_MEMÓRIA(t_exp)
        DEVOLVER 0
    res[0] = 1
    res[1] = 1
    res[2] = total
    INTEIRO_64 k = 0
    SE neg:
        __gravar_byte(res, 24, 45)
        k = 1
    INTEIRO_64 i = 0
    ENQUANTO i < c_int:
        __gravar_byte(res, 24 + k, __ler_byte(t_int, 24 + i))
        k = k + 1
        i = i + 1
    __gravar_byte(res, 24 + k, 46)
    k = k + 1
    i = 0
    ENQUANTO i < c_frac:
        __gravar_byte(res, 24 + k, __ler_byte(buf_f, i))
        k = k + 1
        i = i + 1
    SE exp != 0:
        __gravar_byte(res, 24 + k, 101)
        SE exp > 0:
            __gravar_byte(res, 25 + k, 43)
        SE_NÃO:
            __gravar_byte(res, 25 + k, 45)
        k = k + 2
        i = 0
        ENQUANTO i < c_exp:
            __gravar_byte(res, 24 + k, __ler_byte(t_exp, 24 + i))
            k = k + 1
            i = i + 1
        LIBERTAR_MEMÓRIA(t_exp)
    LIBERTAR_MEMÓRIA(t_int)
    LIBERTAR_MEMÓRIA(buf_f)
    DEVOLVER res
""".strip()


_RUNTIME_IO_WINDOWS_PE_N2 = """
FUNÇÃO __escrever_stdout_pe(PONTEIRO buf, INTEIRO_64 tam) -> VAZIO:
    INTEIRO_64 rsp_salvo = 0
    MONTADOR_INÍCIO:
        GUARDAR_MEMÓRIA([PONTEIRO_BASE - 24], PONTEIRO_PILHA)
        SUBTRAIR(PONTEIRO_PILHA, 80)
        E_LÓGICO(PONTEIRO_PILHA, -16)
        MOVER_VALOR(ARGUMENTO_1, -11)
        MOVER_VALOR(ACUMULADOR, 5368713256)
        CARREGAR_MEMÓRIA(ACUMULADOR, [ACUMULADOR])
        CHAMAR_ENDEREÇO(ACUMULADOR)
        MOVER_REGISTO(ARGUMENTO_1, ACUMULADOR)
        CARREGAR_MEMÓRIA(ARGUMENTO_2, [PONTEIRO_BASE - 8])
        CARREGAR_MEMÓRIA(ARGUMENTO_3, [PONTEIRO_BASE - 16])
        MOVER_REGISTO(ARGUMENTO_4, PONTEIRO_PILHA)
        SOMAR(ARGUMENTO_4, 48)
        MOVER_VALOR(ACUMULADOR, 0)
        GUARDAR_MEMÓRIA([PONTEIRO_PILHA + 32], ACUMULADOR)
        MOVER_VALOR(ACUMULADOR, 5368713264)
        CARREGAR_MEMÓRIA(ACUMULADOR, [ACUMULADOR])
        CHAMAR_ENDEREÇO(ACUMULADOR)
        CARREGAR_MEMÓRIA(PONTEIRO_PILHA, [PONTEIRO_BASE - 24])
    MONTADOR_FIM

FUNÇÃO __escrever(PONTEIRO t) -> VAZIO:
    SE t == 0:
        DEVOLVER
    INTEIRO_64 comp = t[2]
    PONTEIRO buf = ALOCAR_MEMÓRIA(comp + 8)
    SE buf == 0:
        DEVOLVER
    INTEIRO_64 i = 0
    ENQUANTO i < comp:
        __gravar_byte(buf, i, __ler_byte(t, 24 + i))
        i = i + 1
    __escrever_stdout_pe(buf, comp)
    LIBERTAR_MEMÓRIA(buf)

FUNÇÃO __escrever_linha(PONTEIRO t) -> VAZIO:
    SE t == 0:
        DEVOLVER
    INTEIRO_64 comp = t[2]
    PONTEIRO buf = ALOCAR_MEMÓRIA(comp + 8)
    SE buf == 0:
        DEVOLVER
    INTEIRO_64 i = 0
    ENQUANTO i < comp:
        __gravar_byte(buf, i, __ler_byte(t, 24 + i))
        i = i + 1
    __gravar_byte(buf, comp, 10)
    __escrever_stdout_pe(buf, comp + 1)
    LIBERTAR_MEMÓRIA(buf)

FUNÇÃO __ler_stdin_pe(PONTEIRO buf, INTEIRO_64 max_tam) -> INTEIRO_64:
    INTEIRO_64 rsp_salvo = 0
    INTEIRO_64 lidos = 0
    MONTADOR_INÍCIO:
        GUARDAR_MEMÓRIA([PONTEIRO_BASE - 24], PONTEIRO_PILHA)
        SUBTRAIR(PONTEIRO_PILHA, 80)
        E_LÓGICO(PONTEIRO_PILHA, -16)
        MOVER_VALOR(ARGUMENTO_1, -10)
        MOVER_VALOR(ACUMULADOR, 5368713256)
        CARREGAR_MEMÓRIA(ACUMULADOR, [ACUMULADOR])
        CHAMAR_ENDEREÇO(ACUMULADOR)
        MOVER_REGISTO(ARGUMENTO_1, ACUMULADOR)
        MOVER_VALOR(ACUMULADOR, 0)
        GUARDAR_MEMÓRIA([PONTEIRO_PILHA + 48], ACUMULADOR)
        GUARDAR_MEMÓRIA([PONTEIRO_PILHA + 32], ACUMULADOR)
        CARREGAR_MEMÓRIA(ARGUMENTO_2, [PONTEIRO_BASE - 8])
        CARREGAR_MEMÓRIA(ARGUMENTO_3, [PONTEIRO_BASE - 16])
        MOVER_REGISTO(ARGUMENTO_4, PONTEIRO_PILHA)
        SOMAR(ARGUMENTO_4, 48)
        MOVER_VALOR(ACUMULADOR, 5368713280)
        CARREGAR_MEMÓRIA(ACUMULADOR, [ACUMULADOR])
        CHAMAR_ENDEREÇO(ACUMULADOR)
        CARREGAR_MEMÓRIA(ACUMULADOR, [PONTEIRO_PILHA + 48])
        GUARDAR_MEMÓRIA([PONTEIRO_BASE - 32], ACUMULADOR)
        CARREGAR_MEMÓRIA(PONTEIRO_PILHA, [PONTEIRO_BASE - 24])
    MONTADOR_FIM
    DEVOLVER lidos

FUNÇÃO __ler_linha() -> PONTEIRO:
    PONTEIRO buf = ALOCAR_MEMÓRIA(1024)
    SE buf == 0:
        DEVOLVER 0
    PONTEIRO ch_buf = ALOCAR_MEMÓRIA(8)
    SE ch_buf == 0:
        LIBERTAR_MEMÓRIA(buf)
        DEVOLVER 0
    INTEIRO_64 n = 0
    ENQUANTO n < 1024:
        INTEIRO_64 r = __ler_stdin_pe(ch_buf, 1)
        SE r <= 0:
            QUEBRAR
        INTEIRO_64 b = __ler_byte(ch_buf, 0)
        SE b == 10:
            QUEBRAR
        SE b != 13:
            __gravar_byte(buf, n, b)
            n = n + 1
    LIBERTAR_MEMÓRIA(ch_buf)
    PONTEIRO res = ALOCAR_MEMÓRIA(24 + n)
    SE res == 0:
        LIBERTAR_MEMÓRIA(buf)
        DEVOLVER 0
    res[0] = 1
    res[1] = 1
    res[2] = n
    INTEIRO_64 i = 0
    ENQUANTO i < n:
        __gravar_byte(res, 24 + i, __ler_byte(buf, i))
        i = i + 1
    LIBERTAR_MEMÓRIA(buf)
    DEVOLVER res
""".strip()

_RUNTIME_IO_LINUX_X86_64_N2 = """
FUNÇÃO __escrever_stdout_linux_x64(PONTEIRO buf, INTEIRO_64 tam) -> VAZIO:
    MONTADOR_INÍCIO:
        MOVER_VALOR(ACUMULADOR, 1)
        MOVER_VALOR(ÍNDICE_DESTINO, 1)
        CARREGAR_MEMÓRIA(ÍNDICE_ORIGEM, [PONTEIRO_BASE - 8])
        CARREGAR_MEMÓRIA(DADOS, [PONTEIRO_BASE - 16])
        CHAMADA_SISTEMA()
    MONTADOR_FIM

FUNÇÃO __escrever(PONTEIRO t) -> VAZIO:
    SE t == 0:
        DEVOLVER
    INTEIRO_64 comp = t[2]
    PONTEIRO buf = ALOCAR_MEMÓRIA(comp + 8)
    SE buf == 0:
        DEVOLVER
    INTEIRO_64 i = 0
    ENQUANTO i < comp:
        __gravar_byte(buf, i, __ler_byte(t, 24 + i))
        i = i + 1
    __escrever_stdout_linux_x64(buf, comp)
    LIBERTAR_MEMÓRIA(buf)

FUNÇÃO __escrever_linha(PONTEIRO t) -> VAZIO:
    SE t == 0:
        DEVOLVER
    INTEIRO_64 comp = t[2]
    PONTEIRO buf = ALOCAR_MEMÓRIA(comp + 8)
    SE buf == 0:
        DEVOLVER
    INTEIRO_64 i = 0
    ENQUANTO i < comp:
        __gravar_byte(buf, i, __ler_byte(t, 24 + i))
        i = i + 1
    __gravar_byte(buf, comp, 10)
    __escrever_stdout_linux_x64(buf, comp + 1)
    LIBERTAR_MEMÓRIA(buf)

FUNÇÃO __ler_stdin_linux_x64(PONTEIRO buf, INTEIRO_64 max_tam) -> INTEIRO_64:
    INTEIRO_64 lidos = 0
    MONTADOR_INÍCIO:
        MOVER_VALOR(ACUMULADOR, 0)
        MOVER_VALOR(ÍNDICE_DESTINO, 0)
        CARREGAR_MEMÓRIA(ÍNDICE_ORIGEM, [PONTEIRO_BASE - 8])
        CARREGAR_MEMÓRIA(DADOS, [PONTEIRO_BASE - 16])
        CHAMADA_SISTEMA()
        GUARDAR_MEMÓRIA([PONTEIRO_BASE - 24], ACUMULADOR)
    MONTADOR_FIM
    DEVOLVER lidos

FUNÇÃO __ler_linha() -> PONTEIRO:
    PONTEIRO buf = ALOCAR_MEMÓRIA(1024)
    SE buf == 0:
        DEVOLVER 0
    PONTEIRO ch_buf = ALOCAR_MEMÓRIA(8)
    SE ch_buf == 0:
        LIBERTAR_MEMÓRIA(buf)
        DEVOLVER 0
    INTEIRO_64 n = 0
    ENQUANTO n < 1024:
        INTEIRO_64 r = __ler_stdin_linux_x64(ch_buf, 1)
        SE r <= 0:
            QUEBRAR
        INTEIRO_64 b = __ler_byte(ch_buf, 0)
        SE b == 10:
            QUEBRAR
        SE b != 13:
            __gravar_byte(buf, n, b)
            n = n + 1
    LIBERTAR_MEMÓRIA(ch_buf)
    PONTEIRO res = ALOCAR_MEMÓRIA(24 + n)
    SE res == 0:
        LIBERTAR_MEMÓRIA(buf)
        DEVOLVER 0
    res[0] = 1
    res[1] = 1
    res[2] = n
    INTEIRO_64 i = 0
    ENQUANTO i < n:
        __gravar_byte(res, 24 + i, __ler_byte(buf, i))
        i = i + 1
    LIBERTAR_MEMÓRIA(buf)
    DEVOLVER res
""".strip()

_RUNTIME_IO_LINUX_ARM64_N2 = """
FUNÇÃO __escrever_stdout_arm64(PONTEIRO buf, INTEIRO_64 tam) -> VAZIO:
    MONTADOR_INÍCIO:
        MOVER_VALOR(REGISTO_X8_64, 64)
        MOVER_VALOR(REGISTO_X0_64, 1)
        CARREGAR_MEMÓRIA(REGISTO_X1_64, [PONTEIRO_BASE - 8])
        CARREGAR_MEMÓRIA(REGISTO_X2_64, [PONTEIRO_BASE - 16])
        CHAMADA_SISTEMA()
    MONTADOR_FIM

FUNÇÃO __escrever(PONTEIRO t) -> VAZIO:
    SE t == 0:
        DEVOLVER
    INTEIRO_64 comp = t[2]
    PONTEIRO buf = ALOCAR_MEMÓRIA(comp + 8)
    SE buf == 0:
        DEVOLVER
    INTEIRO_64 i = 0
    ENQUANTO i < comp:
        __gravar_byte(buf, i, __ler_byte(t, 24 + i))
        i = i + 1
    __escrever_stdout_arm64(buf, comp)
    LIBERTAR_MEMÓRIA(buf)

FUNÇÃO __escrever_linha(PONTEIRO t) -> VAZIO:
    SE t == 0:
        DEVOLVER
    INTEIRO_64 comp = t[2]
    PONTEIRO buf = ALOCAR_MEMÓRIA(comp + 8)
    SE buf == 0:
        DEVOLVER
    INTEIRO_64 i = 0
    ENQUANTO i < comp:
        __gravar_byte(buf, i, __ler_byte(t, 24 + i))
        i = i + 1
    __gravar_byte(buf, comp, 10)
    __escrever_stdout_arm64(buf, comp + 1)
    LIBERTAR_MEMÓRIA(buf)

FUNÇÃO __ler_stdin_arm64(PONTEIRO buf, INTEIRO_64 max_tam) -> INTEIRO_64:
    INTEIRO_64 lidos = 0
    MONTADOR_INÍCIO:
        MOVER_VALOR(REGISTO_X8_64, 63)
        MOVER_VALOR(REGISTO_X0_64, 0)
        CARREGAR_MEMÓRIA(REGISTO_X1_64, [PONTEIRO_BASE - 8])
        CARREGAR_MEMÓRIA(REGISTO_X2_64, [PONTEIRO_BASE - 16])
        CHAMADA_SISTEMA()
        GUARDAR_MEMÓRIA([PONTEIRO_BASE - 24], REGISTO_X0_64)
    MONTADOR_FIM
    DEVOLVER lidos

FUNÇÃO __ler_linha() -> PONTEIRO:
    PONTEIRO buf = ALOCAR_MEMÓRIA(1024)
    SE buf == 0:
        DEVOLVER 0
    PONTEIRO ch_buf = ALOCAR_MEMÓRIA(8)
    SE ch_buf == 0:
        LIBERTAR_MEMÓRIA(buf)
        DEVOLVER 0
    INTEIRO_64 n = 0
    ENQUANTO n < 1024:
        INTEIRO_64 r = __ler_stdin_arm64(ch_buf, 1)
        SE r <= 0:
            QUEBRAR
        INTEIRO_64 b = __ler_byte(ch_buf, 0)
        SE b == 10:
            QUEBRAR
        SE b != 13:
            __gravar_byte(buf, n, b)
            n = n + 1
    LIBERTAR_MEMÓRIA(ch_buf)
    PONTEIRO res = ALOCAR_MEMÓRIA(24 + n)
    SE res == 0:
        LIBERTAR_MEMÓRIA(buf)
        DEVOLVER 0
    res[0] = 1
    res[1] = 1
    res[2] = n
    INTEIRO_64 i = 0
    ENQUANTO i < n:
        __gravar_byte(res, 24 + i, __ler_byte(buf, i))
        i = i + 1
    LIBERTAR_MEMÓRIA(buf)
    DEVOLVER res
""".strip()


_RUNTIME_IO_LINUX_RISCV64_N2 = """
FUNÇÃO __escrever_stdout_riscv64(PONTEIRO buf, INTEIRO_64 tam) -> VAZIO:
    MONTADOR_INÍCIO:
        MOVER_VALOR(REGISTO_X17_64, 64)
        MOVER_VALOR(REGISTO_X10_64, 1)
        CARREGAR_MEMÓRIA(REGISTO_X11_64, [PONTEIRO_BASE - 8])
        CARREGAR_MEMÓRIA(REGISTO_X12_64, [PONTEIRO_BASE - 16])
        CHAMADA_SISTEMA()
    MONTADOR_FIM

FUNÇÃO __escrever(PONTEIRO t) -> VAZIO:
    SE t == 0:
        DEVOLVER
    INTEIRO_64 comp = t[2]
    PONTEIRO buf = ALOCAR_MEMÓRIA(comp + 8)
    SE buf == 0:
        DEVOLVER
    INTEIRO_64 i = 0
    ENQUANTO i < comp:
        __gravar_byte(buf, i, __ler_byte(t, 24 + i))
        i = i + 1
    __escrever_stdout_riscv64(buf, comp)
    LIBERTAR_MEMÓRIA(buf)

FUNÇÃO __escrever_linha(PONTEIRO t) -> VAZIO:
    SE t == 0:
        DEVOLVER
    INTEIRO_64 comp = t[2]
    PONTEIRO buf = ALOCAR_MEMÓRIA(comp + 8)
    SE buf == 0:
        DEVOLVER
    INTEIRO_64 i = 0
    ENQUANTO i < comp:
        __gravar_byte(buf, i, __ler_byte(t, 24 + i))
        i = i + 1
    __gravar_byte(buf, comp, 10)
    __escrever_stdout_riscv64(buf, comp + 1)
    LIBERTAR_MEMÓRIA(buf)

FUNÇÃO __ler_stdin_riscv64(PONTEIRO buf, INTEIRO_64 max_tam) -> INTEIRO_64:
    INTEIRO_64 lidos = 0
    MONTADOR_INÍCIO:
        MOVER_VALOR(REGISTO_X17_64, 63)
        MOVER_VALOR(REGISTO_X10_64, 0)
        CARREGAR_MEMÓRIA(REGISTO_X11_64, [PONTEIRO_BASE - 8])
        CARREGAR_MEMÓRIA(REGISTO_X12_64, [PONTEIRO_BASE - 16])
        CHAMADA_SISTEMA()
        GUARDAR_MEMÓRIA([PONTEIRO_BASE - 24], REGISTO_X10_64)
    MONTADOR_FIM
    DEVOLVER lidos

FUNÇÃO __ler_linha() -> PONTEIRO:
    PONTEIRO buf = ALOCAR_MEMÓRIA(1024)
    SE buf == 0:
        DEVOLVER 0
    PONTEIRO ch_buf = ALOCAR_MEMÓRIA(8)
    SE ch_buf == 0:
        LIBERTAR_MEMÓRIA(buf)
        DEVOLVER 0
    INTEIRO_64 n = 0
    ENQUANTO n < 1024:
        INTEIRO_64 r = __ler_stdin_riscv64(ch_buf, 1)
        SE r <= 0:
            QUEBRAR
        INTEIRO_64 b = __ler_byte(ch_buf, 0)
        SE b == 10:
            QUEBRAR
        SE b != 13:
            __gravar_byte(buf, n, b)
            n = n + 1
    LIBERTAR_MEMÓRIA(ch_buf)
    PONTEIRO res = ALOCAR_MEMÓRIA(24 + n)
    SE res == 0:
        LIBERTAR_MEMÓRIA(buf)
        DEVOLVER 0
    res[0] = 1
    res[1] = 1
    res[2] = n
    INTEIRO_64 i = 0
    ENQUANTO i < n:
        __gravar_byte(res, 24 + i, __ler_byte(buf, i))
        i = i + 1
    LIBERTAR_MEMÓRIA(buf)
    DEVOLVER res
""".strip()


_RUNTIME_IO_MACHO_N2 = """
FUNÇÃO __escrever_stdout_macho(PONTEIRO buf, INTEIRO_64 tam) -> VAZIO:
    MONTADOR_INÍCIO("x86_64"):
        MOVER_VALOR(ACUMULADOR, 0x2000004)
        MOVER_VALOR(ÍNDICE_DESTINO, 1)
        CARREGAR_MEMÓRIA(ÍNDICE_ORIGEM, [PONTEIRO_BASE - 8])
        CARREGAR_MEMÓRIA(DADOS, [PONTEIRO_BASE - 16])
        CHAMADA_SISTEMA()
    MONTADOR_FIM
    MONTADOR_INÍCIO("arm64"):
        MOVER_VALOR(REGISTO_X16_64, 4)
        MOVER_VALOR(REGISTO_X0_64, 1)
        CARREGAR_MEMÓRIA(REGISTO_X1_64, [PONTEIRO_BASE - 8])
        CARREGAR_MEMÓRIA(REGISTO_X2_64, [PONTEIRO_BASE - 16])
        CHAMADA_SISTEMA()
    MONTADOR_FIM

FUNÇÃO __escrever(PONTEIRO t) -> VAZIO:
    SE t == 0:
        DEVOLVER
    INTEIRO_64 comp = t[2]
    PONTEIRO buf = ALOCAR_MEMÓRIA(comp + 8)
    SE buf == 0:
        DEVOLVER
    INTEIRO_64 i = 0
    ENQUANTO i < comp:
        __gravar_byte(buf, i, __ler_byte(t, 24 + i))
        i = i + 1
    __escrever_stdout_macho(buf, comp)
    LIBERTAR_MEMÓRIA(buf)

FUNÇÃO __escrever_linha(PONTEIRO t) -> VAZIO:
    SE t == 0:
        DEVOLVER
    INTEIRO_64 comp = t[2]
    PONTEIRO buf = ALOCAR_MEMÓRIA(comp + 8)
    SE buf == 0:
        DEVOLVER
    INTEIRO_64 i = 0
    ENQUANTO i < comp:
        __gravar_byte(buf, i, __ler_byte(t, 24 + i))
        i = i + 1
    __gravar_byte(buf, comp, 10)
    __escrever_stdout_macho(buf, comp + 1)
    LIBERTAR_MEMÓRIA(buf)

FUNÇÃO __ler_stdin_macho(PONTEIRO buf, INTEIRO_64 max_tam) -> INTEIRO_64:
    INTEIRO_64 lidos = 0
    MONTADOR_INÍCIO("x86_64"):
        MOVER_VALOR(ACUMULADOR, 0x2000003)
        MOVER_VALOR(ÍNDICE_DESTINO, 0)
        CARREGAR_MEMÓRIA(ÍNDICE_ORIGEM, [PONTEIRO_BASE - 8])
        CARREGAR_MEMÓRIA(DADOS, [PONTEIRO_BASE - 16])
        CHAMADA_SISTEMA()
        GUARDAR_MEMÓRIA([PONTEIRO_BASE - 24], ACUMULADOR)
    MONTADOR_FIM
    MONTADOR_INÍCIO("arm64"):
        MOVER_VALOR(REGISTO_X16_64, 3)
        MOVER_VALOR(REGISTO_X0_64, 0)
        CARREGAR_MEMÓRIA(REGISTO_X1_64, [PONTEIRO_BASE - 8])
        CARREGAR_MEMÓRIA(REGISTO_X2_64, [PONTEIRO_BASE - 16])
        CHAMADA_SISTEMA()
        GUARDAR_MEMÓRIA([PONTEIRO_BASE - 24], REGISTO_X0_64)
    MONTADOR_FIM
    DEVOLVER lidos

FUNÇÃO __ler_linha() -> PONTEIRO:
    PONTEIRO buf = ALOCAR_MEMÓRIA(1024)
    SE buf == 0:
        DEVOLVER 0
    PONTEIRO ch_buf = ALOCAR_MEMÓRIA(8)
    SE ch_buf == 0:
        LIBERTAR_MEMÓRIA(buf)
        DEVOLVER 0
    INTEIRO_64 n = 0
    ENQUANTO n < 1024:
        INTEIRO_64 r = __ler_stdin_macho(ch_buf, 1)
        SE r <= 0:
            QUEBRAR
        INTEIRO_64 b = __ler_byte(ch_buf, 0)
        SE b == 10:
            QUEBRAR
        SE b != 13:
            __gravar_byte(buf, n, b)
            n = n + 1
    LIBERTAR_MEMÓRIA(ch_buf)
    PONTEIRO res = ALOCAR_MEMÓRIA(24 + n)
    SE res == 0:
        LIBERTAR_MEMÓRIA(buf)
        DEVOLVER 0
    res[0] = 1
    res[1] = 1
    res[2] = n
    INTEIRO_64 i = 0
    ENQUANTO i < n:
        __gravar_byte(res, 24 + i, __ler_byte(buf, i))
        i = i + 1
    LIBERTAR_MEMÓRIA(buf)
    DEVOLVER res
""".strip()
