(function () {
  const dataEl = document.getElementById('transits-bootstrap');
  if (!dataEl) {
    return;
  }

  const bootstrap = JSON.parse(dataEl.textContent);
  let transitData = bootstrap.transitData;
  let selectedId = (transitData.aspects[0] && transitData.aspects[0].id) || null;
  let activeNature = 'all';

  const SIGNS = ['♈', '♉', '♊', '♋', '♌', '♍', '♎', '♏', '♐', '♑', '♒', '♓'];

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
    let signRing = '';

    for (let s = 0; s < 12; s += 1) {
      const startDeg = s * 30;
      const p1 = polar(cx, cy, 144, startDeg, ascLon);
      const p2 = polar(cx, cy, 174, startDeg, ascLon);
      const labelPos = polar(cx, cy, 159, startDeg + 15, ascLon);
      signRing += `<line x1="${p1.x.toFixed(1)}" y1="${p1.y.toFixed(1)}" x2="${p2.x.toFixed(1)}" y2="${p2.y.toFixed(1)}" stroke="#cad8d1" stroke-width="1"/>`;
      signRing += `<text x="${labelPos.x.toFixed(1)}" y="${labelPos.y.toFixed(1)}" text-anchor="middle" dominant-baseline="central" font-size="13" fill="#4b655f">${SIGNS[s]}</text>`;
    }

    if (cusps && cusps.length === 12) {
      for (let i = 0; i < 12; i += 1) {
        const hNum = i + 1;
        const startLon = cusps[i];
        const endLon = cusps[(i + 1) % 12];
        const isTransitHouse = selected && selected.transit_house_num === hNum;
        const isNatalHouse = selected && selected.natal_house_num === hNum;

        if (isTransitHouse) {
          wedges += `<path d="${wedgePath(cx, cy, startLon, endLon, 54, 144, ascLon)}" fill="#cce5d9" fill-opacity="0.78"/>`;
        } else if (isNatalHouse) {
          wedges += `<path d="${wedgePath(cx, cy, startLon, endLon, 54, 144, ascLon)}" fill="#f6e6c2" fill-opacity="0.72"/>`;
        }

        const isAngle = hNum === 1 || hNum === 4 || hNum === 7 || hNum === 10;
        const pIn = polar(cx, cy, 54, startLon, ascLon);
        const pOut = polar(cx, cy, 144, startLon, ascLon);
        const numPos = polar(cx, cy, 66, midpointLon(startLon, endLon), ascLon);

        houseLines += `<line x1="${pIn.x.toFixed(1)}" y1="${pIn.y.toFixed(1)}" x2="${pOut.x.toFixed(1)}" y2="${pOut.y.toFixed(1)}" stroke="${isAngle ? '#183e33' : '#cad8d1'}" stroke-width="${isAngle ? 1.5 : 1}"/>`;
        houseLines += `<text x="${numPos.x.toFixed(1)}" y="${numPos.y.toFixed(1)}" text-anchor="middle" dominant-baseline="central" font-size="12" font-weight="${isTransitHouse || isNatalHouse ? '700' : '500'}" fill="${isTransitHouse ? '#183e33' : isNatalHouse ? '#82550b' : '#5e7870'}">${hNum}</text>`;
      }
    }

    let aspectLines = '';
    transitData.aspects.forEach((item) => {
      const isSel = selected && selected.id === item.id;
      const tp = polar(cx, cy, 126, item.transit_longitude, ascLon);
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
      const pos = polar(cx, cy, 126, p.longitude, ascLon);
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
      <svg viewBox="0 0 380 380" role="img" aria-label="Bimandala de trânsitos sobre mapa natal">
        <circle cx="${cx}" cy="${cy}" r="174" fill="#ffffff" stroke="#183e33" stroke-width="1.6"/>
        <circle cx="${cx}" cy="${cy}" r="144" fill="#f7faf8" stroke="#c7d5cf" stroke-width="1.2"/>
        ${wedges}
        <circle cx="${cx}" cy="${cy}" r="110" fill="none" stroke="#c69a45" stroke-width="1.1" stroke-dasharray="3 3"/>
        <circle cx="${cx}" cy="${cy}" r="54" fill="#ffffff" stroke="#c7d5cf" stroke-width="1.2"/>
        ${signRing}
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
          ? ` · Regência: ${selected.natal_name} rege ${selected.natal_rules_label}`
          : '';
        inspectBox.innerHTML = `
          ${bridgeHtml}
          <h3>${selected.transit_glyph} ${selected.transit_name} (${selected.transit_sign}) ${selected.aspect_glyph} ${selected.natal_name} natal</h3>
          <p class="tabular">Orbe ${selected.orb}° (${selected.phase}) · Pico ${selected.peak_date_label}${rulesHtml}</p>
        `;
      }
    }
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

  function navigateToDate(isoDate, includeFast) {
    const url = new URL(window.location.href);
    url.searchParams.set('date', isoDate);
    if (includeFast) {
      url.searchParams.set('include_fast', '1');
    } else {
      url.searchParams.delete('include_fast');
    }
    window.location.href = url.toString();
  }

  function addDaysIso(baseIso, days) {
    const parts = baseIso.split('-').map(Number);
    const dt = new Date(Date.UTC(parts[0], parts[1] - 1, parts[2] + days));
    return dt.toISOString().slice(0, 10);
  }

  // Bind card selection
  document.querySelectorAll('.transit-aspect-card').forEach((card) => {
    card.addEventListener('click', () => selectTransit(card.dataset.transitId));
  });

  // Bind Layer 1 planet cards
  document.querySelectorAll('.outer-house-card').forEach((card) => {
    card.addEventListener('click', () => {
      const match = transitData.aspects.find((a) => a.transit_key === card.dataset.planetKey);
      if (match) {
        selectTransit(match.id);
      }
    });
  });

  // Bind nature filter chips
  document.querySelectorAll('[data-filter-nature]').forEach((chip) => {
    chip.addEventListener('click', () => {
      activeNature = chip.dataset.filterNature;
      document.querySelectorAll('[data-filter-nature]').forEach((c) => c.classList.remove('is-active'));
      chip.classList.add('is-active');
      applyNatureFilter();
    });
  });

  // Bind date picker and quick offsets
  const dateInput = document.getElementById('studio-date-input');
  const fastToggle = document.getElementById('studio-fast-toggle');
  if (dateInput) {
    dateInput.addEventListener('change', () => {
      if (dateInput.value) {
        navigateToDate(dateInput.value, Boolean(fastToggle && fastToggle.checked));
      }
    });
  }
  if (fastToggle) {
    fastToggle.addEventListener('change', () => {
      const currentIso = (dateInput && dateInput.value) || transitData.reference_date_iso;
      navigateToDate(currentIso, fastToggle.checked);
    });
  }
  document.querySelectorAll('[data-date-offset]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const days = Number(btn.dataset.dateOffset);
      const todayIso = new Date().toISOString().slice(0, 10);
      const targetIso = days === 0 ? todayIso : addDaysIso(todayIso, days);
      navigateToDate(targetIso, Boolean(fastToggle && fastToggle.checked));
    });
  });

  // Toggle note textarea visibility when curating
  document.querySelectorAll('[data-curate-box]').forEach((card) => {
    const checkboxes = card.querySelectorAll('input[type="checkbox"]');
    const noteWrap = card.querySelector('.transit-note-wrap');
    if (!noteWrap) {
      return;
    }
    const syncNote = () => {
      const anyChecked = Array.from(checkboxes).some((cb) => cb.checked);
      noteWrap.hidden = !anyChecked;
    };
    checkboxes.forEach((cb) => cb.addEventListener('change', syncNote));
  });

  // Copy client link button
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

  // Guide modal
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

  if (selectedId) {
    selectTransit(selectedId);
  } else {
    renderBiWheel();
  }
  applyNatureFilter();
})();
