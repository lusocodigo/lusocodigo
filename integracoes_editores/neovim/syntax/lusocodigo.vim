" Coloração de sintaxe oficial do LusoCódigo (.luso) para Neovim / Vim
if exists("b:current_syntax")
  finish
endif

syn case match

" Comentários oficiais (';')
syn match lusoComentario ";.*$"

" Diretivas de cabeçalho
syn match lusoDiretiva "^\s*\.\(nível\|arquitetura\|modelo\|global\)\>"

" Cadeias de texto e caracteres
syn region lusoTexto start='"' skip='\\.' end='"'
syn region lusoCaractere start="'" skip="\\." end="'"

" Números (hexadecimal, binário, decimal e inteiro)
syn match lusoNumero "\<0[xX][0-9A-Fa-f_]\+\>"
syn match lusoNumero "\<0[bB][01_]\+\>"
syn match lusoNumero "\<[0-9][0-9_]*\.[0-9][0-9_]*\>"
syn match lusoNumero "\<[0-9][0-9_]*\>"

" Etiquetas
syn match lusoEtiqueta "^\s*[A-Za-zÁÀÂÃÉÊÍÓÔÕÚÇáàâãéêíóôõúç_][A-Za-zÁÀÂÃÉÊÍÓÔÕÚÇáàâãéêíóôõúç0-9_]*:"

" Blocos e diretivas de montagem
syn keyword lusoMontagem origem octetos palavras montagem fim montador_início montador_fim

" Palavras-chave de controlo e estrutura
syn keyword lusoControlo função externo estrutura fraco devolver devolve se se_não_se se_não enquanto para_cada até quebrar continuar importar como

" Operadores naturais em Português
syn keyword lusoOperador e ou não igual diferente menor_que maior_que menor_ou_igual maior_ou_igual resto e_bit ou_bit ou_exclusivo_bit inverter_bits deslocar_esquerda deslocar_direita

" Tipos nativos e constantes
syn keyword lusoTipo inteiro_8 inteiro_16 inteiro_32 inteiro_64 decimal ponteiro caractere booleano vazio texto lista dicionário
syn keyword lusoConstante verdadeiro falso

" Funções padrão e gestão de memória
syn keyword lusoEmbutida alocar_memória libertar_memória comprimento comprimento_octetos adicionar remover_último somar_lista contém_chave caractere_em concatenar textos_iguais contagem_referências máximo mínimo valor_absoluto escrever escrever_linha ler_linha inteiro_para_texto decimal_para_texto para_decimal para_inteiro é_par sistema_criar_janela sistema_janela_ativa sistema_limpar_janela sistema_desenhar_retângulo sistema_mostrar_janela sistema_tecla_premida sistema_esperar_milissegundos sistema_tocar_som sistema_guardar_valor sistema_ler_valor

" Registos universais e específicos
syn keyword lusoRegisto acumulador contador base dados índice_origem índice_destino ponteiro_pilha ponteiro_base
syn match lusoRegisto "\<registo_[a-z0-9_]\+\>"

" Preposições ligadoras dos Níveis 0.4 e 1 (destaque suave distinto)
syn keyword lusoPreposicao para em de com por a sobre no na do da ao

hi def link lusoComentario Comment
hi def link lusoDiretiva PreProc
hi def link lusoTexto String
hi def link lusoCaractere Character
hi def link lusoNumero Number
hi def link lusoEtiqueta Label
hi def link lusoMontagem Macro
hi def link lusoControlo Keyword
hi def link lusoOperador Operator
hi def link lusoTipo Type
hi def link lusoConstante Boolean
hi def link lusoEmbutida Function
hi def link lusoRegisto Special
hi def lusoPreposicao gui=italic cterm=italic guifg=#E5B94E ctermfg=179

let b:current_syntax = "lusocodigo"
