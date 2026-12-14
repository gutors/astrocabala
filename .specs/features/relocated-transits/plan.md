# Trânsitos sobre Mapas Relocados (Astrocartografia)

**Approved**: 2026-12-14 - user: "aprovo o plano. implemente."
**Settled mid-build:** none
**Review:** sent at 326a8ed
**Fix pass:** done - fixed fresh-session CSRF bootstrap, conjunction vs opposition axis tie-break, dynamic PDF preview link update on save, and removed link underlines on client header buttons and city chips
**Break the plan:** round 1 - critical: 0, high: 4 - (1) `POST /transitos/salvar` agora usa `FormData`/form com `csrf` + campo `payload` JSON compatível com `access_guard()` sem mexer no middleware; (2) cidades no círculo polar (`|lat| >= 66.5°`, onde Placidus retorna `houses=None`) têm estado degradado explícito sem crash; (3) status HTTP alinhados ao contrato real de `portal/app.py` (`404` anti-enumeração para outro dono, `401` em `/api/*` sem login, `403` sem CSRF); (4) `POST /transitos/salvar` e leitores do cliente/PDF intersectam `cities` com `relocated_location_ids` do rascunho mais recente para impedir vazamento de cidade removida em outra aba.

## Problem

Hoje o portal calcula Astrocartografia e Mapas Relocados separadamente do módulo de Trânsitos natais. Quando o astrólogo avalia até 4 cidades candidatas para um cliente (ex.: moradia com Vênus–IC na Casa 4 relocada), não consegue ver no portal se o céu de uma data específica está ativando tensamente os ângulos relocados (`ASC/DSC/MC/IC`) ou a casa relocada ligada ao objetivo naquela cidade — nem compartilhar esse recorte temporal no link ou no PDF da Astrocartografia. Além disso, colocar o workbench completo de trânsitos inline nas páginas atuais de Astrocartografia sobrecarregaria a rolagem no celular.

Quando esta entrega estiver no ar, o astrólogo acessa uma subpágina dedicada de **Trânsitos nos Mapas Relocados** a partir da Astrocartografia (mantendo a página principal enxuta), compara todas as cidades curadas em uma data global ou data personalizada por cidade com Bi-Wheel SVG real via Swiss Ephemeris, seleciona quais trânsitos e orientações entram na entrega, e o cliente vê um resumo leve no card da cidade com acesso a uma subpágina dedicada (no mesmo link/token) onde lê a orientação da consulta e pode simular outras datas sem sobrescrever a curadoria, além de um bloco opcional no PDF de Astrocartografia.

## Must never

| Must never | Mechanism | Criterion |
| --- | --- | --- |
| Perder a curadoria de trânsitos relocados ao salvar o rascunho principal da Astrocartografia ou ao adicionar/remover cidades | `save_astrocartography_draft` e `update_astrocartography_cities` em `portal/app.py` carregam `relocated_transits` do rascunho anterior e preservam o estado de todas as cidades mantidas em `relocated_location_ids` | S2-9, S2-10 |
| Exibir ao cliente ou no PDF uma cidade ou trânsito desmarcado pelo astrólogo (ou mostrar botão "Ver momento do céu" quando nenhuma cidade tiver trânsitos ativos, ou vazar cidade removida em outra aba) | Filtragem no backend (`portal/relocated_transits.py` e `portal/app.py`) intersectando `relocated_transits.cities` com `relocated_location_ids` do rascunho atual e aplicando `include_in_client` e `excluded_transit_ids` tanto no salvamento quanto na leitura do cliente e PDF | S2-7, S3-12, S3-13, S4-17 |
| Permitir acesso sem permissão/dono às rotas do astrólogo ou calcular trânsitos relocados para mapas com horário incerto (`uncertainty: true`) | Middleware de ownership (`OWNERSHIP_VIEW_ARGS['chart_id']` retornando `404` anti-enumeração) + `access_guard()` (CSRF via `request.form['csrf']`, `403` se inválido, `401`/`302` sem login), guarda explícita `if chart.get('uncertainty')` retornando `400` (estúdio) ou `404` (cliente), e validação de token via `_load_client_share` | S1-4, S2-11, S3-16 |
| Sobrescrever ou apagar a data/nota curada pelo astrólogo quando o cliente simular outra data na Visão do Cliente | Endpoint de simulação do cliente é estritamente `GET` somente leitura (`/api/cliente/astrocartografia/<token>/transitos`), sem escrita em `astrocartography_drafts`, e a UI preserva a nota/data curada exibida com botão "Voltar à data da consulta" | S3-14, S3-15 |

## External behavior

None - todos os cálculos usam efemérides locais Swiss Ephemeris (`pysweph`, AD-001) e SQLite local, sem chamadas de escrita ou leitura a serviços de terceiros.

## Shape

Reaproveitamos `calculate_relocated_chart` (`portal/astrocartography.py`), `calculate_sky_positions` (`portal/transits.py`) e a persistência JSON existente em `astrocartography_drafts.data` (`portal/storage.py`), sem duplicar cálculo de efemérides nem criar tabelas novas. Todas as regras de cálculo de aspectos aos ângulos relocados (`ASC/DSC/MC/IC`), deduplicação por eixo, casas relocadas sob os 5 planetas lentos, veredito de timing, normalização e filtragem de curadoria rodam em `portal/relocated_transits.py`, camada coberta diretamente por `pytest`.

1. Requisição do astrólogo (`GET /mapas/<chart_id>/astrocartografia/transitos` ou `GET /api/mapas/<chart_id>/astrocartografia/transitos`) -> `portal/app.py` (exists) valida login, ownership (`chart_id`) e `uncertainty`, carrega o rascunho em `portal/storage.py` (exists) e resolve as cidades relocadas via `portal/astrocartography.py` (exists)
2. `portal/relocated_transits.py` (new) calcula posições do céu via `calculate_sky_positions` (`portal/transits.py`, exists), casas relocadas Placidus reais (AD-001) a partir de `relocated['chart']['houses']`, aspectos aos 4 ângulos relocados (`ASC/DSC/MC/IC`) deduplicados por eixo, veredito de timing e Bi-Wheel SVG
3. Salvamento da curadoria (`POST /mapas/<chart_id>/astrocartografia/transitos/salvar`) -> `portal/app.py` (exists) valida CSRF + payload via `portal/relocated_transits.py` (new), persiste `relocated_transits` dentro de `astrocartography_drafts.data` (door 1) via `portal/storage.py` (exists) e atualiza `astrocartography_shares` se já existir link do cliente
4. Leitores: `portal/app.py` (exists) exibe resumo de 1 linha em `astrocartography.html` e `astrocartography_client.html`, serve a subpágina e API somente leitura do cliente (`/cliente/astrocartografia/<token>/transitos`, door 2), e `portal/astrocartography_pdf.py` (exists) inclui a seção opcional de trânsitos relocados ao final do PDF quando ao menos uma cidade tiver `include_in_client = true`

```mermaid
sequenceDiagram
    participant U as Astrólogo / Cliente
    participant A as portal/app.py
    participant R as portal/relocated_transits.py
    participant T as portal/transits.py + portal/astrocartography.py
    participant S as portal/storage.py
    participant P as portal/astrocartography_pdf.py

    U->>A: 1. GET subpágina ou API (data global / própria / simulação)
    A->>S: Carrega chart + astrocartography_drafts.data
    A->>R: 2. evaluate_relocated_transits(chart, cidades, data, curadoria)
    R->>T: calculate_relocated_chart + calculate_sky_positions
    R-->>A: ângulos ativados, casas lentas, veredito, Bi-Wheel SVG
    A-->>U: 4. HTML da subpágina ou JSON recalculado
    U->>A: 3. POST /transitos/salvar (somente astrólogo, com CSRF)
    A->>S: Persiste relocated_transits em astrocartography_drafts.data + atualiza share
    A->>P: 4. render_astrocartography_pdf inclui bloco opcional de trânsitos
```

**Changes underneath**

| Front | What changes |
| --- | --- |
| domain | Nenhum termo de domínio existente muda de significado |
| stored data | `astrocartography_drafts.data` passa a aceitar a chave opcional `relocated_transits`; rascunhos antigos sem a chave funcionam sem migração (normalização em leitura com defaults: data global = hoje, `include_fast = true`, `include_in_client = false` até o astrólogo curar/salvar, ou configurável por cidade) |
| readers | `astrocartography.html` (gancho de 1 linha por cidade + botão no topo), `astrocartography_client.html` (pílula resumo + botão `Ver momento do céu →` quando ativo), `astrocartography_pdf.py` (bloco opcional no final do PDF) |
| shared code | `save_astrocartography_draft` (`portal/app.py:1504`) e `update_astrocartography_cities` (`portal/app.py:1572`) passam a preservar `relocated_transits` do rascunho anterior; `render_astrocartography_pdf` (`portal/astrocartography_pdf.py:298`) aceita argumento opcional `relocated_transits=None` — callers (`grep -rn`): `portal/app.py:1706`, `portal/astrocartography_pdf.py:409`, `tests/test_astrocartography.py:614,624,655,1092` |

```mermaid
erDiagram
    charts ||--o{ astrocartography_drafts : "possui rascunhos JSON"
    astrocartography_drafts ||--o| astrocartography_shares : "expõe link único por token"
    astrocartography_drafts ||--o{ astrocartography_exports : "gera PDF imutável"
```

New: nothing - read/write na chave JSON `relocated_transits` dentro de `astrocartography_drafts.data`. One-way constraints: contrato da chave `relocated_transits` em `astrocartography_drafts.data` (door 1) e rota pública `/cliente/astrocartografia/<token>/transitos` (door 2).

```mermaid
stateDiagram-v2
    [*] --> SemCuradoriaTemporal : rascunho sem relocated_transits
    SemCuradoriaTemporal --> CuradoOculto : astrólogo salva com include_in_client=false
    SemCuradoriaTemporal --> CuradoVisivel : astrólogo salva com ao menos 1 cidade include_in_client=true
    CuradoOculto --> CuradoVisivel : astrólogo marca include_in_client=true e salva
    CuradoVisivel --> CuradoOculto : astrólogo desmarca todas as cidades e salva
    CuradoVisivel --> SimulacaoCliente : cliente escolhe outra data na subpágina (somente leitura)
    SimulacaoCliente --> CuradoVisivel : cliente clica "Voltar à data da consulta"
```

## Surface

| Route | In | Out | Status | Who |
| --- | --- | --- | --- | --- |
| `GET /mapas/<int:chart_id>/astrocartografia/transitos` | query opcional `cidade=<location_id>` | HTML da subpágina do Estúdio de Trânsitos Relocados | `200`, `302` (sem login), `400` (horário incerto), `404` (outro dono ou inexistente) | Astrólogo dono do atendimento ou admin |
| `GET /api/mapas/<int:chart_id>/astrocartografia/transitos` | query `date=YYYY-MM-DD`, `include_fast=0 ou 1`, `location_id` opcional | JSON com posições do céu, avaliações por cidade e Bi-Wheel SVG | `200`, `400` (data inválida ou horário incerto), `401` (sem login), `404` (outro dono ou inexistente) | Astrólogo dono do atendimento ou admin |
| `POST /mapas/<int:chart_id>/astrocartografia/transitos/salvar` | form/FormData com `csrf` e `payload` JSON (`global_date`, `include_fast`, `cities` por `location_id`) | JSON `{ok, draft_id, active_client_count}` (ou redirect se não-AJAX) | `200`/`302`, `400` (data/payload inválido ou horário incerto), `403` (CSRF ausente/inválido), `404` (outro dono ou inexistente) | Astrólogo dono do atendimento ou admin |
| `GET /cliente/astrocartografia/<token>/transitos` | token de compartilhamento existente | HTML da subpágina de Momento do Céu do Cliente | `200`, `404` (token inválido, horário incerto ou nenhuma cidade com `include_in_client=true`) | Qualquer pessoa com o token válido |
| `GET /api/cliente/astrocartografia/<token>/transitos` | query `location_id=<id>`, `date=YYYY-MM-DD` | JSON somente leitura com leitura temporal simulada para a cidade curada | `200`, `400` (data/cidade inválida), `404` (token inválido ou cidade não habilitada ao cliente) | Qualquer pessoa com o token válido |

## Landing

| One-way door | Literal shape | Alternative rejected |
| --- | --- | --- |
| Persistência de curadoria temporal dentro de `astrocartography_drafts.data` (door 1) | `{"relocated_transits": {"global_date": "YYYY-MM-DD", "include_fast": true, "cities": {"<location_id>": {"use_custom_date": false, "custom_date": "YYYY-MM-DD", "include_in_client": true, "excluded_transit_ids": ["saturn_square_IC"], "timing_note": "..."}}}}` | Criar nova tabela SQLite `astrocartography_transit_drafts` — rejeitada porque quebra a atomicidade do snapshot único em `astrocartography_shares.draft_id` e `astrocartography_exports.draft_id` |
| Rota pública de subpágina do cliente sob o mesmo token (door 2) | `GET /cliente/astrocartografia/<token>/transitos` e `GET /api/cliente/astrocartografia/<token>/transitos` | Gerar um segundo token/link separado para trânsitos relocados — rejeitada porque obrigaria o astrólogo a enviar dois links no WhatsApp e duplicaria `astrocartography_shares` |

- Nothing else in this change is hard to reverse

## Criteria

### S1: Motor de cálculo + Subpágina do Estúdio + Gancho na Astrocartografia (P1)

O astrólogo abre a página principal de Astrocartografia, vê o gancho enxuto de trânsitos, entra na subpágina dedicada `/mapas/<chart_id>/astrocartografia/transitos` e inspeciona trânsitos reais (Swiss Ephemeris) sobre os mapas relocados com Bi-Wheel SVG.

**Acceptance Criteria**

1. WHEN o astrólogo abre `GET /mapas/<chart_id>/astrocartografia` THEN a página SHALL exibir o botão `Trânsitos nos Relocados` no cabeçalho/ações e, dentro de cada cidade em `Curadoria e Mapas Relocados`, uma faixa compacta com o status temporal e o link `Avaliar trânsitos locais →` apontando para `/mapas/<chart_id>/astrocartografia/transitos?cidade=<location_id>` (seguindo `.specs/features/relocated-transits/captures/studio-main-desktop.png` e `.specs/features/relocated-transits/captures/studio-main-mobile.png`).
2. WHEN o astrólogo abre `GET /mapas/<chart_id>/astrocartografia/transitos` pela primeira vez (sem `relocated_transits` salvo) THEN a subpágina SHALL iniciar com `global_date` igual à data de hoje, `include_fast` ligado (`true`), a barra de comparação rápida das cidades relocadas e o workbench da primeira cidade (ou da cidade passada em `?cidade=`) com Bi-Wheel SVG, seguindo `.specs/features/relocated-transits/captures/studio-subpage-desktop.png`.
3. WHEN `evaluate_relocated_transits` calcula trânsitos para uma cidade relocada e data `YYYY-MM-DD` THEN o motor SHALL usar posições reais de `pysweph` (`calculate_sky_positions`) e as cúspides Placidus reais de `calculate_relocated_chart`, retornando aspectos em orbe aos 4 ângulos relocados (`ASC/DSC/MC/IC`) sem duplicatas no mesmo eixo (`HORIZON` ou `MERIDIAN`), as casas relocadas ocupadas pelos 5 planetas lentos e um veredito de timing (`caution`, `harmonic`, `portal` ou `unavailable`).
   - Planeta em conjunção ao `DSC` e oposição ao `ASC` → retorna apenas a conjunção ao `DSC`; planeta fora de orbe → não entra em `angle_hits`; cidade dentro do círculo polar (`|lat| >= 66.5°`, onde `houses=None` em Placidus) → retorna estado degradado `unavailable` (`houses_available=False`, listas vazias, aviso claro, sem exceção); data fora de `1900-01-01`..`2100-12-31` ou formato inválido → `ValueError` / HTTP `400`.
4. IF o mapa tiver `uncertainty: true`, o usuário não estiver autenticado ou não for dono/admin THEN `GET /mapas/<chart_id>/astrocartografia/transitos` e `GET /api/mapas/<chart_id>/astrocartografia/transitos` SHALL retornar `400` (horário incerto), `302`/`401` (sem login) ou `404` (outro dono, anti-enumeração conforme `portal/app.py`).
5. WHEN não houver nenhuma cidade em `relocated_location_ids` THEN a subpágina SHALL exibir um estado vazio orientando o astrólogo a fixar ao menos 1 cidade na Astrocartografia com link `← Voltar à Astrocartografia`.
6. WHEN o astrólogo altera a data global, clica num atalho (`Hoje`, `+3 meses`, `+6 meses`, `+1 ano`), liga/desliga `Incluir gatilhos rápidos (Marte e Vênus)` ou alterna `Data global` / `Personalizar data` na cidade THEN a interface SHALL consultar `GET /api/mapas/<chart_id>/astrocartografia/transitos` e atualizar ao vivo a tabela comparativa, o Bi-Wheel SVG, os ângulos ativados e as casas lentas sem recarregar a página.

### S2: Persistência da Curadoria Temporal e Preservação entre Rascunhos (P1)

O astrólogo marca/desmarca trânsitos, define data personalizada por cidade, escreve a orientação de timing, ativa/desativa exibição para o cliente e salva — e essa curadoria nunca é apagada por outras ações na Astrocartografia.

**Acceptance Criteria**

7. WHEN o astrólogo salva na subpágina via `POST /mapas/<chart_id>/astrocartografia/transitos/salvar` com form/FormData contendo `csrf` válido e `payload` JSON THEN o sistema SHALL intersectar `cities` com `relocated_location_ids` do rascunho mais recente (descartando cidades eventualmente removidas em outra aba), persistir `relocated_transits` em `astrocartography_drafts.data` preservando todos os demais campos do rascunho e atualizar `astrocartography_shares` se já existir compartilhamento para aquele `chart_id`.
8. WHEN o astrólogo reabre `GET /mapas/<chart_id>/astrocartografia/transitos` após salvar THEN a subpágina SHALL restaurar exatamente `global_date`, `include_fast`, datas personalizadas por cidade, checkboxes de `excluded_transit_ids`, `include_in_client` e `timing_note`.
9. WHEN o astrólogo salva o formulário principal `POST /mapas/<chart_id>/astrocartografia/rascunho` THEN o sistema SHALL preservar intacto o bloco `relocated_transits` do rascunho anterior para todas as cidades que permanecerem em `relocated_location_ids`.
10. WHEN o astrólogo adiciona ou remove uma cidade via `POST /mapas/<chart_id>/astrocartografia/cidades` THEN o sistema SHALL preservar `relocated_transits` das cidades mantidas e descartar apenas a entrada da cidade removida.
11. IF `POST /mapas/<chart_id>/astrocartografia/transitos/salvar` chegar sem `csrf` válido, com data/payload inválido ou de usuário não dono THEN o sistema SHALL rejeitar com `403` (CSRF), `400` (payload/data inválida ou horário incerto) ou `404` (outro dono) sem alterar o banco.

### S3: Visão do Cliente (Gancho Enxuto + Subpágina de Timing + Simulação Somente Leitura) (P1)

O cliente vê a página principal enxuta no celular e pode abrir a subpágina de Momento do Céu no mesmo link para ler a curadoria e simular outras datas sem alterar nada salvo.

**Acceptance Criteria**

12. WHILE ao menos uma cidade curada tiver `include_in_client = true`, WHEN o cliente abre `GET /cliente/astrocartografia/<token>` THEN o cabeçalho SHALL exibir `Momento do céu` e cada card habilitado SHALL exibir a faixa compacta (`Céu em <Mês/Ano>` + pílula de status) e o botão `Ver momento do céu →` apontando para `/cliente/astrocartografia/<token>/transitos#<location_id>` (seguindo `.specs/features/relocated-transits/captures/client-main-mobile.png`); cidades com `include_in_client = false` SHALL não exibir faixa nem botão de timing.
13. WHILE nenhuma cidade tiver `include_in_client = true`, WHEN o cliente abre `GET /cliente/astrocartografia/<token>` THEN a página SHALL omitir o botão `Momento do céu` do cabeçalho e todas as faixas de timing; e `GET /cliente/astrocartografia/<token>/transitos` SHALL retornar `404`.
14. WHEN o cliente abre `GET /cliente/astrocartografia/<token>/transitos` THEN a subpágina SHALL exibir somente as cidades com `include_in_client = true`, mostrando apenas os trânsitos não excluídos em `excluded_transit_ids`, a `timing_note` curada e os controles `Simular outra época neste destino` (seguindo `.specs/features/relocated-transits/captures/client-subpage-desktop.png`).
15. WHEN o cliente escolhe outra data na subpágina THEN o navegador SHALL chamar `GET /api/cliente/astrocartografia/<token>/transitos?location_id=<id>&date=YYYY-MM-DD`, exibir o aviso de simulação mantendo intacta a `Orientação do seu astrólogo` da data da consulta e oferecer o botão `Voltar à data da consulta`; nenhuma chamada do cliente SHALL modificar `astrocartography_drafts`.
16. IF `GET /api/cliente/astrocartografia/<token>/transitos` receber token inválido, `location_id` que não esteja habilitado com `include_in_client = true` ou data inválida THEN o endpoint SHALL retornar `404` (token/cidade não habilitada) ou `400` (data inválida).

### S4: Seção Opcional de Trânsitos Relocados no PDF de Astrocartografia (P2)

O PDF de Astrocartografia inclui automaticamente o bloco editorial de Trânsitos nos Mapas Relocados quando o astrólogo habilitou ao menos uma cidade.

**Acceptance Criteria**

17. WHEN `render_astrocartography_pdf` gera o documento de um rascunho com ao menos uma cidade com `include_in_client = true` THEN o HTML/PDF SHALL incluir a seção `Trânsitos sobre os Mapas Relocados` contendo apenas as cidades habilitadas, o Bi-Wheel SVG compacto de cada uma, apenas os trânsitos não excluídos e a `timing_note` curada (seguindo `.specs/features/relocated-transits/captures/pdf-desktop.png`).
18. WHEN `render_astrocartography_pdf` gera o documento de um rascunho sem `relocated_transits` ou sem nenhuma cidade com `include_in_client = true` THEN o HTML/PDF SHALL permanecer inalterado (sem página ou bloco extra de trânsitos).

## Out of scope

| Excluded | Why |
| --- | --- |
| Camada de Ciclocartografia (linhas de trânsito projetadas no mapa-múndi Leaflet) | Usuário optou pelas 3 visões (Estúdio, Cliente e PDF) sem linhas de trânsito no globo |
| Simulação livre de trânsitos pelo cliente em cidades não curadas pelo astrólogo | Usuário definiu que o cliente simula datas apenas nas cidades selecionadas/curadas na consulta |
| Alteração de schema SQLite ou criação de tabela separada | `astrocartography_drafts.data` já versiona todo o rascunho em JSON de forma atômica |

## Assumptions

| Assumption | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| Comportamento quando um rascunho antigo não tem `relocated_transits` | Não exibe bloco de timing ao cliente nem no PDF (`include_in_client = false` implícito até o astrólogo salvar a curadoria temporal) | Evita expor leitura temporal não revisada em links de clientes antigos já enviados | y |
| Faixa de datas aceita nas APIs de cálculo | `1900-01-01` a `2100-12-31` | Cobre integralmente as efemérides locais `sepl_18.se1` / `semo_18.se1` disponíveis em `data/ephe/` | y |

**Open questions:** none - all resolved or logged above.

## Answers

- Q1 (Escolha de data nos mapas relocados): "(Recommended) Data global para comparar cidades, com opção de personalizar por cidade na curadoria" - criteria S1-6, S2-7, S2-8
- Q2 (Papel do cliente nos trânsitos do destino): "(Recommended) Ver o recorte temporal e a nota curados por você, com liberdade para testar outra data naquela cidade" - criteria S3-14, S3-15
- Q3 (Visões do protótipo e entrega): "(Recommended) 3 visões sincronizadas: Estúdio (Astrólogo), Visão do Cliente e Prévia no PDF" - criteria S1-1, S3-12, S4-17
- Q4 (Subpágina vs inline na Astrocartografia): "Sim, simule esse clique no prototipo" / "Certo pode implementar." - criteria S1-1, S1-2, S3-12, S3-14
- Q5 (O que nunca pode acontecer): "(Recommended) Concordo com essas 4 travas: (1) não perder curadoria de trânsitos ao salvar/editar cidades na Astrocartografia, (2) nunca exibir ao cliente/PDF o que foi desmarcado, (3) bloquear acesso sem permissão ou mapa com horário incerto, (4) simulação do cliente nunca altera a data/nota da consulta" - Must never, criteria S1-4, S2-9, S2-10, S2-11, S3-12, S3-13, S3-15, S3-16, S4-17
- Q6 (Estado inicial ao abrir a subpágina pela primeira vez): "(Recommended) Data global inicia em "Hoje" e gatilhos rápidos (Marte/Vênus) vêm ligados por padrão (como no protótipo)" - criteria S1-2

## Differences from the source

None - the product matches the source (excluindo apenas a barra superior de demonstração `.proto-bar` e a barra didática `.route-bar`, que pertencem somente ao shell do protótipo estático).

## Sources

- Protótipo interativo aprovado (`prototypes/astrocartografia-transitos/index.html`, `styles.css`, `app.js`) - binding - fluxo de subpáginas, hierarquia visual, Bi-Wheel SVG e textos-base
- ![studio-main-desktop](captures/studio-main-desktop.png) - binding - gancho de 1 linha por cidade e botão no topo da Astrocartografia (desktop)
- ![studio-main-mobile](captures/studio-main-mobile.png) - binding - layout enxuto mobile `390×844` da página principal do astrólogo
- ![studio-subpage-desktop](captures/studio-subpage-desktop.png) - binding - subpágina do Estúdio (barra global, comparativo, Bi-Wheel SVG, ângulos, casas lentas e curadoria)
- ![client-main-mobile](captures/client-main-mobile.png) - binding - cards enxutos do cliente no mobile `390×844` com faixa de timing e botão `Ver momento do céu →`
- ![client-subpage-desktop](captures/client-subpage-desktop.png) - binding - subpágina do cliente com orientação curada e simulador de datas
- ![pdf-desktop](captures/pdf-desktop.png) - binding - bloco editorial A4 de trânsitos relocados no PDF
- `DESIGN.md` e `portal/static/tokens.css` - binding - tokens, regras de tipografia, cores e responsividade
- `.specs/STATE.md` (`AD-001`..`AD-006`) - binding - Swiss Ephemeris tropical, casas Placidus, preservação de retrogradação `℞`
