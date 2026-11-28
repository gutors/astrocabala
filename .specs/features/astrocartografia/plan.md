# Astrocartografia

**Approved**: 2026-11-27 - user: "aprovo o plano. Pode seguir com implementacao."
**Settled mid-build:** none
**Review:** sent at deb7d2e
**Fix pass:** done - populated Brazilian IBGE seat populations from GeoNames BR data, scoped city radar to the active region bbox (unless country is set), documented world_50m -> world_110m fallback, deduplicated selected bodies, fixed high-latitude segment pre-filtering, and preserved full edit context on uncertain-chart 400 fallback

## Problem

Hoje o astrólogo gera e revisa apenas o mapa natal cabalístico em [app.py](file:///Users/gutors/Developer/portaldeautoconhecimento/portal/app.py), sem nenhum recurso no aplicativo para visualizar linhas astrocartográficas, identificar cidades próximas às linhas planetárias ou comparar mapas relocados para cidades de interesse da cliente. Quando uma cliente pergunta sobre moradia, viagem ou mudança de país, o astrólogo precisa sair do sistema local, digitar os dados novamente em sites externos (como Astro.com ou Astro-Seek), conferir manualmente cidades no mapa e montar material separado fora do fluxo de atendimento. A solicitação do usuário em [request.md](file:///Users/gutors/Developer/portaldeautoconhecimento/.specs/features/astrocartografia/request.md) registra a necessidade de pesquisar e disponibilizar o mapa astrocartográfico como função extra independente; não há evidência quantitativa de volume de atendimentos no pedido.

Quando esta entrega entrar no ar, a partir de qualquer atendimento com horário exato já calculado, o astrólogo abre uma tela dedicada de Astrocartografia 100% offline, alterna entre os métodos *In Mundo* e *Zodiacal* com orientação clara de uso, explora o mapa-múndi e recortes regionais com radar automático de cidades, compara até 3 mapas relocados e exporta um PDF astrocartográfico independente vinculado ao mesmo atendimento.

## Shape

Esta funcionalidade reutiliza o motor `pysweph` com as efemérides locais `.se1` ([natal.py](file:///Users/gutors/Developer/portaldeautoconhecimento/portal/natal.py)), o catálogo offline IBGE + GeoNames ([locations.py](file:///Users/gutors/Developer/portaldeautoconhecimento/portal/locations.py)), a mandala `wheel_svg` ([wheel.py](file:///Users/gutors/Developer/portaldeautoconhecimento/portal/wheel.py)), os glifos vetoriais ([glyphs.py](file:///Users/gutors/Developer/portaldeautoconhecimento/portal/glyphs.py)), o renderizador WeasyPrint com `_safe_fetch` ([pdf.py](file:///Users/gutors/Developer/portaldeautoconhecimento/portal/pdf.py)) e a persistência SQLite ([storage.py](file:///Users/gutors/Developer/portaldeautoconhecimento/portal/storage.py)), evitando duplicar cálculos astronômicos ou bases geográficas. Todas as regras que alteram o resultado — cálculo de curvas MC/IC/ASC/DSC, alternância *In Mundo*/*Zodiacal*, filtragem de astros, recorte regional, cálculo de distância geodésica e ordenação do radar de cidades, relocação de casas e bloqueios de incerteza/fuso — vivem em módulos Python sob `portal/` diretamente cobertos pela suíte `unittest` em `tests/`.

1. Requisição local autenticada por host/CSRF entra em `portal/app.py` (exists) na rota `/mapas/<chart_id>/astrocartografia` e lê `chart` e `appointment` via `portal/storage.py` (exists).
2. `portal/astrocartography.py` (door 3) valida se o mapa tem horário exato (sem `uncertainty`), calcula as linhas MC, IC, ASC e DSC em `in_mundo` ou `zodiacal` via `pysweph`, calcula mapas relocados delegando a `portal/natal.py` (exists) (`calculate_instant`) e cruza linhas com cidades de `data/catalog.sqlite` via `portal/locations.py` (exists).
3. `portal/astrocartography_svg.py` (new) lê a geometria vetorial offline em `data/maps/` (door 2), aplica projeção e recorte (`world` ou região selecionada), desenha linhas, glifos via `portal/glyphs.py` (exists) e marcadores de cidades em SVG inline.
4. `portal/storage.py` (exists) persiste rascunhos em `astrocartography_drafts` e PDFs imutáveis em `astrocartography_exports` (door 1).
5. `portal/astrocartography_pdf.py` (new) monta o HTML com SVG inline, tabelas de cidades, mandalas relocadas via `portal/wheel.py` (exists) e notas autorais, renderiza com WeasyPrint sob `_safe_fetch` e devolve o PDF binário ou prévia HTML em `portal/app.py` (exists).

```mermaid
flowchart LR
    A["1. portal/app.py (exists)\nRotas /astrocartografia"] --> B["2. portal/astrocartography.py (door 3)\nLinhas MC/IC/ASC/DSC, Radar e Relocação"]
    B --> C["2b. portal/natal.py (exists)\ncalculate_instant (mapa relocado)"]
    B --> D["2c. portal/locations.py (exists)\ncatalog.sqlite (cidades)"]
    B --> E["3. portal/astrocartography_svg.py (new)\nSVG offline + data/maps/ (door 2)"]
    E --> H["3b. portal/glyphs.py (exists)\nGlifos vetoriais"]
    E --> F["5. portal/astrocartography_pdf.py (new)\nHTML + WeasyPrint"]
    F --> I["5b. portal/wheel.py (exists)\nMandala relocada"]
    A --> G["4. portal/storage.py (exists)\nastrocartography_drafts & exports (door 1)"]
    F --> G
```

**Changes underneath**

| Front | What changes |
| --- | --- |
| domain | Nenhum termo do mapa natal muda de significado; adicionam-se os conceitos independentes de `method` (`in_mundo` / `zodiacal`), `region` (`south_america`, `europe`, `north_america`, `asia_oceania`), `radar` de cidades e `relocated_chart`. |
| stored data | Adição de duas novas tabelas (`astrocartography_drafts` e `astrocartography_exports`) em `data/atendimentos.sqlite` com `CREATE TABLE IF NOT EXISTS`; nenhuma migração ou backfill nas tabelas `appointments`, `charts`, `revisions` ou `exports`. |
| readers | `portal/templates/edit.html` (exists) ganha um link/ação para abrir `/mapas/<chart_id>/astrocartografia` e exibir o aviso quando o horário for incerto; `portal/pdf.py` e o relatório cabalístico de 4–5 páginas não são alterados. |

```mermaid
erDiagram
    appointments ||--o{ charts : "has"
    charts ||--o{ revisions : "has"
    revisions ||--o{ exports : "produces"
    charts ||--o{ astrocartography_drafts : "configures"
    astrocartography_drafts ||--o{ astrocartography_exports : "produces"
```

New: `astrocartography_drafts` (configuração da leitura astrocartográfica vinculada a `charts`) e `astrocartography_exports` (PDFs binários imutáveis vinculados a `astrocartography_drafts`). One-way constraints: `astrocartography_drafts.chart_id` referencia `charts(id)` com `FOREIGN KEY`; `astrocartography_exports.draft_id` referencia `astrocartography_drafts(id)` com `FOREIGN KEY` e `pdf` só aceita payload `%PDF-` (door 1).

## Surface

| Route | In | Out | Status | Who |
| --- | --- | --- | --- | --- |
| `GET /mapas/<int:chart_id>/astrocartografia` | `method` (`in_mundo` ou `zodiacal`), `region`, `bodies` (repetível), `radius_km`, `country` | HTML da tela de Astrocartografia com SVG inline, tabela de cidades e controles | `200`, `400`, `403`, `404` | Somente host local (`127.0.0.1`/`localhost`); demais recebem `403` |
| `POST /mapas/<int:chart_id>/astrocartografia/rascunho` | `csrf`, `method`, `region`, `bodies`, `radius_km`, `relocated_location_ids` (0..3), `notes` | Redireciona para prévia ou recarrega tela com rascunho salvo | `302`, `400`, `403`, `404` | Somente host local com CSRF válido; demais recebem `403` |
| `GET /astrocartografia/<int:draft_id>/previa` | — | HTML completo da prévia de impressão do PDF astrocartográfico | `200`, `403`, `404` | Somente host local; demais recebem `403` |
| `POST /astrocartografia/<int:draft_id>/exportar` | `csrf` | Redireciona para `/astrocartografia/pdfs/<export_id>` | `302`, `400`, `403`, `404` | Somente host local com CSRF válido; demais recebem `403` |
| `GET /astrocartografia/pdfs/<int:export_id>` | — | Arquivo `application/pdf` (`astrocartografia-<export_id>.pdf`) | `200`, `403`, `404` | Somente host local; demais recebem `403` |

## Landing

| One-way door | Literal shape | Alternative rejected |
| --- | --- | --- |
| 1. Tabelas dedicadas no SQLite (`data/atendimentos.sqlite`) | `astrocartography_drafts(id INTEGER PRIMARY KEY, chart_id INTEGER NOT NULL REFERENCES charts(id), data TEXT NOT NULL)` e `astrocartography_exports(id INTEGER PRIMARY KEY, draft_id INTEGER NOT NULL REFERENCES astrocartography_drafts(id), template_version TEXT NOT NULL, pdf BLOB NOT NULL)` | Reaproveitar `revisions` e `exports` com coluna discriminadora — quebraria a numeração sequencial `UNIQUE(chart_id, number)` e o histórico existente do relatório natal. |
| 2. Base cartográfica vetorial offline em `data/maps/` | `data/maps/world_110m.json` e `data/maps/world_50m.json` derivados do Natural Earth (Domínio Público / CC0) gerados por `scripts/build_maps.py`, contendo polígonos simplificados `[lon, lat]` em JSON puro (pasta `data/` permanece local fora do Git, documentada em `docs/dados-locais.md`) | Tiles online (OpenStreetMap/Leaflet CDN) violam `_safe_fetch` offline no WeasyPrint; `geopandas`/`matplotlib` adicionariam centenas de MB de dependências nativas desnecessárias. |
| 3. Esquema versionado de saída astrocartográfica | Dicionário JSON próprio com `schema_version: 1`, `conventions: {"method": "in_mundo" \| "zodiacal", "zodiac": "tropical", "node": "true", "positions": "geocentric"}`, `lines: [{"body", "angle", "points": [[lat, lon], ...]}]` | Persistir apenas o SVG final — impediria reproduzir os números, validar distância de cidades ou reaproveitar o cálculo em um futuro portal interativo (violaria AD-003). |

- Nothing else in this change is hard to reverse

## Criteria

### S1: Mapa-múndi astrocartográfico com seletor In Mundo / Zodiacal e filtro de astros (P1)

O astrólogo abre a tela dedicada de Astrocartografia a partir de um mapa natal exato, visualiza o mapa-múndi vetorial offline com as linhas MC/IC/ASC/DSC, alterna entre *In Mundo* e *Zodiacal* com explicação clara de uso e liga/desliga astros.

**Acceptance Criteria**

1. WHEN o astrólogo visualiza `/mapas/<chart_id>` de um mapa com horário exato THEN the system SHALL exibir um link ou botão `"Astrocartografia"` apontando para `/mapas/<chart_id>/astrocartografia`.
2. IF o mapa em `/mapas/<chart_id>` possui `uncertainty` (`approximate` ou `unknown`) THEN the system SHALL exibir um aviso de que a astrocartografia exige horário exato e rejeitar `GET /mapas/<chart_id>/astrocartografia` com status `400` e mensagem explicativa.
   - mapa `exact` → `200`; mapa `approximate` → `400`; mapa `unknown` → `400`.
3. WHEN o astrólogo acessa `GET /mapas/<chart_id>/astrocartografia` sem parâmetros THEN the system SHALL calcular as linhas `MC`, `IC`, `ASC` e `DSC` usando `method="in_mundo"` por padrão e os 10 planetas (`sun`, `moon`, `mercury`, `venus`, `mars`, `jupiter`, `saturn`, `uranus`, `neptune`, `pluto`) marcados por padrão, com `north_node` e `south_node` disponíveis e desmarcados.
4. The system SHALL exibir ao lado do seletor de método (`In Mundo` e `Zodiacal`) uma descrição breve e legível explicando a diferença prática e quando escolher cada um (padrão clássico Astro.com baseado na posição física no céu vs. projeção exata 1:1 com os graus do mapa relocado).
5. WHEN o astrólogo altera o seletor entre `In Mundo` e `Zodiacal` e aplica os filtros THEN the system SHALL recalcular e atualizar o mapa-múndi SVG refletindo a convenção escolhida e registrar `method` nas convenções exibidas.
   - `15/07/1990 10h30 Maceió` na latitude `-23.55°`: Sol `in_mundo` vs. `zodiacal` difere em `< 0.01°` (0 km); Plutão ASC `in_mundo` vs. `zodiacal` difere em `> 8°` (> 800 km).
6. WHEN o astrólogo marca ou desmarca qualquer astro (entre os 10 planetas, `north_node` e `south_node`) e aplica THEN the system SHALL desenhar no SVG apenas as linhas dos astros selecionados; IF nenhum astro estiver marcado THEN the system SHALL retornar `400` solicitando ao menos um astro.
7. The system SHALL renderizar o mapa-múndi em SVG vetorial inline usando exclusivamente `data/maps/world_110m.json` e os glifos locais de `portal/glyphs.py`, sem qualquer requisição externa; IF o arquivo de mapa local estiver ausente THEN the system SHALL falhar explicitamente com mensagem indicando `scripts/build_maps.py`.
8. IF o método recebido em `method` não for `in_mundo` nem `zodiacal` THEN the system SHALL retornar `400`.

### S2: Zoom regional e Radar de Cidades offline (P1)

O astrólogo escolhe um recorte regional (América do Sul / Brasil por padrão) e consulta automaticamente as cidades do catálogo local próximas às linhas ativas, além de poder consultar a distância de qualquer cidade específica.

**Acceptance Criteria**

9. WHEN o astrólogo abre `/mapas/<chart_id>/astrocartografia` sem escolher região THEN the system SHALL exibir o recorte regional padrão `"América do Sul / Brasil"` (`south_america`) além do mapa-múndi, oferecendo as opções prontas `south_america`, `europe`, `north_america` e `asia_oceania`.
10. WHEN o astrólogo seleciona outra região no seletor de recorte e aplica THEN the system SHALL renderizar o SVG regional recortado para a bounding box correspondente usando `data/maps/world_50m.json` (com fallback explícito para `world_110m.json` apenas se documentado, ou erro se ambos ausentes) e destacar o ponto da cidade natal quando dentro do recorte.
11. WHEN o radar de cidades é calculado para os astros ativos THEN the system SHALL consultar `data/catalog.sqlite` filtrando cidades com `population >= 100000` dentro do raio configurado (padrão `150` km, aceitando inteiros entre `10` e `1000` km), ordenar da menor para a maior distância em km e exibir cidade, região/país, linha (`Planeta + Ângulo`) e distância em km.
    - `radius_km=150` → aceito; `radius_km=0` ou `radius_km=1500` → `400`; cidade exatamente sobre o meridiano MC → distância `< 1 km`; lista vazia no raio → exibe estado vazio claro sem erro.
12. WHEN o astrólogo pesquisa uma cidade qualquer usando a busca local (`/localidades`) para consulta pontual de distância THEN the system SHALL exibir a distância em km dessa cidade até as linhas mais próximas (independentemente da população da cidade).

### S3: Mapa Relocado para até 3 cidades de interesse (P2)

O astrólogo adiciona até 3 cidades de interesse da cliente, visualiza a mandala relocada e o comparativo de Ascendente, Meio do Céu e casas para cada cidade.

**Acceptance Criteria**

13. WHEN o astrólogo seleciona uma cidade via busca `/localidades` e a adiciona à lista de cidades relocadas THEN the system SHALL calcular o mapa relocado com o mesmo instante `utc` do nascimento e as coordenadas da cidade escolhida via `calculate_instant`, exibindo sua mandala (`wheel_svg`), novo Ascendente, novo Meio do Céu, lista de posições/casas e a distância até as linhas astrocartográficas mais próximas.
    - `15/07/1990 13:30 UTC` relocado para Lisboa (`38.7223, -9.1393`) → Ascendente em Libra `29°` e Meio do Céu em Leão `04°`; signos dos 10 planetas idênticos aos do mapa natal.
14. WHEN o astrólogo remove uma cidade da lista de cidades relocadas THEN the system SHALL atualizar a lista exibida sem afetar os dados do mapa natal.
15. IF o astrólogo tentar incluir mais de `3` cidades relocadas ou enviar um `location_id` inexistente em `data/catalog.sqlite` THEN the system SHALL rejeitar a requisição com `400` e mensagem explícita.
16. WHILE o mapa relocado estiver selecionado para uma cidade dentro do recorte exibido THEN the system SHALL marcar essa cidade com rótulo no SVG do mapa-múndi e do recorte regional.

### S4: Revisão autoral e exportação do PDF independente de Astrocartografia (P2)

O astrólogo salva suas notas autorais e configurações da leitura astrocartográfica, confere a prévia e exporta um PDF próprio em paisagem, mantendo o relatório cabalístico original inalterado.

**Acceptance Criteria**

17. WHEN o astrólogo envia `POST /mapas/<chart_id>/astrocartografia/rascunho` com `method`, `region`, `bodies`, `radius_km`, `relocated_location_ids` (0 a 3) e `notes` THEN the system SHALL persistir um registro em `astrocartography_drafts` e redirecionar para a tela de revisão/prévia do rascunho.
18. WHEN o astrólogo acessa `GET /astrocartografia/<draft_id>/previa` THEN the system SHALL renderizar o documento HTML em `A4 landscape` com: Página 1 (Mapa-múndi SVG, legenda, dados de nascimento e convenção *In Mundo*/*Zodiacal*), Página 2 (Zoom regional SVG, tabela do radar de cidades e notas autorais) e 1 página adicional por cidade relocada escolhida (total de `2` a `5` páginas conforme 0 a 3 cidades).
19. WHEN o astrólogo aciona `"Exportar PDF"` em `POST /astrocartografia/<draft_id>/exportar` para um mapa com fuso histórico confirmado THEN the system SHALL gerar o PDF via WeasyPrint sob `_safe_fetch` (sem recursos externos), salvar o binário em `astrocartography_exports` e redirecionar para o download em `GET /astrocartografia/pdfs/<export_id>`.
20. IF `chart.birth.historical_review_required` for `True` THEN the system SHALL exibir aviso na tela de Astrocartografia e bloquear `POST /astrocartografia/<draft_id>/exportar` com status `400` exigindo conferência histórica prévia.
21. WHEN PDFs astrocartográficos já foram exportados para o atendimento THEN the system SHALL listá-los separadamente na tela de Astrocartografia com link de download para `/astrocartografia/pdfs/<export_id>`, sem alterar a lista nem o limite de 4–5 páginas de `portal/pdf.py`.

## Out of scope

| Excluded | Why |
| --- | --- |
| Parans (cruzamentos de latitude) | Decisão acordada para V2 após validação da V1 em atendimentos reais. |
| Local Space (azimutes a partir do local de nascimento) | Não solicitado para V1; pode ser adicionado depois sobre o mesmo motor `pysweph`. |
| Mapa interativo com zoom/pan por tiles online (Leaflet/MapLibre) | O piloto atual é 100% offline e focado em consulta local + PDF; interatividade avançada entra em eventual portal web futuro. |
| Inclusão automática de páginas de astrocartografia no PDF cabalístico de 4–5 páginas | O usuário escolheu função extra independente para preservar o escopo e a trava de páginas do relatório cabalístico. |

## Assumptions

| Assumption | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| Formato no produto | Função extra independente em `/mapas/<chart_id>/astrocartografia` | Mantém o relatório cabalístico de 4–5 páginas intacto e cria um produto separado vinculável ao atendimento | y |
| Convenções de cálculo | Seletor com `in_mundo` (padrão) e `zodiacal`, com descrição curta de quando usar cada um | Alinha o padrão ao Astro.com e permite simetria 1:1 com o mapa relocado quando desejado | y |
| Astros exibidos | 10 planetas marcados por padrão + `north_node` e `south_node` disponíveis no filtro | Mantém o mapa-múndi legível por padrão sem perder a conexão com o eixo nodal cabalístico | y |
| Radar de cidades | Raio padrão de `150` km (ajustável), `population >= 100000`, mais busca manual de qualquer cidade | Evita ruído de povoados pequenos no radar automático sem impedir consulta de cidades pequenas específicas | y |
| Recortes regionais | `south_america` (América do Sul / Brasil, padrão), `europe`, `north_america`, `asia_oceania` | Cobre o público principal no Brasil e destinos frequentes de relocação | y |
| Estrutura de páginas do PDF | 2 páginas base (Mapa-múndi + Zoom/Cidades/Notas) + 1 página por cidade relocada (máx. 3 cidades) | Garante leitura limpa em paisagem sem espremer mandalas relocadas | y |
| Passo de amostragem das curvas ASC/DSC | Passo de `1°` de latitude entre `-66°` e `+66°` (respeitando limite circumpolar) com quebra de segmento no antimeridiano (`±180°`) | Precisão visual suficiente em mapa-múndi e zoom regional com cálculo abaixo de 20 ms | n |
| Largura de tela suportada | Desktop local (`>= 1024px`) com degradação responsiva em `<= 700px` seguindo `base.html` | O piloto roda localmente no computador do astrólogo, no mesmo padrão CSS das telas atuais | n |

**Open questions:** none - all resolved or logged above.

## Differences from the source

None - no binding visual capture was provided.

## Sources

- [request.md](file:///Users/gutors/Developer/portaldeautoconhecimento/.specs/features/astrocartografia/request.md) - binding - pedido original e decisões confirmadas pelo usuário.
- [pesquisa-motores-mapa-cabalistico.md](file:///Users/gutors/Developer/portaldeautoconhecimento/pesquisa-motores-mapa-cabalistico.md) - non-binding - user: "Analise o projeto para entender o que ele faz" - referência de licenciamento Swiss Ephemeris, convenções e arquitetura do projeto.
