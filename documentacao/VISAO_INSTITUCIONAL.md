# Visão do Projeto e Sustentabilidade — LusoCódigo

> **Resumo:** O **LusoCódigo** é um projeto educativo e de código aberto (Licença MIT), sem fins lucrativos imediatos, criado para que qualquer pessoa que fale Português possa aprender a programar e perceber como o computador funciona sem a barreira do inglês.

---

## 1. Para que existe o LusoCódigo

Quem começa a aprender programação em Português esbarra quase sempre em dois problemas logo no primeiro dia:

1. Perceber a lógica de um programa, a memória e o funcionamento do computador.
2. Ter de saber inglês primeiro para escrever instruções, ler erros e usar as ferramentas.

O **LusoCódigo** resolve essa segunda barreira sem esconder como a máquina funciona. Tem **7 níveis** ligados entre si — do binário visual (`0.1`) e hexadecimal (`0.2`), passando pela montagem (`0.3`, `0.4` e `1`), até à programação estruturada (`2`) e de alto nível (`3`). Quem quiser pode começar pelo mais simples (Nível 3) ou pelo mais baixo (Nível 0.1) e ir explorando ao seu ritmo.

Um único ficheiro `.luso` compila diretamente para Windows, Linux, macOS e navegador (WebAssembly), sem precisar de bibliotecas externas.

---

## 2. Código Aberto e Simples de Verificar

- **Gratuito e aberto:** o compilador, as tabelas de arquitetura, a biblioteca padrão, a extensão de editor e a documentação usam a [Licença MIT](../LICENSE).
- **Sem dependências externas:** o compilador usa apenas a biblioteca padrão do Python (`>= 3.12`), com tipagem estrita (`mypy --strict`) e testes automáticos em Linux, Windows e macOS.
- **Para toda a comunidade:** aberto a estudantes, professores, programadores e qualquer pessoa que queira usar, testar ou melhorar o projeto.

---

## 3. Como foi criado (transparência)

- **Origem autodidata:** o LusoCódigo foi pensado por um fundador autodidata que está a aprender programação e sentiu na pele a dificuldade de começar sem dominar o inglês técnico.
- **Uso de Inteligência Artificial na base inicial:** a base inicial do compilador (`0.4.2`) foi construída com apoio direto de ferramentas de Inteligência Artificial, guiadas pelas regras de linguagem, decisões e testes do fundador.
- **Testes e regras claras:** todas as alterações passam por testes automáticos, verificação de tipos e regras definidas em [`AGENTS.md`](../AGENTS.md) e [`CONTRIBUTING.md`](../CONTRIBUTING.md).
- **Aberto a revisão humana:** por estar na versão `0.4.2` e ter sido acelerado com IA, o projeto está aberto a programadores, professores e estudantes que queiram rever o código, apontar erros e ajudar a melhorá-lo.

---

## 4. Plano de Sustentabilidade

O compilador, os manuais e as ferramentas vão continuar **sempre gratuitos e abertos (Licença MIT)**. No futuro, para o projeto não parar e para quem o mantém poder dedicar-lhe tempo, estão previstos quatro apoios possíveis:

1. **Apoio da comunidade:** doações pontuais ou patrocínios voluntários (como *GitHub Sponsors*).
2. **Parcerias educativas:** colaboração com escolas, universidades ou entidades públicas que queiram usar o LusoCódigo no ensino.
3. **Artigos da marca:** camisolas, autocolantes ou cadernos com o símbolo do LusoCódigo, cuja receita ajude a manter o projeto.
4. **Materiais impressos e formação:** livros, guiões ou oficinas para professores, mantendo todo o software e manuais digitais gratuitos.

> **Estado atual (`0.4.2`):** neste momento **ainda não existem contas de doação nem loja ativas**. Esta secção explica apenas o plano previsto para o futuro.

---

## 5. Como Participar e Contactar

- **Programadores:** rever o código em `fonte/lusocodigo/`, testar em diferentes máquinas e abrir sugestões ou Pedidos de Integração.
- **Professores:** experimentar os exemplos e o [Manual do Iniciante](MANUAL_INICIANTE.md) com alunos e dizer o que funciona ou o que falta.
- **Iniciantes:** testar os exemplos, jogar os programas demo e avisar onde a documentação não estiver clara.
- **Contacto:** [lusocodigo.org](https://lusocodigo.org) · [github.com/lusocodigo](https://github.com/lusocodigo) · `geral@lusocodigo.org` (e `seguranca@lusocodigo.org` para segurança).
