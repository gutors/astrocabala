(function () {
  const dataEl = document.getElementById('transits-bootstrap');
  if (!dataEl) {
    return;
  }

  const bootstrap = JSON.parse(dataEl.textContent);
  const apiUrl = bootstrap.apiUrl;
  let transitData = bootstrap.transitData;
  let selectedId = (transitData.aspects[0] && transitData.aspects[0].id) || null;
  let activeNature = 'all';

  // Preservar curadoria em edição na sessão ao navegar pelas datas no slider
  const sessionPinned = new Set(
    transitData.aspects.filter((a) => a.pinned_client).map((a) => a.id)
  );
  const sessionPdf = new Set(
    transitData.aspects.filter((a) => a.include_pdf).map((a) => a.id)
  );
  const sessionNotes = {};
  transitData.aspects.forEach((a) => {
    if (a.astrologer_note) {
      sessionNotes[a.id] = a.astrologer_note;
    }
  });

  // Paleta exata do anel externo da mandala natal (portal/wheel.py)
  const ZODIAC_RING = [
    { glyph: '♈\ufe0e', name: 'Áries', element: 'Fogo', ink: '#ae352d', fill: '#f2b0a8' },
    { glyph: '♉\ufe0e', name: 'Touro', element: 'Terra', ink: '#1b6644', fill: '#c2e3cc' },
    { glyph: '♊\ufe0e', name: 'Gêmeos', element: 'Ar', ink: '#725204', fill: '#f9de80' },
    { glyph: '♋\ufe0e', name: 'Câncer', element: 'Água', ink: '#205c96', fill: '#c2ddf4' },
    { glyph: '♌\ufe0e', name: 'Leão', element: 'Fogo', ink: '#ae352d', fill: '#f2b0a8' },
    { glyph: '♍\ufe0e', name: 'Virgem', element: 'Terra', ink: '#1b6644', fill: '#c2e3cc' },
    { glyph: '♎\ufe0e', name: 'Libra', element: 'Ar', ink: '#725204', fill: '#f9de80' },
    { glyph: '♏\ufe0e', name: 'Escorpião', element: 'Água', ink: '#205c96', fill: '#c2ddf4' },
    { glyph: '♐\ufe0e', name: 'Sagitário', element: 'Fogo', ink: '#ae352d', fill: '#f2b0a8' },
    { glyph: '♑\ufe0e', name: 'Capricórnio', element: 'Terra', ink: '#1b6644', fill: '#c2e3cc' },
    { glyph: '♒\ufe0e', name: 'Aquário', element: 'Ar', ink: '#725204', fill: '#f9de80' },
    { glyph: '♓\ufe0e', name: 'Peixes', element: 'Água', ink: '#205c96', fill: '#c2ddf4' },
  ];

  const TODAY_ISO = new Date().toISOString().slice(0, 10);

  function escapeHtml(text) {
    return String(text || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function addDaysIso(baseIso, days) {
    const parts = baseIso.split('-').map(Number);
    const dt = new Date(Date.UTC(parts[0], parts[1] - 1, parts[2] + days));
    return dt.toISOString().slice(0, 10);
  }

  function diffDaysIso(targetIso, baseIso) {
    const t = targetIso.split('-').map(Number);
    const b = baseIso.split('-').map(Number);
    const dtT = Date.UTC(t[0], t[1] - 1, t[2]);
    const dtB = Date.UTC(b[0], b[1] - 1, b[2]);
    return Math.round((dtT - dtB) / 86400000);
  }

  function formatIsoPt(isoDate) {
    const parts = isoDate.split('-');
    if (parts.length !== 3) {
      return isoDate;
    }
    return `${parts[2]}/${parts[1]}/${parts[0]}`;
  }

  function formatOffsetReadout(isoDate) {
    const label = formatIsoPt(isoDate);
    const diff = diffDaysIso(isoDate, TODAY_ISO);
    if (diff === 0) {
      return `${label} (Hoje)`;
    }
    if (diff > 0) {
      return `${label} (+${diff}d)`;
    }
    return `${label} (${diff}d)`;
  }

  function polar(cx, cy, radius, zodiacLon, ascLon) {
    const rel = ((zodiacLon - ascLon) % 360 + 360) % 360;
    const screenDeg = 180 + rel;
    const rad = (screenDeg * Math.PI) / 180;
    return {
      x: cx + radius * Math.cos(rad),
      y: cy - radius * Math.sin(rad),
    };
  }

  function wedgePath(cx, cy, startLon, endLon, rIn, rOut, ascLon) {
    const span = ((endLon - startLon) % 360 + 360) % 360;
    const largeArc = span > 180 ? 1 : 0;
    const a1 = polar(cx, cy, rIn, startLon, ascLon);
    const a2 = polar(cx, cy, rOut, startLon, ascLon);
    const a3 = polar(cx, cy, rOut, endLon, ascLon);
    const a4 = polar(cx, cy, rIn, endLon, ascLon);
    return (
      `M ${a1.x.toFixed(1)} ${a1.y.toFixed(1)} ` +
      `L ${a2.x.toFixed(1)} ${a2.y.toFixed(1)} ` +
      `A ${rOut} ${rOut} 0 ${largeArc} 0 ${a3.x.toFixed(1)} ${a3.y.toFixed(1)} ` +
      `L ${a4.x.toFixed(1)} ${a4.y.toFixed(1)} ` +
      `A ${rIn} ${rIn} 0 ${largeArc} 1 ${a1.x.toFixed(1)} ${a1.y.toFixed(1)} Z`
    );
  }

  function midpointLon(startLon, endLon) {
    const span = ((endLon - startLon) % 360 + 360) % 360;
    return (startLon + span / 2) % 360;
  }

  function renderBiWheel() {
    const container = document.getElementById('biwheel-svg-box');
    const inspectBox = document.getElementById('biwheel-inspect-box');
    if (!container) {
      return;
    }

    const cx = 190;
    const cy = 190;
    const cusps = transitData.cusps;
    const ascLon = cusps ? cusps[0] : 0;
    const selected = transitData.aspects.find((a) => a.id === selectedId) || transitData.aspects[0] || null;

    let wedges = '';
    let houseLines = '';
    let zodiacBand = '';

    // Anel externo colorido por elemento, fiel à mandala natal (portal/wheel.py)
    for (let s = 0; s < 12; s += 1) {
      const sign = ZODIAC_RING[s];
      const startDeg = s * 30;
      const endDeg = (s + 1) * 30;
      const bandPath = wedgePath(cx, cy, startDeg, endDeg, 146, 174, ascLon);
      const labelPos = polar(cx, cy, 160, startDeg + 15, ascLon);
      zodiacBand += `<g>`;
      zodiacBand += `<title>${sign.name} · ${sign.element}</title>`;
      zodiacBand += `<path d="${bandPath}" fill="${sign.fill}" stroke="#ffffff" stroke-width="1.3"/>`;
      zodiacBand += `<text x="${labelPos.x.toFixed(1)}" y="${labelPos.y.toFixed(1)}" text-anchor="middle" dominant-baseline="central" font-size="14" font-weight="600" fill="${sign.ink}">${sign.glyph}</text>`;
      zodiacBand += `</g>`;
    }

    if (cusps && cusps.length === 12) {
      for (let i = 0; i < 12; i += 1) {
        const hNum = i + 1;
        const startLon = cusps[i];
        const endLon = cusps[(i + 1) % 12];
        const isTransitHouse = selected && selected.transit_house_num === hNum;
        const isNatalHouse = selected && selected.natal_house_num === hNum;

        if (isTransitHouse) {
          wedges += `<path d="${wedgePath(cx, cy, startLon, endLon, 54, 146, ascLon)}" fill="#cce5d9" fill-opacity="0.78"/>`;
        } else if (isNatalHouse) {
          wedges += `<path d="${wedgePath(cx, cy, startLon, endLon, 54, 146, ascLon)}" fill="#f6e6c2" fill-opacity="0.72"/>`;
        }

        const isAngle = hNum === 1 || hNum === 4 || hNum === 7 || hNum === 10;
        const pIn = polar(cx, cy, 54, startLon, ascLon);
        const pOut = polar(cx, cy, 146, startLon, ascLon);
        const numPos = polar(cx, cy, 66, midpointLon(startLon, endLon), ascLon);

        houseLines += `<line x1="${pIn.x.toFixed(1)}" y1="${pIn.y.toFixed(1)}" x2="${pOut.x.toFixed(1)}" y2="${pOut.y.toFixed(1)}" stroke="${isAngle ? '#183e33' : '#cad8d1'}" stroke-width="${isAngle ? 1.5 : 1}"/>`;
        houseLines += `<text x="${numPos.x.toFixed(1)}" y="${numPos.y.toFixed(1)}" text-anchor="middle" dominant-baseline="central" font-size="12" font-weight="${isTransitHouse || isNatalHouse ? '700' : '500'}" fill="${isTransitHouse ? '#183e33' : isNatalHouse ? '#82550b' : '#5e7870'}">${hNum}</text>`;
      }
    }

    let aspectLines = '';
    transitData.aspects.forEach((item) => {
      const isSel = selected && selected.id === item.id;
      const tp = polar(cx, cy, 127, item.transit_longitude, ascLon);
      const np = polar(cx, cy, 94, item.natal_longitude, ascLon);
      const color = item.nature === 'tense' ? '#a8322a' : item.nature === 'portal' ? '#205c96' : '#1b6644';
      aspectLines += `<line x1="${tp.x.toFixed(1)}" y1="${tp.y.toFixed(1)}" x2="${np.x.toFixed(1)}" y2="${np.y.toFixed(1)}" stroke="${color}" stroke-width="${isSel ? 2.6 : 1}" stroke-opacity="${isSel ? 0.95 : 0.22}" stroke-dasharray="${item.nature === 'tense' ? '4 3' : 'none'}"/>`;
    });

    let natalSvg = '';
    (transitData.natal_points || []).forEach((p) => {
      const pos = polar(cx, cy, 94, p.longitude, ascLon);
      const isTarget = selected && selected.natal_key === p.key;
      natalSvg += `<circle cx="${pos.x.toFixed(1)}" cy="${pos.y.toFixed(1)}" r="${isTarget ? 12 : 9}" fill="${isTarget ? '#183e33' : '#edf3ef'}" stroke="#183e33" stroke-width="${isTarget ? 2 : 1.1}"/>`;
      natalSvg += `<text x="${pos.x.toFixed(1)}" y="${pos.y.toFixed(1)}" text-anchor="middle" dominant-baseline="central" font-size="11" font-weight="700" fill="${isTarget ? '#ffffff' : '#172e2b'}">${p.glyph}</text>`;
    });

    let skySvg = '';
    (transitData.sky_points || []).forEach((p) => {
      const pos = polar(cx, cy, 127, p.longitude, ascLon);
      const isSel = selected && selected.transit_key === p.key;
      skySvg += `<g data-sky-key="${p.key}" style="cursor:pointer">`;
      skySvg += `<circle cx="${pos.x.toFixed(1)}" cy="${pos.y.toFixed(1)}" r="${isSel ? 12.5 : 10}" fill="${isSel ? '#b77b18' : '#fbf4e4'}" stroke="#b77b18" stroke-width="${isSel ? 2 : 1.2}"/>`;
      skySvg += `<text x="${pos.x.toFixed(1)}" y="${pos.y.toFixed(1)}" text-anchor="middle" dominant-baseline="central" font-size="12" font-weight="700" fill="${isSel ? '#ffffff' : '#7e5109'}">${p.glyph}</text>`;
      skySvg += `</g>`;
    });

    let centerLine1 = transitData.reference_date_label;
    let centerLine2 = '5 Lentos';
    if (selected) {
      if (selected.transit_house_num && selected.natal_house_num) {
        centerLine1 =
          selected.transit_house_num === selected.natal_house_num
            ? `Casa ${selected.transit_house_num}`
            : `Casa ${selected.transit_house_num} → ${selected.natal_house_num}`;
      }
      centerLine2 = `${selected.transit_glyph} ${selected.aspect_glyph} ${selected.natal_glyph}`;
    }

    container.innerHTML = `
      <svg viewBox="0 0 380 380" role="img" aria-label="Bimandala de trânsitos com anel zodiacal colorido por elemento">
        <circle cx="${cx}" cy="${cy}" r="146" fill="#f7faf8" stroke="#c7d5cf" stroke-width="1.2"/>
        ${wedges}
        ${zodiacBand}
        <circle cx="${cx}" cy="${cy}" r="174" fill="none" stroke="#183e33" stroke-width="1.4"/>
        <circle cx="${cx}" cy="${cy}" r="146" fill="none" stroke="#ffffff" stroke-width="1.2"/>
        <circle cx="${cx}" cy="${cy}" r="110" fill="none" stroke="#c69a45" stroke-width="1.1" stroke-dasharray="3 3"/>
        <circle cx="${cx}" cy="${cy}" r="54" fill="#ffffff" stroke="#c7d5cf" stroke-width="1.2"/>
        ${houseLines}
        ${aspectLines}
        ${natalSvg}
        ${skySvg}
        <text x="${cx}" y="${cy - 6}" text-anchor="middle" font-family="Georgia, serif" font-size="12" font-weight="700" fill="#183e33">${centerLine1}</text>
        <text x="${cx}" y="${cy + 11}" text-anchor="middle" font-size="12" fill="#506a64">${centerLine2}</text>
      </svg>
    `;

    container.querySelectorAll('[data-sky-key]').forEach((node) => {
      node.addEventListener('click', () => {
        const match = transitData.aspects.find((a) => a.transit_key === node.dataset.skyKey);
        if (match) {
          selectTransit(match.id);
        }
      });
    });

    if (inspectBox) {
      if (!selected) {
        inspectBox.innerHTML = '<p>Nenhum aspecto maior ativo dentro da orbe nesta data.</p>';
      } else {
        const bridgeHtml =
          selected.transit_house_num && selected.natal_house_num
            ? `<div class="bridge-row">
                 <span class="t-pill t-pill-transit">Trânsito: Casa ${selected.transit_house_num}</span>
                 <span>→</span>
                 <span class="t-pill t-pill-natal">Natal: Casa ${selected.natal_house_num}</span>
               </div>`
            : '';
        const rulesHtml = selected.natal_rules_label
          ? ` · Regência: ${escapeHtml(selected.natal_name)} rege ${escapeHtml(selected.natal_rules_label)}`
          : '';
        inspectBox.innerHTML = `
          ${bridgeHtml}
          <h3>${escapeHtml(selected.transit_glyph)} ${escapeHtml(selected.transit_name)} (${escapeHtml(selected.transit_sign)}) ${escapeHtml(selected.aspect_glyph)} ${escapeHtml(selected.natal_name)} natal</h3>
          <p class="tabular">Orbe ${selected.orb}° (${escapeHtml(selected.phase)}) · Pico ${escapeHtml(selected.peak_date_label)}${rulesHtml}</p>
        `;
      }
    }
  }

  function renderOuterHousesGrid() {
    const grid = document.getElementById('outer-houses-grid');
    const dateLabel = document.getElementById('outer-houses-date-label');
    if (dateLabel) {
      dateLabel.textContent = transitData.reference_date_label;
    }
    if (!grid) {
      return;
    }

    const selected = transitData.aspects.find((a) => a.id === selectedId);
    grid.innerHTML = (transitData.outer_houses || [])
      .map((item) => {
        const isSel = Boolean(selected && selected.transit_key === item.planet_key);
        const rx = item.retrograde ? ' ℞' : '';
        const housePill = item.house_num
          ? `<span class="t-pill t-pill-transit">Casa ${item.house_num}</span>`
          : '';
        return `
          <button type="button" class="outer-house-card${isSel ? ' is-selected' : ''}" data-planet-key="${item.planet_key}">
            <div class="outer-house-card-top">
              <strong>${escapeHtml(item.glyph)} ${escapeHtml(item.name)}${rx}</strong>
              ${housePill}
            </div>
            <div class="outer-house-topic">${escapeHtml(item.house_short)}</div>
            <div class="outer-house-deg tabular">${escapeHtml(item.sign_formatted)}</div>
          </button>
        `;
      })
      .join('');

    grid.querySelectorAll('.outer-house-card').forEach((card) => {
      card.addEventListener('click', () => {
        const match = transitData.aspects.find((a) => a.transit_key === card.dataset.planetKey);
        if (match) {
          selectTransit(match.id);
        }
      });
    });
  }

  function renderAspectsStack() {
    const stack = document.getElementById('studio-aspects-stack');
    if (!stack) {
      return;
    }

    if (!transitData.aspects || transitData.aspects.length === 0) {
      stack.innerHTML = `
        <div class="panel">
          <p class="hint" style="margin:0">
            Nenhum aspecto maior dos 5 planetas lentos está dentro da orbe exata nesta data. Arraste a linha do tempo acima para explorar outros períodos.
          </p>
        </div>
      `;
      applyNatureFilter();
      return;
    }

    stack.innerHTML = transitData.aspects
      .map((item) => {
        const isSel = item.id === selectedId;
        const isPinned = sessionPinned.has(item.id) || item.pinned_client;
        const isPdf = sessionPdf.has(item.id) || item.include_pdf;
        const noteText = sessionNotes[item.id] !== undefined ? sessionNotes[item.id] : (item.astrologer_note || '');
        const rx = item.transit_retrograde ? ' ℞' : '';
        const rulesHtml = item.natal_rules_label
          ? ` · Regência: ${escapeHtml(item.natal_name)} rege ${escapeHtml(item.natal_rules_label)}`
          : '';

        let bridgeHtml = '';
        if (item.transit_house_num) {
          bridgeHtml += `<span class="t-pill t-pill-transit">Casa ${item.transit_house_num} · ${escapeHtml(item.transit_house_short)}</span>`;
        }
        if (item.transit_house_num && item.natal_house_num) {
          bridgeHtml += '<span aria-hidden="true">→</span>';
        }
        if (item.natal_house_num) {
          bridgeHtml += `<span class="t-pill t-pill-natal">Casa ${item.natal_house_num} · ${escapeHtml(item.natal_house_short)}</span>`;
        }

        const curateHtml = item.is_outer
          ? `
            <div class="transit-curate-row" onclick="event.stopPropagation()">
              <label class="transit-curate-toggle">
                <input type="checkbox" name="pinned_ids" value="${escapeHtml(item.id)}" data-curate-pin="${escapeHtml(item.id)}" ${isPinned ? 'checked' : ''}>
                Fixar p/ Cliente
              </label>
              <label class="transit-curate-toggle">
                <input type="checkbox" name="pdf_ids" value="${escapeHtml(item.id)}" data-curate-pdf="${escapeHtml(item.id)}" ${isPdf ? 'checked' : ''}>
                Incluir no PDF
              </label>
            </div>
            <div class="transit-note-wrap" onclick="event.stopPropagation()" ${!isPinned && !isPdf ? 'hidden' : ''}>
              <label for="note_${escapeHtml(item.id)}">Nota personalizada do astrólogo (Cliente + PDF)</label>
              <textarea id="note_${escapeHtml(item.id)}" name="note_${escapeHtml(item.id)}" data-curate-note="${escapeHtml(item.id)}" rows="2" placeholder="Opcional: substitui o texto padrão nos destaques do cliente e no PDF.">${escapeHtml(noteText)}</textarea>
            </div>
          `
          : '';

        return `
          <article class="transit-aspect-card${isSel ? ' is-selected' : ''}" data-transit-id="${escapeHtml(item.id)}" data-nature="${escapeHtml(item.nature)}" data-curate-box="yes">
            <div class="transit-card-top">
              <div class="bridge-row">${bridgeHtml}</div>
              <span class="t-pill t-pill-${escapeHtml(item.nature)}">${escapeHtml(item.nature_label)} · ${escapeHtml(item.aspect_name)}</span>
            </div>
            <h3 class="transit-card-title">
              ${escapeHtml(item.transit_glyph)} ${escapeHtml(item.transit_name)} (${escapeHtml(item.transit_sign)}${rx}) ${escapeHtml(item.aspect_glyph)} ${escapeHtml(item.natal_name)} natal
            </h3>
            <div class="transit-card-meta tabular">
              Orbe ${item.orb}° (${escapeHtml(item.phase)}) · Pico ${escapeHtml(item.peak_date_label)} · Janela: ${escapeHtml(item.window_label)}${rulesHtml}
            </div>
            <p class="transit-card-reading">${escapeHtml(item.reading)}</p>
            <p class="transit-card-practical"><strong>Direção prática:</strong> ${escapeHtml(item.practical_focus)}</p>
            ${curateHtml}
          </article>
        `;
      })
      .join('');

    bindAspectCardEvents();
    applyNatureFilter();
  }

  function bindAspectCardEvents() {
    document.querySelectorAll('.transit-aspect-card').forEach((card) => {
      card.addEventListener('click', () => selectTransit(card.dataset.transitId));
      const checkboxes = card.querySelectorAll('input[type="checkbox"]');
      const noteWrap = card.querySelector('.transit-note-wrap');
      checkboxes.forEach((cb) => {
        cb.addEventListener('change', () => {
          const pinId = cb.dataset.curatePin;
          const pdfId = cb.dataset.curatePdf;
          if (pinId) {
            if (cb.checked) {
              sessionPinned.add(pinId);
            } else {
              sessionPinned.delete(pinId);
            }
          }
          if (pdfId) {
            if (cb.checked) {
              sessionPdf.add(pdfId);
            } else {
              sessionPdf.delete(pdfId);
            }
          }
          if (noteWrap) {
            noteWrap.hidden = !Array.from(checkboxes).some((item) => item.checked);
          }
        });
      });
      const noteArea = card.querySelector('textarea[data-curate-note]');
      if (noteArea) {
        noteArea.addEventListener('input', () => {
          sessionNotes[noteArea.dataset.curateNote] = noteArea.value;
        });
      }
    });
  }

  function selectTransit(id) {
    selectedId = id;
    document.querySelectorAll('.transit-aspect-card').forEach((card) => {
      card.classList.toggle('is-selected', card.dataset.transitId === id);
    });
    const selected = transitData.aspects.find((a) => a.id === id);
    document.querySelectorAll('.outer-house-card').forEach((card) => {
      card.classList.toggle('is-selected', Boolean(selected && card.dataset.planetKey === selected.transit_key));
    });
    renderBiWheel();
  }

  function applyNatureFilter() {
    let visibleCount = 0;
    document.querySelectorAll('.transit-aspect-card').forEach((card) => {
      const match = activeNature === 'all' || card.dataset.nature === activeNature;
      card.hidden = !match;
      if (match) {
        visibleCount += 1;
      }
    });
    const counter = document.getElementById('studio-visible-count');
    if (counter) {
      counter.textContent = `${visibleCount} ${visibleCount === 1 ? 'aspecto' : 'aspectos'}`;
    }
  }

  // Sincronização do slider, input de data e busca ao vivo via API
  const dateInput = document.getElementById('studio-date-input');
  const dateSlider = document.getElementById('studio-date-slider');
  const sliderLabel = document.getElementById('studio-slider-label');
  const sliderBlock = document.querySelector('.transit-slider-block');
  const fastToggle = document.getElementById('studio-fast-toggle');
  const biwheelDatePill = document.getElementById('biwheel-date-pill');
  const formRefDate = document.getElementById('form-reference-date');

  let fetchTimer = null;
  let fetchController = null;

  function syncDateControlsUI(isoDate) {
    if (dateInput) {
      dateInput.value = isoDate;
    }
    if (formRefDate) {
      formRefDate.value = isoDate;
    }
    if (biwheelDatePill) {
      biwheelDatePill.textContent = formatIsoPt(isoDate);
    }
    if (sliderLabel) {
      sliderLabel.textContent = formatOffsetReadout(isoDate);
    }
    const diff = diffDaysIso(isoDate, TODAY_ISO);
    if (dateSlider) {
      const clamped = Math.max(Number(dateSlider.min), Math.min(Number(dateSlider.max), diff));
      dateSlider.value = String(clamped);
    }
    document.querySelectorAll('[data-date-offset]').forEach((chip) => {
      chip.classList.toggle('is-active', Number(chip.dataset.dateOffset) === diff);
    });
  }

  async function fetchTransitsForDate(isoDate, includeFast) {
    if (!apiUrl) {
      return;
    }
    if (fetchController) {
      fetchController.abort();
    }
    fetchController = new AbortController();
    if (sliderBlock) {
      sliderBlock.classList.add('is-loading');
    }

    const url = new URL(apiUrl, window.location.origin);
    url.searchParams.set('date', isoDate);
    if (includeFast) {
      url.searchParams.set('include_fast', '1');
    }

    try {
      const response = await fetch(url.toString(), { signal: fetchController.signal });
      if (!response.ok) {
        return;
      }
      const nextData = await response.json();
      transitData = nextData;
      const keepSelection = transitData.aspects.some((a) => a.id === selectedId);
      if (!keepSelection) {
        selectedId = (transitData.aspects[0] && transitData.aspects[0].id) || null;
      }

      const pageUrl = new URL(window.location.href);
      pageUrl.searchParams.set('date', isoDate);
      if (includeFast) {
        pageUrl.searchParams.set('include_fast', '1');
      } else {
        pageUrl.searchParams.delete('include_fast');
      }
      window.history.replaceState({}, '', pageUrl.toString());

      syncDateControlsUI(transitData.reference_date_iso);
      renderOuterHousesGrid();
      renderAspectsStack();
      renderBiWheel();
    } catch (err) {
      if (err && err.name !== 'AbortError') {
        console.error('Erro ao atualizar trânsitos:', err);
      }
    } finally {
      if (sliderBlock) {
        sliderBlock.classList.remove('is-loading');
      }
    }
  }

  function scheduleFetch(isoDate, delayMs) {
    clearTimeout(fetchTimer);
    const includeFast = Boolean(fastToggle && fastToggle.checked);
    fetchTimer = setTimeout(() => {
      fetchTransitsForDate(isoDate, includeFast);
    }, delayMs);
  }

  if (dateSlider) {
    dateSlider.addEventListener('input', () => {
      const targetIso = addDaysIso(TODAY_ISO, Number(dateSlider.value));
      syncDateControlsUI(targetIso);
      scheduleFetch(targetIso, 180);
    });
    dateSlider.addEventListener('change', () => {
      const targetIso = addDaysIso(TODAY_ISO, Number(dateSlider.value));
      syncDateControlsUI(targetIso);
      scheduleFetch(targetIso, 0);
    });
  }

  if (dateInput) {
    dateInput.addEventListener('change', () => {
      if (dateInput.value) {
        syncDateControlsUI(dateInput.value);
        scheduleFetch(dateInput.value, 0);
      }
    });
  }

  if (fastToggle) {
    fastToggle.addEventListener('change', () => {
      const currentIso = (dateInput && dateInput.value) || transitData.reference_date_iso;
      scheduleFetch(currentIso, 0);
    });
  }

  document.querySelectorAll('[data-date-offset]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const targetIso = addDaysIso(TODAY_ISO, Number(btn.dataset.dateOffset));
      syncDateControlsUI(targetIso);
      scheduleFetch(targetIso, 0);
    });
  });

  document.querySelectorAll('[data-filter-nature]').forEach((chip) => {
    chip.addEventListener('click', () => {
      activeNature = chip.dataset.filterNature;
      document.querySelectorAll('[data-filter-nature]').forEach((c) => c.classList.remove('is-active'));
      chip.classList.add('is-active');
      applyNatureFilter();
    });
  });

  // Copiar link do cliente
  const copyBtn = document.getElementById('copy-transit-link-btn');
  if (copyBtn) {
    copyBtn.addEventListener('click', async () => {
      const url = copyBtn.dataset.copyUrl;
      if (!url) {
        return;
      }
      try {
        await navigator.clipboard.writeText(url);
        const orig = copyBtn.textContent;
        copyBtn.textContent = 'Link copiado!';
        setTimeout(() => {
          copyBtn.textContent = orig;
        }, 2000);
      } catch (_) {
        window.prompt('Copie o link do cliente:', url);
      }
    });
  }

  // Modal do guia
  const guideModal = document.getElementById('transit-guide-modal');
  const openGuideBtn = document.getElementById('open-transit-guide-btn');
  const closeGuideBtn = document.getElementById('close-transit-guide-btn');
  if (guideModal && openGuideBtn) {
    openGuideBtn.addEventListener('click', () => {
      guideModal.hidden = false;
    });
  }
  if (guideModal && closeGuideBtn) {
    closeGuideBtn.addEventListener('click', () => {
      guideModal.hidden = true;
    });
  }
  if (guideModal) {
    guideModal.addEventListener('click', (event) => {
      if (event.target === guideModal) {
        guideModal.hidden = true;
      }
    });
  }

  // Inicialização
  syncDateControlsUI(transitData.reference_date_iso);
  bindAspectCardEvents();
  document.querySelectorAll('.outer-house-card').forEach((card) => {
    card.addEventListener('click', () => {
      const match = transitData.aspects.find((a) => a.transit_key === card.dataset.planetKey);
      if (match) {
        selectTransit(match.id);
      }
    });
  });
  if (selectedId) {
    selectTransit(selectedId);
  } else {
    renderBiWheel();
  }
  applyNatureFilter();
})();
