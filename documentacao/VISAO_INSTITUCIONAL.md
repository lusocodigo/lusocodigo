# Visão Institucional e Plano de Sustentabilidade — LusoCódigo

> **Resumo executivo:** O **LusoCódigo** é um projeto educativo e tecnológico aberto (Licença MIT), sem fins lucrativos imediatos, criado para remover a barreira linguística no ensino da computação e construir soberania tecnológica para os países e comunidades de língua portuguesa.

---

## 1. Propósito e Soberania Tecnológica Lusófona

Mais de 260 milhões de pessoas falam Português em todo o mundo, mas quem deseja aprender programação ou compreender como funciona um computador enfrenta quase sempre uma dupla barreira logo no primeiro dia:

1. **Barreira conceptual:** compreender lógica, memória, registos, compiladores e arquitetura de máquinas.
2. **Barreira linguística:** ter de dominar primeiro o inglês técnico para escrever instruções, ler diagnósticos e usar ferramentas básicas.

O **LusoCódigo** existe para eliminar essa segunda barreira sem simplificar nem esconder a realidade técnica do computador. Através de uma progressão pedagógica contínua de **7 níveis** — do binário visual (`0.1`) e hexadecimal (`0.2`), passando pela montagem nativa e portátil (`0.3`, `0.4` e `1`), até à programação estruturada (`2`) e de alto nível (`3`) —, qualquer falante de Português pode aprender toda a cadeia da computação na sua própria língua.

A médio e longo prazo, este ecossistema aberto visa dotar escolas, universidades, centros de formação, empresas e instituições públicas do espaço lusófono de ferramentas próprias, auditáveis e independentes, reforçando a **autonomia educativa e a soberania digital** em língua portuguesa.

---

## 2. Natureza Aberta e Voluntária

- **Código aberto e gratuito para sempre:** o compilador, as tabelas de arquitetura, a biblioteca padrão, a extensão de editor e toda a documentação são distribuídos sob a [Licença MIT](../LICENSE).
- **Trabalho voluntário e comunitário:** o projeto nasce como iniciativa independente e voluntária, sem barreiras de nacionalidade dentro do espaço lusófono e sem dependência de licenças comerciais fechadas.
- **Rigor técnico sem dependências externas:** o núcleo do compilador utiliza apenas a biblioteca padrão do Python (`>= 3.12`), com tipagem estrita (`mypy --strict`) e validação automática multiplataforma em Linux, Windows e macOS.

---

## 3. Transparência sobre a Origem e a Construção do Projeto

A confiança numa iniciativa aberta começa pela honestidade sobre como ela é construída:

- **Origem autodidata e visão pedagógica:** o LusoCódigo foi idealizado por um fundador autodidata em processo contínuo de aprendizagem de programação e arquitetura de computadores, que sentiu na própria pele a dificuldade de começar sem dominar o inglês técnico.
- **Apoio intensivo de Inteligência Artificial na base inicial:** a implementação inicial e a prototipagem rápida do compilador (`0.4.2` — pré-lançamento experimental) foram desenvolvidas com o apoio direto de ferramentas de Inteligência Artificial, guiadas pela visão pedagógica, pelas decisões de linguagem e pelo controlo de qualidade do fundador.
- **Verificação automática e governação rigorosa:** todas as alterações são submetidas a uma suíte extensa de testes automatizados, verificação estrita de tipos, integração contínua multiplataforma e regras explícitas de comportamento e auditoria em [`AGENTS.md`](../AGENTS.md) e [`CONTRIBUTING.md`](../CONTRIBUTING.md).
- **Convite aberto à auditoria humana:** precisamente por estar na fase experimental (`0.4.2`) e ter sido prototipado com apoio de Inteligência Artificial, o projeto está aberto à revisão crítica de programadores experientes, professores, linguistas e estudantes para validar, refinar e consolidar cada módulo em conjunto.

---

## 4. Plano de Sustentabilidade

Um compilador, as suas ferramentas de ensino, os manuais e a extensão de editor exigem tempo contínuo de estudo, manutenção, testes e infraestrutura para não estagnarem.

Embora o LusoCódigo seja e continue a ser **gratuito e aberto (Licença MIT)**, está previsto um **modelo de sustentabilidade** pensado exclusivamente para manter o projeto vivo, financiar a sua evolução e permitir que os seus criadores e futuros mantenedores possam dedicar tempo real ao desenvolvimento e ao apoio à comunidade.

### Pilares previstos de sustentabilidade

1. **Apoio comunitário voluntário:** doações pontuais ou patrocínios recorrentes (por exemplo, *GitHub Sponsors* ou plataformas equivalentes) por parte de utilizadores, profissionais e entusiastas que acreditem na missão.
2. **Apoio institucional, educativo e governamental:** parcerias com escolas, universidades, institutos politécnicos, programas públicos de literacia digital, bolsas de investigação ou entidades dos países lusófonos interessadas em adotar e financiar ferramentas educativas em Português.
3. **Artigos oficiais da marca:** disponibilização futura de artigos físicos oficiais (como camisolas, autocolantes, cadernos ou material gráfico com o emblema do LusoCódigo) cuja receita reverta para a manutenção do projeto.
4. **Conteúdos e serviços educativos futuros:** edições impressas ou guiões didáticos, oficinas, formação para docentes ou suporte técnico institucional, mantendo sempre o compilador e os manuais digitais abertos e gratuitos.

### Compromisso de independência

- Nenhuma funcionalidade essencial do compilador ou da linguagem `.luso` será fechada ou tornada paga.
- Qualquer financiamento recebido destina-se à manutenção técnica, infraestrutura, documentação pedagógica e dedicação de tempo ao projeto.

> **Estado atual das plataformas de apoio:** neste momento (`0.4.2`), **ainda não existem contas ou canais de pagamento ativos**. Esta secção apresenta apenas o plano institucional previsto para a fase de maturidade do projeto.

---

## 5. Como Participar e Contactar

O LusoCódigo só ganha escala e impacto real com participação humana:

- **Programadores e revisores técnicos:** auditar o código em `fonte/lusocodigo/`, rever tabelas de arquitetura, propor melhorias e ajudar a preparar a estabilidade rumo à versão `1.0.0`.
- **Professores e educadores:** testar os níveis pedagógicos e o [Manual do Iniciante](MANUAL_INICIANTE.md) em contexto real de aula e sugerir melhorias didáticas.
- **Estudantes e principiantes:** experimentar os exemplos, reportar onde a documentação ou os diagnósticos ainda não são claros e aprender passo a passo.
- **Instituições e potenciais parceiros:** acompanhar a evolução do projeto e estabelecer contacto através da página oficial em [lusocodigo.org](https://lusocodigo.org), da organização no GitHub em [github.com/lusocodigo](https://github.com/lusocodigo) ou pelo correio eletrónico institucional `geral@lusocodigo.org` (e `seguranca@lusocodigo.org` para comunicações de segurança).
