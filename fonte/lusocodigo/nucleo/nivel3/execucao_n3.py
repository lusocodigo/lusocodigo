"""Biblioteca de execução em Nível 2 para o Nível 3.

Este módulo contém os blocos de código-fonte Nível 2 incorporados pelo
tradutor nos programas Nível 3 para assegurar:
- gestão automática de memória por contagem automática de referências;
- manipulação de cadeias de texto em formato universal, listas
  dinâmicas e dicionários na memória dinâmica;
- conversão de inteiros e decimais para texto e operações matemáticas básicas;
- entrada e saída na consola específica de cada sistema operativo.

Disposição em memória dos objetos geridos por contagem automática de referências (palavras de 64 dígitos binários):
- ``obj[0]``: contagem de referências fortes ativa (destrói o conteúdo ao atingir 0);
- ``obj[1]``: nos 32 dígitos binários inferiores, a etiqueta de tipo (``1`` = ``texto``, ``2`` = ``lista``,
  ``3`` = ``dicionário``, ``4`` = ``lista[Tipo]`` com elementos geridos por contagem automática de referências,
  ``>= 100`` = ``estrutura`` definida pelo utilizador); nos 32 dígitos binários superiores,
  a contagem de referências ``fraco`` (a memória do bloco só é libertada quando fortes e fracas chegam a 0);
- ``obj[2]``: comprimento (em octetos no ``texto``; número de elementos nas coleções);
- ``obj[3]``: capacidade reservada (em ``lista`` e ``dicionário``) ou início dos
  octetos de texto a partir do deslocamento 24;
- ``obj[4]``: ponteiro para a área de dados (``lista``) ou tabela de entradas
  (``dicionário``).
"""

from __future__ import annotations

# Núcleo da biblioteca de execução e da biblioteca padrão:
# - __arc_reter / __contagem_referencias: incrementam e consultam obj[0] na
#   contagem automática de referências.
# - __ler_ponteiro / __ler_decimal / __ler_byte / __gravar_byte: leituras e escritas
#   portáteis em memória dinâmica para arquiteturas de 64 dígitos binários (x86-64, ARM64 e RISC-V 64).
# - __comprimento, __comprimento_octetos, __caractere_em, __concatenar, __textos_iguais:
#   operações sobre textos codificados em formato universal.
# - __lista_*: vetor dinâmico com duplicação automática da capacidade quando esgotada.
# - __dic_*: tabela associativa com entradas de 32 octetos
#   [tipo_chave (0=inteiro, 1=texto), chave_ou_ponteiro, código de dispersão, valor],
#   retendo e libertando chaves de tipo 'texto' através de contagem automática de referências.
# - __maximo, __minimo, __valor_absoluto e __inteiro_para_texto.
_RUNTIME_ARC_E_STDLIB_N2 = """
função __arc_reter(ponteiro obj) devolve ponteiro:
    se obj diferente 0:
        obj[0] = obj[0] + 1
    devolver obj

função __arc_reter_fraco(ponteiro obj) devolve ponteiro:
    se obj diferente 0:
        inteiro_64 passo = 1 deslocar_esquerda 32
        obj[1] = obj[1] + passo
    devolver obj

função __arc_libertar_fraco(ponteiro obj) devolve vazio:
    se obj diferente 0:
        inteiro_64 passo = 1 deslocar_esquerda 32
        inteiro_64 fracas = obj[1] deslocar_direita 32
        se fracas maior_que 0:
            obj[1] = obj[1] - passo
            fracas = fracas - 1
        se obj[0] menor_ou_igual 0 e fracas igual 0:
            libertar_memória(obj)

função __arc_ler_fraco(ponteiro obj) devolve ponteiro:
    se obj diferente 0:
        se obj[0] maior_que 0:
            devolver obj
    devolver 0

função __ler_ponteiro(ponteiro obj, inteiro_64 idx) devolve ponteiro:
    ponteiro res = 0
    montador_início:
        carregar_memória [ponteiro_base - 8] para contador
        carregar_memória [ponteiro_base - 16] para dados
        mover_valor 8 para acumulador
        multiplicar acumulador com dados
        somar dados em contador
        carregar_memória [contador] para acumulador
        guardar_memória acumulador em [ponteiro_base - 24]
    montador_fim
    devolver res

função __ler_decimal(ponteiro obj, inteiro_64 idx) devolve decimal:
    decimal res = 0.0
    montador_início:
        carregar_memória [ponteiro_base - 8] para contador
        carregar_memória [ponteiro_base - 16] para dados
        mover_valor 8 para acumulador
        multiplicar acumulador com dados
        somar dados em contador
        carregar_memória [contador] para acumulador
        guardar_memória acumulador em [ponteiro_base - 24]
    montador_fim
    devolver res

função __ler_byte(ponteiro buf, inteiro_64 idx) devolve inteiro_64:
    inteiro_64 res = 0
    montador_início x86_64:
        carregar_memória [ponteiro_base - 8] para contador
        carregar_memória [ponteiro_base - 16] para dados
        somar dados em contador
        carregar_octeto_sem_sinal [contador] para acumulador
        guardar_memória acumulador em [ponteiro_base - 24]
    montador_fim
    montador_início arm64:
        carregar_memória [ponteiro_base - 8] para contador
        carregar_memória [ponteiro_base - 16] para dados
        somar dados em contador
        carregar_octeto_sem_sinal [contador] para acumulador
        guardar_memória acumulador em [ponteiro_base - 24]
    montador_fim
    montador_início riscv64:
        carregar_memória [ponteiro_base - 8] para contador
        carregar_memória [ponteiro_base - 16] para dados
        somar dados em contador
        mover_valor 7 para acumulador
        e_lógico contador com acumulador
        mover_valor -8 para índice_origem
        e_lógico índice_origem com contador
        carregar_memória [contador] para dados
    __ler_byte_rv_loop:
        saltar_se_igual acumulador, registo_geral_0_64, __ler_byte_rv_fim
        deslocar_direita_lógico 8 para dados
        somar -1 em acumulador
        saltar __ler_byte_rv_loop
    __ler_byte_rv_fim:
        mover_valor 255 para acumulador
        e_lógico acumulador com dados
        guardar_memória dados em [ponteiro_base - 24]
    montador_fim
    devolver res

função __gravar_byte(ponteiro buf, inteiro_64 idx, inteiro_64 valor) devolve vazio:
    montador_início x86_64:
        carregar_memória [ponteiro_base - 8] para contador
        carregar_memória [ponteiro_base - 16] para dados
        somar dados em contador
        carregar_memória [ponteiro_base - 24] para acumulador
        guardar_octeto acumulador em [contador]
    montador_fim
    montador_início arm64:
        carregar_memória [ponteiro_base - 8] para contador
        carregar_memória [ponteiro_base - 16] para dados
        somar dados em contador
        carregar_memória [ponteiro_base - 24] para acumulador
        guardar_octeto acumulador em [contador]
    montador_fim
    montador_início riscv64:
        carregar_memória [ponteiro_base - 24] para índice_destino
        mover_valor 255 para acumulador
        e_lógico acumulador com índice_destino
        mover_valor 255 para índice_origem
        carregar_memória [ponteiro_base - 8] para contador
        carregar_memória [ponteiro_base - 16] para dados
        somar dados em contador
        mover_valor 7 para acumulador
        e_lógico contador com acumulador
        mover_valor -8 para dados
        e_lógico dados com contador
        carregar_memória [contador] para dados
    __gravar_byte_rv_loop:
        saltar_se_igual acumulador, registo_geral_0_64, __gravar_byte_rv_fim
        deslocar_esquerda 8 para índice_origem
        deslocar_esquerda 8 para índice_destino
        somar -1 em acumulador
        saltar __gravar_byte_rv_loop
    __gravar_byte_rv_fim:
        mover_valor -1 para acumulador
        ou_exclusivo acumulador com índice_origem
        e_lógico índice_origem com dados
        ou_lógico índice_destino com dados
        guardar_memória dados em [contador]
    montador_fim

função __contagem_referencias(ponteiro obj) devolve inteiro_64:
    se obj igual 0:
        devolver 0
    devolver obj[0]

função __comprimento(ponteiro obj) devolve inteiro_64:
    se obj igual 0:
        devolver 0
    inteiro_64 passo = 1 deslocar_esquerda 32
    inteiro_64 mascara_tipo = passo - 1
    inteiro_64 tipo_obj = obj[1] e_bit mascara_tipo
    se tipo_obj igual 1:
        inteiro_64 nbytes = obj[2]
        inteiro_64 chars = 0
        inteiro_64 i = 0
        enquanto i menor_que nbytes:
            inteiro_64 b = __ler_byte(obj, 24 + i)
            se b menor_que 128 ou b maior_ou_igual 192:
                chars = chars + 1
            i = i + 1
        devolver chars
    devolver obj[2]

função __comprimento_octetos(ponteiro t) devolve inteiro_64:
    se t igual 0:
        devolver 0
    devolver t[2]

função __caractere_em(ponteiro t, inteiro_64 idx) devolve caractere:
    se t igual 0 ou idx menor_que 0:
        devolver 0
    inteiro_64 nbytes = t[2]
    inteiro_64 pos = 0
    inteiro_64 atual = 0
    enquanto pos menor_que nbytes:
        inteiro_64 b = __ler_byte(t, 24 + pos)
        se b menor_que 128 ou b maior_ou_igual 192:
            se atual igual idx:
                se b menor_que 128:
                    devolver b
                se b menor_que 224 e pos + 1 menor_que nbytes:
                    inteiro_64 b1 = __ler_byte(t, 24 + pos + 1)
                    devolver ((b e_bit 31) deslocar_esquerda 6) ou_bit (b1 e_bit 63)
                se b menor_que 240 e pos + 2 menor_que nbytes:
                    inteiro_64 b1 = __ler_byte(t, 24 + pos + 1)
                    inteiro_64 b2 = __ler_byte(t, 24 + pos + 2)
                    devolver ((b e_bit 15) deslocar_esquerda 12) ou_bit ((b1 e_bit 63) deslocar_esquerda 6) ou_bit (b2 e_bit 63)
                se pos + 3 menor_que nbytes:
                    inteiro_64 b1 = __ler_byte(t, 24 + pos + 1)
                    inteiro_64 b2 = __ler_byte(t, 24 + pos + 2)
                    inteiro_64 b3 = __ler_byte(t, 24 + pos + 3)
                    devolver ((b e_bit 7) deslocar_esquerda 18) ou_bit ((b1 e_bit 63) deslocar_esquerda 12) ou_bit ((b2 e_bit 63) deslocar_esquerda 6) ou_bit (b3 e_bit 63)
                devolver b
            atual = atual + 1
        pos = pos + 1
    devolver 0

função __concatenar(ponteiro a, ponteiro b) devolve ponteiro:
    se a igual 0 ou b igual 0:
        devolver 0
    inteiro_64 ca = a[2]
    inteiro_64 cb = b[2]
    inteiro_64 total = ca + cb
    ponteiro res = alocar_memória(24 + total)
    se res igual 0:
        devolver 0
    res[0] = 1
    res[1] = 1
    res[2] = total
    inteiro_64 i = 0
    enquanto i menor_que ca:
        __gravar_byte(res, 24 + i, __ler_byte(a, 24 + i))
        i = i + 1
    inteiro_64 j = 0
    enquanto j menor_que cb:
        __gravar_byte(res, 24 + ca + j, __ler_byte(b, 24 + j))
        j = j + 1
    devolver res

função __textos_iguais(ponteiro a, ponteiro b) devolve inteiro_64:
    se a igual 0 ou b igual 0:
        devolver a igual b
    inteiro_64 ca = a[2]
    inteiro_64 cb = b[2]
    se ca diferente cb:
        devolver 0
    inteiro_64 i = 0
    enquanto i menor_que ca:
        se __ler_byte(a, 24 + i) diferente __ler_byte(b, 24 + i):
            devolver 0
        i = i + 1
    devolver 1

função __hash_texto(ponteiro t) devolve inteiro_64:
    se t igual 0:
        devolver 0
    inteiro_64 h = 5381
    inteiro_64 comp = t[2]
    inteiro_64 i = 0
    enquanto i menor_que comp:
        h = h * 33 + __ler_byte(t, 24 + i)
        i = i + 1
    devolver h

função __lista_nova(inteiro_64 cap) devolve ponteiro:
    se cap menor_que 8:
        cap = 8
    ponteiro lst = alocar_memória(40)
    se lst igual 0:
        devolver 0
    ponteiro dados = alocar_memória(cap * 8)
    se dados igual 0:
        libertar_memória(lst)
        devolver 0
    lst[0] = 1
    lst[1] = 2
    lst[2] = 0
    lst[3] = cap
    lst[4] = dados
    devolver lst

função __lista_adicionar(ponteiro lst, inteiro_64 val) devolve vazio:
    se lst igual 0:
        devolver
    inteiro_64 comp = lst[2]
    inteiro_64 cap = lst[3]
    ponteiro dados = __ler_ponteiro(lst, 4)
    se comp maior_ou_igual cap:
        inteiro_64 nova_cap = cap * 2
        ponteiro novos = alocar_memória(nova_cap * 8)
        se novos igual 0:
            devolver
        inteiro_64 i = 0
        enquanto i menor_que comp:
            novos[i] = dados[i]
            i = i + 1
        libertar_memória(dados)
        lst[3] = nova_cap
        lst[4] = novos
        dados = novos
    dados[comp] = val
    lst[2] = comp + 1

função __lista_obter(ponteiro lst, inteiro_64 i) devolve inteiro_64:
    se lst igual 0:
        devolver 0
    se i menor_que 0 ou i maior_ou_igual lst[2]:
        devolver 0
    ponteiro dados = __ler_ponteiro(lst, 4)
    devolver dados[i]

função __lista_definir(ponteiro lst, inteiro_64 i, inteiro_64 val) devolve vazio:
    se lst igual 0:
        devolver
    se i menor_que 0 ou i maior_ou_igual lst[2]:
        devolver
    ponteiro dados = __ler_ponteiro(lst, 4)
    dados[i] = val

função __lista_remover_ultimo(ponteiro lst) devolve inteiro_64:
    se lst igual 0:
        devolver 0
    inteiro_64 comp = lst[2]
    se comp menor_ou_igual 0:
        devolver 0
    comp = comp - 1
    lst[2] = comp
    ponteiro dados = __ler_ponteiro(lst, 4)
    devolver dados[comp]

função __lista_somar(ponteiro lst) devolve inteiro_64:
    se lst igual 0:
        devolver 0
    inteiro_64 comp = lst[2]
    ponteiro dados = __ler_ponteiro(lst, 4)
    inteiro_64 s = 0
    inteiro_64 i = 0
    enquanto i menor_que comp:
        s = s + dados[i]
        i = i + 1
    devolver s

função __lista_arc_nova(inteiro_64 cap) devolve ponteiro:
    se cap menor_que 8:
        cap = 8
    ponteiro lst = alocar_memória(40)
    se lst igual 0:
        devolver 0
    ponteiro dados = alocar_memória(cap * 8)
    se dados igual 0:
        libertar_memória(lst)
        devolver 0
    lst[0] = 1
    lst[1] = 4
    lst[2] = 0
    lst[3] = cap
    lst[4] = dados
    devolver lst

função __lista_arc_adicionar(ponteiro lst, ponteiro val) devolve vazio:
    se lst igual 0:
        devolver
    inteiro_64 comp = lst[2]
    inteiro_64 cap = lst[3]
    ponteiro dados = __ler_ponteiro(lst, 4)
    se comp maior_ou_igual cap:
        inteiro_64 nova_cap = cap * 2
        ponteiro novos = alocar_memória(nova_cap * 8)
        se novos igual 0:
            devolver
        inteiro_64 i = 0
        enquanto i menor_que comp:
            novos[i] = dados[i]
            i = i + 1
        libertar_memória(dados)
        lst[3] = nova_cap
        lst[4] = novos
        dados = novos
    ponteiro retido = __arc_reter(val)
    dados[comp] = retido
    lst[2] = comp + 1

função __lista_arc_obter(ponteiro lst, inteiro_64 i) devolve ponteiro:
    se lst igual 0:
        devolver 0
    se i menor_que 0 ou i maior_ou_igual lst[2]:
        devolver 0
    ponteiro dados = __ler_ponteiro(lst, 4)
    devolver __ler_ponteiro(dados, i)

função __lista_arc_definir(ponteiro lst, inteiro_64 i, ponteiro val) devolve vazio:
    se lst igual 0:
        devolver
    se i menor_que 0 ou i maior_ou_igual lst[2]:
        devolver
    ponteiro retido = __arc_reter(val)
    ponteiro dados = __ler_ponteiro(lst, 4)
    __arc_libertar(__ler_ponteiro(dados, i))
    dados[i] = retido

função __lista_arc_remover_ultimo(ponteiro lst) devolve ponteiro:
    se lst igual 0:
        devolver 0
    inteiro_64 comp = lst[2]
    se comp menor_ou_igual 0:
        devolver 0
    comp = comp - 1
    lst[2] = comp
    ponteiro dados = __ler_ponteiro(lst, 4)
    devolver __ler_ponteiro(dados, comp)

função __dic_novo(inteiro_64 cap) devolve ponteiro:
    se cap menor_que 8:
        cap = 8
    ponteiro d = alocar_memória(40)
    se d igual 0:
        devolver 0
    ponteiro entradas = alocar_memória(cap * 32)
    se entradas igual 0:
        libertar_memória(d)
        devolver 0
    d[0] = 1
    d[1] = 3
    d[2] = 0
    d[3] = cap
    d[4] = entradas
    devolver d

função __dic_crescer(ponteiro d) devolve ponteiro:
    se d igual 0:
        devolver 0
    inteiro_64 comp = d[2]
    inteiro_64 nova_cap = d[3] * 2
    ponteiro antigas = __ler_ponteiro(d, 4)
    ponteiro novas = alocar_memória(nova_cap * 32)
    se novas igual 0:
        devolver antigas
    inteiro_64 i = 0
    inteiro_64 total_words = comp * 4
    enquanto i menor_que total_words:
        novas[i] = antigas[i]
        i = i + 1
    libertar_memória(antigas)
    d[3] = nova_cap
    d[4] = novas
    devolver novas

função __dic_inserir_int(ponteiro d, inteiro_64 chave, inteiro_64 val) devolve vazio:
    se d igual 0:
        devolver
    inteiro_64 comp = d[2]
    ponteiro ent = __ler_ponteiro(d, 4)
    inteiro_64 i = 0
    enquanto i menor_que comp:
        inteiro_64 base = i * 4
        se ent[base] igual 0 e ent[base + 1] igual chave:
            ent[base + 3] = val
            devolver
        i = i + 1
    se comp maior_ou_igual d[3]:
        ent = __dic_crescer(d)
        se comp maior_ou_igual d[3]:
            devolver
    inteiro_64 pos = comp * 4
    ent[pos] = 0
    ent[pos + 1] = chave
    ent[pos + 2] = chave
    ent[pos + 3] = val
    d[2] = comp + 1

função __dic_obter_int(ponteiro d, inteiro_64 chave) devolve inteiro_64:
    se d igual 0:
        devolver 0
    inteiro_64 comp = d[2]
    ponteiro ent = __ler_ponteiro(d, 4)
    inteiro_64 i = 0
    enquanto i menor_que comp:
        inteiro_64 base = i * 4
        se ent[base] igual 0 e ent[base + 1] igual chave:
            devolver ent[base + 3]
        i = i + 1
    devolver 0

função __dic_contem_int(ponteiro d, inteiro_64 chave) devolve inteiro_64:
    se d igual 0:
        devolver 0
    inteiro_64 comp = d[2]
    ponteiro ent = __ler_ponteiro(d, 4)
    inteiro_64 i = 0
    enquanto i menor_que comp:
        inteiro_64 base = i * 4
        se ent[base] igual 0 e ent[base + 1] igual chave:
            devolver 1
        i = i + 1
    devolver 0

função __dic_inserir_texto(ponteiro d, ponteiro chave_t, inteiro_64 val) devolve vazio:
    se d igual 0 ou chave_t igual 0:
        devolver
    inteiro_64 h = __hash_texto(chave_t)
    inteiro_64 comp = d[2]
    ponteiro ent = __ler_ponteiro(d, 4)
    inteiro_64 i = 0
    enquanto i menor_que comp:
        inteiro_64 base = i * 4
        se ent[base] igual 1 e ent[base + 2] igual h:
            se __textos_iguais(__ler_ponteiro(ent, base + 1), chave_t):
                ent[base + 3] = val
                devolver
        i = i + 1
    se comp maior_ou_igual d[3]:
        ent = __dic_crescer(d)
        se comp maior_ou_igual d[3]:
            devolver
    inteiro_64 pos = comp * 4
    ent[pos] = 1
    ent[pos + 1] = __arc_reter(chave_t)
    ent[pos + 2] = h
    ent[pos + 3] = val
    d[2] = comp + 1

função __dic_obter_texto(ponteiro d, ponteiro chave_t) devolve inteiro_64:
    se d igual 0 ou chave_t igual 0:
        devolver 0
    inteiro_64 h = __hash_texto(chave_t)
    inteiro_64 comp = d[2]
    ponteiro ent = __ler_ponteiro(d, 4)
    inteiro_64 i = 0
    enquanto i menor_que comp:
        inteiro_64 base = i * 4
        se ent[base] igual 1 e ent[base + 2] igual h:
            se __textos_iguais(__ler_ponteiro(ent, base + 1), chave_t):
                devolver ent[base + 3]
        i = i + 1
    devolver 0

função __dic_contem_texto(ponteiro d, ponteiro chave_t) devolve inteiro_64:
    se d igual 0 ou chave_t igual 0:
        devolver 0
    inteiro_64 h = __hash_texto(chave_t)
    inteiro_64 comp = d[2]
    ponteiro ent = __ler_ponteiro(d, 4)
    inteiro_64 i = 0
    enquanto i menor_que comp:
        inteiro_64 base = i * 4
        se ent[base] igual 1 e ent[base + 2] igual h:
            se __textos_iguais(__ler_ponteiro(ent, base + 1), chave_t):
                devolver 1
        i = i + 1
    devolver 0

função __dic_destruir_entradas(ponteiro d) devolve vazio:
    se d igual 0:
        devolver
    inteiro_64 comp = d[2]
    ponteiro ent = __ler_ponteiro(d, 4)
    inteiro_64 i = 0
    enquanto i menor_que comp:
        inteiro_64 base = i * 4
        se ent[base] igual 1:
            __arc_libertar(__ler_ponteiro(ent, base + 1))
        i = i + 1
    libertar_memória(ent)

função __maximo(inteiro_64 a, inteiro_64 b) devolve inteiro_64:
    se a maior_ou_igual b:
        devolver a
    devolver b

função __minimo(inteiro_64 a, inteiro_64 b) devolve inteiro_64:
    se a menor_ou_igual b:
        devolver a
    devolver b

função __valor_absoluto(inteiro_64 x) devolve inteiro_64:
    se x menor_que 0:
        devolver -x
    devolver x

função __inteiro_para_texto(inteiro_64 n) devolve ponteiro:
    se n igual 0:
        ponteiro z = alocar_memória(25)
        se z igual 0:
            devolver 0
        z[0] = 1
        z[1] = 1
        z[2] = 1
        __gravar_byte(z, 24, 48)
        devolver z
    inteiro_64 negativo = 0
    inteiro_64 min_int = -9223372036854775807 - 1
    se n igual min_int:
        ponteiro m = alocar_memória(44)
        se m igual 0:
            devolver 0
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
        devolver m
    se n menor_que 0:
        negativo = 1
        n = -n
    ponteiro tmp = alocar_memória(32)
    se tmp igual 0:
        devolver 0
    inteiro_64 qtd = 0
    enquanto n maior_que 0:
        inteiro_64 dig = n resto 10
        __gravar_byte(tmp, qtd, 48 + dig)
        qtd = qtd + 1
        n = n / 10
    inteiro_64 total = qtd + negativo
    ponteiro res = alocar_memória(24 + total)
    se res igual 0:
        libertar_memória(tmp)
        devolver 0
    res[0] = 1
    res[1] = 1
    res[2] = total
    inteiro_64 pos = 0
    se negativo:
        __gravar_byte(res, 24, 45)
        pos = 1
    inteiro_64 i = 0
    enquanto i menor_que qtd:
        __gravar_byte(res, 24 + pos + i, __ler_byte(tmp, qtd - 1 - i))
        i = i + 1
    libertar_memória(tmp)
    devolver res
""".strip()


# Conversão de números decimais para texto: trata valores especiais como não
# numérico (NaN) e infinito (+Inf / -Inf), usa notação científica para magnitudes
# extremas e arredonda a parte fracionária até quatro casas decimais.
_RUNTIME_DECIMAL_N2 = """
função __decimal_para_texto(decimal x) devolve ponteiro:
    se x diferente x:
        ponteiro t_nan = alocar_memória(27)
        se t_nan igual 0:
            devolver 0
        t_nan[0] = 1
        t_nan[1] = 1
        t_nan[2] = 3
        __gravar_byte(t_nan, 24, 78)
        __gravar_byte(t_nan, 25, 97)
        __gravar_byte(t_nan, 26, 78)
        devolver t_nan
    decimal z = 0.0
    decimal pinf = 1.0 / z
    decimal ninf = -1.0 / z
    se x igual pinf:
        ponteiro t_pinf = alocar_memória(28)
        se t_pinf igual 0:
            devolver 0
        t_pinf[0] = 1
        t_pinf[1] = 1
        t_pinf[2] = 4
        __gravar_byte(t_pinf, 24, 43)
        __gravar_byte(t_pinf, 25, 73)
        __gravar_byte(t_pinf, 26, 110)
        __gravar_byte(t_pinf, 27, 102)
        devolver t_pinf
    se x igual ninf:
        ponteiro t_ninf = alocar_memória(28)
        se t_ninf igual 0:
            devolver 0
        t_ninf[0] = 1
        t_ninf[1] = 1
        t_ninf[2] = 4
        __gravar_byte(t_ninf, 24, 45)
        __gravar_byte(t_ninf, 25, 73)
        __gravar_byte(t_ninf, 26, 110)
        __gravar_byte(t_ninf, 27, 102)
        devolver t_ninf
    inteiro_64 neg = 0
    se x menor_que 0.0:
        neg = 1
        x = -x
    inteiro_64 exp = 0
    se x maior_ou_igual 1000000000000000.0:
        enquanto x maior_ou_igual 10.0:
            x = x / 10.0
            exp = exp + 1
    se_não_se x maior_que 0.0 e x menor_que 0.0001:
        enquanto x menor_que 1.0:
            x = x * 10.0
            exp = exp - 1
    inteiro_64 p_int = para_inteiro(x)
    decimal parte_frac = x - para_decimal(p_int)
    inteiro_64 frac = para_inteiro(parte_frac * 10000.0 + 0.5)
    se frac maior_ou_igual 10000:
        p_int = p_int + 1
        frac = frac - 10000
    se exp diferente 0 e p_int maior_ou_igual 10:
        p_int = 1
        frac = 0
        exp = exp + 1
    ponteiro t_int = __inteiro_para_texto(p_int)
    se t_int igual 0:
        devolver 0
    inteiro_64 c_int = t_int[2]
    ponteiro buf_f = alocar_memória(8)
    se buf_f igual 0:
        libertar_memória(t_int)
        devolver 0
    inteiro_64 d3 = frac resto 10
    frac = frac / 10
    inteiro_64 d2 = frac resto 10
    frac = frac / 10
    inteiro_64 d1 = frac resto 10
    inteiro_64 d0 = frac / 10
    __gravar_byte(buf_f, 0, 48 + d0)
    __gravar_byte(buf_f, 1, 48 + d1)
    __gravar_byte(buf_f, 2, 48 + d2)
    __gravar_byte(buf_f, 3, 48 + d3)
    inteiro_64 c_frac = 4
    enquanto c_frac maior_que 1 e __ler_byte(buf_f, c_frac - 1) igual 48:
        c_frac = c_frac - 1
    ponteiro t_exp = 0
    inteiro_64 c_exp = 0
    inteiro_64 extra_exp = 0
    inteiro_64 exp_abs = exp
    se exp menor_que 0:
        exp_abs = -exp
    se exp diferente 0:
        t_exp = __inteiro_para_texto(exp_abs)
        se t_exp igual 0:
            libertar_memória(t_int)
            libertar_memória(buf_f)
            devolver 0
        c_exp = t_exp[2]
        extra_exp = 2 + c_exp
    inteiro_64 total = neg + c_int + 1 + c_frac + extra_exp
    ponteiro res = alocar_memória(24 + total)
    se res igual 0:
        libertar_memória(t_int)
        libertar_memória(buf_f)
        se t_exp diferente 0:
            libertar_memória(t_exp)
        devolver 0
    res[0] = 1
    res[1] = 1
    res[2] = total
    inteiro_64 k = 0
    se neg:
        __gravar_byte(res, 24, 45)
        k = 1
    inteiro_64 i = 0
    enquanto i menor_que c_int:
        __gravar_byte(res, 24 + k, __ler_byte(t_int, 24 + i))
        k = k + 1
        i = i + 1
    __gravar_byte(res, 24 + k, 46)
    k = k + 1
    i = 0
    enquanto i menor_que c_frac:
        __gravar_byte(res, 24 + k, __ler_byte(buf_f, i))
        k = k + 1
        i = i + 1
    se exp diferente 0:
        __gravar_byte(res, 24 + k, 101)
        se exp maior_que 0:
            __gravar_byte(res, 25 + k, 43)
        se_não:
            __gravar_byte(res, 25 + k, 45)
        k = k + 2
        i = 0
        enquanto i menor_que c_exp:
            __gravar_byte(res, 24 + k, __ler_byte(t_exp, 24 + i))
            k = k + 1
            i = i + 1
        libertar_memória(t_exp)
    libertar_memória(t_int)
    libertar_memória(buf_f)
    devolver res
""".strip()


# Entrada e saída para Windows no formato executável do Windows:
# invoca funções do sistema Windows (GetStdHandle, WriteFile e ReadFile) através dos endereços fixos da
# tabela de endereços de importação, alinhando a pilha de execução
# a 16 octetos segundo a convenção de chamada do sistema.
_RUNTIME_IO_WINDOWS_PE_N2 = """
função __escrever_stdout_pe(ponteiro buf, inteiro_64 tam) devolve vazio:
    inteiro_64 rsp_salvo = 0
    montador_início:
        guardar_memória ponteiro_pilha em [ponteiro_base - 24]
        subtrair 80 de ponteiro_pilha
        e_lógico -16 com ponteiro_pilha
        mover_valor -11 para argumento_1
        mover_valor 5368713256 para acumulador
        carregar_memória [acumulador] para acumulador
        chamar_endereço acumulador
        mover_registo acumulador para argumento_1
        carregar_memória [ponteiro_base - 8] para argumento_2
        carregar_memória [ponteiro_base - 16] para argumento_3
        mover_registo ponteiro_pilha para argumento_4
        somar 48 em argumento_4
        mover_valor 0 para acumulador
        guardar_memória acumulador em [ponteiro_pilha + 32]
        mover_valor 5368713264 para acumulador
        carregar_memória [acumulador] para acumulador
        chamar_endereço acumulador
        carregar_memória [ponteiro_base - 24] para ponteiro_pilha
    montador_fim

função __escrever(ponteiro t) devolve vazio:
    se t igual 0:
        devolver
    inteiro_64 comp = t[2]
    ponteiro buf = alocar_memória(comp + 8)
    se buf igual 0:
        devolver
    inteiro_64 i = 0
    enquanto i menor_que comp:
        __gravar_byte(buf, i, __ler_byte(t, 24 + i))
        i = i + 1
    __escrever_stdout_pe(buf, comp)
    libertar_memória(buf)

função __escrever_linha(ponteiro t) devolve vazio:
    se t igual 0:
        devolver
    inteiro_64 comp = t[2]
    ponteiro buf = alocar_memória(comp + 8)
    se buf igual 0:
        devolver
    inteiro_64 i = 0
    enquanto i menor_que comp:
        __gravar_byte(buf, i, __ler_byte(t, 24 + i))
        i = i + 1
    __gravar_byte(buf, comp, 10)
    __escrever_stdout_pe(buf, comp + 1)
    libertar_memória(buf)

função __ler_stdin_pe(ponteiro buf, inteiro_64 max_tam) devolve inteiro_64:
    inteiro_64 rsp_salvo = 0
    inteiro_64 lidos = 0
    montador_início:
        guardar_memória ponteiro_pilha em [ponteiro_base - 24]
        subtrair 80 de ponteiro_pilha
        e_lógico -16 com ponteiro_pilha
        mover_valor -10 para argumento_1
        mover_valor 5368713256 para acumulador
        carregar_memória [acumulador] para acumulador
        chamar_endereço acumulador
        mover_registo acumulador para argumento_1
        mover_valor 0 para acumulador
        guardar_memória acumulador em [ponteiro_pilha + 48]
        guardar_memória acumulador em [ponteiro_pilha + 32]
        carregar_memória [ponteiro_base - 8] para argumento_2
        carregar_memória [ponteiro_base - 16] para argumento_3
        mover_registo ponteiro_pilha para argumento_4
        somar 48 em argumento_4
        mover_valor 5368713280 para acumulador
        carregar_memória [acumulador] para acumulador
        chamar_endereço acumulador
        carregar_memória [ponteiro_pilha + 48] para acumulador
        guardar_memória acumulador em [ponteiro_base - 32]
        carregar_memória [ponteiro_base - 24] para ponteiro_pilha
    montador_fim
    devolver lidos

função __ler_linha devolve ponteiro:
    ponteiro buf = alocar_memória(1024)
    se buf igual 0:
        devolver 0
    ponteiro ch_buf = alocar_memória(8)
    se ch_buf igual 0:
        libertar_memória(buf)
        devolver 0
    inteiro_64 n = 0
    enquanto n menor_que 1024:
        inteiro_64 r = __ler_stdin_pe(ch_buf, 1)
        se r menor_ou_igual 0:
            quebrar
        inteiro_64 b = __ler_byte(ch_buf, 0)
        se b igual 10:
            quebrar
        se b diferente 13:
            __gravar_byte(buf, n, b)
            n = n + 1
    libertar_memória(ch_buf)
    ponteiro res = alocar_memória(24 + n)
    se res igual 0:
        libertar_memória(buf)
        devolver 0
    res[0] = 1
    res[1] = 1
    res[2] = n
    inteiro_64 i = 0
    enquanto i menor_que n:
        __gravar_byte(res, 24 + i, __ler_byte(buf, i))
        i = i + 1
    libertar_memória(buf)
    devolver res
""".strip()

# Entrada e saída para Linux em arquitetura de 64 dígitos binários (x86-64) usando
# chamadas ao sistema operativo diretas de escrita (1) e leitura (0).
_RUNTIME_IO_LINUX_X86_64_N2 = """
função __escrever_stdout_linux_x64(ponteiro buf, inteiro_64 tam) devolve vazio:
    montador_início:
        mover_valor 1 para acumulador
        mover_valor 1 para índice_destino
        carregar_memória [ponteiro_base - 8] para índice_origem
        carregar_memória [ponteiro_base - 16] para dados
        chamada_sistema
    montador_fim

função __escrever(ponteiro t) devolve vazio:
    se t igual 0:
        devolver
    inteiro_64 comp = t[2]
    ponteiro buf = alocar_memória(comp + 8)
    se buf igual 0:
        devolver
    inteiro_64 i = 0
    enquanto i menor_que comp:
        __gravar_byte(buf, i, __ler_byte(t, 24 + i))
        i = i + 1
    __escrever_stdout_linux_x64(buf, comp)
    libertar_memória(buf)

função __escrever_linha(ponteiro t) devolve vazio:
    se t igual 0:
        devolver
    inteiro_64 comp = t[2]
    ponteiro buf = alocar_memória(comp + 8)
    se buf igual 0:
        devolver
    inteiro_64 i = 0
    enquanto i menor_que comp:
        __gravar_byte(buf, i, __ler_byte(t, 24 + i))
        i = i + 1
    __gravar_byte(buf, comp, 10)
    __escrever_stdout_linux_x64(buf, comp + 1)
    libertar_memória(buf)

função __ler_stdin_linux_x64(ponteiro buf, inteiro_64 max_tam) devolve inteiro_64:
    inteiro_64 lidos = 0
    montador_início:
        mover_valor 0 para acumulador
        mover_valor 0 para índice_destino
        carregar_memória [ponteiro_base - 8] para índice_origem
        carregar_memória [ponteiro_base - 16] para dados
        chamada_sistema
        guardar_memória acumulador em [ponteiro_base - 24]
    montador_fim
    devolver lidos

função __ler_linha devolve ponteiro:
    ponteiro buf = alocar_memória(1024)
    se buf igual 0:
        devolver 0
    ponteiro ch_buf = alocar_memória(8)
    se ch_buf igual 0:
        libertar_memória(buf)
        devolver 0
    inteiro_64 n = 0
    enquanto n menor_que 1024:
        inteiro_64 r = __ler_stdin_linux_x64(ch_buf, 1)
        se r menor_ou_igual 0:
            quebrar
        inteiro_64 b = __ler_byte(ch_buf, 0)
        se b igual 10:
            quebrar
        se b diferente 13:
            __gravar_byte(buf, n, b)
            n = n + 1
    libertar_memória(ch_buf)
    ponteiro res = alocar_memória(24 + n)
    se res igual 0:
        libertar_memória(buf)
        devolver 0
    res[0] = 1
    res[1] = 1
    res[2] = n
    inteiro_64 i = 0
    enquanto i menor_que n:
        __gravar_byte(res, 24 + i, __ler_byte(buf, i))
        i = i + 1
    libertar_memória(buf)
    devolver res
""".strip()

# Entrada e saída para Linux em arquitetura ARM de 64 dígitos binários (ARM64) usando
# chamadas ao sistema operativo de escrita (64) e leitura (63).
_RUNTIME_IO_LINUX_ARM64_N2 = """
função __escrever_stdout_arm64(ponteiro buf, inteiro_64 tam) devolve vazio:
    montador_início:
        mover_valor 64 para registo_geral_8_64
        mover_valor 1 para registo_geral_0_64
        carregar_memória [ponteiro_base - 8] para registo_geral_1_64
        carregar_memória [ponteiro_base - 16] para registo_geral_2_64
        chamada_sistema
    montador_fim

função __escrever(ponteiro t) devolve vazio:
    se t igual 0:
        devolver
    inteiro_64 comp = t[2]
    ponteiro buf = alocar_memória(comp + 8)
    se buf igual 0:
        devolver
    inteiro_64 i = 0
    enquanto i menor_que comp:
        __gravar_byte(buf, i, __ler_byte(t, 24 + i))
        i = i + 1
    __escrever_stdout_arm64(buf, comp)
    libertar_memória(buf)

função __escrever_linha(ponteiro t) devolve vazio:
    se t igual 0:
        devolver
    inteiro_64 comp = t[2]
    ponteiro buf = alocar_memória(comp + 8)
    se buf igual 0:
        devolver
    inteiro_64 i = 0
    enquanto i menor_que comp:
        __gravar_byte(buf, i, __ler_byte(t, 24 + i))
        i = i + 1
    __gravar_byte(buf, comp, 10)
    __escrever_stdout_arm64(buf, comp + 1)
    libertar_memória(buf)

função __ler_stdin_arm64(ponteiro buf, inteiro_64 max_tam) devolve inteiro_64:
    inteiro_64 lidos = 0
    montador_início:
        mover_valor 63 para registo_geral_8_64
        mover_valor 0 para registo_geral_0_64
        carregar_memória [ponteiro_base - 8] para registo_geral_1_64
        carregar_memória [ponteiro_base - 16] para registo_geral_2_64
        chamada_sistema
        guardar_memória registo_geral_0_64 em [ponteiro_base - 24]
    montador_fim
    devolver lidos

função __ler_linha devolve ponteiro:
    ponteiro buf = alocar_memória(1024)
    se buf igual 0:
        devolver 0
    ponteiro ch_buf = alocar_memória(8)
    se ch_buf igual 0:
        libertar_memória(buf)
        devolver 0
    inteiro_64 n = 0
    enquanto n menor_que 1024:
        inteiro_64 r = __ler_stdin_arm64(ch_buf, 1)
        se r menor_ou_igual 0:
            quebrar
        inteiro_64 b = __ler_byte(ch_buf, 0)
        se b igual 10:
            quebrar
        se b diferente 13:
            __gravar_byte(buf, n, b)
            n = n + 1
    libertar_memória(ch_buf)
    ponteiro res = alocar_memória(24 + n)
    se res igual 0:
        libertar_memória(buf)
        devolver 0
    res[0] = 1
    res[1] = 1
    res[2] = n
    inteiro_64 i = 0
    enquanto i menor_que n:
        __gravar_byte(res, 24 + i, __ler_byte(buf, i))
        i = i + 1
    libertar_memória(buf)
    devolver res
""".strip()


# Entrada e saída para Linux em arquitetura RISC-V de 64 dígitos binários (RISC-V 64)
# usando chamadas ao sistema operativo de escrita (64) e leitura (63).
_RUNTIME_IO_LINUX_RISCV64_N2 = """
função __escrever_stdout_riscv64(ponteiro buf, inteiro_64 tam) devolve vazio:
    montador_início:
        mover_valor 64 para registo_geral_17_64
        mover_valor 1 para registo_geral_10_64
        carregar_memória [ponteiro_base - 8] para registo_geral_11_64
        carregar_memória [ponteiro_base - 16] para registo_geral_12_64
        chamada_sistema
    montador_fim

função __escrever(ponteiro t) devolve vazio:
    se t igual 0:
        devolver
    inteiro_64 comp = t[2]
    ponteiro buf = alocar_memória(comp + 8)
    se buf igual 0:
        devolver
    inteiro_64 i = 0
    enquanto i menor_que comp:
        __gravar_byte(buf, i, __ler_byte(t, 24 + i))
        i = i + 1
    __escrever_stdout_riscv64(buf, comp)
    libertar_memória(buf)

função __escrever_linha(ponteiro t) devolve vazio:
    se t igual 0:
        devolver
    inteiro_64 comp = t[2]
    ponteiro buf = alocar_memória(comp + 8)
    se buf igual 0:
        devolver
    inteiro_64 i = 0
    enquanto i menor_que comp:
        __gravar_byte(buf, i, __ler_byte(t, 24 + i))
        i = i + 1
    __gravar_byte(buf, comp, 10)
    __escrever_stdout_riscv64(buf, comp + 1)
    libertar_memória(buf)

função __ler_stdin_riscv64(ponteiro buf, inteiro_64 max_tam) devolve inteiro_64:
    inteiro_64 lidos = 0
    montador_início:
        mover_valor 63 para registo_geral_17_64
        mover_valor 0 para registo_geral_10_64
        carregar_memória [ponteiro_base - 8] para registo_geral_11_64
        carregar_memória [ponteiro_base - 16] para registo_geral_12_64
        chamada_sistema
        guardar_memória registo_geral_10_64 em [ponteiro_base - 24]
    montador_fim
    devolver lidos

função __ler_linha devolve ponteiro:
    ponteiro buf = alocar_memória(1024)
    se buf igual 0:
        devolver 0
    ponteiro ch_buf = alocar_memória(8)
    se ch_buf igual 0:
        libertar_memória(buf)
        devolver 0
    inteiro_64 n = 0
    enquanto n menor_que 1024:
        inteiro_64 r = __ler_stdin_riscv64(ch_buf, 1)
        se r menor_ou_igual 0:
            quebrar
        inteiro_64 b = __ler_byte(ch_buf, 0)
        se b igual 10:
            quebrar
        se b diferente 13:
            __gravar_byte(buf, n, b)
            n = n + 1
    libertar_memória(ch_buf)
    ponteiro res = alocar_memória(24 + n)
    se res igual 0:
        libertar_memória(buf)
        devolver 0
    res[0] = 1
    res[1] = 1
    res[2] = n
    inteiro_64 i = 0
    enquanto i menor_que n:
        __gravar_byte(res, 24 + i, __ler_byte(buf, i))
        i = i + 1
    libertar_memória(buf)
    devolver res
""".strip()


# Entrada e saída para macOS no formato executável do macOS,
# com blocos condicionais de chamadas ao sistema operativo para
# arquitetura de 64 dígitos binários (x86-64) e arquitetura ARM de 64 dígitos binários (ARM64).
_RUNTIME_IO_MACHO_N2 = """
função __escrever_stdout_macho(ponteiro buf, inteiro_64 tam) devolve vazio:
    montador_início x86_64:
        mover_valor 0x2000004 para acumulador
        mover_valor 1 para índice_destino
        carregar_memória [ponteiro_base - 8] para índice_origem
        carregar_memória [ponteiro_base - 16] para dados
        chamada_sistema
    montador_fim
    montador_início arm64:
        mover_valor 4 para registo_geral_16_64
        mover_valor 1 para registo_geral_0_64
        carregar_memória [ponteiro_base - 8] para registo_geral_1_64
        carregar_memória [ponteiro_base - 16] para registo_geral_2_64
        chamada_sistema
    montador_fim

função __escrever(ponteiro t) devolve vazio:
    se t igual 0:
        devolver
    inteiro_64 comp = t[2]
    ponteiro buf = alocar_memória(comp + 8)
    se buf igual 0:
        devolver
    inteiro_64 i = 0
    enquanto i menor_que comp:
        __gravar_byte(buf, i, __ler_byte(t, 24 + i))
        i = i + 1
    __escrever_stdout_macho(buf, comp)
    libertar_memória(buf)

função __escrever_linha(ponteiro t) devolve vazio:
    se t igual 0:
        devolver
    inteiro_64 comp = t[2]
    ponteiro buf = alocar_memória(comp + 8)
    se buf igual 0:
        devolver
    inteiro_64 i = 0
    enquanto i menor_que comp:
        __gravar_byte(buf, i, __ler_byte(t, 24 + i))
        i = i + 1
    __gravar_byte(buf, comp, 10)
    __escrever_stdout_macho(buf, comp + 1)
    libertar_memória(buf)

função __ler_stdin_macho(ponteiro buf, inteiro_64 max_tam) devolve inteiro_64:
    inteiro_64 lidos = 0
    montador_início x86_64:
        mover_valor 0x2000003 para acumulador
        mover_valor 0 para índice_destino
        carregar_memória [ponteiro_base - 8] para índice_origem
        carregar_memória [ponteiro_base - 16] para dados
        chamada_sistema
        guardar_memória acumulador em [ponteiro_base - 24]
    montador_fim
    montador_início arm64:
        mover_valor 3 para registo_geral_16_64
        mover_valor 0 para registo_geral_0_64
        carregar_memória [ponteiro_base - 8] para registo_geral_1_64
        carregar_memória [ponteiro_base - 16] para registo_geral_2_64
        chamada_sistema
        guardar_memória registo_geral_0_64 em [ponteiro_base - 24]
    montador_fim
    devolver lidos

função __ler_linha devolve ponteiro:
    ponteiro buf = alocar_memória(1024)
    se buf igual 0:
        devolver 0
    ponteiro ch_buf = alocar_memória(8)
    se ch_buf igual 0:
        libertar_memória(buf)
        devolver 0
    inteiro_64 n = 0
    enquanto n menor_que 1024:
        inteiro_64 r = __ler_stdin_macho(ch_buf, 1)
        se r menor_ou_igual 0:
            quebrar
        inteiro_64 b = __ler_byte(ch_buf, 0)
        se b igual 10:
            quebrar
        se b diferente 13:
            __gravar_byte(buf, n, b)
            n = n + 1
    libertar_memória(ch_buf)
    ponteiro res = alocar_memória(24 + n)
    se res igual 0:
        libertar_memória(buf)
        devolver 0
    res[0] = 1
    res[1] = 1
    res[2] = n
    inteiro_64 i = 0
    enquanto i menor_que n:
        __gravar_byte(res, 24 + i, __ler_byte(buf, i))
        i = i + 1
    libertar_memória(buf)
    devolver res
""".strip()

# Entrada e saída para navegador WebAssembly (formato Web):
# delega a escrita de texto para a função externa ``__web_escrever(ptr, tam)``.
_RUNTIME_IO_WEB_N2 = """
externo função __web_escrever(ponteiro buf, inteiro_64 tam) devolve vazio

função __escrever(ponteiro t) devolve vazio:
    se t igual 0:
        devolver
    inteiro_64 comp = t[2]
    ponteiro buf = alocar_memória(comp + 8)
    se buf igual 0:
        devolver
    inteiro_64 i = 0
    enquanto i menor_que comp:
        __gravar_byte(buf, i, __ler_byte(t, 24 + i))
        i = i + 1
    __web_escrever(buf, comp)
    libertar_memória(buf)

função __escrever_linha(ponteiro t) devolve vazio:
    se t igual 0:
        devolver
    inteiro_64 comp = t[2]
    ponteiro buf = alocar_memória(comp + 8)
    se buf igual 0:
        devolver
    inteiro_64 i = 0
    enquanto i menor_que comp:
        __gravar_byte(buf, i, __ler_byte(t, 24 + i))
        i = i + 1
    __gravar_byte(buf, comp, 10)
    __web_escrever(buf, comp + 1)
    libertar_memória(buf)

função __ler_linha devolve ponteiro:
    ponteiro res = alocar_memória(24)
    se res igual 0:
        devolver 0
    res[0] = 1
    res[1] = 1
    res[2] = 0
    devolver res
""".strip()
