# Review — Astrocartografia (commits `84d0eff`..`deb7d2e`)

**Verdict:** Changes requested  
**Reviewed range:** commits after `1833142` (`84d0eff`, `8b5122b`, `515ef28`, `deb7d2e`) plus uncommitted diff on `.specs/features/astrocartografia/plan.md` (which only updates `**Review:** sent at deb7d2e`).  
**Execution method:** Offline `unittest` suite (`SWISS_EPHEMERIS_PATH=data/ephe .venv/bin/python -m unittest discover -s tests -v`), direct Python astronomical cross-checks against `pysweph` (`calculate_instant` and `swiss.azalt`), read-only queries against `data/catalog.sqlite` and `data/maps/*.json`, and Flask `app.test_client()` exercised exclusively against `tempfile.TemporaryDirectory` instances (no live server started, no repository code edited, no production database touched).

---

## Findings

### 1. Critical — City radar returns zero Brazilian cities (`catalog.sqlite` has `population = 0` for all IBGE entries and skips GeoNames `BR`)
- **Where:** [scripts/build_catalog.py](file:///Users/gutors/Developer/portaldeautoconhecimento/scripts/build_catalog.py#L106-L120), [portal/locations.py](file:///Users/gutors/Developer/portaldeautoconhecimento/portal/locations.py#L59-L78), [portal/astrocartography.py](file:///Users/gutors/Developer/portaldeautoconhecimento/portal/astrocartography.py#L321-L324), [portal/templates/astrocartography.html](file:///Users/gutors/Developer/portaldeautoconhecimento/portal/templates/astrocartography.html#L61-L63)
- **Evidence:**
  - `scripts/build_catalog.py` inserts every IBGE locality with hardcoded `population = 0` (`L107`) and skips all Brazilian cities from GeoNames (`or row[8] == 'BR': continue`, `L119`).
  - Querying `data/catalog.sqlite` directly returned `0` rows for both `country = 'Brasil' AND population >= 100000` and `country = 'Brazil' AND population >= 100000`.
  - For the reference birth chart `15/07/1990 10h30 Maceió`, Venus MC (`lon ≈ -51.6°`) and Uranus IC (`lon ≈ -38.0°`) cross directly through Brazil, yet `find_nearby_cities(astro, Path('data/catalog.sqlite'), radius_km=1000, country='Brasil')` returned `0 []`.
  - Meanwhile, `astrocartography.html` explicitly prompts `placeholder="Ex.: Brasil, Portugal"`, which always produces an empty radar when filtering for `"Brasil"`.
- **Impact:** Violates S2 / AC 11 and the confirmed assumption in `plan.md` (*"Cobre o público principal no Brasil"*): no Brazilian city can ever appear in the automatic city radar.

### 2. Major — City radar (UI top 80 and PDF Page 2 top 14) is global and ignores the selected region
- **Where:** [portal/astrocartography.py](file:///Users/gutors/Developer/portaldeautoconhecimento/portal/astrocartography.py#L321-L385), [portal/astrocartography_pdf.py](file:///Users/gutors/Developer/portaldeautoconhecimento/portal/astrocartography_pdf.py#L46-L64), [portal/templates/astrocartography_pdf.html](file:///Users/gutors/Developer/portaldeautoconhecimento/portal/templates/astrocartography_pdf.html#L64-L85), [portal/templates/astrocartography.html](file:///Users/gutors/Developer/portaldeautoconhecimento/portal/templates/astrocartography.html#L102-L128)
- **Evidence:**
  - `find_nearby_cities` searches all 5,886 cities with `population >= 100000` globally without considering the active `region` bounding box.
  - On PDF Page 2 (`Recorte regional · América do Sul / Brasil`), `render_astrocartography_pdf` renders `nearby_cities[:14]` (`L50`). For `15/07/1990 10h30 Maceió` (`region='south_america'`, `radius_km=150`), all 14 rows rendered on Page 2 are in the United States, Russia, United Kingdom, Pakistan, India, Spain, Nepal, Zambia, and Guatemala — zero in South America or Brazil.
  - In the web UI, `nearby_cities[:80]` truncates out of `1064` global matches, so cities inside the chosen region beyond rank 80 worldwide are hidden.

### 3. Moderate — `world_50m.json` → `world_110m.json` fallback is undocumented
- **Where:** [portal/astrocartography_svg.py](file:///Users/gutors/Developer/portaldeautoconhecimento/portal/astrocartography_svg.py#L46-L58), [docs/dados-locais.md](file:///Users/gutors/Developer/portaldeautoconhecimento/docs/dados-locais.md#L11-L18)
- **Evidence:**
  - AC 10 requires `data/maps/world_50m.json` *(com fallback explícito para `world_110m.json` apenas se documentado, ou erro se ambos ausentes)*.
  - `load_map_data` implements the fallback (`L50-L55`), and `test_criteria_9_and_10` tests it, but neither `docs/dados-locais.md` nor the user-facing/module documentation documents that `world_50m.json` falls back to `world_110m.json`.

### 4. Minor — Duplicate `bodies` query/form parameters duplicate lines, labels, and legend entries
- **Where:** [portal/astrocartography.py](file:///Users/gutors/Developer/portaldeautoconhecimento/portal/astrocartography.py#L165-L173), [portal/app.py](file:///Users/gutors/Developer/portaldeautoconhecimento/portal/app.py#L325), [portal/app.py](file:///Users/gutors/Developer/portaldeautoconhecimento/portal/app.py#L444)
- **Evidence:**
  - `selected_bodies` is not deduplicated. Requesting `GET /mapas/<chart_id>/astrocartografia?bodies=sun&bodies=sun&filter_applied=1` via `test_client()` returned `200` and rendered `Sol · MC` twice per SVG (`5` occurrences total in the HTML instead of `3`).

### 5. Minor — High-latitude circumpolar ASC/DSC segment can be skipped by `find_nearby_cities` pre-filter
- **Where:** [portal/astrocartography.py](file:///Users/gutors/Developer/portaldeautoconhecimento/portal/astrocartography.py#L355-L360)
- **Evidence:**
  - For non-meridian lines (`ASC`/`DSC`), `find_nearby_cities` rejects any line where no integer-latitude vertex `lat_map[lat_key]` (`lat_lo..lat_hi`) lies within `deg_lon_margin` of `clon`.
  - Near a circumpolar turning point ($|\delta| > 24^\circ$, latitudes $\approx 60^\circ\text{–}66^\circ$), $d\lambda/d\phi$ grows rapidly so consecutive $1^\circ$ samples can jump tens of degrees in longitude; a city lying close to the segment midpoint can exceed `deg_lon_margin` from both integer-latitude endpoints and be filtered out before `distance_to_line_km` is evaluated.

### 6. Minor — `400` fallback render of `edit.html` on uncertain charts drops positions and revision state
- **Where:** [portal/app.py](file:///Users/gutors/Developer/portaldeautoconhecimento/portal/app.py#L275-L293)
- **Evidence:**
  - When `chart.get('uncertainty')` is truthy, `GET /mapas/<chart_id>/astrocartografia` returns HTTP `400` with `edit.html` and the required error banner, but passes placeholder empty values (`revision={'comments': [], ...}`, `version=0`, `positions=[]`, `house_ranges=[]`, `pending_labels=[]`) instead of loading the chart's actual positions and latest revision.

---

## Request Check (sentence by sentence against `.specs/features/astrocartografia/request.md`)

1. **Pedido inicial (`2026-11-27`) — pesquisa de bibliotecas/licenciamento e relatório inicial:** Covered prior to implementation (`pesquisa-motores-mapa-cabalistico.md`), using offline `pysweph` + `.se1` ephemerides and CC0 Natural Earth JSON maps with no paid or external-network dependencies.
2. **Decisão 1 — *"Funcao extra independente."*:** Implemented as a separate route tree (`/mapas/<chart_id>/astrocartografia`, `/astrocartografia/...`), separate SQLite tables (`astrocartography_drafts`, `astrocartography_exports`), separate templates, and separate PDF generator (`portal/astrocartography_pdf.py`), leaving `portal/pdf.py` and the 4–5 page cabalistic report untouched.
3. **Decisões 2 e 3 + confirmação — *"Quanto aos dois estilos, o in mundo e o zodiacal, pode deixar os dois mesmo com seletor, mas também lembra de colocar uma descrição com uma breve distinção ou quando usar, algo assim, para a pessoa poder escolher e ter uma ideia, não ter que lembrar exatamente qual é a diferença."*:** Both `in_mundo` and `zodiacal` are available via radio selector (`portal/templates/astrocartography.html:24-32`), each accompanied by a label and summary in `METHOD_DESCRIPTIONS` (`portal/astrocartography.py:49-64`) explaining the practical distinction (physical sky position with ecliptic latitude / Astro.com standard vs. projection onto the ecliptic plane for 1:1 correspondence with relocated chart cusps) and when to use each. Both are also shown in Page 1 of the PDF (`portal/templates/astrocartography_pdf.html:48-52`). Parans remain excluded per confirmed V1 scope.
4. **Aprovação e gatilho do plano — *"e aprovo teu plano."* / `"/tlc-spec-lean crie o plano disto."`:** Implementation follows the planned 4-slice structure (S1–S4) and one-way doors in `plan.md`, except for the radar/catalog and documentation defects listed above.

---

## Spec Rules & Test Audit (`tests/test_astrocartography.py`)

Suite run: `SWISS_EPHEMERIS_PATH=data/ephe .venv/bin/python -m unittest discover -s tests -v` → **77 tests passed** (including **12 tests** in `tests/test_astrocartography.py`).

| Spec Rule / AC | Test | Would test fail if rule were wrong? & Gaps |
| --- | --- | --- |
| **AC 1** (link on `/mapas/<id>` for exact chart) | `test_criteria_1_and_2_edit_link_and_uncertainty_rejection` | **Yes.** Asserts exact `href`, text `"Astrocartografia"`, and `200` on the target route. |
| **AC 2** (warning + `400` on `approximate`/`unknown`) | `test_criteria_1_and_2_edit_link_and_uncertainty_rejection` | **Yes** for `GET /astrocartografia` and `edit.html` (checks both `approximate` and `unknown`). *Gap:* `POST .../rascunho` rejection for uncertain charts is not tested. |
| **AC 3** (defaults: `in_mundo`, 4 angles, 10 planets checked, nodes unchecked) | `test_criteria_3_and_4_defaults_and_method_descriptions` | **Partial.** Fails if default method or form checkbox defaults are wrong, **but would not fail** if `IC`, `ASC`, or `DSC` lines or planetary lines were omitted from the default SVG. |
| **AC 4** (clear method descriptions next to selector) | `test_criteria_3_and_4_defaults_and_method_descriptions` | **Partial.** Fails if `'Astro.com'` or `'mapa relocado'` is absent anywhere in the HTML, though it doesn't verify proximity to the radio inputs. |
| **AC 5** (`in_mundo` vs `zodiacal` recalculation, Sol `<0.01°`, Plutão `>8°`) | `test_criterion_5_in_mundo_vs_zodiacal_accuracy_and_route` | **Partial.** Unit test fails if `in_mundo`/`zodiacal` math is wrong; route check verifies `método <code>zodiacal</code>`, **but would not fail** if the route's SVG `<polyline>` didn't actually change. |
| **AC 6** (planet/node filter & `400` when 0 bodies) | `test_criteria_6_and_8_filter_bodies_and_validation` | **Partial.** Fails if `sun`/`north_node`/`pluto` filtering or empty-body `400` breaks. *Gaps:* `south_node` in SVG, duplicate `bodies` (`?bodies=sun&bodies=sun`), and error message text on `400` are untested. |
| **AC 7** (offline inline SVG from `world_110m.json` + local glyphs; error pointing to `scripts/build_maps.py`) | `test_criterion_7_offline_svg_and_missing_map_error` | **Yes** for network isolation (`socket.socket.connect` patched), valid SVG XML, and missing-map `FileNotFoundError`/`400` mentioning `scripts/build_maps.py`. *Gap:* doesn't specifically assert `world_110m.json` (vs `50m`) or glyph `<path>` elements. |
| **AC 8** (`400` on invalid `method`) | `test_criteria_6_and_8_filter_bodies_and_validation` | **Yes** on `GET`. (`POST .../rascunho` invalid `method` not tested.) |
| **AC 9** (default region `south_america` + 4 options) | `test_criteria_9_and_10_default_region_switch_and_fallback` | **Yes** for heading and all 4 region `<option>` values (`selected` attribute on `south_america` is not explicitly asserted). |
| **AC 10** (regional `50m` SVG, documented fallback to `110m` or error if both missing, natal marker inside bbox) | `test_criteria_9_and_10_default_region_switch_and_fallback` | **Partial.** Fails if region switching, natal marker inclusion/exclusion, or fallback to `110m` breaks; **does not test** missing-both error for `50m` nor whether fallback is documented. |
| **AC 11** (`population >= 100000`, `radius_km` `10..1000`, sorting, `<1 km` on MC, empty state) | `test_criterion_11_city_radar_filtering_sorting_and_empty_state` | **Missed critical defect.** Passes globally while returning **0 Brazilian cities** (Finding #1). Also does not test non-empty radar HTML on the route or non-integer `radius_km`. |
| **AC 12** (inspect any city regardless of population via `/localidades`) | `test_criterion_12_inspect_small_city_regardless_of_population` | **Yes** (`Laufnitzgraben` + nonexistent ID `400`). |
| **AC 13** (relocated chart: Lisboa Libra `29°` / Leão `04°`, same 10 planet signs, 12 houses, `wheel_svg`, nearest lines) | `test_criterion_13_relocated_lisbon_angles_and_planet_signs` | **Yes** at unit level (`calculate_relocated_chart`). Route rendering of all 12 houses/positions isn't asserted in HTTP tests. |
| **AC 14** (remove relocated city without altering natal chart) | `test_criteria_14_15_16_add_remove_limit_invalid_and_svg_labels` | **Yes.** Compares full `/mapas/<chart_id>` HTML before/after. |
| **AC 15** (`400` for `>3` relocated cities or missing `location_id`) | `test_criteria_14_15_16_add_remove_limit_invalid_and_svg_labels` | **Yes** for `relocated_location_ids` x4 and missing ID on `GET`. (`add_relocated_id` as 4th and `POST .../rascunho` tested separately via `test_client()` in this review and returned `400`.) |
| **AC 16** (relocated city marker/label in world & regional SVGs) | `test_criteria_14_15_16_add_remove_limit_invalid_and_svg_labels` | **Yes.** Checks `class="relocated-marker"` and canonical city name in both SVG sections. |
| **AC 17** (`POST .../rascunho` persists draft and redirects to preview) | `test_criteria_17_18_19_21_draft_preview_page_counts_and_export` | **Yes.** |
| **AC 18** (`GET .../previa` A4 landscape, 2–5 pages) | `test_criteria_17_18_19_21_draft_preview_page_counts_and_export` | **Partial.** Verifies `size: A4 landscape`, notes, and WeasyPrint/pdfinfo page counts (`2`, `3`, `5`), **but does not assert** Page 1 legend/birth/method or Page 2 regional SVG/radar table directly on `/previa` HTML. |
| **AC 19** (`POST .../exportar` offline WeasyPrint under `_safe_fetch`, stores `%PDF-`, redirects to `/astrocartografia/pdfs/<id>`) | `test_criteria_17_18_19_21_draft_preview_page_counts_and_export` | **Yes.** Patches `socket.socket.connect`, checks `%PDF-` and `pdfinfo`. Also tests CSRF (`403`) and non-local `Host` (`403`). |
| **AC 20** (`historical_review_required` warning + `400` on export) | `test_criterion_20_historical_review_blocks_export` | **Yes.** Checks warning, hidden export button, and `400` on `POST .../exportar`. |
| **AC 21** (exports listed separately; natal PDF list & 4–5 page limit untouched) | `test_criteria_17_18_19_21_draft_preview_page_counts_and_export` | **Yes.** Verifies export URL appears on `/astrocartografia` and not on `/mapas/<chart_id>`. |
| **Doors 1–3 & Security** (`astrocartography_drafts`/`exports` FKs & `%PDF-`, JSON `schema_version: 1`, local host + CSRF) | `test_criteria_17_18_19_21` + `Storage` | **Partial.** Host and CSRF tested on GET/export; `Storage.save_astrocartography_export` non-PDF rejection and `draft_id` cross-chart isolation (`404`) aren't explicitly tested in `tests/test_astrocartography.py` (cross-chart `draft_id` verified `404` via `test_client()` in this review). |

---

## Independent Verification Checks Performed (Read-Only / Throwaway Temp Dir)

- `SWISS_EPHEMERIS_PATH=data/ephe .venv/bin/python -m unittest discover -s tests -v`: **77 tests OK** (`56.18s`).
- `pysweph` cross-check (`1990-07-15T13:30:00Z`):
  - `zodiacal` `MC`, `IC`, `ASC`, `DSC` at `-23.0°` for `sun`, `moon`, `pluto`, `north_node`, `south_node` matched `calculate_instant` angles within `< 0.01°` (`-0.0000°`).
  - `in_mundo` `pluto` and `moon` `ASC`/`DSC` at `-23.0°` verified via `swiss.azalt(..., EQU2HOR, ...)`: true altitude `0.00002°`–`0.00004°` (on geometric horizon, East/West azimuths `~271°`/`~255°` rising and `~89°`/`~105°` setting).
- `render_astrocartography_pdf` edge checks:
  - `12` bodies + `625`-char notes with `0`, `1`, `3` relocated cities produced `2`, `3`, `5` pages respectively; `1480`-char notes with `0` cities produced `2` pages.
  - Polar relocated city (`Longyearbyen`, `78.22° N`) handled gracefully without error (`Indisponível`).
- `app.test_client()` (in `tempfile.TemporaryDirectory`) verified:
  - Adding 4th city via `add_relocated_id` → `400`.
  - `POST .../rascunho` with 4 cities → `400`; empty `bodies` → `400`; missing city → `400`.
  - `GET /astrocartografia/9999/previa` → `404`; `GET /astrocartografia/pdfs/9999` → `404`; cross-chart `?draft_id=` → `404`.
