/* Subpágina do Cliente: Momento do Céu nos Destinos (Simulação Somente Leitura)
 * Consome GET /api/cliente/astrocartografia/<token>/transitos sem alterar rascunhos.
 */

(function () {
  'use strict';

  const bootEl = document.getElementById('client-relocated-transits-bootstrap');
  if (!bootEl) {
    return;
  }

  let boot;
  try {
    boot = JSON.parse(bootEl.textContent);
  } catch (err) {
    return;
  }

  const apiUrl = boot.api_url;
  const curatedByCity = {};
  (boot.cities || []).forEach((city) => {
    curatedByCity[city.location_id] = city;
  });

  function escapeHtml(text) {
    return String(text == null ? '' : text)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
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
    }, 2600);
  }

  function renderHighlights(slot, cityData, isSimulating) {
    const hits = isSimulating
      ? (cityData.angle_hits || []).slice(0, 3)
      : (cityData.included_angle_hits || []).slice(0, 3);

    if (hits.length > 0) {
      slot.innerHTML = `<ul class="client-highlights-list">${hits
        .map(
          (h) => `
          <li class="client-highlight-item">
            <div class="client-highlight-top">
              <span>${escapeHtml(h.client_title)}</span>
              <span class="rt-pill rt-pill-${escapeHtml(h.nature)}">${escapeHtml(h.aspect_label)}</span>
            </div>
            <p>${escapeHtml(h.client_summary)}</p>
          </li>
        `
        )
        .join('')}</ul>`;
      return;
    }

    const goalSlow = (cityData.slow_houses || []).find((s) => s.is_goal_house);
    const emptyMsg = goalSlow
      ? `${escapeHtml(goalSlow.planet_name)} transita suavemente sua área de ${escapeHtml(goalSlow.house_short.toLowerCase())} neste período, sem tensões agudas nos pontos principais deste destino.`
      : `Sem grandes ativações tensas nos pontos principais deste destino em ${escapeHtml(cityData.month_year)} — o lugar se expressa de forma leve e fiel ao seu mapa natal.`;

    slot.innerHTML = `<div class="empty-state-box">${emptyMsg}</div>`;
  }

  function updateCityBand(locationId, cityData, isSimulating) {
    const curated = curatedByCity[locationId];
    const band = document.querySelector(`[data-timing-band="${CSS.escape(locationId)}"]`);
    if (!band || !curated) {
      return;
    }

    const dateTag = band.querySelector('[data-date-tag]');
    if (dateTag) {
      dateTag.textContent = isSimulating
        ? `Simulação para ${cityData.date_br} · Data da consulta: ${curated.date_br}`
        : `Referência da consulta: ${curated.date_br}`;
    }

    const verdictPill = band.querySelector('[data-verdict-pill]');
    if (verdictPill && cityData.verdict) {
      verdictPill.className = `rt-pill rt-pill-${cityData.verdict.status}`;
      verdictPill.textContent = cityData.verdict.client_headline;
    }

    const simBanner = band.querySelector('[data-sim-banner]');
    const simBannerText = band.querySelector('[data-sim-banner-text]');
    if (simBanner && simBannerText) {
      if (isSimulating) {
        simBannerText.innerHTML = `Você está simulando <strong>${escapeHtml(cityData.month_year)}</strong>. A orientação do astrólogo abaixo refere-se à data da consulta (${escapeHtml(curated.month_year)}).`;
        simBanner.hidden = false;
      } else {
        simBanner.hidden = true;
      }
    }

    const slot = band.querySelector('[data-highlights-slot]');
    if (slot) {
      renderHighlights(slot, cityData, isSimulating);
    }

    band.querySelectorAll(`[data-client-sim-city="${CSS.escape(locationId)}"]`).forEach((btn) => {
      const btnDate = btn.getAttribute('data-client-sim-date');
      btn.classList.toggle('is-active', btnDate === cityData.iso_date);
    });

    const input = band.querySelector(`[data-client-sim-input="${CSS.escape(locationId)}"]`);
    if (input) {
      input.value = cityData.iso_date;
    }
  }

  async function simulateCityDate(locationId, targetDate) {
    const curated = curatedByCity[locationId];
    if (!curated) {
      return;
    }
    if (targetDate === curated.iso_date) {
      updateCityBand(locationId, curated, false);
      return;
    }

    try {
      const params = new URLSearchParams({
        location_id: locationId,
        date: targetDate,
      });
      const response = await fetch(`${apiUrl}?${params.toString()}`, {
        headers: { Accept: 'application/json' },
      });
      const payload = await response.json();
      if (!response.ok) {
        showToast(payload.error || 'Não foi possível simular esta data.');
        return;
      }
      updateCityBand(locationId, payload, true);
    } catch (err) {
      showToast('Erro de rede ao simular a data.');
    }
  }

  document.addEventListener('click', (event) => {
    const simBtn = event.target.closest('[data-client-sim-city]');
    if (simBtn) {
      const locId = simBtn.getAttribute('data-client-sim-city');
      const targetDate = simBtn.getAttribute('data-client-sim-date');
      if (locId && targetDate) {
        simulateCityDate(locId, targetDate);
      }
      return;
    }

    const resetBtn = event.target.closest('[data-client-reset-sim]');
    if (resetBtn) {
      const locId = resetBtn.getAttribute('data-client-reset-sim');
      const curated = curatedByCity[locId];
      if (curated) {
        updateCityBand(locId, curated, false);
        showToast('Voltamos para a data curada na consulta.');
      }
    }
  });

  document.addEventListener('change', (event) => {
    const input = event.target.closest('[data-client-sim-input]');
    if (input && input.value) {
      const locId = input.getAttribute('data-client-sim-input');
      simulateCityDate(locId, input.value);
    }
  });

  function applyHashFocus() {
    const hashId = window.location.hash.replace('#', '');
    document.querySelectorAll('[data-client-city-card]').forEach((card) => {
      card.classList.toggle('is-focused-target', Boolean(hashId) && card.id === hashId);
    });
    document.querySelectorAll('[data-client-jump]').forEach((chip) => {
      chip.classList.toggle('is-active', Boolean(hashId) && chip.getAttribute('data-client-jump') === hashId);
    });
  }

  window.addEventListener('hashchange', applyHashFocus);
  applyHashFocus();
})();
