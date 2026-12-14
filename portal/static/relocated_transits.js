/* Subpágina do Estúdio: Trânsitos nos Mapas Relocados (AstroCabala)
 * Consome GET /api/mapas/<chart_id>/astrocartografia/transitos e salva via POST /transitos/salvar.
 */

(function () {
  'use strict';

  const bootEl = document.getElementById('relocated-transits-bootstrap');
  if (!bootEl) {
    return;
  }

  let boot;
  try {
    boot = JSON.parse(bootEl.textContent);
  } catch (err) {
    return;
  }

  const state = {
    chartId: boot.chart_id,
    csrf: boot.csrf,
    apiUrl: boot.api_url,
    saveUrl: boot.save_url,
    clientShareUrl: boot.client_share_url || '',
    globalDate: boot.data.global_date,
    includeFast: Boolean(boot.data.include_fast),
    skyStrip: boot.data.sky_strip || [],
    cities: (boot.data.cities || []).map((city) => ({ ...city })),
    selectedCityId: boot.selected_city_id || (boot.data.cities[0] ? boot.data.cities[0].location_id : ''),
    highlightedKey: null,
    isLoading: false,
    isSaving: false,
  };

  function escapeHtml(text) {
    return String(text == null ? '' : text)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function formatDateBR(iso) {
    if (!iso) {
      return '';
    }
    const parts = String(iso).split('-');
    if (parts.length !== 3) {
      return String(iso);
    }
    return `${parts[2]}/${parts[1]}/${parts[0]}`;
  }

  function formatMonthYear(iso) {
    const months = ['Jan', 'Fev', 'Mar', 'Abr', 'Mai', 'Jun', 'Jul', 'Ago', 'Set', 'Out', 'Nov', 'Dez'];
    const parts = String(iso || '').split('-');
    if (parts.length !== 3) {
      return String(iso || '');
    }
    const idx = Math.max(0, Math.min(11, parseInt(parts[1], 10) - 1));
    return `${months[idx]}/${parts[0]}`;
  }

  function getSelectedCity() {
    return state.cities.find((c) => c.location_id === state.selectedCityId) || state.cities[0] || null;
  }

  let toastTimer = null;
  function showToast(message) {
    const el = document.getElementById('rt-toast');
    if (!el) {
      return;
    }
    el.textContent = message;
    el.classList.add('is-visible');
    if (toastTimer) {
      clearTimeout(toastTimer);
    }
    toastTimer = setTimeout(() => {
      el.classList.remove('is-visible');
    }, 2800);
  }

  function syncGlobalPresetChips() {
    document.querySelectorAll('[data-global-preset]').forEach((chip) => {
      chip.classList.toggle('is-active', chip.dataset.globalPreset === state.globalDate);
    });
  }

  function renderGlobalSkyStrip() {
    const strip = document.getElementById('global-sky-strip');
    if (!strip) {
      return;
    }
    strip.innerHTML = (state.skyStrip || [])
      .map(
        (item) =>
          `<span class="sky-chip"><span>${escapeHtml(item.glyph)}</span><span>${escapeHtml(item.formatted_compact)}</span></span>`
      )
      .join('');
  }

  function renderCompareTable() {
    const tbody = document.getElementById('compare-table-body');
    if (!tbody) {
      return;
    }
    tbody.innerHTML = state.cities
      .map((city) => {
        const isSelected = city.location_id === state.selectedCityId;
        const dateBadge = city.use_custom_date
          ? `<span class="rt-pill rt-pill-caution rt-tabular">${escapeHtml(city.date_br)} · própria</span>`
          : `<span class="rt-tabular">${escapeHtml(city.date_br)} <span class="hint">(global)</span></span>`;

        let anglesHtml;
        if (!city.houses_available) {
          anglesHtml = '<span class="rt-pill rt-pill-unavailable">Latitude polar</span>';
        } else {
          const topHits = (city.angle_hits || []).slice(0, 2);
          anglesHtml =
            topHits.length > 0
              ? topHits
                  .map(
                    (h) =>
                      `<span class="rt-pill rt-pill-${escapeHtml(h.nature)}">${escapeHtml(h.planet_glyph)} ${escapeHtml(h.aspect_glyph)} ${escapeHtml(h.angle_short)} (${escapeHtml(h.orb_br)}°)</span>`
                  )
                  .join(' ')
              : '<span class="rt-pill rt-pill-neutral">Sem aspecto direto</span>';
        }

        let goalHouseHtml;
        if (!city.houses_available) {
          goalHouseHtml = 'Casas Placidus indisponíveis';
        } else {
          const goalSlow = (city.slow_houses || []).filter((s) => s.is_goal_house);
          goalHouseHtml =
            goalSlow.length > 0
              ? goalSlow
                  .map((s) => `${escapeHtml(s.planet_glyph)} ${escapeHtml(s.planet_name)} na Casa ${city.goal_house}`)
                  .join(', ')
              : `Casa ${city.goal_house} livre de lentos`;
        }

        return `
          <tr class="${isSelected ? 'is-selected' : ''}" data-select-city="${escapeHtml(city.location_id)}">
            <td data-label="Destino e objetivo">
              <div class="compare-city-cell">
                <span class="compare-city-name">${escapeHtml(city.city_label)}</span>
                <span class="compare-city-sub">${escapeHtml(city.goal_short)} · ${escapeHtml(city.horizon_label)}</span>
              </div>
            </td>
            <td data-label="Data avaliada" class="compare-date-cell">${dateBadge}</td>
            <td data-label="Ângulos relocados ativados" class="compare-angle-cell">${anglesHtml}</td>
            <td data-label="Casa do objetivo">${goalHouseHtml}</td>
            <td data-label="Leitura de timing">
              <span class="rt-pill rt-pill-${escapeHtml(city.verdict.status)}">${escapeHtml(city.verdict.pill_label)}</span>
            </td>
          </tr>
        `;
      })
      .join('');
  }

  function renderCityTabs() {
    const tabsEl = document.getElementById('studio-city-tabs');
    const resetBtn = document.getElementById('reset-all-custom-dates');
    if (!tabsEl) {
      return;
    }

    const anyCustom = state.cities.some((c) => c.use_custom_date);
    if (resetBtn) {
      resetBtn.hidden = !anyCustom;
    }

    tabsEl.innerHTML = state.cities
      .map((city) => {
        const active = city.location_id === state.selectedCityId;
        return `
          <button
            type="button"
            class="city-tab-btn${active ? ' is-active' : ''}"
            role="tab"
            aria-selected="${active ? 'true' : 'false'}"
            data-select-city="${escapeHtml(city.location_id)}"
          >
            <span class="city-tab-dot is-${escapeHtml(city.verdict.status)}" aria-hidden="true"></span>
            <span>${escapeHtml(city.city_label)}</span>
          </button>
        `;
      })
      .join('');
  }

  function applyWheelHighlight(container) {
    const key = state.highlightedKey;
    const chords = container.querySelectorAll('.wheel-aspect-chord');
    chords.forEach((line) => {
      const chordId = line.getAttribute('data-chord-id');
      const chordPlanet = line.getAttribute('data-chord-planet');
      if (!key) {
        line.style.opacity = '';
        line.style.strokeWidth = '';
        return;
      }
      const match = chordId === key || chordPlanet === key;
      line.style.opacity = match ? '1' : '0.14';
      line.style.strokeWidth = match ? '2.4' : '';
    });
  }

  function bindTextareaCornerResize(root) {
    const wraps = root.querySelectorAll('.textarea-wrap');
    wraps.forEach((wrap) => {
      const textarea = wrap.querySelector('textarea');
      const handle = wrap.querySelector('.textarea-corner-handle');
      if (!textarea || !handle) {
        return;
      }

      handle.addEventListener('pointerdown', (event) => {
        event.preventDefault();
        const startY = event.clientY;
        const startH = textarea.getBoundingClientRect().height;
        handle.setPointerCapture(event.pointerId);

        function onMove(moveEvent) {
          const nextH = Math.max(88, Math.min(420, startH + (moveEvent.clientY - startY)));
          textarea.style.height = `${Math.round(nextH)}px`;
        }

        function onUp(upEvent) {
          handle.releasePointerCapture(upEvent.pointerId);
          handle.removeEventListener('pointermove', onMove);
          handle.removeEventListener('pointerup', onUp);
          handle.removeEventListener('pointercancel', onUp);
        }

        handle.addEventListener('pointermove', onMove);
        handle.addEventListener('pointerup', onUp);
        handle.addEventListener('pointercancel', onUp);
      });
    });
  }

  function renderCityDetail() {
    const container = document.getElementById('studio-city-detail');
    if (!container) {
      return;
    }

    const city = getSelectedCity();
    if (!city) {
      container.innerHTML = '';
      return;
    }

    const excludedSet = new Set(city.excluded_transit_ids || []);
    const angleHits = city.angle_hits || [];
    const includedCount = angleHits.filter((h) => !excludedSet.has(h.id)).length;

    const natalLinePill =
      city.natal_lines && city.natal_lines.length > 0
        ? `<span class="rt-pill rt-pill-${escapeHtml(city.natal_profile_tone)}">Natal: ${escapeHtml(city.natal_lines[0])}</span>`
        : '';

    const verdictIconSvg =
      city.verdict.status === 'caution' || city.verdict.status === 'unavailable'
        ? '<svg class="verdict-icon" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="10"></circle><line x1="12" y1="8" x2="12" y2="12"></line><line x1="12" y1="16" x2="12.01" y2="16"></line></svg>'
        : '<svg class="verdict-icon" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"></path><polyline points="22 4 12 14.01 9 11.01"></polyline></svg>';

    let wheelColumnHtml;
    if (city.houses_available) {
      const anglesList = [
        { key: 'ASC', label: 'ASC (Casa 1)' },
        { key: 'DSC', label: 'DSC (Casa 7)' },
        { key: 'MC', label: 'MC (Casa 10)' },
        { key: 'IC', label: 'IC (Casa 4)' },
      ];
      const anglesStripHtml = anglesList
        .map((a) => {
          const isGoal = a.key === city.goal_angle;
          const formatted = (city.angles_formatted && city.angles_formatted[a.key]) || '—';
          return `
            <div class="angle-datum${isGoal ? ' is-goal-angle' : ''}">
              <strong>${escapeHtml(a.label)}${isGoal ? ' · Foco' : ''}</strong>
              <span>${escapeHtml(formatted)}</span>
            </div>
          `;
        })
        .join('');

      wheelColumnHtml = `
        <div class="wheel-column">
          <div class="biwheel-frame">
            ${city.biwheel_svg || ''}
            <div class="biwheel-legend">
              <div class="biwheel-legend-items">
                <span class="legend-swatch"><span class="swatch-dot" style="background:#ae352d"></span>Tenso</span>
                <span class="legend-swatch"><span class="swatch-dot" style="background:#1b6644"></span>Harmônico</span>
                <span class="legend-swatch"><span class="swatch-dot" style="background:#205c96"></span>Portal</span>
              </div>
              ${
                state.highlightedKey
                  ? '<button type="button" class="rt-btn-link" id="clear-wheel-focus">Limpar destaque</button>'
                  : '<span>Clique num planeta ou linha</span>'
              }
            </div>
          </div>
          <div class="relocated-angles-strip">
            ${anglesStripHtml}
          </div>
        </div>
      `;
    } else {
      wheelColumnHtml = `
        <div class="wheel-column">
          <div class="empty-state-box">
            <strong>Bi-Wheel indisponível</strong><br>
            Latitude polar (|lat| ≥ 66,5°): casas Placidus não são definidas pelo Swiss Ephemeris nesta região.
          </div>
        </div>
      `;
    }

    let angleHitsHtml;
    if (!city.houses_available) {
      angleHitsHtml = `
        <div class="empty-state-box">
          Não há ângulos Placidus calculáveis para ${escapeHtml(city.city_label)}.
        </div>
      `;
    } else if (angleHits.length > 0) {
      angleHitsHtml = `<ul class="transit-list">${angleHits
        .map((hit) => {
          const checked = !excludedSet.has(hit.id);
          const isHighlighted =
            state.highlightedKey === hit.id || state.highlightedKey === hit.planet_key;
          const retroTag = hit.retrograde ? ' ℞' : '';
          return `
            <li
              class="transit-row${isHighlighted ? ' is-highlighted' : ''}"
              data-focus-transit="${escapeHtml(hit.id)}"
            >
              <div class="transit-row-main">
                <input
                  type="checkbox"
                  class="transit-row-check"
                  data-toggle-transit="${escapeHtml(hit.id)}"
                  aria-label="Incluir ${escapeHtml(hit.planet_name)} ${escapeHtml(hit.aspect_label)} ${escapeHtml(hit.angle_short)} para o cliente"
                  ${checked ? 'checked' : ''}
                >
                <div class="transit-row-content">
                  <div class="transit-row-title">
                    <span class="astro-glyph">${escapeHtml(hit.planet_glyph)}</span>
                    <span>${escapeHtml(hit.planet_name)}${retroTag} ${escapeHtml(hit.aspect_glyph)} ${escapeHtml(hit.angle_short)} relocado</span>
                    <span class="rt-pill rt-pill-${escapeHtml(hit.nature)}">${escapeHtml(hit.aspect_label)}</span>
                    ${hit.hits_goal_axis ? '<span class="rt-pill rt-pill-accent">Eixo do objetivo</span>' : ''}
                    ${!hit.is_outer ? '<span class="rt-pill rt-pill-neutral">Gatilho rápido</span>' : ''}
                  </div>
                  <p class="transit-row-desc">${escapeHtml(hit.studio_summary)}</p>
                </div>
              </div>
              <div class="transit-row-meta">
                <strong>Orbe ${escapeHtml(hit.orb_br)}°</strong>
                <span>${escapeHtml(hit.window_hint)}</span>
              </div>
            </li>
          `;
        })
        .join('')}</ul>`;
    } else {
      angleHitsHtml = `
        <div class="empty-state-box">
          Nenhum trânsito em orbe exata sobre ASC, DSC, MC ou IC relocados em ${escapeHtml(city.date_br)}.
          ${
            !state.includeFast
              ? 'Ative os gatilhos rápidos acima caso esteja avaliando uma viagem curta.'
              : 'Isso indica uma janela temporal limpa nos ângulos deste destino.'
          }
        </div>
      `;
    }

    const slowHousesHtml =
      city.houses_available && (city.slow_houses || []).length > 0
        ? (city.slow_houses || [])
            .map((item) => {
              const isGoalTense =
                item.is_goal_house &&
                (item.planet_key === 'saturn' || item.planet_key === 'uranus' || item.planet_key === 'pluto');
              const cls = isGoalTense ? ' is-goal-tense' : item.is_goal_house ? ' is-goal-match' : '';
              return `
                <div class="house-item${cls}">
                  <div class="house-item-top">
                    <span>${escapeHtml(item.planet_glyph)} ${escapeHtml(item.planet_name)} · Casa ${item.house}</span>
                    ${
                      item.is_goal_house
                        ? '<span class="rt-pill rt-pill-accent">Objetivo</span>'
                        : `<span class="hint rt-tabular">${escapeHtml(item.formatted)}</span>`
                    }
                  </div>
                  <span class="house-item-sub">${escapeHtml(item.house_short)}: ${escapeHtml(item.action_short)}.</span>
                </div>
              `;
            })
            .join('')
        : '<div class="empty-state-box">Casas relocadas indisponíveis para este destino.</div>';

    const clientLinkBtn = state.clientShareUrl
      ? `<a class="rt-btn rt-btn-secondary rt-btn-sm" href="${escapeHtml(state.clientShareUrl)}" target="_blank" rel="noopener">Conferir na Visão do Cliente</a>`
      : '';

    container.innerHTML = `
      <div class="city-header-band">
        <div class="city-title-group">
          <h3>${escapeHtml(city.city_label)}${city.country ? ` · ${escapeHtml(city.country)}` : ''}</h3>
          <div class="city-meta-pills">
            <span class="rt-pill rt-pill-accent">${escapeHtml(city.goal_label)}</span>
            <span class="rt-pill rt-pill-neutral">${escapeHtml(city.horizon_label)}</span>
            ${natalLinePill}
          </div>
        </div>

        <div class="city-date-override${city.use_custom_date ? ' is-custom' : ''}">
          <div class="rt-segmented" role="group" aria-label="Origem da data para ${escapeHtml(city.city_label)}">
            <button
              type="button"
              class="rt-segmented-btn${!city.use_custom_date ? ' is-active' : ''}"
              data-city-date-mode="global"
            >
              Data global
            </button>
            <button
              type="button"
              class="rt-segmented-btn${city.use_custom_date ? ' is-active' : ''}"
              data-city-date-mode="custom"
            >
              Personalizar data
            </button>
          </div>

          ${
            city.use_custom_date
              ? `<input
                  type="date"
                  id="city-custom-date-input"
                  class="rt-input-date"
                  value="${escapeHtml(city.custom_date || city.iso_date)}"
                  min="1900-01-01"
                  max="2100-12-31"
                  aria-label="Data personalizada de trânsitos para ${escapeHtml(city.city_label)}"
                >`
              : `<span class="hint rt-tabular">Acompanhando ${escapeHtml(formatDateBR(state.globalDate))}</span>`
          }
        </div>
      </div>

      <div class="workbench-grid">
        ${wheelColumnHtml}

        <div class="analysis-column">
          <div class="verdict-banner is-${escapeHtml(city.verdict.status)}">
            ${verdictIconSvg}
            <div class="verdict-body">
              <h4>${escapeHtml(city.verdict.headline)}</h4>
              <p>${escapeHtml(city.verdict.summary)}</p>
            </div>
          </div>

          <div class="analysis-block">
            <div class="analysis-block-head">
              <h4>Ângulos relocados ativados (${escapeHtml(city.date_br)})</h4>
              <span class="hint rt-tabular">${includedCount} selecionado(s) para o cliente</span>
            </div>
            ${angleHitsHtml}
          </div>

          <div class="analysis-block">
            <div class="analysis-block-head">
              <h4>Casas relocadas sob os 5 planetas lentos</h4>
              <span class="hint">Destaque automático para a Casa ${city.goal_house} (${escapeHtml(city.goal_short)})</span>
            </div>
            <div class="house-activation-grid">
              ${slowHousesHtml}
            </div>
          </div>

          <div class="curation-block">
            <div class="curation-head">
              <h4>Curadoria temporal para o cliente e PDF</h4>
              <label class="rt-toggle-check">
                <input
                  type="checkbox"
                  id="toggle-city-in-client"
                  ${city.include_in_client ? 'checked' : ''}
                >
                <span>Exibir trânsitos deste destino ao cliente</span>
              </label>
            </div>

            <div class="textarea-block">
              <label for="studio-timing-note">Orientação de timing do astrólogo (${escapeHtml(formatMonthYear(city.iso_date))})</label>
              <div class="textarea-wrap">
                <textarea
                  id="studio-timing-note"
                  rows="3"
                  placeholder="Explique como o momento do céu conversa com o objetivo do cliente neste destino..."
                >${escapeHtml(city.timing_note || '')}</textarea>
                <span class="textarea-corner-handle" aria-hidden="true">
                  <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round">
                    <line x1="12" y1="5" x2="5" y2="12"></line>
                    <line x1="12" y1="9.5" x2="9.5" y2="12"></line>
                  </svg>
                </span>
              </div>
            </div>

            <div class="curation-footer">
              <span class="hint" id="curation-save-hint">Salve para atualizar a Visão do Cliente e o PDF.</span>
              <div class="curation-footer-actions">
                ${clientLinkBtn}
                <button type="button" class="rt-btn rt-btn-primary rt-btn-sm" id="save-relocated-transits-btn">
                  Salvar curadoria temporal
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    `;

    applyWheelHighlight(container);
    bindTextareaCornerResize(container);
  }

  function renderAll() {
    renderGlobalSkyStrip();
    renderCompareTable();
    renderCityTabs();
    renderCityDetail();
    syncGlobalPresetChips();
  }

  async function refreshFromApi(targetLocationId) {
    if (state.isLoading) {
      return;
    }
    state.isLoading = true;
    try {
      const params = new URLSearchParams();
      if (targetLocationId) {
        const city = state.cities.find((c) => c.location_id === targetLocationId);
        const dateToQuery = city && city.use_custom_date ? city.custom_date : state.globalDate;
        params.set('date', dateToQuery);
        params.set('location_id', targetLocationId);
      } else {
        params.set('date', state.globalDate);
      }
      params.set('include_fast', state.includeFast ? '1' : '0');

      const response = await fetch(`${state.apiUrl}?${params.toString()}`, {
        headers: { Accept: 'application/json' },
      });
      const payload = await response.json();
      if (!response.ok) {
        showToast(payload.error || 'Não foi possível recalcular os trânsitos.');
        return;
      }

      if (!targetLocationId && payload.sky_strip) {
        state.skyStrip = payload.sky_strip;
      }

      const byId = new Map((payload.cities || []).map((c) => [c.location_id, c]));
      state.cities = state.cities.map((localCity) => {
        const fresh = byId.get(localCity.location_id);
        if (!fresh) {
          return localCity;
        }
        if (!targetLocationId && localCity.use_custom_date) {
          return localCity;
        }
        return {
          ...fresh,
          use_custom_date: localCity.use_custom_date,
          custom_date: localCity.custom_date,
          include_in_client: localCity.include_in_client,
          excluded_transit_ids: localCity.excluded_transit_ids,
          timing_note: localCity.timing_note,
        };
      });

      renderAll();
    } catch (err) {
      showToast('Erro de rede ao recalcular trânsitos.');
    } finally {
      state.isLoading = false;
    }
  }

  async function saveCuration() {
    if (state.isSaving || !state.saveUrl) {
      return;
    }
    state.isSaving = true;
    const btn = document.getElementById('save-relocated-transits-btn');
    if (btn) {
      btn.disabled = true;
      btn.textContent = 'Salvando...';
    }

    try {
      const citiesPayload = {};
      state.cities.forEach((city) => {
        citiesPayload[city.location_id] = {
          use_custom_date: Boolean(city.use_custom_date),
          custom_date: city.custom_date || state.globalDate,
          include_in_client: Boolean(city.include_in_client),
          excluded_transit_ids: Array.isArray(city.excluded_transit_ids) ? city.excluded_transit_ids : [],
          timing_note: city.timing_note || '',
        };
      });

      const bodyObj = {
        global_date: state.globalDate,
        include_fast: Boolean(state.includeFast),
        cities: citiesPayload,
      };

      const formData = new FormData();
      formData.append('csrf', state.csrf);
      formData.append('payload', JSON.stringify(bodyObj));

      const response = await fetch(state.saveUrl, {
        method: 'POST',
        headers: {
          Accept: 'application/json',
          'X-Requested-With': 'XMLHttpRequest',
        },
        body: formData,
      });
      const result = await response.json();
      if (!response.ok) {
        showToast(result.error || 'Erro ao salvar a curadoria temporal.');
        return;
      }
      if (result.draft_id) {
        const pdfLink = document.getElementById('studio-pdf-preview-link');
        if (pdfLink) {
          pdfLink.setAttribute('href', `/astrocartografia/${result.draft_id}/previa`);
          pdfLink.hidden = false;
        }
      }
      showToast('Curadoria temporal salva com sucesso.');
    } catch (err) {
      showToast('Erro de rede ao salvar a curadoria temporal.');
    } finally {
      state.isSaving = false;
      const freshBtn = document.getElementById('save-relocated-transits-btn');
      if (freshBtn) {
        freshBtn.disabled = false;
        freshBtn.textContent = 'Salvar curadoria temporal';
      }
    }
  }

  document.addEventListener('click', (event) => {
    const target = event.target;

    const presetBtn = target.closest('[data-global-preset]');
    if (presetBtn) {
      state.globalDate = presetBtn.dataset.globalPreset;
      const input = document.getElementById('global-date-input');
      if (input) {
        input.value = state.globalDate;
      }
      state.highlightedKey = null;
      syncGlobalPresetChips();
      refreshFromApi(null);
      return;
    }

    if (target.closest('#reset-all-custom-dates')) {
      state.cities.forEach((c) => {
        c.use_custom_date = false;
      });
      state.highlightedKey = null;
      refreshFromApi(null);
      showToast('Todas as cidades voltaram a seguir a data global.');
      return;
    }

    const cityTrigger = target.closest('[data-select-city]');
    if (cityTrigger) {
      state.selectedCityId = cityTrigger.dataset.selectCity;
      state.highlightedKey = null;
      renderCompareTable();
      renderCityTabs();
      renderCityDetail();
      return;
    }

    const modeBtn = target.closest('[data-city-date-mode]');
    if (modeBtn) {
      const city = getSelectedCity();
      if (city) {
        city.use_custom_date = modeBtn.dataset.cityDateMode === 'custom';
        if (city.use_custom_date && !city.custom_date) {
          city.custom_date = state.globalDate;
        }
        state.highlightedKey = null;
        refreshFromApi(city.location_id);
      }
      return;
    }

    if (target.closest('#clear-wheel-focus')) {
      state.highlightedKey = null;
      renderCityDetail();
      return;
    }

    const wheelNode = target.closest('[data-wheel-planet]');
    if (wheelNode) {
      const pKey = wheelNode.getAttribute('data-wheel-planet');
      state.highlightedKey = state.highlightedKey === pKey ? null : pKey;
      renderCityDetail();
      return;
    }

    const transitRow = target.closest('[data-focus-transit]');
    if (transitRow && !target.closest('[data-toggle-transit]')) {
      const tId = transitRow.dataset.focusTransit;
      state.highlightedKey = state.highlightedKey === tId ? null : tId;
      renderCityDetail();
      return;
    }

    if (target.closest('#save-relocated-transits-btn')) {
      saveCuration();
    }
  });

  document.addEventListener('change', (event) => {
    const target = event.target;

    if (target.id === 'global-date-input' && target.value) {
      state.globalDate = target.value;
      state.highlightedKey = null;
      syncGlobalPresetChips();
      refreshFromApi(null);
      return;
    }

    if (target.id === 'toggle-fast-triggers') {
      state.includeFast = target.checked;
      state.highlightedKey = null;
      (async () => {
        await refreshFromApi(null);
        const customCities = state.cities.filter((c) => c.use_custom_date);
        for (const c of customCities) {
          await refreshFromApi(c.location_id);
        }
      })();
      return;
    }

    if (target.id === 'city-custom-date-input' && target.value) {
      const city = getSelectedCity();
      if (city) {
        city.custom_date = target.value;
        city.use_custom_date = true;
        state.highlightedKey = null;
        refreshFromApi(city.location_id);
      }
      return;
    }

    if (target.matches('[data-toggle-transit]')) {
      const city = getSelectedCity();
      if (city) {
        const hitId = target.dataset.toggleTransit;
        const nextExcluded = new Set(city.excluded_transit_ids || []);
        if (target.checked) {
          nextExcluded.delete(hitId);
        } else {
          nextExcluded.add(hitId);
        }
        city.excluded_transit_ids = Array.from(nextExcluded);
        renderCityDetail();
      }
      return;
    }

    if (target.id === 'toggle-city-in-client') {
      const city = getSelectedCity();
      if (city) {
        city.include_in_client = target.checked;
        showToast(
          city.include_in_client
            ? `Trânsitos de ${city.city_label} marcados para a Visão do Cliente e PDF. Salve para aplicar.`
            : `Trânsitos de ${city.city_label} ocultados da Visão do Cliente e PDF. Salve para aplicar.`
        );
      }
    }
  });

  document.addEventListener('input', (event) => {
    const target = event.target;
    if (target.id === 'studio-timing-note') {
      const city = getSelectedCity();
      if (city) {
        city.timing_note = target.value;
      }
    }
  });

  renderAll();
})();
