verified_sha: 326a8ed5b4fbd1960f839176ad59ad4cbc6e1517
fix_pass_sha: d8735bdc4352c483d0ada55bb3081c5653a39544

# Review — Trânsitos sobre Mapas Relocados (`relocated-transits`)

**Verdict:** FAIL (changes requested — 3 probe-confirmed behavioral bugs + 2 visual `differs` defects)

**Test environment:** Throwaway `data_dir` in `/tmp/rt_review_server` (deleted after inspection) with symlinked `ephe`, `maps`, and `catalog.sqlite`; seeded with synthetic appointment `Camila Duarte` (`19/08/1990 · 06h15 · Curitiba, PR, Brasil`), 3 curated cities, and a share token. Existing unit tests (`.venv/bin/python -m unittest tests/test_relocated_transits.py`) pass (12/12).

## Findings

### Behavioral (Probe-Confirmed)

1. **Fresh-session CSRF token is empty in Studio subpage bootstrap, causing `POST /transitos/salvar` to fail with HTTP 403** (`portal/app.py:1610`, violates S2-7, S2-8)
   - **Cause:** `astrocartography_transits()` builds `bootstrap_payload['csrf'] = session.get('csrf', '')` *before* `render_template()` runs the `inject_token()` context processor (`portal/app.py:833`) that initializes `session['csrf']`. Opening `/mapas/<chart_id>/astrocartografia/transitos` directly in a fresh session embeds `"csrf": ""` in `#relocated-transits-bootstrap`, while `render_template()` sets a random `session['csrf']` cookie. Submitting "Salvar curadoria temporal" then posts `csrf=""` and is rejected by `access_guard()`.
   - **Probe (`scratch/probes.py` -> `probe_1_fresh_session_csrf`):**
     - Input: fresh `app.test_client()` -> `GET /mapas/1/astrocartografia/transitos` -> extract `boot['csrf']` -> `POST /mapas/1/astrocartografia/transitos/salvar` with `csrf=boot['csrf']` and valid `payload`.
     - Returned: `bootstrap csrf = ''`, `POST /transitos/salvar -> HTTP 403`.

2. **Axis deduplication violates S1-3 when a planet is in conjunction to the opposite angle of `goal_angle`** (`portal/relocated_transits.py:1020-1024`, violates S1-3)
   - **Cause:** `priority_score = asp['priority'] + (25 if ang['key'] == goal_angle else 0) - orb`. Because `conjunction` has priority `40`, `opposition` has priority `15`, and `goal_angle` adds `25`, `15 + 25 == 40`. When a planet is in conjunction to `DSC` and opposition to `ASC` with `goal_angle == 'ASC'` (e.g., `goal='vitalidade'`, `'estudos'`, or `'proposito'`), `ASC` is checked before `DSC` and retains `prev` on tie (or flips on floating-point orb noise, also observed with `uranus_opposition_IC` beating `uranus_conjunction_MC` when `goal_angle == 'IC'`).
   - **Probe (`scratch/probes2.py` -> `probe_conjunction_dsc_vs_opposition_asc`):**
     - Input: `evaluate_city_relocated_transits` with `ASC=100.0` (`DSC=280.0`), Saturn at `280.0°` (exact conjunction to `DSC`), `curated_city={'goal': 'vitalidade', 'horizon': 'moradia'}` (`goal_angle='ASC'`).
     - Returned: `[('saturn_opposition_ASC', 'opposition', 'ASC', 0.0), ('saturn_square_MC', 'square', 'MC', 0.0)]` instead of `saturn_conjunction_DSC`.

3. **Header `Prévia do PDF` link in Studio subpage becomes stale after saving curation** (`portal/static/relocated_transits.js:645-650`, `portal/templates/astrocartography_transits.html:7`, violates S2-7, S4-17, Q3)
   - **Cause:** `POST /mapas/<chart_id>/astrocartografia/transitos/salvar` inserts a new `astrocartography_drafts` row and returns `{ok: true, draft_id: <new_id>, active_client_count: ...}`, but `saveCuration()` ignores `result.draft_id` and never updates the header's `<a class="header-link" href="/astrocartografia/{{ draft_id }}/previa">`. Clicking `Prévia do PDF` immediately after saving opens the pre-save `draft_id` without the saved transits/curation.
   - **Probe (`scratch/probes.py` -> `probe_2_excluded_transits_and_stale_pdf_link`):**
     - Input: `GET /mapas/1/astrocartografia/transitos` (initial link `/astrocartografia/1/previa`) -> `POST /transitos/salvar` with `include_in_client=True` -> inspect `GET /astrocartografia/1/previa` vs `GET /astrocartografia/2/previa`.
     - Returned: Save returned `{'active_client_count': 1, 'draft_id': 2, 'ok': True}`; old `/astrocartografia/1/previa` has `'Trânsitos sobre os Mapas Relocados' == False`; new `/astrocartografia/2/previa` has `True`; `relocated_transits.js` does not update `href`.

### Visual Capture Diffs (`differs`)

4. **Underlined text on `<a class="client-header-btn">` in Client main and Client subpage headers** (`portal/templates/astrocartography_client.html:40`, `portal/templates/astrocartography_client_transits.html:36`, `portal/static/astro_client.css`)
   - Captures `client-main-mobile.png` and `client-subpage-desktop.png` show header action buttons (`Momento do céu`, `← Voltar ao Mapa`) without underline. The running app renders browser default `text-decoration: underline` on both links.

5. **Underlined text on `<a class="rt-chip">` city jump chips in Client subpage** (`portal/templates/astrocartography_client_transits.html:49`, `portal/static/relocated_transits.css`)
   - Capture `client-subpage-desktop.png` (and `.rt-chip` styling) shows pill chips without underline. The running app renders all city jump `<a class="rt-chip">` elements with browser default `text-decoration: underline`.

---

## Capture Inventories

*Note: Per `## Differences from the source`, the prototype shell bars (`.proto-bar` and `.route-bar`) are intentionally excluded in the running app and are noted rather than counted as `differs`.*

### 1. `studio-main-desktop.png` (`1440x900` desktop — `/mapas/1/astrocartografia`)

| Element | Capture | Running screen | Status |
| --- | --- | --- | --- |
| Top nav bar | Dark green `#183e33` bar with `AC AstroCabala` + links | Dark green `#183e33` bar with `AC AstroCabala`, `Voltar ao mapa natal`, `Atendimentos`, `Administração`, `Astrólogo local`, `Instalar app`, `Sair` (real app nav) | same (app shell) |
| Prototype shell `.proto-bar` / `.route-bar` | Shown in capture | Omitted (approved in `## Differences from the source`) | same (approved) |
| Page title & subtitle | `Astrocartografia de Camila Duarte` + birth/location line | `Astrocartografia de Camila Duarte` + `19/08/1990 · 06h15 · Curitiba, PR, Brasil` | same |
| Header primary CTA `Trânsitos nos Relocados` | Dark green button with clock icon | Dark green `#183e33` button with clock SVG icon `Trânsitos nos Relocados` | same |
| Other header actions | `Ver como o cliente vê` | `Guia do Astrólogo`, `Copiar link do cliente`, `Abrir Visão do Cliente` (existing studio actions) | same (existing UI) |
| Section `Curadoria e Mapas Relocados` header | Title + `3/4 cidades` pill + `Comparar todas em Trânsitos →` button right-aligned | Title + `3/4 cidades` pill + hint + `Comparar todas em Trânsitos →` right-aligned | same |
| Per-city timing hook box | Rounded `#f7faf8` strip with status pill (`Cautela no timing` / `Janela favorável`), date + `(global)`/`(própria)`, top angle hit pill, right-aligned `Avaliar trânsitos locais →` | Rounded `#f7faf8` strip with status pill, `15/06/2026 (global)` / `15/12/2026 (própria)`, top angle hit pill (`♃ △ IC (2,9°)`), right-aligned `Avaliar trânsitos locais →` | same |
| Layout & spacing | Single-row hook per city, clean borders and alignment | Single-row hook per city, clean borders and alignment | same |

### 2. `studio-main-mobile.png` (`390x844` mobile — `/mapas/1/astrocartografia`)

| Element | Capture | Running screen | Status |
| --- | --- | --- | --- |
| Top nav bar | Compact mobile bar with `AC` mark | Compact mobile bar with `AC`, `Voltar ao mapa natal`, hamburger menu | same (app shell) |
| Page title & CTA buttons | Stacked title, full-width green `Trânsitos nos Relocados` button | Stacked title, full-width green `Trânsitos nos Relocados` button + existing studio buttons | same |
| `Comparar todas em Trânsitos →` | Secondary button above cities | Secondary button above `Adicionar cidade` input | same |
| Per-city timing hook card | Stacked inside bordered box: status pill + date on row 1, top hit pill on row 2, full-width `Avaliar trânsitos locais →` button at bottom | Stacked inside bordered box: status pill + date on row 1, top hit pill on row 2, full-width `Avaliar trânsitos locais →` button at bottom | same |
| Mobile fit of timing hook | Fits cleanly within `390px` width | Fits cleanly within `390px` width | same |

### 3. `studio-subpage-desktop.png` (`1440x900` desktop — `/mapas/1/astrocartografia/transitos`)

| Element | Capture | Running screen | Status |
| --- | --- | --- | --- |
| Header nav & page title | Prototype header + `Astrocartografia de Camila Duarte` | Subpage nav (`← Voltar à Astrocartografia`, `Prévia do PDF`), title `Trânsitos nos Mapas Relocados`, buttons `← Voltar à Astrocartografia` + `Ver como o cliente vê` (approved subpage flow) | same (approved) |
| Panel heading | `Curadoria, Mapas Relocados e Trânsitos Locais` + `3/4 cidades` | `Curadoria Temporal por Destino` + `3/4 cidades` + subtitle | same (approved) |
| Global date bar | Calendar icon + `Data global de comparação` + date input + 4 preset chips (`Hoje`, `+3 meses`, `+6 meses`, `+1 ano`) | Exact match: calendar icon, label, date input, 4 preset chips | same |
| Fast triggers & sky strip | Checkbox `Incluir gatilhos rápidos (Marte e Vênus)` + 7 planetary degree chips (`♃`, `♄`, `♅`, `♆`, `♇`, `♂`, `♀`, with `℞` on retrograde Pluto) | Exact match, including `℞` on retrograde Pluto (`♇ Aqu 05° ℞`) | same |
| Comparative table | 5 columns (`Destino e objetivo`, `Data avaliada`, `Ângulos relocados ativados`, `Casa do objetivo`, `Leitura de timing`), selected row tinted `#eef5f1`, custom date amber pill | Exact match across all 5 columns, row selection tint, and custom date pill | same |
| City tabs & reset button | Pill tabs with colored status dots + `Alinhar todas à data global` button right-aligned when custom date exists | Exact match | same |
| Bi-Wheel SVG & legend | Circular wheel with 4-element zodiac ring, Placidus cusps, goal house highlight, transit outer ring, chords, center `Casa 4 / Jun/2026`, legend (`Tenso`, `Harmônico`, `Portal`, `Clique num planeta ou linha`) | Exact match | same |
| 4 relocated angles strip | 2x2 grid (`ASC`, `DSC`, `MC`, `IC · FOCO` highlighted) | Exact match | same |
| Verdict banner | Tinted banner with icon, headline, and summary | Exact match | same |
| Activated angles list | Checkboxes, planet/aspect/angle title, nature pill, `Eixo do objetivo` pill, orb & window hint on right | Exact match | same |
| Slow planets in houses | 2-col grid for 5 outer planets with house number, degree, and theme | Exact match | same |
| Curation block | `Exibir trânsitos deste destino ao cliente` checkbox, textarea with corner resize handle, `Conferir na Visão do Cliente` + `Salvar curadoria temporal` | Exact match (save button added for real persistence) | same |
| Horizontal fit (desktop & mobile) | No horizontal overflow | `0px` horizontal overflow on both `1440x900` and `390x844` | same |

### 4. `client-main-mobile.png` (`390x844` mobile — `/cliente/astrocartografia/<token>`)

| Element | Capture | Running screen | Status |
| --- | --- | --- | --- |
| Dark green header & title | `AC` logo + `Mapa Astrocartográfico de Camila Duarte` + birth line | Exact match | same |
| Header button `Momento do céu` | Outlined translucent pill button, no underline | Outlined button with **underline** (`text-decoration: underline`) | **differs** |
| Section heading | `Cidades Selecionadas para Você` + intro paragraph | Exact match | same |
| City card header & pills | City name, energy profile pill (`Lazer`), goal pill, horizon pill, natal note | Exact match | same |
| Compact timing strip | `Céu em Jun/2026` + status pill (`Cautela no timing` / `Janela favorável`) above card footer | Exact match (`client-compact-timing`) | same |
| Card footer buttons | `Ver no mapa` + dark green `Ver momento do céu →` side by side | Exact match | same |
| Mobile fit | No horizontal overflow | `0px` horizontal overflow on `390x844` | same |

### 5. `client-subpage-desktop.png` (`1440x900` desktop — `/cliente/astrocartografia/<token>/transitos`)

| Element | Capture | Running screen | Status |
| --- | --- | --- | --- |
| Dark green header | `AC` logo + title + birth line + right action button (no underline) | `AC` logo + `Momento do Céu · Camila Duarte` + birth line + `← Voltar ao Mapa` button with **underline** | **differs** |
| Subpage back & city jump bar | Back button + city chips without underline | `← Voltar para o Mapa Astrocartográfico` (clean) + city jump `<a class="rt-chip">` links with **underline** | **differs** |
| Section heading | `Cidades Selecionadas e Momento do Céu` + description | Exact match | same |
| City card top & natal block | City title + country, goal/horizon pills, energy profile pill, natal note, natal lines pills | Exact match | same |
| Timing band header | `Momento do Céu neste Destino`, `Referência da consulta: 15/06/2026`, verdict pill on right | Exact match | same |
| Curated guidance box | `ORIENTAÇÃO DO SEU ASTRÓLOGO · JUN/2026` + curated note | Exact match | same |
| Highlights cards (3-col grid) | Up to 3 cards with title, aspect pill, client-friendly summary | Exact match | same |
| Date simulator bar | `Simular outra época neste destino:` + `Consulta (Jun/2026)` active chip + 3 preset chips (`Set/2026`, `Dez/2026`, `Jun/2027`) + date input | Exact match; clicking `Set/2026` shows simulation banner and `Voltar à data da consulta` restores reference cleanly | same |
| Footer | `AC` dark logo + `AstroCabala` + author/email | Exact match | same |
| Horizontal fit (desktop & mobile) | No horizontal overflow | `0px` horizontal overflow on both `1440x900` and `390x844` | same |

### 6. `pdf-desktop.png` (`1440x900` desktop — `/astrocartografia/1/previa`, last section)

| Element | Capture | Running screen | Status |
| --- | --- | --- | --- |
| Section header | `Trânsitos sobre os Mapas Relocados` + client/date metadata + conventions right-aligned | Exact match | same |
| City header & verdict pill | City name + country, pill `<Verdict> · <DD/MM/YYYY>` right-aligned, goal/horizon/lines meta line | Exact match | same |
| 2-col city grid | Left compact Bi-Wheel SVG (`52mm` col), right table (`Trânsito local`, `Orbe`, `Leitura prática`) with `℞` preserved | Exact match | same |
| Timing guidance box | Rounded `#f7faf8` bordered box `Orientação de timing (<Mês/Ano>): ...` | Exact match | same |
| Colophon footer | `AC` logo + `ASTROCABALA` + `Gustavo Schmid de Jesus` at bottom of last section | Exact match | same |

---

## Notes

- `portal/static/relocated_transits_client.js:52-54`: During client simulation (`isSimulating === true`), `renderHighlights()` renders `cityData.angle_hits.slice(0, 3)` instead of `cityData.included_angle_hits.slice(0, 3)` (so a transit explicitly unchecked by the astrologer can reappear if the client simulates an adjacent date where that slow transit is still in orb), and `#client-relocated-transits-bootstrap` embeds `angle_hits` alongside `included_angle_hits`.
- `portal/static/relocated_transits.js:775-789`: Toggling a transit checkbox in the Studio updates the counter and `excluded_transit_ids`, but re-renders the cached `city.biwheel_svg` without updating the chord's SVG opacity until reload or API refresh.
- `portal/static/relocated_transits.js:548-550`: `refreshFromApi` silently drops rapid successive date/preset clicks while `state.isLoading` is `true` instead of queuing or aborting the in-flight request.
- Pre-existing layout overflows unrelated to this feature: `astrocartography.html` has a full-bleed `100vw` map section (`8px` horizontal scroll past `clientWidth` when scrollbar is present) and `astrocartography_pdf.html` has `.brand-banner-compact` overflowing viewport width in browser preview.
- Auth, ownership (`404` anti-enumeration), `uncertainty: true` (`400` studio / `404` client), date bounds (`1900-01-01`..`2100-12-31`), polar latitude degradation (`|lat| >= 66.5°`), draft preservation across main draft/city edits, and read-only client simulation all passed verification probes.
