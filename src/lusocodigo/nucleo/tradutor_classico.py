"""Tradutor bidirecional entre linguagem de montagem clássica em inglês e LusoCódigo (Níveis 0.3 e 0.4).

Todo o mapeamento de mnemónicas, registos, sinónimos, operandos implícitos e ordem
de operandos é lido diretamente das tabelas externas em `tabelas_arquitetura/`, sem
regras fixas por código de operação no motor. Inclui também ``formatar_imagem_desmontada``
para emitir programas desmontados de ``ImagemBinaria`` nos Níveis ``0.2``, ``0.3``,
``0.4``, ``1`` e em linguagem de montagem clássica em inglês.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from lusocodigo.nucleo.desmontador import DesmontadorBinario, InstrucaoDesmontada, _formatar_operando
from lusocodigo.nucleo.erros import ErroCodificacao, ErroSintatico
from lusocodigo.nucleo.montador import (
    _tipo_operando_compativel,
    montar_codigo_fonte,
    resolver_perfil_cpu,
)
from lusocodigo.nucleo.representacao_intermedia import (
    ImagemBinaria,
    Operando,
    OperandoEtiqueta,
    OperandoImediato,
    OperandoMemoriaBaseDeslocamento,
    OperandoMemoriaDireta,
    OperandoMemoriaIndexada,
    OperandoMemoriaIndireta,
    OperandoRegisto,
)
from lusocodigo.nucleo.tabela import DefinicaoInstrucao, DefinicaoOperando, TabelaArquitetura, VarianteInstrucao

_QUALIFICADORES_TAMANHO_INTEL = re.compile(
    r"^(?:qword|dword|word|byte|xmmword|ymmword)\s+ptr\s+",
    re.IGNORECASE,
)

_PREPOSICAO_PADRAO_04_POR_CATEGORIA: dict[str, tuple[str, ...]] = {
    "movimentacao": ("para",),
    "memoria": ("em",),
    "aritmetica": ("em",),
    "logica": ("com",),
    "bits": ("em",),
    "comparacao": ("com",),
    "entrada_saida": ("para",),
}


def escolher_preposicao_nivel_04(
    definicao: DefinicaoInstrucao,
    indice_separador: int,
    total_operandos: int,
) -> str:
    """Escolhe uma preposição natural em Português para separar operandos no Nível 0.4."""
    if total_operandos == 3:
        return "com" if indice_separador == 0 else "para"
    if definicao.mnemonica == "carregar_memória" or definicao.mnemonica == "carregar_decimal":
        return "para"
    if definicao.mnemonica in {"guardar_memória", "guardar_octeto", "guardar_decimal"}:
        return "em"
    if definicao.mnemonica == "comparar" or definicao.mnemonica == "comparar_decimal":
        return "com"
    if definicao.mnemonica in {"mover_valor", "mover_registo", "mover_decimal"}:
        return "para"
    if definicao.mnemonica == "subtrair":
        return "de"
    prefs = _PREPOSICAO_PADRAO_04_POR_CATEGORIA.get(definicao.categoria, ("para",))
    return prefs[min(indice_separador, len(prefs) - 1)]


def ordenar_operandos_de_canonica(
    operandos_canonicos: Sequence[Operando],
    definicao: DefinicaoInstrucao,
    variante: VarianteInstrucao,
    tabela: TabelaArquitetura,
    nivel: str,
) -> tuple[Operando, ...]:
    """Permuta operandos da ordem canónica interna para a ordem do Nível 0.3 ou 0.4."""
    if len(operandos_canonicos) != len(variante.operandos):
        return tuple(operandos_canonicos)
    ordem_canonica = tuple(o.nome for o in variante.operandos)
    ordem_destino = tabela.obter_ordem_operandos_nivel(definicao, variante, nivel)
    if ordem_destino == ordem_canonica:
        return tuple(operandos_canonicos)
    por_nome = dict(zip(ordem_canonica, operandos_canonicos))
    return tuple(por_nome[nome] for nome in ordem_destino)


def formatar_instrucao_luso_nivel(
    inst: InstrucaoDesmontada,
    tabela: TabelaArquitetura,
    nivel: str = "0.3",
    usar_preposicoes: bool = False,
) -> str:
    """Formata uma instrução desmontada em sintaxe LusoCódigo Nível 0.3, 0.4 ou 1 (sem parênteses)."""
    if inst.variante_id == "dados_brutos" or inst.mnemonica not in tabela.instrucoes:
        if inst.operandos_texto:
            return f"{inst.mnemonica} {inst.operandos_texto}"
        return inst.mnemonica

    def_inst = tabela.instrucoes[inst.mnemonica]
    variante = next((v for v in def_inst.variantes if v.identificador == inst.variante_id), None)
    if variante is None:
        if inst.operandos_texto:
            return f"{inst.mnemonica} {inst.operandos_texto}"
        return inst.mnemonica

    ops_ord = ordenar_operandos_de_canonica(inst.operandos, def_inst, variante, tabela, nivel)
    if not ops_ord:
        return inst.mnemonica

    textos = [_formatar_operando(op) for op in ops_ord]
    if nivel in {"0.4", "1"} and usar_preposicoes:
        partes = [textos[0]]
        for idx in range(1, len(textos)):
            prep = escolher_preposicao_nivel_04(def_inst, idx - 1, len(textos))
            partes.append(prep)
            partes.append(textos[idx])
        return f"{inst.mnemonica} " + " ".join(partes)

    return f"{inst.mnemonica} {', '.join(textos)}"


def _formatar_operando_classico(op: Operando, tabela: TabelaArquitetura) -> str:
    """Formata um operando na sintaxe clássica em inglês da arquitetura ativa."""
    sintaxe = tabela.metadados.sintaxe_classica
    dialeto = sintaxe.dialeto
    estilo_mem = sintaxe.estilo_memoria

    def _nome_reg(nome_luso: str) -> str:
        esp = tabela.obter_nome_registo_especifico(nome_luso)
        reg_def = tabela.registos_especificos[esp]
        return reg_def.nome_nativo_referencia or esp

    if isinstance(op, OperandoRegisto):
        return _nome_reg(op.nome)

    if isinstance(op, OperandoImediato):
        if dialeto == "mos6502":
            return f"#${op.valor:02X}" if op.valor >= 0 else f"#{op.valor}"
        if dialeto == "arm64":
            return f"#0x{op.valor:X}" if op.valor > 255 else f"#{op.valor}"
        return f"0x{op.valor:X}" if op.valor > 255 else str(op.valor)

    if isinstance(op, OperandoEtiqueta):
        return op.nome

    if isinstance(op, OperandoMemoriaIndireta):
        reg = _nome_reg(op.registo_base)
        if estilo_mem == "deslocamento_parenteses":
            return f"0({reg})"
        if estilo_mem == "parenteses":
            return f"({reg})"
        return f"[{reg}]"

    if isinstance(op, OperandoMemoriaBaseDeslocamento):
        reg = _nome_reg(op.registo_base)
        if estilo_mem == "deslocamento_parenteses":
            return f"{op.deslocamento}({reg})"
        if estilo_mem == "colchetes_imediato_cardinal":
            if op.deslocamento == 0:
                return f"[{reg}]"
            return f"[{reg}, #{op.deslocamento}]"
        sinal = "+" if op.deslocamento >= 0 else "-"
        return f"[{reg} {sinal} {abs(op.deslocamento)}]"

    if isinstance(op, OperandoMemoriaIndexada):
        base = _nome_reg(op.registo_base)
        idx = _nome_reg(op.registo_indice)
        if estilo_mem == "colchetes_imediato_cardinal":
            if op.escala == 8:
                return f"[{base}, {idx}, lsl #3]"
            if op.escala == 4:
                return f"[{base}, {idx}, lsl #2]"
            if op.escala == 2:
                return f"[{base}, {idx}, lsl #1]"
            return f"[{base}, {idx}]"
        partes = [base, "+", f"{idx} * {op.escala}" if op.escala != 1 else idx]
        if op.deslocamento != 0:
            sinal = "+" if op.deslocamento > 0 else "-"
            partes.extend([sinal, str(abs(op.deslocamento))])
        return "[" + " ".join(partes) + "]"

    if isinstance(op, OperandoMemoriaDireta):
        if estilo_mem == "direto_cifrao":
            if op.endereco <= 0xFF:
                return f"${op.endereco:02X}"
            return f"${op.endereco:04X}"
        if estilo_mem == "parenteses":
            return f"(0x{op.endereco:04X})"
        return f"[0x{op.endereco:04X}]"

    return str(op)


def formatar_instrucao_classica(
    inst: InstrucaoDesmontada,
    tabela: TabelaArquitetura,
) -> str:
    """Formata uma instrução desmontada em linguagem de montagem clássica em inglês."""
    if inst.variante_id == "dados_brutos" or inst.mnemonica not in tabela.instrucoes:
        vals = ", ".join(f"0x{b:02X}" for b in inst.bytes_brutos)
        return f".byte {vals}"

    def_inst = tabela.instrucoes[inst.mnemonica]
    variante = next((v for v in def_inst.variantes if v.identificador == inst.variante_id), None)
    if variante is None:
        return inst.mnemonica

    mnem_en = tabela.obter_mnemonica_classica(def_inst, variante)
    ordem_nativa = tabela.obter_ordem_operandos_nivel(def_inst, variante, "0.3")
    ordem_canonica = tuple(o.nome for o in variante.operandos)
    por_nome = dict(zip(ordem_canonica, inst.operandos))

    implicitos = variante.operandos_implicitos_classicos
    ops_visiveis = [
        _formatar_operando_classico(por_nome[nome], tabela)
        for nome in ordem_nativa
        if nome not in implicitos and nome in por_nome
    ]
    if not ops_visiveis:
        return mnem_en
    return f"{mnem_en} {', '.join(ops_visiveis)}"


def exportar_assembly_classico(
    codigo_luso: str,
    tabela: TabelaArquitetura,
    modelo: str | None = None,
) -> str:
    """Exporta código LusoCódigo (Nível 0.3, 0.4, 0.2, 0.1 ou 1) para linguagem de montagem clássica."""
    perfil = resolver_perfil_cpu(modelo) if modelo else None
    resultado = montar_codigo_fonte(codigo_luso, tabela, perfil=perfil)
    tabela_efetiva = resultado.tabela
    desmontador = DesmontadorBinario(tabela_efetiva)
    instrucoes = desmontador.desmontar(
        resultado.codigo,
        endereco_base=resultado.endereco_base,
        simbolos=resultado.simbolos,
    )

    etiquetas_ref: set[str] = set()
    for inst in instrucoes:
        for op in inst.operandos:
            if isinstance(op, OperandoEtiqueta):
                etiquetas_ref.add(op.nome)

    simb_por_end: dict[int, list[str]] = {}
    for nome_s, end_s in resultado.simbolos.items():
        simb_por_end.setdefault(end_s, []).append(nome_s)

    arq_id = tabela_efetiva.metadados.identificador
    dialeto = tabela_efetiva.metadados.sintaxe_classica.dialeto
    linhas = [f"; Exportado de LusoCódigo ({arq_id}, dialeto {dialeto})"]
    if dialeto == "intel":
        linhas.append(".intel_syntax noprefix")
    linhas.append("")

    for inst in instrucoes:
        etqs: list[str] = []
        for s in simb_por_end.get(inst.endereco, ()):
            if s not in etqs:
                etqs.append(s)
        etq_padrao = f"etq_0x{inst.endereco:X}"
        if etq_padrao in etiquetas_ref and etq_padrao not in etqs:
            etqs.append(etq_padrao)
        for etq in etqs:
            linhas.append(f"{etq}:")
        linhas.append(f"    {formatar_instrucao_classica(inst, tabela_efetiva)}")

    return "\n".join(linhas) + "\n"


def _remover_comentario_classico(linha: str) -> str:
    """Remove comentários `;` ou `//` (e `#` no início de linha) preservando imediatos `#42`."""
    em_aspas = False
    for idx, ch in enumerate(linha):
        if ch == '"':
            em_aspas = not em_aspas
            continue
        if em_aspas:
            continue
        if ch == ";":
            return linha[:idx]
        if ch == "/" and idx + 1 < len(linha) and linha[idx + 1] == "/":
            return linha[:idx]
        if ch == "#" and linha[:idx].strip() == "":
            return ""
    return linha


def _dividir_operandos_classicos(texto: str) -> list[str]:
    """Divide operandos por vírgula respeitando colchetes `[...]` e parênteses `(...)`."""
    if not texto.strip():
        return []
    partes: list[str] = []
    atual: list[str] = []
    prof_col = 0
    prof_par = 0
    for ch in texto:
        if ch == "[":
            prof_col += 1
        elif ch == "]":
            prof_col = max(0, prof_col - 1)
        elif ch == "(":
            prof_par += 1
        elif ch == ")":
            prof_par = max(0, prof_par - 1)
        elif ch == "," and prof_col == 0 and prof_par == 0:
            partes.append("".join(atual).strip())
            atual = []
            continue
        atual.append(ch)
    resto = "".join(atual).strip()
    if resto:
        partes.append(resto)
    return partes


def _converter_numero_classico(texto: str) -> int | None:
    """Interpreta inteiros em decimal, `0x...`, `0b...`, `$...` ou `...h`."""
    t = texto.strip().replace("_", "")
    if not t:
        return None
    sinal = 1
    if t.startswith("-"):
        sinal = -1
        t = t[1:].strip()
    elif t.startswith("+"):
        t = t[1:].strip()
    try:
        if t.lower().startswith("0x"):
            return sinal * int(t, 16)
        if t.lower().startswith("0b"):
            return sinal * int(t, 2)
        if t.startswith("$"):
            return sinal * int(t[1:], 16)
        if t.lower().endswith("h") and len(t) > 1 and all(c in "0123456789abcdefABCDEF" for c in t[:-1]):
            return sinal * int(t[:-1], 16)
        if t.isdigit():
            return sinal * int(t, 10)
    except ValueError:
        return None
    return None


def _analisar_operando_classico(
    bruto: str,
    tabela: TabelaArquitetura,
    linha: int,
) -> Operando:
    """Converte um operando em linguagem de montagem clássica para o `Operando` interno Luso."""
    t = _QUALIFICADORES_TAMANHO_INTEL.sub("", bruto.strip()).strip()
    if not t:
        raise ErroSintatico("Operando vazio na instrução clássica.", linha=linha, coluna=1)

    # Imediato com prefixo `#` (ARM64 / MOS 6502)
    if t.startswith("#"):
        val = _converter_numero_classico(t[1:])
        if val is None:
            raise ErroSintatico(f"Imediato clássico inválido '{bruto}'.", linha=linha, coluna=1)
        return OperandoImediato(val)

    # Memória em RISC-V: `disp(reg)` (por exemplo, `8(sp)` ou `0(x2)`)
    m_riscv = re.match(r"^([+-]?(?:0x[0-9a-fA-F]+|\d+))\s*\(\s*([A-Za-z0-9_]+)\s*\)$", t)
    if m_riscv:
        disp = _converter_numero_classico(m_riscv.group(1))
        reg_luso = tabela.resolver_registo_nativo(m_riscv.group(2))
        if disp is not None and reg_luso is not None:
            if disp == 0:
                return OperandoMemoriaIndireta(reg_luso)
            return OperandoMemoriaBaseDeslocamento(reg_luso, disp)

    # Memória entre parênteses no Z80: `(hl)` ou `(0x0200)`
    if t.startswith("(") and t.endswith(")"):
        interno = t[1:-1].strip()
        reg_luso = tabela.resolver_registo_nativo(interno)
        if reg_luso is not None:
            return OperandoMemoriaIndireta(reg_luso)
        end = _converter_numero_classico(interno)
        if end is not None:
            return OperandoMemoriaDireta(end)

    # Memória entre colchetes `[...]` (Intel / ARM64 / AVR)
    if t.startswith("[") and t.endswith("]"):
        interno = t[1:-1].strip()
        # Endereço direto `[0x0200]`
        end_dir = _converter_numero_classico(interno)
        if end_dir is not None:
            return OperandoMemoriaDireta(end_dir)

        # Estilo ARM64 com vírgulas: `[x1, #8]`, `[x1, x2]`, `[x1, x2, lsl #3]`
        if "," in interno:
            itens_mem = [p.strip() for p in interno.split(",")]
            reg_base = tabela.resolver_registo_nativo(itens_mem[0])
            if reg_base is None:
                raise ErroCodificacao(
                    f"Registo base desconhecido '{itens_mem[0]}' na memória '{bruto}'.",
                    linha=linha,
                )
            if len(itens_mem) == 2 and itens_mem[1].startswith("#"):
                disp_arm = _converter_numero_classico(itens_mem[1][1:])
                if disp_arm is None:
                    raise ErroSintatico(f"Deslocamento inválido '{itens_mem[1]}'.", linha=linha, coluna=1)
                if disp_arm == 0:
                    return OperandoMemoriaIndireta(reg_base)
                return OperandoMemoriaBaseDeslocamento(reg_base, disp_arm)
            reg_idx = tabela.resolver_registo_nativo(itens_mem[1])
            if reg_idx is not None:
                escala = 1
                if len(itens_mem) == 3:
                    m_lsl = re.match(r"^lsl\s+#?(\d+)$", itens_mem[2], re.IGNORECASE)
                    if m_lsl:
                        escala = 1 << int(m_lsl.group(1))
                return OperandoMemoriaIndexada(reg_base, reg_idx, escala=escala, deslocamento=0)

        # Estilo Intel/AVR: `[reg]`, `[reg + disp]`, `[reg - disp]`, `[base + idx * escala + disp]`
        m_idx = re.match(
            r"^([A-Za-z0-9_]+)\s*\+\s*([A-Za-z0-9_]+)(?:\s*\*\s*(\d+))?(?:\s*([+-])\s*([A-Za-z0-9_$]+))?$",
            interno,
        )
        if m_idx:
            base_luso = tabela.resolver_registo_nativo(m_idx.group(1))
            idx_luso = tabela.resolver_registo_nativo(m_idx.group(2))
            if base_luso is not None and idx_luso is not None:
                escala = int(m_idx.group(3)) if m_idx.group(3) else 1
                disp = 0
                if m_idx.group(4) and m_idx.group(5):
                    v_disp = _converter_numero_classico(m_idx.group(5))
                    if v_disp is None:
                        raise ErroSintatico(f"Deslocamento inválido '{m_idx.group(5)}'.", linha=linha, coluna=1)
                    disp = -v_disp if m_idx.group(4) == "-" else v_disp
                return OperandoMemoriaIndexada(base_luso, idx_luso, escala=escala, deslocamento=disp)

        m_disp = re.match(r"^([A-Za-z0-9_]+)\s*([+-])\s*([A-Za-z0-9_$]+)$", interno)
        if m_disp:
            base_luso = tabela.resolver_registo_nativo(m_disp.group(1))
            v_disp = _converter_numero_classico(m_disp.group(3))
            if base_luso is not None and v_disp is not None:
                disp = -v_disp if m_disp.group(2) == "-" else v_disp
                return OperandoMemoriaBaseDeslocamento(base_luso, disp)

        reg_simples = tabela.resolver_registo_nativo(interno)
        if reg_simples is not None:
            return OperandoMemoriaIndireta(reg_simples)
        raise ErroCodificacao(f"Operando de memória clássico não reconhecido '{bruto}'.", linha=linha)

    # Memória direta estilo 6502 (`$0200`)
    if tabela.metadados.sintaxe_classica.dialeto == "mos6502" and t.startswith("$"):
        end_6502 = _converter_numero_classico(t)
        if end_6502 is not None:
            return OperandoMemoriaDireta(end_6502)

    # Registo clássico nativo (ou sinónimo)
    reg_res = tabela.resolver_registo_nativo(t)
    if reg_res is not None:
        return OperandoRegisto(reg_res)

    # Imediato numérico simples
    val_num = _converter_numero_classico(t)
    if val_num is not None:
        return OperandoImediato(val_num)

    # Etiqueta simbólica
    if re.match(r"^[A-Za-z_áàâãéêíóôõúçÁÀÂÃÉÊÍÓÔÕÚÇ][A-Za-z0-9_áàâãéêíóôõúçÁÀÂÃÉÊÍÓÔÕÚÇ]*$", t):
        return OperandoEtiqueta(t)

    raise ErroSintatico(f"Operando clássico inválido '{bruto}'.", linha=linha, coluna=1)


def _operando_respeita_restricoes(
    op: Operando,
    def_op: DefinicaoOperando,
    tabela: TabelaArquitetura,
) -> bool:
    """Verifica compatibilidade de tipo, registo, largura e intervalo para desambiguar variantes."""
    if not _tipo_operando_compativel(op, def_op.tipo):
        return False

    if isinstance(op, OperandoRegisto):
        reg_esp = tabela.obter_nome_registo_especifico(op.nome)
        reg_def = tabela.registos_especificos[reg_esp]
        if def_op.largura_bits is not None and reg_def.largura_bits != def_op.largura_bits:
            return False
        if def_op.classe_registo is not None and reg_def.classe not in def_op.classe_registo:
            return False
        if def_op.registos_permitidos is not None and reg_esp not in def_op.registos_permitidos:
            return False
        if def_op.registos_proibidos is not None and reg_esp in def_op.registos_proibidos:
            return False
        return True

    if isinstance(op, OperandoImediato):
        if def_op.valor_minimo is not None and op.valor < def_op.valor_minimo:
            return False
        if def_op.valor_maximo is not None and op.valor > def_op.valor_maximo:
            return False
        return True

    if isinstance(op, OperandoMemoriaIndireta):
        reg_esp = tabela.obter_nome_registo_especifico(op.registo_base)
        if def_op.registos_permitidos is not None and reg_esp not in def_op.registos_permitidos:
            return False
        if def_op.registos_proibidos is not None and reg_esp in def_op.registos_proibidos:
            return False
        return True

    if isinstance(op, OperandoMemoriaBaseDeslocamento):
        reg_esp = tabela.obter_nome_registo_especifico(op.registo_base)
        if def_op.registos_permitidos is not None and reg_esp not in def_op.registos_permitidos:
            return False
        if def_op.registos_proibidos is not None and reg_esp in def_op.registos_proibidos:
            return False
        if def_op.valor_minimo is not None and op.deslocamento < def_op.valor_minimo:
            return False
        if def_op.valor_maximo is not None and op.deslocamento > def_op.valor_maximo:
            return False
        return True

    if isinstance(op, OperandoMemoriaDireta):
        if def_op.valor_minimo is not None and op.endereco < def_op.valor_minimo:
            return False
        if def_op.valor_maximo is not None and op.endereco > def_op.valor_maximo:
            return False
        return True

    return True


def _resolver_instrucao_classica(
    mnem_en: str,
    ops_en: list[Operando],
    tabela: TabelaArquitetura,
    linha: int,
) -> tuple[DefinicaoInstrucao, VarianteInstrucao, tuple[Operando, ...]]:
    """Resolve uma instrução em inglês e os seus operandos para a variante exata da tabela."""
    alvo = mnem_en.lower()
    candidatos: list[tuple[DefinicaoInstrucao, VarianteInstrucao]] = []

    for def_inst in tabela.instrucoes.values():
        for var in def_inst.variantes:
            nomes_en: set[str] = set()
            if var.mnemonica_classica:
                nomes_en.add(var.mnemonica_classica.lower())
            elif def_inst.mnemonica_classica:
                nomes_en.add(def_inst.mnemonica_classica.lower())
            for a in var.aliases_classicos:
                nomes_en.add(a.lower())
            for a in def_inst.aliases_classicos:
                nomes_en.add(a.lower())
            if alvo in nomes_en:
                candidatos.append((def_inst, var))

    if not candidatos:
        raise ErroCodificacao(
            f"Instrução clássica '{mnem_en}' não reconhecida na arquitetura "
            f"'{tabela.metadados.identificador}'.",
            linha=linha,
        )

    for def_inst, var in candidatos:
        ordem_nativa = tabela.obter_ordem_operandos_nivel(def_inst, var, "0.3")
        ordem_canonica = tuple(o.nome for o in var.operandos)
        implicitos = var.operandos_implicitos_classicos
        nomes_esperados = [n for n in ordem_nativa if n not in implicitos]
        if len(ops_en) != len(nomes_esperados):
            continue
        por_nome: dict[str, Operando] = {
            nome: OperandoRegisto(reg_imp) for nome, reg_imp in implicitos.items()
        }
        for nome, op_val in zip(nomes_esperados, ops_en):
            por_nome[nome] = op_val
        ops_canonicos = tuple(por_nome[n] for n in ordem_canonica)
        if all(
            _operando_respeita_restricoes(op, def_op, tabela)
            for op, def_op in zip(ops_canonicos, var.operandos)
        ):
            return def_inst, var, ops_canonicos

    raise ErroCodificacao(
        f"Nenhuma variante compatível para '{mnem_en}' com {len(ops_en)} operando(s) "
        f"na arquitetura '{tabela.metadados.identificador}'.",
        linha=linha,
    )


def importar_assembly_classico(
    codigo_ingles: str,
    tabela: TabelaArquitetura,
    modelo: str | None = None,
    nivel_destino: str = "0.3",
    usar_preposicoes: bool = False,
) -> str:
    """Importa linguagem de montagem clássica em inglês para LusoCódigo Nível 0.3 ou 0.4."""
    if nivel_destino not in {"0.3", "0.4"}:
        raise ErroCodificacao(
            f"A importação clássica gera Nível '0.3' ou '0.4', não '{nivel_destino}'."
        )

    arq_id = tabela.metadados.identificador
    modelo_efetivo = modelo or f"{arq_id}_generico"
    linhas_saida = [
        f".nível {nivel_destino}",
        f".arquitetura {arq_id}",
        f".modelo {modelo_efetivo}",
        "",
    ]

    for num_linha, linha_bruta in enumerate(codigo_ingles.splitlines(), start=1):
        limpa = _remover_comentario_classico(linha_bruta).strip()
        if not limpa:
            continue

        # Ignora diretivas estruturais de sintaxe/secção que não emitem instruções
        baixa = limpa.lower()
        if baixa.startswith((".intel_syntax", ".text", ".section", ".align", ".p2align")):
            continue
        if baixa.startswith((".global ", ".globl ")):
            simbolos = limpa.split(None, 1)[1].strip()
            linhas_saida.append(f".global {simbolos}")
            continue
        if baixa.startswith((".byte ", "db ")):
            dados = limpa.split(None, 1)[1].strip()
            linhas_saida.append(f"    octetos {dados}")
            continue
        if baixa.startswith((".org ", "org ")):
            end_txt = limpa.split(None, 1)[1].strip()
            linhas_saida.append(f"    origem {end_txt}")
            continue

        # Etiqueta opcional no início da linha
        if ":" in limpa:
            antes, depois = limpa.split(":", 1)
            if re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", antes.strip()):
                linhas_saida.append(f"{antes.strip()}:")
                limpa = depois.strip()
                if not limpa:
                    continue

        # Separa mnemónica clássica dos operandos (aceita pontos como `b.eq`)
        partes = limpa.split(None, 1)
        mnem_en = partes[0].strip()
        ops_txt = partes[1].strip() if len(partes) > 1 else ""
        ops_brutos = _dividir_operandos_classicos(ops_txt)
        ops_en = [_analisar_operando_classico(op_b, tabela, num_linha) for op_b in ops_brutos]

        def_inst, var, ops_canonicos = _resolver_instrucao_classica(mnem_en, ops_en, tabela, num_linha)
        inst_ficticia = InstrucaoDesmontada(
            endereco=0,
            bytes_brutos=b"",
            mnemonica=def_inst.mnemonica,
            variante_id=var.identificador,
            operandos=ops_canonicos,
            operandos_texto="",
            mapa_bits=(),
        )
        linha_luso = formatar_instrucao_luso_nivel(
            inst_ficticia,
            tabela=tabela,
            nivel=nivel_destino,
            usar_preposicoes=usar_preposicoes,
        )
        linhas_saida.append(f"    {linha_luso}")

    return "\n".join(linhas_saida) + "\n"


def formatar_imagem_desmontada(
    imagem: ImagemBinaria,
    tabela: TabelaArquitetura,
    nivel_saida: str = "0.3",
    modelo: str | None = None,
    usar_preposicoes: bool = False,
) -> str:
    """Emite o resultado da desmontagem de um executável ou binário em `0.2`, `0.3`, `0.4`, `1` ou `ingles`."""
    destino = nivel_saida.strip().lower()
    if destino not in {"0.2", "0.3", "0.4", "1", "ingles"}:
        raise ErroCodificacao(
            f"Formato de saída de desmontagem inválido '{nivel_saida}'. "
            "Use '0.2', '0.3', '0.4', '1' ou 'ingles'."
        )

    secoes_codigo, secoes_dados = DesmontadorBinario(tabela).desmontar_imagem(imagem)
    arq_id = tabela.metadados.identificador
    modelo_efetivo = modelo or f"{arq_id}_generico"

    etiquetas_ref: set[str] = set()
    for _, insts in secoes_codigo:
        for inst in insts:
            for op in inst.operandos:
                if isinstance(op, OperandoEtiqueta):
                    etiquetas_ref.add(op.nome)

    simb_por_end: dict[int, list[str]] = {}
    for nome_s, end_s in imagem.simbolos.items():
        simb_por_end.setdefault(end_s, []).append(nome_s)

    def _etqs_em(endereco: int) -> list[str]:
        nomes: list[str] = []
        for s in simb_por_end.get(endereco, ()):
            if s not in nomes:
                nomes.append(s)
        etq_padrao = f"etq_0x{endereco:X}"
        if etq_padrao in etiquetas_ref and etq_padrao not in nomes:
            nomes.append(etq_padrao)
        return nomes

    linhas: list[str] = []
    if destino == "ingles":
        dialeto = tabela.metadados.sintaxe_classica.dialeto
        linhas.append(f"; Desmontado de {imagem.formato} ({arq_id}, dialeto {dialeto})")
        if dialeto == "intel":
            linhas.append(".intel_syntax noprefix")
        linhas.append("")
    elif destino == "0.2":
        linhas.append(".nível 0.2")
        linhas.append(f".arquitetura {arq_id}")
        linhas.append(f".modelo {modelo_efetivo}")
        linhas.append("")
    elif destino in {"0.3", "0.4"}:
        linhas.append(f".nível {destino}")
        linhas.append(f".arquitetura {arq_id}")
        linhas.append(f".modelo {modelo_efetivo}")
        linhas.append("")
    else:
        linhas.append(".nível 1")
        linhas.append(f".arquitetura {arq_id}")
        linhas.append("")

    mapa_inverso: dict[str, str] = {}
    if destino == "1":
        for reg_univ, reg_esp in tabela.registos_universais.items():
            if reg_esp is not None and reg_esp not in mapa_inverso:
                mapa_inverso[reg_esp] = reg_univ

    for regiao, insts in secoes_codigo:
        linhas.append(
            f"; --- Secção executável {regiao.nome} (0x{regiao.endereco_virtual:X}, {len(regiao.dados)} octeto(s)) ---"
        )
        for inst in insts:
            if destino == "0.2":
                hex_str = " ".join(f"{b:02X}" for b in inst.bytes_brutos)
                mnem_txt = formatar_instrucao_luso_nivel(inst, tabela, nivel="0.3")
                linhas.append(f"{hex_str:<24} ; 0x{inst.endereco:08X} | {mnem_txt}")
                continue

            for etq in _etqs_em(inst.endereco):
                linhas.append(f"{etq}:")

            if destino == "ingles":
                linhas.append(f"    {formatar_instrucao_classica(inst, tabela)}")
            elif destino in {"0.3", "0.4"}:
                linhas.append(
                    f"    {formatar_instrucao_luso_nivel(inst, tabela, nivel=destino, usar_preposicoes=usar_preposicoes)}"
                )
            else:
                # Nível 1: reordena para destino no fim, substitui registos nativos por universais e formata sem parênteses.
                ops_base = inst.operandos
                def_inst_1 = tabela.instrucoes.get(inst.mnemonica)
                var_1 = (
                    next((v for v in def_inst_1.variantes if v.identificador == inst.variante_id), None)
                    if def_inst_1 is not None
                    else None
                )
                if def_inst_1 is not None and var_1 is not None:
                    ops_base = ordenar_operandos_de_canonica(inst.operandos, def_inst_1, var_1, tabela, "1")

                ops_elev: list[str] = []
                for op in ops_base:
                    if isinstance(op, OperandoRegisto):
                        ops_elev.append(mapa_inverso.get(op.nome, op.nome))
                    elif isinstance(op, OperandoMemoriaIndireta):
                        ops_elev.append(f"[{mapa_inverso.get(op.registo_base, op.registo_base)}]")
                    elif isinstance(op, OperandoMemoriaBaseDeslocamento):
                        b_nome = mapa_inverso.get(op.registo_base, op.registo_base)
                        sinal = "+" if op.deslocamento >= 0 else "-"
                        ops_elev.append(f"[{b_nome} {sinal} {abs(op.deslocamento)}]")
                    else:
                        ops_elev.append(_formatar_operando(op))
                if ops_elev:
                    if usar_preposicoes and def_inst_1 is not None:
                        partes_n1 = [ops_elev[0]]
                        for idx in range(1, len(ops_elev)):
                            prep = escolher_preposicao_nivel_04(def_inst_1, idx - 1, len(ops_elev))
                            partes_n1.append(prep)
                            partes_n1.append(ops_elev[idx])
                        linhas.append(f"    {inst.mnemonica} " + " ".join(partes_n1))
                    else:
                        linhas.append(f"    {inst.mnemonica} {', '.join(ops_elev)}")
                else:
                    linhas.append(f"    {inst.mnemonica}")

    for reg_dados in secoes_dados:
        linhas.append("")
        linhas.append(
            f"; --- Secção de dados {reg_dados.nome} (0x{reg_dados.endereco_virtual:X}, {len(reg_dados.dados)} octeto(s)) ---"
        )
        if destino == "0.2":
            for i in range(0, len(reg_dados.dados), 16):
                fatia = reg_dados.dados[i : i + 16]
                hex_d = " ".join(f"{b:02X}" for b in fatia)
                linhas.append(f"; 0x{reg_dados.endereco_virtual + i:08X} [dados]: {hex_d}")
        else:
            diretiva_d = ".byte" if destino == "ingles" else "octetos"
            for i in range(0, len(reg_dados.dados), 16):
                fatia = reg_dados.dados[i : i + 16]
                vals = ", ".join(f"0x{b:02X}" for b in fatia)
                linhas.append(f"    {diretiva_d} {vals}")

    return "\n".join(linhas) + "\n"
