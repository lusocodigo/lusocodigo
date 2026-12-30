# Visão do Projeto e Sustentabilidade — LusoCódigo

> **Resumo:** O **LusoCódigo** é um projeto educativo e de código aberto (Licença MIT), sem fins lucrativos imediatos, criado para que qualquer pessoa possa aprender a programar e perceber como o computador funciona totalmente em Português.

---

## 1. Para que existe o LusoCódigo

Quem começa a aprender programação em Português enfrenta quase sempre dois problemas logo no início:

1. Perceber a lógica de um programa, a memória e o funcionamento do computador.
2. Ter de saber inglês ou decorar siglas curtas para escrever instruções, ler erros e usar as ferramentas.

O **LusoCódigo** tem **7 níveis** ligados entre si — do binário visual (`0.1`) e hexadecimal (`0.2`), passando pela montagem (`0.3`, `0.4` e `1`), até à programação estruturada (`2`) e de alto nível (`3`). Quem quiser pode começar pelo mais simples (Nível 3) ou pelo mais baixo (Nível 0.1) e ir explorando ao seu ritmo.

Um único ficheiro `.luso` compila diretamente para Windows, Linux, macOS, Android (`.apk`) e navegador (*WebAssembly*), sem precisar de bibliotecas externas.

---

## 2. Código Aberto e Simples de Verificar

- **Gratuito e aberto:** o compilador, as tabelas de arquitetura, a biblioteca padrão, a extensão de editor e a documentação usam a [Licença MIT](../LICENSE).
- **Sem dependências externas:** o compilador usa apenas a biblioteca padrão do Python (`>= 3.12`), com tipagem estrita (`mypy --strict`) e testes automáticos em Linux, Windows e macOS.
- **Para toda a comunidade:** aberto a estudantes, professores, programadores e qualquer pessoa que queira usar, testar ou melhorar o projeto.

---

## 3. Origem e uso de Inteligência Artificial

- **Objetivo do projeto:** o LusoCódigo nasceu da ideia de ter uma linguagem totalmente em Português, sem necessidade de saber inglês ou decorar siglas curtas. Não pretende reinventar a roda, mas sim criar uma comunidade mais forte em língua portuguesa com apoio da Inteligência Artificial — mesmo com a IA a assumir cada vez mais a escrita de código, ter tudo em Português facilita aprender lógica e depurar código.
- **Testes e revisão:** toda a base de código é validada automaticamente (`mypy --strict`, `pytest`, integração contínua multiplataforma) e segue regras explícitas em [`AGENTS.md`](../AGENTS.md), [`CONTRIBUTING.md`](../CONTRIBUTING.md) e [`ARQUITETURA.md`](ARQUITETURA.md). O projeto está aberto à revisão e contribuição de qualquer pessoa.

---

## 4. Plano de Sustentabilidade

O compilador, os manuais e as ferramentas vão continuar **sempre gratuitos e abertos (Licença MIT)**. No futuro, para o projeto não parar e para quem o mantém poder dedicar-lhe tempo, estão previstos quatro apoios possíveis:

1. **Apoio da comunidade:** doações pontuais ou patrocínios voluntários (como *GitHub Sponsors*).
2. **Parcerias educativas:** colaboração com escolas, universidades ou entidades públicas que queiram usar o LusoCódigo no ensino.
3. **Artigos da marca:** camisolas, autocolantes ou cadernos com o símbolo do LusoCódigo, cuja receita ajude a manter o projeto.
4. **Materiais impressos e formação:** livros, guiões ou oficinas para professores, mantendo todos os programas, ferramentas e manuais digitais gratuitos.

> **Estado atual (`0.4.3`):** neste momento **ainda não existem contas de doação nem loja ativas**. Esta secção explica apenas o plano previsto para o futuro.

---

## 5. Como Participar e Contactar

- **Programadores:** rever o código em `fonte/lusocodigo/`, testar em diferentes máquinas e abrir sugestões ou Pedidos de Integração.
- **Professores:** experimentar os exemplos e o [Manual do Iniciante](MANUAL_INICIANTE.md) com alunos e dizer o que funciona ou o que falta.
- **Iniciantes:** testar os exemplos, experimentar os programas de demonstração e avisar onde a documentação não estiver clara.
- **Contacto:** [lusocodigo.org](https://lusocodigo.org) · [github.com/lusocodigo](https://github.com/lusocodigo) · `geral@lusocodigo.org` (e `seguranca@lusocodigo.org` para segurança).
