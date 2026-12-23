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

  const ephemerisTrack = boot.ephemeris_track || null;
  const TODAY_ISO =
    (ephemerisTrack && ephemerisTrack.anchor_iso) || new Date().toISOString().slice(0, 10);
  const MAX_DAYS =
    ephemerisTrack && Number.isFinite(ephemerisTrack.days_after)
      ? Number(ephemerisTrack.days_after)
      : 730;
  const MIN_TRACK_DAYS =
    ephemerisTrack && Number.isFinite(ephemerisTrack.days_before)
      ? -Number(ephemerisTrack.days_before)
      : -365;

  const ANGLE_FULL_LABELS = {
    ASC: 'Ascendente (Casa 1)',
    DSC: 'Descendente (Casa 7)',
    MC: 'Meio do Céu (Casa 10)',
    IC: 'Fundo do Céu (Casa 4)',
  };

  const OUTER_TONE = {
    jupiter: 'harmonic',
    saturn: 'tense',
    uranus: 'tense',
    neptune: 'portal',
    pluto: 'portal',
  };

  const timelineCache = {};

  // Paleta exata do anel externo da mandala natal (portal/wheel.py e portal/static/transits.js)
  const ZODIAC_RING = [
    { glyph: '♈\ufe0e', name: 'Áries', short: 'Ari', element: 'Fogo', ink: '#ae352d', fill: '#f2b0a8' },
    { glyph: '♉\ufe0e', name: 'Touro', short: 'Tou', element: 'Terra', ink: '#1b6644', fill: '#c2e3cc' },
    { glyph: '♊\ufe0e', name: 'Gêmeos', short: 'Gêm', element: 'Ar', ink: '#725204', fill: '#f9de80' },
    { glyph: '♋\ufe0e', name: 'Câncer', short: 'Cân', element: 'Água', ink: '#205c96', fill: '#c2ddf4' },
    { glyph: '♌\ufe0e', name: 'Leão', short: 'Leã', element: 'Fogo', ink: '#ae352d', fill: '#f2b0a8' },
    { glyph: '♍\ufe0e', name: 'Virgem', short: 'Vir', element: 'Terra', ink: '#1b6644', fill: '#c2e3cc' },
    { glyph: '♎\ufe0e', name: 'Libra', short: 'Lib', element: 'Ar', ink: '#725204', fill: '#f9de80' },
    { glyph: '♏\ufe0e', name: 'Escorpião', short: 'Esc', element: 'Água', ink: '#205c96', fill: '#c2ddf4' },
    { glyph: '♐\ufe0e', name: 'Sagitário', short: 'Sag', element: 'Fogo', ink: '#ae352d', fill: '#f2b0a8' },
    { glyph: '♑\ufe0e', name: 'Capricórnio', short: 'Cap', element: 'Terra', ink: '#1b6644', fill: '#c2e3cc' },
    { glyph: '♒\ufe0e', name: 'Aquário', short: 'Aqu', element: 'Ar', ink: '#725204', fill: '#f9de80' },
    { glyph: '♓\ufe0e', name: 'Peixes', short: 'Pei', element: 'Água', ink: '#205c96', fill: '#c2ddf4' },
  ];

  const HOUSE_TOPICS_SHORT = {
    1: 'Identidade e postura',
    2: 'Recursos próprios',
    3: 'Comunicação e rotina local',
    4: 'Lar e raízes',
    5: 'Criação e prazer',
    6: 'Trabalho diário e saúde',
    7: 'Relações e parcerias',
    8: 'Recursos compartilhados',
    9: 'Expansão e viagens',
    10: 'Carreira e imagem pública',
    11: 'Redes e projetos coletivos',
    12: 'Bastidores e descanso',
  };

  const LIVE_ASPECTS = [
    { key: 'conjunction', angle: 0, glyph: '☌', name: 'Conjunção', nature: 'portal', outerOrb: 3.0, fastOrb: 2.0 },
    { key: 'square', angle: 90, glyph: '□', name: 'Quadratura', nature: 'tense', outerOrb: 3.0, fastOrb: 2.0 },
    { key: 'trine', angle: 120, glyph: '△', name: 'Trígono', nature: 'harmonic', outerOrb: 3.0, fastOrb: 2.0 },
    { key: 'opposition', angle: 180, glyph: '☍', name: 'Oposição', nature: 'tense', outerOrb: 3.0, fastOrb: 2.0 },
  ];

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
    selectedCityId:
      boot.selected_city_id || (boot.data.cities[0] ? boot.data.cities[0].location_id : ''),
    highlightedKey: null,
    selectedNatalKey: null,
    isSaving: false,
  };

  let fetchController = null;
  let fetchTimer = null;

  function escapeHtml(text) {
    return String(text == null ? '' : text)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function addDaysIso(baseIso, days) {
    const parts = String(baseIso).split('-').map(Number);
    const dt = new Date(Date.UTC(parts[0], parts[1] - 1, parts[2] + days));
    return dt.toISOString().slice(0, 10);
  }

  function diffDaysIso(targetIso, baseIso) {
    const t = String(targetIso).split('-').map(Number);
    const b = String(baseIso).split('-').map(Number);
    const dtT = Date.UTC(t[0], t[1] - 1, t[2]);
    const dtB = Date.UTC(b[0], b[1] - 1, b[2]);
    return Math.round((dtT - dtB) / 86400000);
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

  function formatOffsetReadout(isoDate) {
    const label = formatDateBR(isoDate);
    const diff = diffDaysIso(isoDate, TODAY_ISO);
    if (diff === 0) {
      return `${label} (Hoje)`;
    }
    if (diff > 0) {
      return `${label} (+${diff}d)`;
    }
    return `${label} (${diff}d)`;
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

  function formatDegreeJs(lon) {
    const norm = ((lon % 360) + 360) % 360;
    const signIndex = Math.floor(norm / 30);
    const inSign = norm % 30;
    let totalMin = Math.round(inSign * 60);
    if (totalMin >= 1800) {
      totalMin = 1799;
    }
    const deg = String(Math.floor(totalMin / 60)).padStart(2, '0');
    const min = String(totalMin % 60).padStart(2, '0');
    return `${ZODIAC_RING[signIndex].name} ${deg}°${min}′`;
  }

  function formatDegreeCompactJs(lon, retrograde) {
    const norm = ((lon % 360) + 360) % 360;
    const signIndex = Math.floor(norm / 30);
    const deg = String(Math.floor(norm % 30)).padStart(2, '0');
    return `${ZODIAC_RING[signIndex].short} ${deg}°${retrograde ? ' ℞' : ''}`;
  }

  function houseForLongitudeJs(lon, cusps) {
    if (!cusps || cusps.length !== 12) {
      return null;
    }
    const norm = ((lon % 360) + 360) % 360;
    for (let i = 0; i < 12; i += 1) {
      const start = ((cusps[i] % 360) + 360) % 360;
      const end = ((cusps[(i + 1) % 12] % 360) + 360) % 360;
      if (start <= end) {
        if (norm >= start && norm < end) {
          return i + 1;
        }
      } else if (norm >= start || norm < end) {
        return i + 1;
      }
    }
    return 1;
  }

  function interpolateLongitude(planetKey, dayOffset) {
    if (!ephemerisTrack || !ephemerisTrack.series || !ephemerisTrack.series[planetKey]) {
      return null;
    }
    const arr = ephemerisTrack.series[planetKey];
    const shifted = dayOffset + ephemerisTrack.days_before;
    const rawIdx = shifted / ephemerisTrack.step_days;
    const i0 = Math.max(0, Math.min(arr.length - 1, Math.floor(rawIdx)));
    const i1 = Math.max(0, Math.min(arr.length - 1, i0 + 1));
    const frac = Math.max(0, Math.min(1, rawIdx - i0));
    const a = arr[i0];
    const b = arr[i1];
    const delta = ((b - a + 540) % 360) - 180;
    return {
      longitude: (((a + delta * frac) % 360) + 360) % 360,
      retrograde: delta < 0,
    };
  }

  function polar(cx, cy, radius, zodiacLon, ascLon) {
    const rel = (((zodiacLon - ascLon) % 360) + 360) % 360;
    const screenDeg = 180 + rel;
    const rad = (screenDeg * Math.PI) / 180;
    return {
      x: cx + radius * Math.cos(rad),
      y: cy - radius * Math.sin(rad),
    };
  }

  function wedgePath(cx, cy, startLon, endLon, rIn, rOut, ascLon) {
    const span = (((endLon - startLon) % 360) + 360) % 360;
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
    const span = (((endLon - startLon) % 360) + 360) % 360;
    return (startLon + span / 2) % 360;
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

  function getActiveControlDate(city) {
    if (city && city.use_custom_date) {
      return city.custom_date || city.iso_date || state.globalDate;
    }
    return state.globalDate;
  }

  function normDeg(deg) {
    return ((Number(deg) % 360) + 360) % 360;
  }

  function shortestDiff(a, b) {
    const d = Math.abs(normDeg(a) - normDeg(b));
    return d > 180 ? 360 - d : d;
  }

  function evaluateQuickStatusAtOffset(city, dayOffset) {
    if (!city || !city.houses_available || !Array.isArray(city.cusps) || city.cusps.length !== 12) {
      return { status: 'unavailable', pillLabel: 'Indisponível' };
    }
    const cusps = city.cusps;
    const angles = city.angles || {
      ASC: cusps[0],
      IC: cusps[3],
      DSC: cusps[6],
      MC: cusps[9],
    };
    const goalHouse = Number(city.goal_house || 10);
    const goalAngle = city.goal_angle || 'MC';

    const outerKeys = ['jupiter', 'saturn', 'uranus', 'neptune', 'pluto'];
    let hasTenseOuterGoal = false;
    let hasHarmonic = false;
    let hasCaution = false;

    outerKeys.forEach((pKey) => {
      const interp = interpolateLongitude(pKey, dayOffset);
      if (!interp) {
        return;
      }
      const tone = OUTER_TONE[pKey] || 'neutral';
      const hNum = houseForLongitudeJs(interp.longitude, cusps);

      if (hNum === goalHouse) {
        if (pKey === 'jupiter') {
          hasHarmonic = true;
        }
        if (pKey === 'saturn' || pKey === 'uranus' || pKey === 'pluto') {
          hasCaution = true;
        }
      }

      ['ASC', 'DSC', 'MC', 'IC'].forEach((aKey) => {
        if (angles[aKey] === undefined) {
          return;
        }
        const sep = shortestDiff(interp.longitude, angles[aKey]);
        if (sep <= 2.0) {
          const hitsGoal = aKey === goalAngle;
          if (tone === 'tense' && hitsGoal) {
            hasTenseOuterGoal = true;
          }
          if (tone === 'harmonic' || pKey === 'jupiter') {
            hasHarmonic = true;
          }
          if (tone === 'tense' || tone === 'portal') {
            hasCaution = true;
          }
        }
      });
    });

    if (hasTenseOuterGoal) {
      return { status: 'caution', pillLabel: 'Atenção' };
    }
    if (hasHarmonic) {
      return { status: 'harmonic', pillLabel: 'Favorável' };
    }
    if (hasCaution) {
      return { status: 'caution', pillLabel: 'Atenção' };
    }
    return { status: 'neutral', pillLabel: 'Neutro' };
  }

  function getTwoYearTimeline(city) {
    if (!city) {
      return [];
    }
    const locId = city.location_id;
    if (timelineCache[locId]) {
      return timelineCache[locId];
    }
    const blocks = [];
    const baseParts = TODAY_ISO.split('-').map(Number);
    for (let m = 0; m < 24; m += 1) {
      const dt = new Date(Date.UTC(baseParts[0], baseParts[1] - 1 + m, baseParts[2]));
      const iso = dt.toISOString().slice(0, 10);
      const offset = Math.max(0, Math.min(MAX_DAYS, diffDaysIso(iso, TODAY_ISO)));
      const quick = evaluateQuickStatusAtOffset(city, offset);
      blocks.push({
        monthIndex: m,
        iso,
        offset,
        monthYear: formatMonthYear(iso),
        status: quick.status,
        pillLabel: quick.pillLabel,
      });
    }
    timelineCache[locId] = blocks;
    return blocks;
  }

  function renderClimateStrip(city, activeIso) {
    const stripEl = document.getElementById('studio-climate-strip');
    if (!stripEl || !city) {
      return;
    }

    const activeOffsetRaw = diffDaysIso(activeIso, TODAY_ISO);
    const activeInRange = activeOffsetRaw >= 0 && activeOffsetRaw <= MAX_DAYS;

    const timeline = getTwoYearTimeline(city);
    let closestIdx = -1;
    let closestDist = Infinity;

    timeline.forEach((block, idx) => {
      if (activeInRange) {
        const dCur = Math.abs(block.offset - activeOffsetRaw);
        if (dCur < closestDist) {
          closestDist = dCur;
          closestIdx = idx;
        }
      }
    });

    stripEl.innerHTML = timeline
      .map((block, idx) => {
        const isCur = idx === closestIdx;
        const label = `${block.monthYear}: ${block.pillLabel}`;
        return `
          <button
            type="button"
            class="crt-climate-cell is-${escapeHtml(block.status)}${isCur ? ' is-current' : ''}"
            data-studio-month-iso="${escapeHtml(block.iso)}"
            title="${escapeHtml(label)}"
            aria-label="${escapeHtml(label)}"
          ></button>
        `;
      })
      .join('');
  }

  function formatFocusAnglePill(city) {
    if (!city || !city.houses_available) {
      return '';
    }
    const goalAngle = city.goal_angle || 'MC';
    const angles = city.angles || {};
    if (angles[goalAngle] === undefined) {
      return '';
    }
    const norm = normDeg(angles[goalAngle]);
    const signIndex = Math.floor(norm / 30);
    const sign = ZODIAC_RING[signIndex];
    const inSign = norm % 30;
    let totalMin = Math.round(inSign * 60);
    if (totalMin >= 1800) {
      totalMin = 1799;
    }
    const deg = String(Math.floor(totalMin / 60)).padStart(2, '0');
    const min = String(totalMin % 60).padStart(2, '0');
    const fullAngleLabel = ANGLE_FULL_LABELS[goalAngle] || goalAngle;
    const titleText = `Foco da cidade: ${fullAngleLabel} em ${sign.name} ${deg}°${min}′ (${sign.element})`;

    return `
      <span
        class="rt-focus-angle-pill rt-tabular"
        style="background:${sign.fill};color:${sign.ink};border-color:${sign.ink}40;"
        title="${escapeHtml(titleText)}"
      >
        <strong class="rt-focus-angle-code">${escapeHtml(goalAngle)}</strong>
        <span class="rt-focus-angle-glyph" aria-hidden="true">${sign.glyph}</span>
        <span>${deg}°${min}′</span>
      </span>
    `;
  }

  function syncActiveDateControlsUI(overrideIso) {
    const city = getSelectedCity();
    const isCustom = Boolean(city && city.use_custom_date);
    const activeIso = overrideIso || getActiveControlDate(city);

    const bar = document.getElementById('studio-timing-control-bar');
    const modeHint = document.getElementById('timing-mode-hint');
    const dateInput = document.getElementById('global-date-input');
    const slider = document.getElementById('global-date-slider');
    const resetBtn = document.getElementById('reset-all-custom-dates');

    if (bar) {
      bar.classList.toggle('is-custom', isCustom);
    }
    document.querySelectorAll('[data-city-date-mode]').forEach((btn) => {
      const btnIsCustom = btn.dataset.cityDateMode === 'custom';
      btn.classList.toggle('is-active', btnIsCustom === isCustom);
    });
    if (modeHint) {
      if (isCustom && city) {
        modeHint.textContent = `Global: ${formatDateBR(state.globalDate)}`;
      } else {
        modeHint.textContent = `Data global (${formatDateBR(state.globalDate)})`;
      }
    }
    if (resetBtn) {
      const anyCustom = state.cities.some((c) => c.use_custom_date);
      resetBtn.hidden = !anyCustom;
    }
    if (dateInput) {
      dateInput.value = activeIso;
    }
    const diff = diffDaysIso(activeIso, TODAY_ISO);
    if (slider) {
      const clamped = Math.max(Number(slider.min), Math.min(Number(slider.max), diff));
      slider.value = String(clamped);
    }
    renderClimateStrip(city, activeIso);
  }

  function computeLiveNatalAspects(city) {
    const cusps = city.cusps || [];
    const skyPoints = city.sky_points || [];
    const natalPoints = city.natal_points || [];
    if (cusps.length !== 12 || skyPoints.length === 0 || natalPoints.length === 0) {
      return [];
    }

    const liveAspects = [];
    skyPoints.forEach((tp) => {
      const tHouse = houseForLongitudeJs(tp.longitude, cusps);
      natalPoints.forEach((np) => {
        const sep = Math.abs((((tp.longitude - np.longitude + 180) % 360) + 360) % 360 - 180);
        for (let i = 0; i < LIVE_ASPECTS.length; i += 1) {
          const asp = LIVE_ASPECTS[i];
          const maxOrb = tp.is_outer ? asp.outerOrb : asp.fastOrb;
          const orb = Math.abs(sep - asp.angle);
          if (orb <= maxOrb) {
            const nHouse = np.house_num || houseForLongitudeJs(np.longitude, cusps);
            liveAspects.push({
              id: `${tp.key}_${asp.key}_${np.key}`,
              is_outer: Boolean(tp.is_outer),
              transit_key: tp.key,
              transit_name: tp.name,
              transit_glyph: tp.glyph,
              transit_sign: tp.sign_formatted || formatDegreeJs(tp.longitude),
              transit_retrograde: Boolean(tp.retrograde),
              transit_longitude: tp.longitude,
              transit_house_num: tHouse,
              transit_house_short: tHouse ? HOUSE_TOPICS_SHORT[tHouse] : '',
              aspect_key: asp.key,
              aspect_name: asp.name,
              aspect_glyph: asp.glyph,
              nature: asp.nature,
              natal_key: np.key,
              natal_name: np.name,
              natal_glyph: np.glyph,
              natal_sign: np.sign_formatted || formatDegreeJs(np.longitude),
              natal_longitude: np.longitude,
              natal_house_num: nHouse,
              natal_house_short: nHouse ? HOUSE_TOPICS_SHORT[nHouse] : '',
              orb: Number(orb.toFixed(2)),
            });
            break;
          }
        }
      });
    });

    liveAspects.sort((a, b) =>
      a.is_outer === b.is_outer ? a.orb - b.orb : a.is_outer ? -1 : 1
    );
    return liveAspects;
  }

  function resolveWheelFocus(city, liveAspects) {
    const cusps = city.cusps || [];
    const skyPoints = city.sky_points || [];
    const natalPoints = city.natal_points || [];
    const angleHits = city.angle_hits || [];
    const key = state.highlightedKey;

    let selectedHit = null;
    let selectedAspect = null;
    let selectedPlanet = null;

    if (key) {
      selectedHit = angleHits.find((h) => h.id === key) || null;
      if (!selectedHit) {
        selectedPlanet = skyPoints.find((p) => p.key === key) || null;
      }
      if (!selectedHit && !selectedPlanet) {
        selectedAspect = liveAspects.find((a) => a.id === key) || null;
      }
    }

    if (selectedHit) {
      const targetNatalKey =
        state.selectedNatalKey ||
        (selectedHit.natal_aspects && selectedHit.natal_aspects[0]
          ? selectedHit.natal_aspects[0].natal_key
          : null);
      if (targetNatalKey) {
        selectedAspect =
          liveAspects.find(
            (a) => a.transit_key === selectedHit.planet_key && a.natal_key === targetNatalKey
          ) || null;
      }
      if (!selectedAspect) {
        selectedAspect = liveAspects.find((a) => a.transit_key === selectedHit.planet_key) || null;
      }
      selectedPlanet = skyPoints.find((p) => p.key === selectedHit.planet_key) || null;
    } else if (selectedPlanet) {
      selectedHit = angleHits.find((h) => h.planet_key === selectedPlanet.key) || null;
      selectedAspect =
        (state.selectedNatalKey
          ? liveAspects.find(
              (a) =>
                a.transit_key === selectedPlanet.key && a.natal_key === state.selectedNatalKey
            )
          : null) ||
        liveAspects.find((a) => a.transit_key === selectedPlanet.key) ||
        null;
    } else if (!selectedAspect) {
      // Seleção padrão: primeiro aspecto natal ativo ou primeiro trânsito de ângulo
      if (angleHits.length > 0) {
        selectedHit = angleHits[0];
        const firstCross =
          selectedHit.natal_aspects && selectedHit.natal_aspects[0]
            ? selectedHit.natal_aspects[0].natal_key
            : null;
        if (firstCross) {
          selectedAspect =
            liveAspects.find(
              (a) => a.transit_key === selectedHit.planet_key && a.natal_key === firstCross
            ) || null;
        }
        if (!selectedAspect) {
          selectedAspect = liveAspects.find((a) => a.transit_key === selectedHit.planet_key) || null;
        }
        selectedPlanet = skyPoints.find((p) => p.key === selectedHit.planet_key) || null;
      } else if (liveAspects.length > 0) {
        selectedAspect = liveAspects[0];
        selectedPlanet = skyPoints.find((p) => p.key === selectedAspect.transit_key) || null;
      } else if (skyPoints.length > 0) {
        selectedPlanet = skyPoints[0];
      }
    }

    const transitKey =
      (selectedAspect && selectedAspect.transit_key) ||
      (selectedHit && selectedHit.planet_key) ||
      (selectedPlanet && selectedPlanet.key) ||
      null;

    const transitLon =
      (selectedPlanet && selectedPlanet.longitude) ??
      (selectedAspect && selectedAspect.transit_longitude) ??
      (selectedHit && selectedHit.planet_lon) ??
      null;

    const transitHouseNum =
      transitLon !== null ? houseForLongitudeJs(transitLon, cusps) : null;

    let natalKey = (selectedAspect && selectedAspect.natal_key) || null;
    let natalHouseNum = (selectedAspect && selectedAspect.natal_house_num) || null;

    if (!natalKey && selectedHit && selectedHit.natal_aspects && selectedHit.natal_aspects[0]) {
      const nc = selectedHit.natal_aspects[0];
      const np = natalPoints.find((p) => p.key === nc.natal_key);
      if (np) {
        natalKey = np.key;
        natalHouseNum = np.house_num || houseForLongitudeJs(np.longitude, cusps);
      }
    }

    return {
      selectedHit,
      selectedAspect,
      selectedPlanet,
      transitKey,
      transitHouseNum,
      natalKey,
      natalHouseNum,
    };
  }

  function renderBiWheelOnly(city) {
    const svgBox = document.getElementById('rt-biwheel-svg-box');
    const inspectBox = document.getElementById('rt-biwheel-inspect-box');

    if (!svgBox || !city.houses_available) {
      return;
    }

    const cusps = city.cusps || [];
    if (cusps.length !== 12) {
      svgBox.innerHTML = city.biwheel_svg || '';
      return;
    }

    const cx = 190;
    const cy = 190;
    const ascLon = cusps[0];
    const liveAspects = computeLiveNatalAspects(city);
    const focus = resolveWheelFocus(city, liveAspects);

    let wedges = '';
    let houseLines = '';
    let zodiacBand = '';

    // Anel externo colorido por elemento com símbolos dos signos (padrão transits.js)
    for (let s = 0; s < 12; s += 1) {
      const sign = ZODIAC_RING[s];
      const startDeg = s * 30;
      const endDeg = (s + 1) * 30;
      const bandPath = wedgePath(cx, cy, startDeg, endDeg, 146, 174, ascLon);
      const labelPos = polar(cx, cy, 160, startDeg + 15, ascLon);
      zodiacBand += '<g>';
      zodiacBand += `<title>${sign.name} · ${sign.element}</title>`;
      zodiacBand += `<path d="${bandPath}" fill="${sign.fill}" stroke="#ffffff" stroke-width="1.3"/>`;
      zodiacBand += `<text x="${labelPos.x.toFixed(1)}" y="${labelPos.y.toFixed(1)}" text-anchor="middle" dominant-baseline="central" font-size="14" font-weight="600" fill="${sign.ink}">${sign.glyph}</text>`;
      zodiacBand += '</g>';
    }

    // Casas relocadas: Verde = casa do trânsito, Dourado = casa do planeta natal
    for (let i = 0; i < 12; i += 1) {
      const hNum = i + 1;
      const startLon = cusps[i];
      const endLon = cusps[(i + 1) % 12];
      const isTransitHouse = focus.transitHouseNum === hNum;
      const isNatalHouse = focus.natalHouseNum === hNum;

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

    // Marcadores sutis dos 4 ângulos relocados (ASC, DSC, MC, IC) fora do anel zodiacal
    let angleLabels = '';
    const angles = city.angles || {};
    ['ASC', 'DSC', 'MC', 'IC'].forEach((aKey) => {
      if (angles[aKey] === undefined) {
        return;
      }
      const aLon = Number(angles[aKey]);
      const isGoal = aKey === city.goal_angle;
      const tIn = polar(cx, cy, 174, aLon, ascLon);
      const tOut = polar(cx, cy, 179, aLon, ascLon);
      const lPos = polar(cx, cy, 190, aLon, ascLon);
      angleLabels += `<line x1="${tIn.x.toFixed(1)}" y1="${tIn.y.toFixed(1)}" x2="${tOut.x.toFixed(1)}" y2="${tOut.y.toFixed(1)}" stroke="${isGoal ? '#b77b18' : '#183e33'}" stroke-width="${isGoal ? 2 : 1.4}"/>`;
      angleLabels += `<text x="${lPos.x.toFixed(1)}" y="${lPos.y.toFixed(1)}" text-anchor="middle" dominant-baseline="central" font-size="9.5" font-weight="700" fill="${isGoal ? '#82550b' : '#183e33'}">${aKey}</text>`;
    });

    // Linhas de aspecto (trânsito → planeta natal)
    let aspectLines = '';
    liveAspects.forEach((item) => {
      const isSel = Boolean(focus.selectedAspect && focus.selectedAspect.id === item.id);
      const tp = polar(cx, cy, 127, item.transit_longitude, ascLon);
      const np = polar(cx, cy, 94, item.natal_longitude, ascLon);
      const color =
        item.nature === 'tense' ? '#a8322a' : item.nature === 'portal' ? '#205c96' : '#1b6644';
      aspectLines += `<line x1="${tp.x.toFixed(1)}" y1="${tp.y.toFixed(1)}" x2="${np.x.toFixed(1)}" y2="${np.y.toFixed(1)}" stroke="${color}" stroke-width="${isSel ? 2.6 : 1}" stroke-opacity="${isSel ? 0.95 : 0.22}" stroke-dasharray="${item.nature === 'tense' ? '4 3' : 'none'}"/>`;
    });

    // Planetas natais (anel interno r=94)
    let natalSvg = '';
    (city.natal_points || []).forEach((p) => {
      const pos = polar(cx, cy, 94, p.longitude, ascLon);
      const isTarget = focus.natalKey === p.key;
      natalSvg += `<g>`;
      natalSvg += `<title>${escapeHtml(p.name)} natal · ${escapeHtml(p.sign_formatted || formatDegreeJs(p.longitude))} (Casa ${p.house_num})</title>`;
      natalSvg += `<circle cx="${pos.x.toFixed(1)}" cy="${pos.y.toFixed(1)}" r="${isTarget ? 12 : 9}" fill="${isTarget ? '#183e33' : '#edf3ef'}" stroke="#183e33" stroke-width="${isTarget ? 2 : 1.1}"/>`;
      natalSvg += `<text x="${pos.x.toFixed(1)}" y="${pos.y.toFixed(1)}" text-anchor="middle" dominant-baseline="central" font-size="11" font-weight="700" fill="${isTarget ? '#ffffff' : '#172e2b'}">${p.glyph}</text>`;
      natalSvg += `</g>`;
    });

    // Planetas em trânsito (anel externo r=127)
    let skySvg = '';
    (city.sky_points || []).forEach((p) => {
      const pos = polar(cx, cy, 127, p.longitude, ascLon);
      const isSel = focus.transitKey === p.key;
      const rx = p.retrograde ? ' ℞' : '';
      const tHouse = houseForLongitudeJs(p.longitude, cusps);
      skySvg += `<g class="wheel-transit-node" data-wheel-planet="${escapeHtml(p.key)}" style="cursor:pointer">`;
      skySvg += `<title>${escapeHtml(p.name)} em trânsito · ${escapeHtml(p.sign_formatted || formatDegreeJs(p.longitude))}${rx} (Casa ${tHouse})</title>`;
      skySvg += `<circle cx="${pos.x.toFixed(1)}" cy="${pos.y.toFixed(1)}" r="${isSel ? 12.5 : 10}" fill="${isSel ? '#b77b18' : '#fbf4e4'}" stroke="#b77b18" stroke-width="${isSel ? 2 : 1.2}"/>`;
      skySvg += `<text x="${pos.x.toFixed(1)}" y="${pos.y.toFixed(1)}" text-anchor="middle" dominant-baseline="central" font-size="12" font-weight="700" fill="${isSel ? '#ffffff' : '#7e5109'}">${p.glyph}</text>`;
      skySvg += `</g>`;
    });

    // Miolo central
    let centerLine1 = city.date_br || formatDateBR(city.iso_date);
    let centerLine2 = `Casa ${city.goal_house}`;
    if (focus.transitHouseNum && focus.natalHouseNum) {
      centerLine1 =
        focus.transitHouseNum === focus.natalHouseNum
          ? `Casa ${focus.transitHouseNum}`
          : `Casa ${focus.transitHouseNum} → ${focus.natalHouseNum}`;
    } else if (focus.transitHouseNum) {
      centerLine1 = `Casa ${focus.transitHouseNum}`;
    }
    if (focus.selectedAspect) {
      centerLine2 = `${focus.selectedAspect.transit_glyph} ${focus.selectedAspect.aspect_glyph} ${focus.selectedAspect.natal_glyph}`;
    } else if (focus.selectedHit) {
      centerLine2 = `${focus.selectedHit.planet_glyph} ${focus.selectedHit.aspect_glyph} ${focus.selectedHit.angle_short}`;
    } else if (focus.selectedPlanet) {
      centerLine2 = `${focus.selectedPlanet.glyph} ${focus.selectedPlanet.name}`;
    }

    svgBox.innerHTML = `
      <svg class="biwheel-svg" viewBox="-14 -14 408 408" role="img" aria-label="Bimandala relocada de ${escapeHtml(city.city_label)} com anel zodiacal colorido e casas destacadas">
        <circle cx="${cx}" cy="${cy}" r="146" fill="#f7faf8" stroke="#c7d5cf" stroke-width="1.2"/>
        ${wedges}
        ${zodiacBand}
        <circle cx="${cx}" cy="${cy}" r="174" fill="none" stroke="#183e33" stroke-width="1.4"/>
        <circle cx="${cx}" cy="${cy}" r="146" fill="none" stroke="#ffffff" stroke-width="1.2"/>
        <circle cx="${cx}" cy="${cy}" r="110" fill="none" stroke="#c69a45" stroke-width="1.1" stroke-dasharray="3 3"/>
        <circle cx="${cx}" cy="${cy}" r="54" fill="#ffffff" stroke="#c7d5cf" stroke-width="1.2"/>
        ${houseLines}
        ${angleLabels}
        ${aspectLines}
        ${natalSvg}
        ${skySvg}
        <text x="${cx}" y="${cy - 6}" text-anchor="middle" font-family="Georgia, serif" font-size="12" font-weight="700" fill="#183e33">${escapeHtml(centerLine1)}</text>
        <text x="${cx}" y="${cy + 11}" text-anchor="middle" font-size="12" fill="#506a64">${escapeHtml(centerLine2)}</text>
      </svg>
    `;

    // Caixa de inspeção abaixo da legenda (padrão transits.js)
    if (inspectBox) {
      const bridgeParts = [];
      if (focus.transitHouseNum) {
        bridgeParts.push(
          `<span class="rt-pill rt-pill-transit">Trânsito: Casa ${focus.transitHouseNum}</span>`
        );
      }
      if (focus.transitHouseNum && focus.natalHouseNum) {
        bridgeParts.push('<span aria-hidden="true">→</span>');
      }
      if (focus.natalHouseNum) {
        bridgeParts.push(
          `<span class="rt-pill rt-pill-natal">Natal: Casa ${focus.natalHouseNum}</span>`
        );
      }
      const bridgeHtml =
        bridgeParts.length > 0 ? `<div class="rt-bridge-row">${bridgeParts.join('')}</div>` : '';

      if (focus.selectedAspect) {
        const a = focus.selectedAspect;
        const rx = a.transit_retrograde ? ' ℞' : '';
        const angleNote = focus.selectedHit
          ? ` · Também ${focus.selectedHit.aspect_glyph} ${focus.selectedHit.angle_short} relocado`
          : '';
        inspectBox.innerHTML = `
          ${bridgeHtml}
          <h5 class="rt-inspect-heading">
            <span class="rt-inspect-glyph" title="${escapeHtml(a.transit_name)}">${escapeHtml(a.transit_glyph)}</span>
            <span class="rt-inspect-sign">(${escapeHtml(a.transit_sign)}${rx})</span>
            <span class="rt-inspect-aspect" title="${escapeHtml(a.aspect_name)}">${escapeHtml(a.aspect_glyph)}</span>
            <span class="rt-inspect-glyph" title="${escapeHtml(a.natal_name)} natal">${escapeHtml(a.natal_glyph)}</span>
            <span class="rt-inspect-natal-tag">natal</span>
          </h5>
          <p class="rt-tabular">Orbe ${a.orb}° · ${escapeHtml(a.transit_house_short || '')}${a.natal_house_short ? ` → ${escapeHtml(a.natal_house_short)}` : ''}${escapeHtml(angleNote)}</p>
        `;
      } else if (focus.selectedHit) {
        const h = focus.selectedHit;
        const rx = h.retrograde ? ' ℞' : '';
        inspectBox.innerHTML = `
          ${bridgeHtml}
          <h5 class="rt-inspect-heading">
            <span class="rt-inspect-glyph" title="${escapeHtml(h.planet_name)}">${escapeHtml(h.planet_glyph)}</span>${rx}
            <span class="rt-inspect-aspect" title="${escapeHtml(h.aspect_label)}">${escapeHtml(h.aspect_glyph)}</span>
            <span>${escapeHtml(h.angle_short)} relocado</span>
          </h5>
          <p class="rt-tabular">Orbe ${escapeHtml(h.orb_br)}° · ${escapeHtml(h.window_hint)}</p>
        `;
      } else if (focus.selectedPlanet) {
        const p = focus.selectedPlanet;
        const rx = p.retrograde ? ' ℞' : '';
        const hTopic = focus.transitHouseNum ? HOUSE_TOPICS_SHORT[focus.transitHouseNum] : '';
        inspectBox.innerHTML = `
          ${bridgeHtml}
          <h5 class="rt-inspect-heading">
            <span class="rt-inspect-glyph" title="${escapeHtml(p.name)}">${escapeHtml(p.glyph)}</span>
            <span class="rt-inspect-sign">(${escapeHtml(p.sign_formatted || formatDegreeJs(p.longitude))}${rx})</span>
          </h5>
          <p>${hTopic ? `Transitando a área de ${escapeHtml(hTopic.toLowerCase())} neste destino.` : 'Clique em outro planeta na roda para inspecionar sua casa relocada.'}</p>
        `;
      } else {
        inspectBox.innerHTML = '<p>Clique em um planeta na roda para inspecionar sua casa relocada.</p>';
      }
    }
  }

  function renderGlobalSkyStrip() {
    const strip = document.getElementById('global-sky-strip');
    if (!strip) {
      return;
    }
    const city = getSelectedCity();
    if (city && city.use_custom_date && (city.sky_points || []).length > 0) {
      strip.innerHTML = city.sky_points
        .map(
          (item) =>
            `<span class="sky-chip"><span>${escapeHtml(item.glyph)}</span><span>${escapeHtml(formatDegreeCompactJs(item.longitude, item.retrograde))}</span></span>`
        )
        .join('');
      return;
    }
    strip.innerHTML = (state.skyStrip || [])
      .map(
        (item) =>
          `<span class="sky-chip"><span>${escapeHtml(item.glyph)}</span><span>${escapeHtml(item.formatted_compact)}</span></span>`
      )
      .join('');
  }

  function renderSlowHousesGridOnly(city) {
    const grid = document.getElementById('studio-slow-houses-grid');
    if (!grid) {
      return;
    }
    if (!city.houses_available || !(city.slow_houses || []).length) {
      grid.innerHTML =
        '<div class="empty-state-box">Casas relocadas indisponíveis para este destino.</div>';
      return;
    }
    grid.innerHTML = (city.slow_houses || [])
      .map((item) => {
        const isGoalTense =
          item.is_goal_house &&
          (item.planet_key === 'saturn' ||
            item.planet_key === 'uranus' ||
            item.planet_key === 'pluto');
        const isSel = state.highlightedKey === item.planet_key;
        const cls =
          (isGoalTense ? ' is-goal-tense' : item.is_goal_house ? ' is-goal-match' : '') +
          (isSel ? ' is-selected' : '');
        return `
          <div class="house-item is-interactive${cls}" data-wheel-planet="${escapeHtml(item.planet_key)}">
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
      .join('');
  }

  function previewScrubDate(dayOffset) {
    const targetIso = addDaysIso(TODAY_ISO, dayOffset);
    const targetBr = formatDateBR(targetIso);
    const targetMonthYear = formatMonthYear(targetIso);
    const city = getSelectedCity();
    const isCustomCity = Boolean(city && city.use_custom_date);

    if (isCustomCity) {
      city.custom_date = targetIso;
    } else {
      state.globalDate = targetIso;
    }
    syncActiveDateControlsUI(targetIso);

    if (!ephemerisTrack) {
      return;
    }

    if (!isCustomCity) {
      (state.skyStrip || []).forEach((item) => {
        const interp = interpolateLongitude(item.key, dayOffset);
        if (interp) {
          item.longitude = interp.longitude;
          item.retrograde = interp.retrograde;
          item.formatted_compact = formatDegreeCompactJs(interp.longitude, interp.retrograde);
        }
      });
    }

    if (!city || !city.houses_available) {
      renderGlobalSkyStrip();
      return;
    }

    city.iso_date = targetIso;
    city.date_br = targetBr;
    city.month_year = targetMonthYear;

    const cusps = city.cusps || [];
    (city.sky_points || []).forEach((p) => {
      const interp = interpolateLongitude(p.key, dayOffset);
      if (interp) {
        p.longitude = interp.longitude;
        p.retrograde = interp.retrograde;
        p.sign_formatted = formatDegreeJs(interp.longitude);
        p.house_num = houseForLongitudeJs(interp.longitude, cusps) || p.house_num;
      }
    });

    (city.slow_houses || []).forEach((sh) => {
      const interp = interpolateLongitude(sh.planet_key, dayOffset);
      if (interp) {
        sh.lon = interp.longitude;
        sh.retrograde = interp.retrograde;
        sh.formatted = formatDegreeCompactJs(interp.longitude, interp.retrograde);
        const hNum = houseForLongitudeJs(interp.longitude, cusps);
        if (hNum) {
          sh.house = hNum;
          sh.house_short = HOUSE_TOPICS_SHORT[hNum] || sh.house_short;
          sh.is_goal_house = hNum === city.goal_house;
        }
      }
    });

    renderGlobalSkyStrip();
    renderSlowHousesGridOnly(city);
    renderBiWheelOnly(city);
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
              : '<span class="rt-pill rt-pill-neutral">Sem conjunção nos ângulos</span>';
        }

        let goalHouseHtml;
        if (!city.houses_available) {
          goalHouseHtml = 'Casas Placidus indisponíveis';
        } else {
          const goalSlow = (city.slow_houses || []).filter((s) => s.is_goal_house);
          goalHouseHtml =
            goalSlow.length > 0
              ? goalSlow
                  .map(
                    (s) =>
                      `${escapeHtml(s.planet_glyph)} ${escapeHtml(s.planet_name)} na Casa ${city.goal_house}`
                  )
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
    const headerEl = document.getElementById('studio-city-header');
    const container = document.getElementById('studio-city-detail');
    if (!container) {
      return;
    }

    const city = getSelectedCity();
    if (!city) {
      if (headerEl) {
        headerEl.replaceChildren();
      }
      container.replaceChildren();
      return;
    }

    const excludedSet = new Set(city.excluded_transit_ids || []);
    const angleHits = city.angle_hits || [];
    const includedCount = angleHits.filter((h) => !excludedSet.has(h.id)).length;

    const nearbyLines = Array.isArray(city.natal_lines) ? city.natal_lines : [];
    const nearbyLinesHtml =
      nearbyLines.length > 0
        ? `
          <div class="city-nearby-lines">
            <span class="city-nearby-lines-label">Linhas planetárias próximas:</span>
            <div class="city-meta-pills">
              ${nearbyLines
                .map((line, idx) => {
                  const pillTone = idx === 0 ? city.natal_profile_tone || 'neutral' : 'neutral';
                  return `<span class="rt-pill rt-pill-${escapeHtml(pillTone)}">${escapeHtml(line)}</span>`;
                })
                .join('')}
            </div>
          </div>
        `
        : '';

    const verdictIconSvg =
      city.verdict.status === 'caution' || city.verdict.status === 'unavailable'
        ? '<svg class="verdict-icon" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="10"></circle><line x1="12" y1="8" x2="12" y2="12"></line><line x1="12" y1="16" x2="12.01" y2="16"></line></svg>'
        : '<svg class="verdict-icon" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"></path><polyline points="22 4 12 14.01 9 11.01"></polyline></svg>';

    let wheelColumnHtml;
    if (city.houses_available) {
      const focusAnglePillHtml = formatFocusAnglePill(city);

      wheelColumnHtml = `
        <div class="wheel-column">
          <div class="biwheel-frame">
            <div class="rt-biwheel-head">
              <h4>Bimandala · Ponte das Casas</h4>
              ${focusAnglePillHtml}
            </div>
            <div class="rt-biwheel-box" id="rt-biwheel-svg-box"></div>
            <div class="biwheel-legend">
              <div class="biwheel-legend-items">
                <span class="legend-swatch"><span class="swatch-dot" style="background:#245c4a"></span>Verde: Casa do trânsito</span>
                <span class="legend-swatch"><span class="swatch-dot" style="background:#c69a45"></span>Dourado: Casa do planeta natal</span>
              </div>
              ${
                state.highlightedKey
                  ? '<button type="button" class="rt-btn-link" id="clear-wheel-focus">Limpar destaque</button>'
                  : ''
              }
            </div>
            <div class="rt-biwheel-inspect" id="rt-biwheel-inspect-box"></div>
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
          const natalAspects = hit.natal_aspects || [];
          const natalCrossHtml =
            natalAspects.length > 0
              ? `<div class="transit-natal-cross">
                  <span class="transit-natal-cross-label">Cruza mapa natal (≤ 3°):</span>
                  ${natalAspects
                    .map((na) => {
                      const isSelNatal =
                        isHighlighted && state.selectedNatalKey === na.natal_key;
                      return `<button type="button" class="rt-pill rt-pill-${escapeHtml(na.nature)} transit-natal-pill-btn${isSelNatal ? ' is-selected' : ''}" data-focus-hit-natal="${escapeHtml(hit.id)}" data-natal-key="${escapeHtml(na.natal_key)}" title="${escapeHtml(na.summary)}">${escapeHtml(na.label)}</button>`;
                    })
                    .join('')}
                </div>`
              : '';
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
                  ${natalCrossHtml}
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
          Nenhuma conjunção em orbe de até 2° sobre ASC, DSC, MC ou IC relocados em ${escapeHtml(city.date_br)}.
          ${
            !state.includeFast
              ? 'Ative os gatilhos rápidos acima caso esteja avaliando uma viagem curta.'
              : 'Isso indica uma janela temporal limpa nos ângulos deste destino.'
          }
        </div>
      `;
    }

    const clientLinkBtn = state.clientShareUrl
      ? `<a class="rt-btn rt-btn-secondary rt-btn-sm" href="${escapeHtml(state.clientShareUrl)}" target="_blank" rel="noopener">Visão do Cliente</a>`
      : '';

    if (headerEl) {
      headerEl.innerHTML = `
        <div class="city-header-band">
          <div class="city-title-group">
            <div class="city-title-row">
              <h3>${escapeHtml(city.city_label)}${city.country ? ` · ${escapeHtml(city.country)}` : ''}</h3>
              <div class="city-meta-pills">
                <span class="rt-pill rt-pill-accent">${escapeHtml(city.goal_label)}</span>
                <span class="rt-pill rt-pill-neutral">${escapeHtml(city.horizon_label)}</span>
              </div>
            </div>
            ${nearbyLinesHtml}
          </div>
        </div>
      `;
    }

    container.innerHTML = `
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
              <span class="hint">Clique em um planeta para destacá-lo na bimandala · Foco: Casa ${city.goal_house}</span>
            </div>
            <div class="house-activation-grid" id="studio-slow-houses-grid"></div>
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
                  data-va-audio-scope="astrocartography_transits"
                  data-va-audio-key="city:${escapeHtml(city.location_id)}"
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
                  Salvar Curadoria
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    `;

    renderSlowHousesGridOnly(city);
    renderBiWheelOnly(city);
    bindTextareaCornerResize(container);
  }

  function renderAll() {
    syncActiveDateControlsUI();
    renderGlobalSkyStrip();
    renderCompareTable();
    renderCityDetail();
  }

  async function refreshFromApi(targetLocationId) {
    if (fetchController) {
      fetchController.abort();
    }
    fetchController = new AbortController();

    const sliderBlock = document.getElementById('global-slider-block');
    if (sliderBlock) {
      sliderBlock.classList.add('is-loading');
    }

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
        signal: fetchController.signal,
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
      if (err && err.name !== 'AbortError') {
        showToast('Erro de rede ao recalcular trânsitos.');
      }
    } finally {
      if (sliderBlock) {
        sliderBlock.classList.remove('is-loading');
      }
    }
  }

  function scheduleRefresh(targetLocationId, delayMs) {
    clearTimeout(fetchTimer);
    fetchTimer = setTimeout(() => {
      refreshFromApi(targetLocationId);
    }, delayMs);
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
          excluded_transit_ids: Array.isArray(city.excluded_transit_ids)
            ? city.excluded_transit_ids
            : [],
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
        freshBtn.textContent = 'Salvar Curadoria';
      }
    }
  }

  function applyTargetIsoDate(targetIso) {
    const city = getSelectedCity();
    state.highlightedKey = null;
    state.selectedNatalKey = null;
    const diff = diffDaysIso(targetIso, TODAY_ISO);
    if (diff >= MIN_TRACK_DAYS && diff <= MAX_DAYS) {
      previewScrubDate(diff);
    } else if (city && city.use_custom_date) {
      city.custom_date = targetIso;
      syncActiveDateControlsUI(targetIso);
    } else {
      state.globalDate = targetIso;
      syncActiveDateControlsUI(targetIso);
    }
    if (city && city.use_custom_date) {
      scheduleRefresh(city.location_id, 0);
    } else {
      scheduleRefresh(null, 0);
    }
  }

  document.addEventListener('click', (event) => {
    const target = event.target;

    const monthBtn = target.closest('[data-studio-month-iso]');
    if (monthBtn) {
      const targetIso = monthBtn.getAttribute('data-studio-month-iso');
      if (targetIso) {
        applyTargetIsoDate(targetIso);
      }
      return;
    }

    if (target.closest('#studio-btn-prev-month')) {
      const city = getSelectedCity();
      const curIso = getActiveControlDate(city);
      const nextIso = addDaysIso(curIso, -30);
      if (nextIso >= '1900-01-01') {
        applyTargetIsoDate(nextIso);
      }
      return;
    }

    if (target.closest('#studio-btn-next-month')) {
      const city = getSelectedCity();
      const curIso = getActiveControlDate(city);
      const nextIso = addDaysIso(curIso, 30);
      if (nextIso <= '2100-12-31') {
        applyTargetIsoDate(nextIso);
      }
      return;
    }

    if (target.closest('#studio-btn-today')) {
      applyTargetIsoDate(TODAY_ISO);
      return;
    }

    if (target.closest('#reset-all-custom-dates')) {
      state.cities.forEach((c) => {
        c.use_custom_date = false;
      });
      state.highlightedKey = null;
      state.selectedNatalKey = null;
      refreshFromApi(null);
      showToast('Todas as cidades voltaram a seguir a data global.');
      return;
    }

    const cityTrigger = target.closest('[data-select-city]');
    if (cityTrigger) {
      state.selectedCityId = cityTrigger.dataset.selectCity;
      state.highlightedKey = null;
      state.selectedNatalKey = null;
      renderAll();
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
        state.selectedNatalKey = null;
        syncActiveDateControlsUI();
        refreshFromApi(city.location_id);
      }
      return;
    }

    if (target.closest('#clear-wheel-focus')) {
      state.highlightedKey = null;
      state.selectedNatalKey = null;
      renderCityDetail();
      return;
    }

    const natalPillBtn = target.closest('[data-focus-hit-natal]');
    if (natalPillBtn) {
      event.stopPropagation();
      state.highlightedKey = natalPillBtn.dataset.focusHitNatal;
      state.selectedNatalKey = natalPillBtn.dataset.natalKey;
      renderCityDetail();
      return;
    }

    const wheelNode = target.closest('[data-wheel-planet]');
    if (wheelNode) {
      const pKey = wheelNode.getAttribute('data-wheel-planet');
      state.highlightedKey = state.highlightedKey === pKey ? null : pKey;
      state.selectedNatalKey = null;
      const city = getSelectedCity();
      if (city) {
        renderSlowHousesGridOnly(city);
        renderBiWheelOnly(city);
      }
      return;
    }

    const transitRow = target.closest('[data-focus-transit]');
    if (transitRow && !target.closest('[data-toggle-transit]')) {
      const tId = transitRow.dataset.focusTransit;
      state.highlightedKey = state.highlightedKey === tId ? null : tId;
      state.selectedNatalKey = null;
      renderCityDetail();
      return;
    }

    if (target.closest('#save-relocated-transits-btn')) {
      saveCuration();
    }
  });

  document.addEventListener('change', (event) => {
    const target = event.target;

    if (target.id === 'global-date-slider') {
      const targetIso = addDaysIso(TODAY_ISO, Number(target.value));
      const city = getSelectedCity();
      if (city && city.use_custom_date) {
        city.custom_date = targetIso;
        syncActiveDateControlsUI(targetIso);
        scheduleRefresh(city.location_id, 0);
      } else {
        state.globalDate = targetIso;
        syncActiveDateControlsUI(targetIso);
        scheduleRefresh(null, 0);
      }
      return;
    }

    if (target.id === 'global-date-input' && target.value) {
      const city = getSelectedCity();
      state.highlightedKey = null;
      state.selectedNatalKey = null;
      if (city && city.use_custom_date) {
        city.custom_date = target.value;
        syncActiveDateControlsUI(target.value);
        scheduleRefresh(city.location_id, 0);
      } else {
        state.globalDate = target.value;
        syncActiveDateControlsUI(target.value);
        scheduleRefresh(null, 0);
      }
      return;
    }

    if (target.id === 'toggle-fast-triggers') {
      state.includeFast = target.checked;
      state.highlightedKey = null;
      state.selectedNatalKey = null;
      (async () => {
        await refreshFromApi(null);
        const customCities = state.cities.filter((c) => c.use_custom_date);
        for (const c of customCities) {
          await refreshFromApi(c.location_id);
        }
      })();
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

    if (target.id === 'global-date-slider') {
      clearTimeout(fetchTimer);
      previewScrubDate(Number(target.value));
      return;
    }

    if (target.id === 'studio-timing-note') {
      const city = getSelectedCity();
      if (city) {
        city.timing_note = target.value;
      }
    }
  });

  renderAll();
})();
