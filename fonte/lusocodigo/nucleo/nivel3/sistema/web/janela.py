"""Rotinas WebAssembly de janela gráfica 2D e teclado em Nível 2 para navegador."""

from __future__ import annotations

CODIGO_JANELA_WEB = """
externo função __web_janela_criar(ponteiro titulo_buf, inteiro_64 tam_titulo, inteiro_64 larg, inteiro_64 alt, inteiro_64 escala) devolve inteiro_64
externo função __web_janela_ativa devolve booleano
externo função __web_janela_apresentar(ponteiro pixels, inteiro_64 larg, inteiro_64 alt) devolve vazio
externo função __web_tecla_premida(inteiro_64 codigo) devolve booleano
externo função __web_definir_espera(inteiro_64 ms) devolve vazio

função __web_gravar_ponto(ponteiro tampao, inteiro_64 deslocamento, inteiro_64 cor_rgb) devolve vazio:
    inteiro_64 r = (cor_rgb deslocar_direita 16) e_bit 255
    inteiro_64 g = (cor_rgb deslocar_direita 8) e_bit 255
    inteiro_64 b = cor_rgb e_bit 255
    __gravar_byte(tampao, deslocamento, r)
    __gravar_byte(tampao, deslocamento + 1, g)
    __gravar_byte(tampao, deslocamento + 2, b)
    __gravar_byte(tampao, deslocamento + 3, 255)

função __janela_criar(ponteiro titulo_txt, inteiro_64 largura, inteiro_64 altura, inteiro_64 escala) devolve ponteiro:
    inteiro_64 comp = 0
    se titulo_txt diferente 0:
        comp = titulo_txt[2]
    ponteiro tbuf = alocar_memória(comp + 8)
    inteiro_64 i = 0
    enquanto i menor_que comp:
        __gravar_byte(tbuf, i, __ler_byte(titulo_txt, 24 + i))
        i = i + 1
    inteiro_64 ok = __web_janela_criar(tbuf, comp, largura, altura, escala)
    libertar_memória(tbuf)
    se ok igual 0:
        devolver 0
    ponteiro j = alocar_memória(32)
    ponteiro pixels = alocar_memória(largura * altura * 4 + 16)
    j[0] = 1
    j[1] = largura
    j[2] = altura
    j[3] = pixels
    devolver j

função __janela_ativa(ponteiro j) devolve booleano:
    se j igual 0:
        devolver falso
    devolver __web_janela_ativa()

função __janela_limpar(ponteiro j, inteiro_64 cor) devolve vazio:
    se j igual 0:
        devolver
    ponteiro pixels = __ler_ponteiro(j, 3)
    inteiro_64 total = j[1] * j[2]
    inteiro_64 r = (cor deslocar_direita 16) e_bit 255
    inteiro_64 g = (cor deslocar_direita 8) e_bit 255
    inteiro_64 b = cor e_bit 255
    inteiro_64 px32 = r ou_bit (g deslocar_esquerda 8) ou_bit (b deslocar_esquerda 16) ou_bit (255 deslocar_esquerda 24)
    inteiro_64 px64 = px32 ou_bit (px32 deslocar_esquerda 32)
    inteiro_64 pares = total / 2
    inteiro_64 i = 0
    enquanto i menor_que pares:
        pixels[i] = px64
        i = i + 1
    se (total e_bit 1) diferente 0:
        __web_gravar_ponto(pixels, (total - 1) * 4, cor)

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
    ponteiro pixels = __ler_ponteiro(j, 3)
    inteiro_64 py = y0
    enquanto py menor_que y1:
        inteiro_64 base = (py * larg + x0) * 4
        inteiro_64 px = x0
        enquanto px menor_que x1:
            __web_gravar_ponto(pixels, base, cor)
            base = base + 4
            px = px + 1
        py = py + 1

função __janela_apresentar(ponteiro j) devolve vazio:
    se j igual 0:
        devolver
    __web_janela_apresentar(__ler_ponteiro(j, 3), j[1], j[2])

função __tecla_premida(inteiro_64 codigo) devolve booleano:
    devolver __web_tecla_premida(codigo)

função __esperar_milissegundos(inteiro_64 ms) devolve vazio:
    __web_definir_espera(ms)
""".strip()
