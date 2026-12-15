# Client Astrocartography Explorer

**Approved**: 2026-12-15 - user: "sim"
**Settled mid-build:** none
**Review:** sent at 1931df3
**Fix pass:** done - no changes needed
**Break the plan:** round 1 - critical: 0, high: 2 - (1) adicionado `BEGIN IMMEDIATE` em `Storage.add_client_saved_place` + bloqueio in-flight do botão na UI para impedir corrida no limite de 30 e na deduplicação de pontos livres; (2) explicitado que `"__all__"` é modo de exibição (normalizado para `goal_id=""` ao inspecionar e salvar, e `applyGoal` trata `"__all__"` sem depender de `GOALS_BY_ID`)

## Problem

Na visão do cliente do mapa astrocartográfico (`/cliente/astrocartografia/<token>`), a seção "Explore seu mapa" hoje oferece apenas o seletor de objetivo (sem opção de ver todas as linhas de uma vez) e a busca de cidade, dentro de um container estreito (`1140px`). Quem navega no mapa não consegue escolher o horizonte da estadia (`Viagem`, `Temporada`, `Moradia`) para contextualizar a interpretação das linhas, não consegue visualizar todas as linhas planetárias simultaneamente, vê o mapa menor do que no estúdio do astrólogo e perde qualquer cidade ou ponto interessante que descobrir durante a exploração porque não há como salvar uma lista própria de locais.

Quando esta entrega entrar no ar, o cliente vê o mapa expandido na mesma largura do estúdio do astrólogo, escolhe objetivo (incluindo "Todas as linhas") e horizonte (`Viagem`, `Temporada`, `Moradia`) com orientação contextual na leitura das linhas no inspetor, e salva ou remove cidades e pontos livres nomeados em uma seção "Locais salvos" persistida no servidor e sincronizada entre dispositivos.

## Must never

| Must never | Mechanism | Criterion |
| --- | --- | --- |
| Um cliente ver, salvar ou remover locais salvos de outro cliente (outro token) | Toda leitura, criação e remoção resolve `share_id` exclusivamente pelo `token` validado em `_load_client_share(token)` e filtra queries por `WHERE id = ? AND share_id = ?` em `Storage` | 10, 14 |
| Locais salvos pelo cliente alterarem ou apagarem "Cidades Selecionadas para Você" (curadoria do astrólogo) | Tabela dedicada `astrocartography_client_saved_places` separada de `astrocartography_drafts`, sem escrita no draft em nenhuma rota `/api/cliente/...` | 9, 13 |
| Duplicação acidental do mesmo local salvo | `BEGIN IMMEDIATE` em `Storage.add_client_saved_place` combinado com índice único `(share_id, location_id)` para cidades do catálogo, tolerância de proximidade (`0.005°`) para pontos livres retornando `409 already_saved`, e bloqueio in-flight + estado "Local salvo" na UI | 11 |
| Overflow horizontal ou quebra de layout em viewport mobile (`390x844`) | Regras responsivas de `#explorar-mapa` usando `body { overflow-x: clip }` e padding/empilhamento mobile em `astro_client.css`, verificadas em navegador integrado em `390x844` | 15 |

## External behavior

None - no third-party write or external API contract is added; the map continues using existing client-side Leaflet/OpenStreetMap tiles and the local SQLite database.

## Shape

Reutiliza a matriz `HORIZONS`, `ENERGY_PROFILES`, `describe_line`, o motor de inspeção `inspect_city_lines` / `inspect_point_lines` e o componente de mapa Leaflet em `portal/static/astro_map.js`, evitando duplicar lógica de cálculo ou renderização. Todas as regras que decidem resultado — orientação por horizonte, validação/limite/deduplicação de locais salvos e isolamento por token — rodam em Python (`portal/astrocartography_interpretations.py`, `portal/storage.py` e `portal/app.py`), camada coberta por `pytest` (`tests/test_astrocartography.py`).

1. Cliente abre `/cliente/astrocartografia/<token>` -> `portal/app.py` (exists) carrega o share, calcula o mapa e consulta `portal/storage.py` (door 1) para listar os locais salvos, enriquecendo cada local com até 2 linhas principais e renderizando `portal/templates/astrocartography_client.html` (exists).
2. Cliente seleciona Objetivo (incluindo `"__all__"` para Todas as linhas) e/ou Horizonte (`viagem`, `temporada`, `moradia`) em `portal/static/astro_map.js` (exists) -> ao inspecionar cidade ou ponto, consulta `portal/app.py` (exists).
3. `portal/app.py` (exists) repassa o horizonte para `portal/astrocartography_interpretations.py` (exists), que retorna a leitura da linha com `horizon_guidance` combinando o perfil energético (`fluxo`/`construcao`/`transformacao`) com o horizonte escolhido.
4. Cliente clica em "Salvar local" no inspetor (com nome opcional para ponto livre) em `portal/static/astro_map.js` (exists) -> `portal/app.py` (exists) valida o payload (door 2) e grava via `portal/storage.py` (door 1), retornando o card enriquecido (`201`).
5. Cliente clica em "Remover" em um card de "Locais salvos" em `portal/static/astro_map.js` (exists) -> `portal/app.py` (exists) valida o token (door 2) e remove via `portal/storage.py` (door 1), retornando `200`.

```mermaid
sequenceDiagram
    participant UI as portal/static/astro_map.js
    participant Tpl as portal/templates/astrocartography_client.html
    participant App as portal/app.py
    participant Interp as portal/astrocartography_interpretations.py
    participant DB as portal/storage.py
    UI->>App: 1. GET /cliente/astrocartografia/<token>
    App->>DB: 1. list_client_saved_places(share_id)
    DB-->>App: 1. saved places rows
    App->>Tpl: 1. render HTML + saved_places
    Tpl-->>UI: 1. page + interactive_map_data
    UI->>App: 2. GET /api/cliente/.../inspecionar?goal=&horizon=
    App->>Interp: 3. describe_line(..., goal_id, horizon)
    Interp-->>App: 3. interpretation + horizon_guidance
    App-->>UI: 3. JSON inspect payload
    UI->>App: 4. POST /api/cliente/.../locais-salvos
    App->>DB: 4. add_client_saved_place(share_id, ...)
    DB-->>App: 4. saved row
    App-->>UI: 4. 201 saved place card JSON
    UI->>App: 5. DELETE /api/cliente/.../locais-salvos/<id>
    App->>DB: 5. delete_client_saved_place(share_id, id)
    DB-->>App: 5. deleted
    App-->>UI: 5. 200 ok
```

**Changes underneath**

| Front | What changes |
| --- | --- |
| domain | `describe_line` passa a aceitar `horizon=None` opcional e retornar `horizon_guidance` quando informado |
| stored data | Nova tabela `astrocartography_client_saved_places` criada com `CREATE TABLE IF NOT EXISTS` no boot de `Storage`; sem migração ou backfill de tabelas existentes |
| readers | Visão do cliente (`astrocartography_client.html`) passa a exibir seção `#locais-salvos` com os itens salvos pelo token |
| shared code | `describe_line` em `portal/astrocartography_interpretations.py` — callers (`grep -rn "describe_line"`): `portal/app.py` (`_build_curated_cards`, `api_astrocartography_inspect`, `api_client_astrocartography_inspect`) e `portal/astrocartography_pdf.py` (`build_astrocartography_pdf_context`); assinatura com default `horizon=None` mantém callers existentes intactos (critério 4) |
| shared code | `access_guard` em `portal/app.py` — passa a permitir `POST` e `DELETE` na rota pública `/api/cliente/astrocartografia/<token>/locais-salvos` sem exigir login de astrólogo nem CSRF de formulário HTML, exigindo `Content-Type: application/json` no `POST` e mantendo login + CSRF obrigatórios em todas as demais rotas |

```mermaid
erDiagram
    astrocartography_shares ||--o{ astrocartography_client_saved_places : "owns"
```

New: tabela `astrocartography_client_saved_places` vinculada a `astrocartography_shares(id)` com `ON DELETE CASCADE`. One-way constraints: unicidade parcial de `(share_id, location_id)` quando `location_id IS NOT NULL` (door 1) e limite de 30 registros por `share_id`.

```mermaid
stateDiagram-v2
    [*] --> CleanMap
    CleanMap --> AllLines : select "__all__"
    CleanMap --> GoalFiltered : select goal_id
    AllLines --> CleanMap : select ""
    AllLines --> GoalFiltered : select goal_id
    GoalFiltered --> CleanMap : select ""
    GoalFiltered --> AllLines : select "__all__"
```

## Surface

| Route | In | Out | Status | Who |
| --- | --- | --- | --- | --- |
| `GET /api/cliente/astrocartografia/<token>/inspecionar` | query `lat`, `lon` ou `location_id`, `goal` (opt), `horizon` (`viagem`, `temporada`, `moradia`, opt), `limit` (opt) | JSON existente + `interpretation.horizon_guidance` em cada linha e `horizon` ativo | `200`, `400`, `404` | Portador de `token` válido; token inválido recebe `404` |
| `POST /api/cliente/astrocartografia/<token>/locais-salvos` | JSON `{ location_id?, name?, latitude, longitude, goal_id?, horizon? }` com `Content-Type: application/json` | `{ place: { id, name, location_id, latitude, longitude, goal_id, goal_short_label, horizon, horizon_short_label, nearest_lines, created_at } }` | `201`, `400`, `404`, `409`, `415`, `422` | Portador de `token` válido; token inválido recebe `404`, content-type não-JSON recebe `415` |
| `DELETE /api/cliente/astrocartografia/<token>/locais-salvos/<int:place_id>` | path `token`, `place_id` | `{ deleted: true, id: place_id }` | `200`, `404` | Portador de `token` válido dono do registro; outro token ou id inexistente recebe `404` |

## Landing

| One-way door | Literal shape | Alternative rejected |
| --- | --- | --- |
| 1. Tabela SQLite `astrocartography_client_saved_places` | `CREATE TABLE IF NOT EXISTS astrocartography_client_saved_places (id INTEGER PRIMARY KEY, share_id INTEGER NOT NULL REFERENCES astrocartography_shares(id) ON DELETE CASCADE, location_id TEXT, name TEXT NOT NULL, latitude REAL NOT NULL, longitude REAL NOT NULL, goal_id TEXT NOT NULL DEFAULT '', horizon TEXT NOT NULL DEFAULT 'moradia', created_at TEXT NOT NULL)` + `CREATE UNIQUE INDEX IF NOT EXISTS idx_client_saved_share_loc ON astrocartography_client_saved_places(share_id, location_id) WHERE location_id IS NOT NULL` + escrita serializada com `BEGIN IMMEDIATE` | Guardar em `localStorage` do navegador (rejeitado pelo usuário: não sincroniza entre celular e PC) ou embutir no JSON de `astrocartography_drafts` (rejeitado: acoplaria ações do cliente ao draft imutável/curado do astrólogo e violaria isolamento) |
| 2. Endpoints públicos de escrita por token `/api/cliente/astrocartografia/<token>/locais-salvos` | `POST /api/cliente/astrocartografia/<token>/locais-salvos` (JSON only, `Content-Type: application/json`) e `DELETE /api/cliente/astrocartografia/<token>/locais-salvos/<int:place_id>` liberados em `access_guard` sem exigir sessão de astrólogo, validando `token` via `_load_client_share` | Exigir login do cliente (rejeitado: clientes acessam via link mágico sem conta no portal) |

- Nothing else in this change is hard to reverse

## Criteria

### S1: Horizonte, "Todas as linhas" e mapa expandido na visão do cliente (P1)

O cliente explora o mapa em largura expandida (igual ao estúdio do astrólogo), pode mostrar todas as linhas de uma vez e escolher o horizonte (`Viagem`, `Temporada`, `Moradia`) recebendo orientação contextual na leitura das linhas.

**Acceptance Criteria**

1. WHEN o cliente abre `/cliente/astrocartografia/<token>` THEN a seção `#explorar-mapa` SHALL renderizar com largura expandida de tela cheia (`100vw`, mesmo padrão de `#mapa-interativo` no estúdio do astrólogo) sem overflow horizontal.
2. WHEN o cliente abre `#client-goal-select` THEN o seletor SHALL listar `Mapa limpo (escolha um objetivo)` como primeira opção, `Todas as linhas` (`value="__all__"`) imediatamente como segunda opção, seguido pelos objetivos de `GOALS`.
3. WHEN o cliente seleciona `Todas as linhas` (`value="__all__"`) em `#client-goal-select` THEN `applyGoal("__all__")` SHALL desenhar todas as linhas planetárias simultaneamente (`allowedLineKeys = null`, `activeGoalId = null`), ocultar `#studio-goal-profiles` e atualizar o inspetor caso um local já esteja selecionado; WHEN o cliente volta para `Mapa limpo` (`value=""`) THEN o mapa SHALL ocultar todas as linhas novamente.
4. WHEN `GET /api/cliente/astrocartografia/<token>/inspecionar` é chamado com `horizon` em `viagem`, `temporada` ou `moradia` THEN cada linha em `lines` SHALL incluir `interpretation.horizon_guidance` preenchido de acordo com o par `(profile, horizon)` e callers existentes de `describe_line(body, angle, distance_km, goal_id=...)` sem `horizon` SHALL continuar funcionando sem erro.
   - `horizon=viagem` com perfil `fluxo` → texto específico de viagem para Lazer; `horizon=moradia` com perfil `transformacao` → texto específico de moradia para Transformação; `horizon=invalido` → fallback seguro para `moradia`; `horizon` omitido em caller legado → `horizon_guidance` é `""`.
5. WHEN o cliente abre `/cliente/astrocartografia/<token>` THEN a barra de `#explorar-mapa` SHALL exibir os 3 botões de horizonte (`Viagem`, `Temporada`, `Moradia`, com `Moradia` ativo por padrão) e a frase explicativa `#studio-horizon-tip`; WHEN o cliente clica em outro horizonte THEN o botão ativo e `#studio-horizon-tip` SHALL atualizar imediatamente e, se já houver local inspecionado, o inspetor SHALL reconsultar a API com o novo `horizon` e exibir o bloco de orientação contextual (`horizon_guidance`) na leitura da linha selecionada.

### S2: Salvar, listar, navegar e remover "Locais salvos" no servidor (P1)

O cliente salva cidades do catálogo ou pontos livres (com nome personalizado opcional) a partir do inspetor, visualiza a lista na seção "Locais salvos" abaixo de "Explore seu mapa", volta para qualquer local no mapa e remove locais quando quiser.

**Acceptance Criteria**

6. WHEN o cliente inspeciona uma cidade do catálogo no mapa THEN `#astro-inspector-actions` SHALL exibir o botão `Salvar local` (ou o estado `Local salvo` caso já esteja salva) abaixo de eventual nota do astrólogo; WHEN o cliente clica em `Salvar local` THEN o botão SHALL ficar desabilitado enquanto a requisição está em andamento, a página SHALL enviar `POST /api/cliente/astrocartografia/<token>/locais-salvos` com `location_id`, `latitude`, `longitude`, `goal_id` (vazio `""` se em `Mapa limpo` ou `Todas as linhas`) e `horizon` ativos, adicionar o card em `#locais-salvos` e atualizar o botão para `Local salvo`.
7. WHEN o cliente inspeciona um ponto livre clicado no mapa (sem `location_id`) THEN `#astro-inspector-actions` SHALL exibir um campo de texto opcional para nomear o local e o botão `Salvar local`; WHEN o cliente salva com nome preenchido THEN o local SHALL ser gravado com esse nome (trimado, até 120 caracteres); WHEN o cliente salva com o campo vazio THEN o sistema SHALL gravar com nome padrão contendo as coordenadas (`Ponto salvo (lat°, lon°)`).
8. WHEN `POST /api/cliente/astrocartografia/<token>/locais-salvos` recebe payload válido com `Content-Type: application/json` THEN o servidor SHALL normalizar `goal_id` ausente, `"__all__"` ou fora de `GOALS_BY_ID` para `""`, persistir em `astrocartography_client_saved_places` dentro de transação `BEGIN IMMEDIATE` e retornar `201` com o objeto do local salvo incluindo até 2 `nearest_lines` (`human_label`), `goal_short_label` (se houver objetivo) e `horizon_short_label`.
   - Cidade do catálogo válida (`location_id` existente) → `201` usando nome canônico do catálogo se `name` omitido; ponto livre com `latitude=-23.55`, `longitude=-46.63`, `name="Praia"`, `goal_id="__all__"` → `201` com `goal_id=""`; `latitude=95` ou ausente → `400`; `Content-Type: text/plain` → `415`.
9. WHEN o cliente salva ou remove locais em `/api/cliente/astrocartografia/<token>/locais-salvos` THEN `astrocartography_drafts` e a seção `#cidades-selecionadas` (curadoria do astrólogo) SHALL permanecer inalterados.
10. IF um cliente tenta listar, salvar ou remover usando `token` inexistente, ou tenta remover um `place_id` pertencente a outro `token` THEN a API SHALL responder `404` sem alterar nenhum registro.
11. IF o cliente tenta salvar uma `location_id` já salva naquele `token` ou um ponto livre dentro de `0.005°` em latitude e longitude de outro ponto livre já salvo naquele `token` THEN `POST` SHALL responder `409` com `{ "error": "...", "code": "already_saved" }`.
12. IF o `token` já possui 30 locais salvos e tenta salvar um 31º THEN `POST` SHALL responder `422` com `{ "error": "...", "code": "limit_reached" }`.
13. WHEN o cliente carrega `/cliente/astrocartografia/<token>` THEN a seção `#locais-salvos` logo abaixo de `#explorar-mapa` SHALL renderizar todos os locais salvos daquele token em ordem do mais recente para o mais antigo (ou um estado vazio orientando a clicar no mapa e salvar), preservando os dados após recarregar a página.
14. WHEN o cliente clica em `Ver no mapa` em um card de `#locais-salvos` THEN a página SHALL rolar até o mapa, centralizar em `[latitude, longitude]`, restaurar o `horizon` salvo, restaurar o `goal_id` salvo se existir em `GOALS_BY_ID` (ou destacar as linhas próximas se `goal_id` for vazio e o mapa estiver limpo) e inspecionar o local; WHEN o cliente clica em `Remover` THEN a página SHALL enviar `DELETE /api/cliente/astrocartografia/<token>/locais-salvos/<id>`, remover o card da seção (exibindo o estado vazio se era o último) e reabilitar o botão `Salvar local` se aquele local estiver aberto no inspetor.

### S3: Verificação mobile e responsividade (P2)

A experiência completa permanece coesa e sem quebras em celular.

**Acceptance Criteria**

15. WHEN a página `/cliente/astrocartografia/<token>` é aberta em viewport mobile (`390x844`) THEN `#explorar-mapa` (incluindo seletor de objetivo, chips de horizonte, busca de cidade, mapa, inspetor com formulário de salvar local) e `#locais-salvos` SHALL renderizar sem overflow horizontal (`document.documentElement.scrollWidth <= window.innerWidth`) e com todos os controles clicáveis.

## Out of scope

| Excluded | Why |
| --- | --- |
| Exibir ou gerenciar "Locais salvos" do cliente dentro do estúdio do astrólogo | Não solicitado; o cliente mantém sua lista própria na visão do cliente |
| Alterar o estúdio do astrólogo para incluir `horizon_guidance` no PDF ou na curadoria | Pedido focado exclusivamente na visão do cliente |
| Notas livres longas ou edição posterior do nome de um local já salvo | Não solicitado; usuário pode remover e salvar novamente com outro nome se desejar |

## Assumptions

| Assumption | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| Persistência dos locais salvos | Banco SQLite do portal vinculado ao token do cliente | Mantém a lista entre celular e computador | y |
| Comportamento do Horizonte no inspetor | Seletor + dica na barra e nota contextual `horizon_guidance` na leitura da linha | Atende ao pedido de refletir o horizonte na interpretação das linhas | y |
| Conteúdo dos cards de "Locais salvos" e limite | Nome (editável em ponto livre) + Objetivo e Horizonte salvos + até 2 linhas principais + "Ver no mapa" e "Remover", limite de 30 locais | Escolhido pelo usuário | y |
| Proteções obrigatórias ("Must never") | Isolamento por token, curadoria do astrólogo intocada, anti-duplicação e layout mobile sem quebras | Confirmado pelo usuário | y |

**Open questions:** none - all resolved or logged above.

## Answers

- Q1 Onde os "Locais salvos" do cliente devem ficar salvos?: "(Recommended) No servidor (banco do portal, vinculado ao token do cliente) — mantém a lista no celular e no computador" - criteria 8, 10, 13, 14 / Landing door 1, 2 / Assumptions
- Q2 Hoje no estúdio do astrólogo o Horizonte só muda a frase de orientação na barra. Na visão do cliente, como ele deve influenciar a leitura?: "(Recommended) Seletor + dica na barra E nota contextual na leitura da linha no inspetor (combinando o horizonte escolhido com o ritmo Lazer/Trabalho/Transformação da linha)" - criteria 4, 5 / Assumptions
- Q3 O que cada card na seção "Locais salvos" deve mostrar?: "(Recommended) Nome (editável em ponto livre) + Objetivo e Horizonte do momento + linhas principais + botões "Ver no mapa" e "Remover" (limite de 30 locais)" - criteria 6, 7, 8, 12, 13, 14 / Assumptions
- Q4 O que nunca pode acontecer nessa funcionalidade?: "(Recommended) Confirmar: (1) cliente nunca acessa/altera locais de outro token; (2) locais salvos nunca alteram a curadoria do astrólogo; (3) sem duplicação acidental do mesmo local nem quebra de layout mobile" - Must never / criteria 9, 10, 11, 15 / Assumptions

## Differences from the source

None - no visual capture was provided with the request.

## Sources

- Pedido do usuário nesta conversa - binding - requisitos de horizonte, "Todas as linhas", "Locais salvos" e expansão do mapa na visão do cliente
- `portal/templates/astrocartography.html` e `portal/static/astro_map.css` (`#mapa-interativo`) - non-binding - user: "assim como tem no prostrólogo... Deixa no mesmo tamanho que está no estúdio do astrólogo" - referência de largura de mapa e padrão visual dos chips de horizonte
