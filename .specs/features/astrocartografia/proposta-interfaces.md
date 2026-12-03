# Proposta: Duas Interfaces, Dois Guias e a Ponte via PDF

Esta proposta desenha como a **Abordagem Híbrida em Camadas** (com tom neutro e Nodos Lunares explicados) se desdobra em **duas experiências complementares** — uma para o **Astrólogo** e outra para o **Cliente** — conectadas pelo mesmo estudo e pelo **PDF**.

---

## 1. Visão Geral do Fluxo

```mermaid
flowchart LR
    A["Estúdio do Astrólogo\n(4 Camadas completas)"] --> B["Curadoria de até 4 Cidades\n+ Nota personalizada"]
    B --> C["PDF Personalizado\n(Guia + Curadoria + Mapas)"]
    B --> D["Link Exclusivo do Cliente\n(Interface Simplificada)"]
    D --> E["Cliente vê as 4 cidades\ne explora outras com segurança"]
```

A ideia central é **evitar retrabalho**: tudo o que o astrólogo seleciona e comenta na sua interface alimenta automaticamente tanto o **PDF** quanto a **Interface do Cliente**.

---

## 2. Interface 1: Estúdio do Astrólogo

**Objetivo:** dar velocidade e rigor técnico nas **4 camadas**, permitindo sair da pergunta do cliente até **até 4 cidades recomendadas** com clareza.

### O que aparece na tela do Astrólogo
1. **Seletor de Pergunta / Objetivo (Camada 1):**
   - Atalhos de objetivo (*Carreira*, *Prosperidade*, *Amor*, *Lar e Paz*, *Estudos*, *Vitalidade*, *Propósito*) + horizonte (*Viagem curta*, *Temporada*, *Moradia fixa*).
   - Ao clicar em um objetivo, o mapa destaca automaticamente as linhas correspondentes agrupadas nos 3 perfis neutros (**Fluxo**, **Construção**, **Transformação/Propósito**), mas o astrólogo continua podendo ligar/desligar qualquer astro ou ângulo manualmente.
2. **Cartão de Contexto Natal (Camada 2 — *Sugestão nova*):**
   - Como o Portal já calcula o Mapa Natal do cliente, podemos exibir um resumo compacto na própria tela da astrocartografia:
     - **Seita:** Mapa Diurno ou Noturno (indicando rapidamente quais planetas tendem a fluir com mais naturalidade).
     - **Condição dos Planetas:** signo, casa natal e aspectos principais (ex.: alerta discreto se uma linha de Vênus envolve quadratura natal com Saturno).
3. **Inspetor Técnico Completo (Camadas 3 e 4):**
   - Distância exata em km, Zênites, Parans na latitude, troca entre `In Mundo` e `Zodiacal`, Radar de Cidades com raio ajustável e comparação de até **4 Mapas Relocados**.
4. **Painel de Curadoria ("Entrega para o Cliente"):**
   - Permite fixar **até 4 cidades sugeridas**.
   - Para cada cidade, o astrólogo define:
     - **Objetivo principal** (ex.: *Carreira*, *Moradia*, *Amor*, *Propósito*)
     - **Horizonte indicado** (*Viagem*, *Temporada*, *Moradia*)
     - **Nota do astrólogo** (1 parágrafo explicando *por que* aquela cidade faz sentido para o cliente).
   - Botões finais: **Exportar PDF do Cliente** e **Copiar link da Visão do Cliente**.

### Guia do Astrólogo (Playbook Técnico)
Um guia estruturado em formato de **protocolo de atendimento** (acessível em um drawer/modal ou página própria):
- **Roteiro das 4 Camadas:** passo a passo de 10 minutos para conduzir a leitura.
- **Matriz Completa:** *Pergunta do cliente × Ângulo × Planetas/Nodos por perfil (Fluxo, Construção, Transformação)*.
- **Guia de Nodos Lunares na Astrocartografia:** quando usar `Nodo Norte` (crescimento, propósito, novos rumos) e `Nodo Sul` (familiaridade, talentos já consolidados, repouso/revisão).
- **Checklist da Camada 2 e 4:** como usar Seita, aspectos natais, Parans e Mapa Relocado para desempatar duas cidades parecidas.
- **Boas práticas de linguagem neutra:** como traduzir linhas de Construção/Transformação para o cliente sem gerar medo ou fatalismo.

---

## 3. Interface 2: Experiência do Cliente

**Objetivo:** acolher quem entende pouco ou nada de astrologia, valorizar a curadoria do astrólogo e permitir que o cliente explore novas cidades **sem se perder em 48 linhas**.

### O que aparece na tela do Cliente
1. **Bloco 1 (Topo) — "Cidades Selecionadas para Você" (até 4 cards):**
   - É a primeira coisa que o cliente vê ao abrir o link.
   - Cada card traz: nome da cidade, selo de tema e horizonte (ex.: *Lar e Paz · Moradia*), o comentário escrito pelo astrólogo e o botão **"Ver no mapa"** (que aproxima a cidade e acende apenas as linhas atuantes ali).
2. **Bloco 2 — Mapa Interativo em Modo Guiado:**
   - **Abre limpo** (em vez de 48 linhas simultâneas): mostra o ponto de nascimento e os marcadores dourados das cidades selecionadas pelo astrólogo.
   - **Barra simples "O que você quer explorar?"**: botões de intenção (*Carreira*, *Amor*, *Lar e Paz*, *Prosperidade*, *Estudos*, *Vitalidade*, *Propósito*). Ao escolher um tema, o mapa acende apenas as linhas daquele objetivo, já identificadas em linguagem humana:
     - Ex.: em vez de apenas `Júpiter MC`, mostra **Júpiter · Carreira (Fluxo)**.
   - **Busca livre de cidades:** o cliente pode pesquisar qualquer outra cidade do mundo. Ao clicar, o painel lateral mostra:
     - As linhas próximas traduzidas em linguagem simples + selo de perfil (*Fluxo*, *Construção* ou *Transformação*).
     - Explicação clara dos planetas e dos **Nodos Lunares** quando aparecerem.
     - Uma nota gentil lembrando que, para decisões grandes (como morar fora), vale validar com o astrólogo o mapa natal e o mapa relocado daquela nova cidade.
3. **O que fica oculto por padrão para não assustar:**
   - Sem seletor técnico de `In Mundo` vs. `Zodiacal`, sem tabela crua de graus/cúspides e sem painel complexo de Parans técnicos. (Se desejar, pode existir um link discreto *"Ver detalhes técnicos"* recolhido).

### Guia do Cliente (Leve e Visual)
Integrado tanto em uma seção recolhível/modal na tela quanto nas primeiras páginas do PDF:
- **"Como ler seu mapa em 3 passos":**
  1. Comece pela sua intenção (Carreira, Lar, Identidade ou Relações — os 4 ângulos explicados sem jargão).
  2. Entenda os 3 ritmos de energia (**Fluxo**, **Construção** e **Transformação**).
  3. Considere o tempo da experiência (viagem curta vs. temporada vs. moradia definitiva).
- **Mini-guia dos Astros (incluindo Nodos Lunares):** 1 frase direta e humana para cada planeta e para o Nodo Norte e Nodo Sul.
- **Como usar as cidades selecionadas + explorar novas:** explica a diferença entre a curadoria feita pelo astrólogo (que já passou pelas 4 camadas) e a exploração livre (Camada 1).

---

## 4. O PDF como Ponte

O PDF atual ([astrocartography_pdf.html](file:///Users/gutors/Developer/portaldeautoconhecimento/portal/templates/astrocartography_pdf.html)) já tem uma base muito boa. Podemos evoluí-lo para esta sequência:
1. **Página 1 — Mapa Mundial + Mini-Guia do Cliente:** mapa global limpo + bloco visual explicando os 4 cenários (`MC/IC/ASC/DSC`) e os 3 perfis (*Fluxo*, *Construção*, *Transformação*).
2. **Página 2 — Curadoria do Astrólogo (até 4 cidades):** resumo comparativo das cidades selecionadas, com objetivo, horizonte e a nota personalizada de cada uma (+ link/QR Code opcional para abrir a versão interativa).
3. **Páginas seguintes — Detalhamento por Cidade:** mapa regional/destaque + leitura amigável das linhas + mapa relocado simplificado (ou completo, se o astrólogo optar por incluir).

---

## 5. Sugestões de Modificação / Melhorias Práticas

Aproveitando o que já existe hoje no código do Portal, sugiro estas 4 melhorias que elevam muito o valor percebido:

1. **Subir o limite de cidades de `3` para `4`:** hoje `MAX_RELOCATED_CITIES = 3` em [astrocartography.py](file:///Users/gutors/Developer/portaldeautoconhecimento/portal/astrocartography.py). Subir para `4` alinha perfeitamente com a sua ideia e ainda cabe bem em um grid 2×2 na tela do cliente e no PDF.
2. **Nota individual por cidade (em vez de apenas uma nota geral):** hoje o PDF tem um bloco único de anotações. Ter uma nota curta *por cidade selecionada* + tag de objetivo deixa a entrega muito mais pessoal e fácil de o cliente consultar depois.
3. **Link exclusivo de compartilhamento para o cliente:** a tela do astrólogo tem acesso à lista de `Atendimentos` e ao mapa natal completo. Criar uma rota dedicada para o cliente (via link com token único daquele atendimento) garante privacidade total — o cliente só vê o próprio mapa, sem menu administrativo.
4. **Cartão automático da Camada 2 (Mapa Natal) na tela do Astrólogo:** sem precisar criar um motor astrológico novo, podemos aproveitar o cálculo natal que o Portal já faz para mostrar *"Mapa Diurno/Noturno"* e os aspectos principais de cada planeta ao lado do mapa astrocartográfico, acelerando muito a sua análise.
