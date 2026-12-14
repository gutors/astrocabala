---
name: AstroCabala
description: Portal de atendimento do astrólogo cabalístico — mapas, trânsitos, astrocartografia e relatórios PDF.
colors:
  gabinete-green: "#183e33"
  sage-deep: "#245c4a"
  seal-gold: "#c69a45"
  seal-gold-light: "#e0ba68"
  focus-amber: "#b77b18"
  ink: "#172e2b"
  muted: "#506a64"
  muted-print: "#465e58"
  line: "#c7d5cf"
  line-subtle: "#dde7e2"
  field-stroke: "#9bafa6"
  paper: "#ffffff"
  mist: "#edf3ef"
  tinted-paper: "#f7faf8"
  sage-wash: "#e4ece7"
  hover-wash: "#e6f0ec"
  on-dark: "#f4f7f5"
  error: "#a42f28"
  error-wash: "#fdf1ef"
  warning-wash: "#fdf8eb"
  success: "#1b6644"
  success-wash: "#ebf6f0"
  element-fire: "#ae352d"
  element-earth: "#1b6644"
  element-air: "#725204"
  element-water: "#205c96"
typography:
  display:
    fontFamily: "Georgia, serif"
    fontSize: "2.4rem"
    fontWeight: 400
    lineHeight: 1.14
  headline:
    fontFamily: "Georgia, serif"
    fontSize: "1.55rem"
    fontWeight: 400
    lineHeight: 1.14
  title:
    fontFamily: "Georgia, serif"
    fontSize: "1.15rem"
    fontWeight: 400
    lineHeight: 1.2
  brand:
    fontFamily: "Georgia, serif"
    fontSize: "22px"
    fontWeight: 400
    lineHeight: 1
    letterSpacing: "0.06em"
  body:
    fontFamily: "system-ui, sans-serif"
    fontSize: "16px"
    fontWeight: 400
    lineHeight: 1.5
  label:
    fontFamily: "system-ui, sans-serif"
    fontSize: "13.5px"
    fontWeight: 600
    lineHeight: 1.3
  overline:
    fontFamily: "system-ui, sans-serif"
    fontSize: "13px"
    fontWeight: 600
    lineHeight: 1.2
    letterSpacing: "0.04em"
rounded:
  sm: "5px"
  md: "8px"
  lg: "10px"
  pill: "999px"
spacing:
  xs: "6px"
  sm: "12px"
  md: "16px"
  lg: "24px"
  xl: "32px"
components:
  button-primary:
    backgroundColor: "{colors.sage-deep}"
    textColor: "{colors.paper}"
    typography: "{typography.label}"
    rounded: "{rounded.sm}"
    padding: "11px 18px"
  button-primary-hover:
    backgroundColor: "{colors.gabinete-green}"
  button-secondary:
    backgroundColor: "{colors.sage-wash}"
    textColor: "{colors.ink}"
    rounded: "{rounded.sm}"
    padding: "11px 18px"
  header-action:
    backgroundColor: "{colors.gabinete-green}"
    textColor: "{colors.paper}"
    rounded: "{rounded.sm}"
    padding: "8px 14px"
  input:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.sm}"
    padding: "10px"
    height: "44px"
  panel:
    backgroundColor: "{colors.paper}"
    rounded: "{rounded.lg}"
    padding: "24px"
  chip:
    backgroundColor: "{colors.tinted-paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.pill}"
    padding: "6px 12px"
  chip-active:
    backgroundColor: "{colors.sage-deep}"
    textColor: "{colors.paper}"
  tag:
    backgroundColor: "{colors.sage-wash}"
    textColor: "{colors.ink}"
    rounded: "{rounded.pill}"
    padding: "2px 8px"
  site-header:
    backgroundColor: "{colors.gabinete-green}"
    textColor: "{colors.paper}"
    padding: "16px 24px"
---

# Design System: AstroCabala

## Overview

**Creative North Star: "O Gabinete do Astrólogo"**

O AstroCabala é a mesa de trabalho de um astrólogo cabalístico: papel claro, instrumentos precisos e um único selo dourado que assina o trabalho. A interface não encena misticismo; ela organiza dados de nascimento, mapas, trânsitos e relatórios com a sobriedade de um gabinete bem cuidado. O mistério fica no conteúdo — glifos, rodas zodiacais, linhas planetárias — e o chrome ao redor recua.

O humor é **sóbrio, confiável, contemplativo e artesanal**. A densidade é de ferramenta (Operate): formulários compactos, tabelas legíveis, painéis com bordas finas sobre um fundo verde-névoa. A personalidade aparece em detalhes precisos: o cabeçalho verde-gabinete com filete dourado, títulos em Georgia, o anel de foco âmbar, os glifos coloridos pelos quatro elementos.

A mesma identidade atravessa a web e os PDFs (WeasyPrint): faixa institucional verde-profunda com filete ouro no topo, cabeçalhos de página em versalete Georgia e um colofão autoral ao final. Um relatório impresso e a tela do portal devem parecer saídos do mesmo gabinete.

**Key Characteristics:**
- Fundo verde-névoa (`mist`) com painéis brancos de borda fina; profundidade por tom e filete, não por sombra.
- Serifa Georgia para títulos e marca; system-ui para tudo que é operacional.
- Um único verde de ação (`sage-deep`) e um ouro reservado para assinatura e foco.
- Cor semântica forte só onde carrega significado astrológico (elementos, aspectos tensos/harmônicos).
- Mobile-first de verdade: tabelas viram fichas, ações do cabeçalho viram drawer.

## Colors

Uma paleta de verdes profundos e neutros esverdeados, pontuada por ouro como selo e por quatro cores elementares reservadas ao conteúdo astrológico. Na interface web, todos os tokens vivem num único `:root` em `portal/static/tokens.css`.

### Primary
- **Verde Gabinete** (gabinete-green): a cor da casa. Cabeçalho do site, drawer mobile, faixa institucional dos PDFs, `theme-color` do PWA e estado hover do botão primário. Sempre como superfície grande e escura, com texto claro por cima.
- **Verde Sálvia Profundo** (sage-deep): a cor de ação. Botões primários, chips e segmentos ativos, links de ação, item ativo da navegação administrativa, `accent-color` de radios e checkboxes.

### Secondary
- **Ouro Selo** (seal-gold): o filete de assinatura. Borda inferior de 2px do cabeçalho, borda do drawer, contorno do avatar, filete da faixa dos PDFs. Nunca preenche áreas.
- **Ouro Selo Claro** (seal-gold-light): a versão do ouro sobre fundo escuro — acento do logo na faixa, botão "Instalar app" (em washes translúcidos de 14–26%).

### Tertiary
- **Âmbar Foco** (focus-amber): anel de foco universal (`outline: 3px solid`, offset 2px) e borda esquerda de avisos. É a única cor de foco do sistema.
- **Elementos** (element-fire, element-earth, element-air, element-water): Fogo, Terra, Ar e Água na roda zodiacal, nos pills de aspectos (tenso = fogo, harmônico = terra, portal = água) e nas linhas da astrocartografia. Cada elemento tem um par claro para preenchimento (`#f2b0a8`, `#c2e3cc`, `#f9de80`, `#c2ddf4`).

### Neutral
- **Tinta** (ink): todo texto principal. Um preto esverdeado, nunca `#000`.
- **Musgo Apagado** (muted): texto secundário, leads, hints, cabeçalhos de tabela. Nos PDFs usa-se **muted-print**, um grau mais escuro, para sobreviver à impressão.
- **Filete** (line): bordas de painéis, divisores de tabela, contornos de chips.
- **Contorno de Campo** (field-stroke): borda de inputs e selects — mais escura que `line` para dar affordance.
- **Névoa** (mist): fundo de página.
- **Papel** (paper) e **Papel Tingido** (tinted-paper): superfícies de painéis e sub-caixas internas.
- **Sálvia Lavada** (sage-wash) e **Lavado de Hover** (hover-wash): botão secundário, tags, nav admin inativa, hover de itens de lista.
- **Sobre Escuro** (on-dark): texto claro em superfícies verde-gabinete.

### Named Rules
**The One Seal Rule.** O ouro é filete e assinatura, nunca preenchimento. Se o ouro ocupa mais que uma linha de 2px ou um contorno, está errado.

**The Elements Belong to the Sky Rule.** Vermelho, verde-terra, ocre e azul elementares só aparecem para significar algo astrológico. Estados de interface usam seus próprios washes (erro, aviso, sucesso), mesmo quando o matiz coincide.

## Typography

**Display Font:** Georgia (com serif)
**Body Font:** system-ui (com sans-serif)
**PDF Body Font:** Arial (com sans-serif), para metadados e rodapés impressos

**Character:** Uma serifa clássica e calma para a voz do astrólogo — títulos, marca, nomes — contra uma sans de sistema neutra para a máquina — formulários, tabelas, botões. O contraste é de papel e instrumento.

### Hierarchy
- **Display** (400, 2.4rem / 2rem no mobile, 1.14): H1 de página. No login, até `clamp(2.2rem, 4vw, 3.4rem)` com `text-wrap: balance`.
- **Headline** (400, 1.55rem, 1.14): H2 de seções e painéis.
- **Title** (400, 1.15rem, 1.2): H3 de inspetores e cards (astrocartografia, trânsitos).
- **Brand** (400, 22px, letter-spacing 0.06em): wordmark "AstroCabala" no cabeçalho e drawer. Nos PDFs vira versalete 700 com 0.1–0.13em.
- **Body** (400, 16px, 1.5): texto corrido, com parágrafos limitados a 72ch.
- **Label** (600, 13.5px): rótulos de campo, botões compactos, chips (13–14.5px). Botão padrão a 600 16px.
- **Overline** (600, 13px, 0.04em, MAIÚSCULAS): cabeçalhos de tabela e rótulos de ficha no mobile (11px).

### Named Rules
**The Serif Speaks, Sans Works Rule.** Georgia só para títulos, marca e nomes autorais. Qualquer coisa clicável, editável ou tabular é system-ui.

**The Tabular Numbers Rule.** Datas, horas, coordenadas, graus e UTC usam `font-variant-numeric: tabular-nums`.

## Layout

Coluna central de no máximo 1100px (`main`: padding 32px 24px 80px; mobile 20px 16px 64px). O cabeçalho estende o fundo até a borda e alinha o conteúdo à mesma coluna com `padding: 16px max(24px, calc((100vw - 1100px) / 2))`.

O grid principal é `.layout` (2fr / minmax(240px, 1fr), gap 28px) para formulário + coluna lateral; `.grid` de duas colunas (gap 16px) para campos. Formulários de intake usam linhas de 2 colunas com gap 10–12px e gap vertical de 16px. Ferramentas de largura total (mapa de astrocartografia) quebram a coluna e ocupam 100vw, com um inspetor lateral de 340px.

Breakpoints observados: 960/920/900px (ferramentas colapsam o inspetor), 820px (login empilha), **700px (breakpoint principal: tudo vira uma coluna)** e 360px (cabeçalho compacta ainda mais). Alvos de toque de 44px nos campos.

### Named Rules
**The Table-to-Card Rule.** Abaixo de 700px, `table.data` vira lista de fichas: `thead` some, cada `td` mostra seu `data-label` em overline. Nunca scroll horizontal em tabela no celular.

## Elevation & Depth

O sistema é plano por padrão. Profundidade vem de tom (névoa → papel → papel tingido) e de filetes de 1px. Sombras existem apenas em camadas que flutuam sobre o conteúdo, sempre com sombra tingida de verde (`rgba(23, 46, 43, …)` ou `rgba(10, 28, 22, …)`), nunca preto puro.

### Shadow Vocabulary
- **Hairline lift** (`box-shadow: 0 1px 3px rgba(23, 46, 43, 0.18)`): segmento selecionado num controle segmentado; botão de login em repouso (`0 1px 2px … .08`).
- **Dropdown** (`box-shadow: 0 10px 26px rgba(23, 46, 43, 0.14)`): resultados de busca de cidade, autocomplete do mapa.
- **Drawer** (`box-shadow: -12px 0 36px rgba(10, 24, 19, 0.35)`): drawer mobile lateral.
- **Modal** (`box-shadow: 0 24px 64px rgba(10, 28, 22, 0.32)`): diálogos e modal da Mandala, sobre backdrop `rgba(16, 38, 32, 0.56)`.

### Named Rules
**The Flat-At-Rest Rule.** Painéis, cards e tabelas não têm sombra. Se algo não flutua sobre outro conteúdo, sua separação é borda e tom.

## Shapes

Cantos suavemente arredondados, sem nada pontiagudo nem bolhoso. Três raios principais: **5px** para controles base (botões, inputs, ações do cabeçalho), **8px** para a maioria dos contêineres internos (sub-caixas, segmentados, dropdowns, alertas, cards de ferramenta) e **10px** para o painel de página. Pills (999px) para tags, chips, status do usuário e avatar. Nos PDFs, raios em milímetros (1.5–2mm).

Bordas são sempre 1px sólidas; a exceção é a borda esquerda de 4px em avisos e erros e o filete dourado de 2px (1.5pt no PDF) nas superfícies verde-gabinete.

## Components

Precisos e discretos — instrumentos de trabalho, não ornamentos.

### Buttons
- **Shape:** cantos suaves (5px; 8px em botões de largura total do intake e no login).
- **Primary:** fundo sálvia profundo, texto branco, 600 16px, padding 11px 18px. Hover escurece para verde gabinete.
- **Hover / Focus:** transições de 140–180ms em background, border e sombra. Foco: anel âmbar de 3px com offset 2px.
- **Secondary:** fundo sálvia lavada, texto tinta.
- **Link button:** texto sálvia profundo sublinhado (offset 3px), 600 12.5px; hover ganha wash `hover-wash`.
- **On-dark (cabeçalho/drawer):** borda branca 28–34%, fundo branco 8–10%, hover 18%. O botão "Instalar" usa o mesmo padrão em ouro claro.

### Chips
- **Style:** pill, fundo papel tingido, borda `line` (ou `#b5c6be`), texto tinta 500–600 13–13.5px.
- **State:** hover troca borda para sálvia profundo; ativo preenche com sálvia profundo e texto branco; silenciado a 45% de opacidade. Chips de camada do mapa levam um ponto colorido de 9px.

### Tags / Pills semânticos
- Pill de 12px 600 com trio fundo-claro / texto-escuro / borda-média: trânsito (verde), natal (ouro), tenso (fogo), harmônico (terra), portal (água), neutro. Tag `off` em rosa apagado.

### Cards / Containers
- **Corner Style:** 10px (painel de página), 8–9px (cards internos).
- **Background:** papel sobre névoa; sub-caixas em papel tingido.
- **Shadow Strategy:** nenhuma (ver Flat-At-Rest).
- **Border:** 1px `line`.
- **Internal Padding:** 24px (18px 16px no mobile); cards internos 12–14px.

### Inputs / Fields
- **Style:** fundo branco, borda 1px `field-stroke`, raio 5–6px, padding 9–11px, altura mínima 44px, 15–16px.
- **Focus:** anel âmbar de 3px, offset 2px.
- **Error:** mensagem inline 600 13px em vermelho (`#9e2a23`); bloco de erro com borda esquerda de 4px e wash rosado.
- **Segmented control:** trilho papel tingido com borda `field-stroke`, raio 8px, padding 3px; opção ativa em sálvia profundo com hairline lift.

### Navigation
- **Site header:** verde gabinete, filete dourado de 2px embaixo, logo 32px + wordmark Georgia. Ações à direita em botões on-dark; pill do usuário com ponto verde-menta de status.
- **Mobile:** abaixo de 700px o wordmark some, o menu do usuário vira um gatilho hambúrguer de 38px que abre um drawer lateral (min(300px, 84vw)) verde gabinete com borda dourada, nav em blocos de 12px 14px, rodapé com avatar de iniciais, instalar e sair.
- **Admin nav:** pills retangulares (5px) em sálvia lavada; a página atual em sálvia profundo com texto branco.

### Brand Banner & Colophon (PDF)
Faixa institucional sangrando as margens do A4: verde gabinete, filete dourado 1.5pt, logo em ouro claro, nome em versalete Georgia 700 com 0.13em, astrólogo e e-mail à direita (e-mail em `#e8cf90`). Páginas seguintes têm cabeçalho corrido com "ASTROCABALA" em Georgia 7.6pt e numeração "n / total". O colofão final é uma caixa `on-dark` com borda `#cbd7d0`, logo, nome, função e nota em itálico Georgia.

### Zodiac Wheel & Astro Map (Signature)
A roda natal colore signos pelos quatro elementos (traço escuro + preenchimento claro). O mapa de astrocartografia dessatura os tiles OSM (`saturate(0.55) brightness(1.04) contrast(0.95)`) para que as linhas planetárias coloridas sejam a única informação saturada na tela.

## Do's and Don'ts

### Do:
- **Do** usar `gabinete-green` apenas para superfícies de marca grandes (cabeçalho, drawer, faixa do PDF) e `sage-deep` para toda ação.
- **Do** acompanhar toda superfície verde gabinete com o filete dourado de 2px.
- **Do** usar o anel âmbar (`3px solid`, offset 2px) em todo elemento focável.
- **Do** manter números de data/hora/grau em `tabular-nums`.
- **Do** converter tabelas em fichas e o menu em drawer abaixo de 700px; testar em 390×844.
- **Do** tingir sombras de verde e reservá-las a dropdowns, drawers e modais.
- **Do** consumir cores, raios, sombras e durações via `var(--*)` de `portal/static/tokens.css` em vez de literais soltos na interface web.
- **Do** honrar `prefers-reduced-motion` em animações de entrada (sheets, diálogos).

### Don't:
- **Don't** preencher áreas com ouro nem usar ouro como cor de botão.
- **Don't** usar as cores elementares para estados de interface ou decoração.
- **Don't** colocar sombra em painéis, cards ou tabelas em repouso.
- **Don't** usar Georgia em botões, campos, tabelas ou rótulos.
- **Don't** usar preto puro (`#000`) para texto ou sombras.
- **Don't** introduzir um segundo verde de ação ou uma segunda cor de foco.
