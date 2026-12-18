/* Subpágina do Cliente: Momento do Céu nos Destinos (Palco da Mandala + Clima de 24 Meses)
 * Consome GET /api/cliente/astrocartografia/<token>/transitos sem alterar rascunhos.
 * Usa `ephemeris_track` (Hoje até +2 anos) para scrub em 60fps na mandala e faixa de 24 meses.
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

  const cities = Array.isArray(boot.cities) ? boot.cities : [];
  if (cities.length === 0) {
    return;
  }

  const apiUrl = boot.api_url;
  const ephemerisTrack = boot.ephemeris_track || null;
  const TODAY_ISO =
    boot.today_iso ||
    (ephemerisTrack && ephemerisTrack.anchor_iso) ||
    new Date().toISOString().slice(0, 10);
  const MAX_DAYS =
    ephemerisTrack && Number.isFinite(ephemerisTrack.days_after)
      ? Number(ephemerisTrack.days_after)
      : 730;

  const MONTHS_PT = [
    'Jan',
    'Fev',
    'Mar',
    'Abr',
    'Mai',
    'Jun',
    'Jul',
    'Ago',
    'Set',
    'Out',
    'Nov',
    'Dez',
  ];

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

  const HOUSE_TOPICS = {
    1: { short: 'Identidade e postura', area: 'identidade, corpo e presença pessoal' },
    2: { short: 'Recursos próprios', area: 'finanças próprias e estabilidade material' },
    3: { short: 'Comunicação e rotina local', area: 'comunicação, estudos e trocas cotidianas' },
    4: { short: 'Lar e raízes', area: 'moradia, família, pertencimento e base emocional' },
    5: { short: 'Criação e prazer', area: 'criatividade, projetos autorais e lazer' },
    6: { short: 'Trabalho diário e saúde', area: 'rotina produtiva, organização e bem-estar físico' },
    7: { short: 'Relações e parcerias', area: 'vínculos afetivos, parcerias e acordos a dois' },
    8: { short: 'Recursos compartilhados', area: 'contratos, intimidade e transformações profundas' },
    9: { short: 'Expansão e viagens', area: 'estudos, horizontes internacionais e visão de futuro' },
    10: { short: 'Carreira e imagem pública', area: 'vocação, visibilidade profissional e metas públicas' },
    11: { short: 'Redes e projetos coletivos', area: 'amizades, grupos e planos de longo prazo' },
    12: { short: 'Bastidores e descanso', area: 'recolhimento, encerramentos e mundo interno' },
  };

  const PLANET_FRIENDLY = {
    jupiter: {
      name: 'Júpiter',
      glyph: '♃',
      tone: 'harmonic',
      isOuter: true,
      clientTone: 'Abertura, fluidez e oportunidades em destaque.',
    },
    saturn: {
      name: 'Saturno',
      glyph: '♄',
      tone: 'tense',
      isOuter: true,
      clientTone: 'Pede planejamento firme, paciência e revisão de compromissos.',
    },
    uranus: {
      name: 'Urano',
      glyph: '♅',
      tone: 'tense',
      isOuter: true,
      clientTone: 'Traz movimento inesperado e pedido de flexibilidade na rotina.',
    },
    neptune: {
      name: 'Netuno',
      glyph: '♆',
      tone: 'portal',
      isOuter: true,
      clientTone: 'Aumenta intuição e inspiração, mas pede clareza nos combinados práticos.',
    },
    pluto: {
      name: 'Plutão',
      glyph: '♇',
      tone: 'portal',
      isOuter: true,
      clientTone: 'Ativa mudanças estruturais e encerramento de ciclos antigos.',
    },
    mars: {
      name: 'Marte',
      glyph: '♂',
      tone: 'tense',
      isOuter: false,
      clientTone: 'Acelera o ritmo dos dias; ótimo para agir, pede calma para evitar desgaste.',
    },
    venus: {
      name: 'Vênus',
      glyph: '♀',
      tone: 'harmonic',
      isOuter: false,
      clientTone: 'Favorece prazer, receptividade, acordos agradáveis e bem-estar imediato.',
    },
  };

  const curatedById = {};
  cities.forEach((city) => {
    curatedById[city.location_id] = city;
  });

  const simCache = {};
  const timelineCache = {};

  const initialHashId = window.location.hash.replace('#', '');
  let selectedCityId = curatedById[initialHashId] ? initialHashId : cities[0].location_id;
  let activeCityData = cloneCityData(curatedById[selectedCityId]);
  let selectedPlanetKey = null;
  let isSimulating = false;
  let fetchTimer = null;
  let fetchController = null;

  const sliderEl = document.getElementById('crt-date-slider');
  const dateInputEl = document.getElementById('crt-date-input');

  function cloneCityData(city) {
    return JSON.parse(JSON.stringify(city));
  }

  function escapeHtml(text) {
    return String(text == null ? '' : text)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function normDeg(deg) {
    return ((Number(deg) % 360) + 360) % 360;
  }

  function shortestDiff(a, b) {
    const d = Math.abs(normDeg(a) - normDeg(b));
    return d > 180 ? 360 - d : d;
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
    const parts = String(iso || '').split('-');
    if (parts.length !== 3) {
      return String(iso || '');
    }
    return `${parts[2]}/${parts[1]}/${parts[0]}`;
  }

  function formatMonthYear(iso) {
    const parts = String(iso || '').split('-');
    if (parts.length !== 3) {
      return String(iso || '');
    }
    const idx = Math.max(0, Math.min(11, parseInt(parts[1], 10) - 1));
    return `${MONTHS_PT[idx]}/${parts[0]}`;
  }

  function houseForLon(lon, cusps) {
    if (!Array.isArray(cusps) || cusps.length !== 12) {
      return null;
    }
    const n = normDeg(lon);
    for (let i = 0; i < 12; i += 1) {
      const start = normDeg(cusps[i]);
      const end = normDeg(cusps[(i + 1) % 12]);
      if (start <= end) {
        if (n >= start && n < end) {
          return i + 1;
        }
      } else if (n >= start || n < end) {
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
    const shifted = dayOffset + Number(ephemerisTrack.days_before || 0);
    const rawIdx = shifted / Number(ephemerisTrack.step_days || 10);
    const i0 = Math.max(0, Math.min(arr.length - 1, Math.floor(rawIdx)));
    const i1 = Math.max(0, Math.min(arr.length - 1, i0 + 1));
    const frac = Math.max(0, Math.min(1, rawIdx - i0));
    const a = arr[i0];
    const b = arr[i1];
    const delta = ((b - a + 540) % 360) - 180;
    return {
      longitude: normDeg(a + delta * frac),
      retrograde: delta < 0,
    };
  }

  function evaluateQuickStatusAtOffset(curatedCity, dayOffset) {
    if (!curatedCity.houses_available || !Array.isArray(curatedCity.cusps) || curatedCity.cusps.length !== 12) {
      return { status: 'unavailable', pillLabel: 'Indisponível' };
    }
    const cusps = curatedCity.cusps;
    const angles = curatedCity.angles || {
      ASC: cusps[0],
      IC: cusps[3],
      DSC: cusps[6],
      MC: cusps[9],
    };
    const goalHouse = Number(curatedCity.goal_house || 10);
    const goalAngle = curatedCity.goal_angle || 'MC';

    const outerKeys = ['jupiter', 'saturn', 'uranus', 'neptune', 'pluto'];
    let hasTenseOuterGoal = false;
    let hasHarmonic = false;
    let hasCaution = false;

    outerKeys.forEach((pKey) => {
      const interp = interpolateLongitude(pKey, dayOffset);
      if (!interp) {
        return;
      }
      const meta = PLANET_FRIENDLY[pKey];
      const hNum = houseForLon(interp.longitude, cusps);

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
          if (meta.tone === 'tense' && hitsGoal) {
            hasTenseOuterGoal = true;
          }
          if (meta.tone === 'harmonic' || pKey === 'jupiter') {
            hasHarmonic = true;
          }
          if (meta.tone === 'tense' || meta.tone === 'portal') {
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

  function getTwoYearTimeline(curatedCity) {
    const locId = curatedCity.location_id;
    if (timelineCache[locId]) {
      return timelineCache[locId];
    }
    const blocks = [];
    const baseParts = TODAY_ISO.split('-').map(Number);
    for (let m = 0; m < 24; m += 1) {
      const dt = new Date(Date.UTC(baseParts[0], baseParts[1] - 1 + m, baseParts[2]));
      const iso = dt.toISOString().slice(0, 10);
      const offset = Math.max(0, Math.min(MAX_DAYS, diffDaysIso(iso, TODAY_ISO)));
      const quick = evaluateQuickStatusAtOffset(curatedCity, offset);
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

  function polar(cx, cy, radius, zodiacLon, ascLon) {
    const rel = normDeg(zodiacLon - ascLon);
    const screenDeg = 180 + rel;
    const rad = (screenDeg * Math.PI) / 180;
    return {
      x: cx + radius * Math.cos(rad),
      y: cy - radius * Math.sin(rad),
    };
  }

  function wedgePath(cx, cy, startLon, endLon, rIn, rOut, ascLon) {
    const span = normDeg(endLon - startLon);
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
    return normDeg(startLon + normDeg(endLon - startLon) / 2);
  }

  // Separa visualmente planetas muito próximos para comportar símbolos maiores sem sobreposição
  function spreadPlotLongitudes(points, minGapDeg) {
    if (!Array.isArray(points) || points.length === 0) {
      return [];
    }
    const items = points.map((p, idx) => ({
      idx,
      lon: normDeg(p.longitude),
      plotLon: normDeg(p.longitude),
    }));
    items.sort((a, b) => a.lon - b.lon);
    for (let pass = 0; pass < 3; pass += 1) {
      for (let i = 0; i < items.length; i += 1) {
        const next = items[(i + 1) % items.length];
        let diff = normDeg(next.plotLon - items[i].plotLon);
        if (diff < minGapDeg && diff >= 0) {
          const push = (minGapDeg - diff) / 2;
          items[i].plotLon = normDeg(items[i].plotLon - push);
          next.plotLon = normDeg(next.plotLon + push);
        }
      }
    }
    const out = new Array(points.length);
    items.forEach((item) => {
      out[item.idx] = item.plotLon;
    });
    return out;
  }

  function renderBiWheel(cityData) {
    const svgSlot = document.getElementById('crt-wheel-svg-slot');
    const inspectSlot = document.getElementById('crt-wheel-inspect-slot');
    const dateTag = document.getElementById('crt-mandala-date-tag');

    if (dateTag) {
      dateTag.textContent = cityData.date_br || formatDateBR(cityData.iso_date);
    }
    if (!svgSlot) {
      return;
    }

    if (!cityData.houses_available || !Array.isArray(cityData.cusps) || cityData.cusps.length !== 12) {
      svgSlot.innerHTML =
        '<div class="empty-state-box">Mapa relocado indisponível para esta latitude polar extrema.</div>';
      if (inspectSlot) {
        inspectSlot.innerHTML =
          '<p>Cidades dentro do círculo polar não possuem divisão de casas Placidus para leitura angular.</p>';
      }
      return;
    }

    const cx = 190;
    const cy = 190;
    const cusps = cityData.cusps;
    const ascLon = cusps[0];
    const skyPoints = Array.isArray(cityData.sky_points) ? cityData.sky_points : [];
    const natalPoints = Array.isArray(cityData.natal_points) ? cityData.natal_points : [];
    const visibleHits = isSimulating
      ? cityData.angle_hits || []
      : cityData.included_angle_hits || [];

    const activeKey =
      selectedPlanetKey ||
      (visibleHits[0] ? visibleHits[0].planet_key : skyPoints[0] ? skyPoints[0].key : null);

    const activePlanet = skyPoints.find((p) => p.key === activeKey) || skyPoints[0] || null;
    const transitHouseNum = activePlanet
      ? houseForLon(activePlanet.longitude, cusps)
      : Number(cityData.goal_house || 10);

    let zodiacBand = '';
    for (let s = 0; s < 12; s += 1) {
      const sign = ZODIAC_RING[s];
      const startDeg = s * 30;
      const endDeg = (s + 1) * 30;
      const bandPath = wedgePath(cx, cy, startDeg, endDeg, 146, 174, ascLon);
      const labelPos = polar(cx, cy, 160, startDeg + 15, ascLon);
      zodiacBand += `<g><title>${sign.name} · ${sign.element}</title>`;
      zodiacBand += `<path d="${bandPath}" fill="${sign.fill}" stroke="#ffffff" stroke-width="1.3"/>`;
      zodiacBand += `<text x="${labelPos.x.toFixed(1)}" y="${labelPos.y.toFixed(1)}" text-anchor="middle" dominant-baseline="central" font-size="14" font-weight="600" fill="${sign.ink}">${sign.glyph}</text>`;
      zodiacBand += '</g>';
    }

    let wedges = '';
    let houseLines = '';
    for (let i = 0; i < 12; i += 1) {
      const hNum = i + 1;
      const startLon = cusps[i];
      const endLon = cusps[(i + 1) % 12];
      const isTransitHouse = transitHouseNum === hNum;
      const isGoalHouse = Number(cityData.goal_house) === hNum;

      if (isTransitHouse) {
        wedges += `<path d="${wedgePath(cx, cy, startLon, endLon, 52, 146, ascLon)}" fill="#cce5d9" fill-opacity="0.78"/>`;
      } else if (isGoalHouse) {
        wedges += `<path d="${wedgePath(cx, cy, startLon, endLon, 52, 146, ascLon)}" fill="#f6e6c2" fill-opacity="0.58"/>`;
      }

      const isAngle = hNum === 1 || hNum === 4 || hNum === 7 || hNum === 10;
      const pIn = polar(cx, cy, 52, startLon, ascLon);
      const pOut = polar(cx, cy, 146, startLon, ascLon);
      const numPos = polar(cx, cy, 63, midpointLon(startLon, endLon), ascLon);

      houseLines += `<line x1="${pIn.x.toFixed(1)}" y1="${pIn.y.toFixed(1)}" x2="${pOut.x.toFixed(1)}" y2="${pOut.y.toFixed(1)}" stroke="${isAngle ? '#183e33' : '#cad8d1'}" stroke-width="${isAngle ? 1.5 : 1}"/>`;
      houseLines += `<text x="${numPos.x.toFixed(1)}" y="${numPos.y.toFixed(1)}" text-anchor="middle" dominant-baseline="central" font-size="11.5" font-weight="${isTransitHouse || isGoalHouse ? '700' : '500'}" fill="${isTransitHouse ? '#183e33' : isGoalHouse ? '#82550b' : '#5e7870'}">${hNum}</text>`;
    }

    let angleLabels = '';
    const angles = cityData.angles || {};
    ['ASC', 'DSC', 'MC', 'IC'].forEach((aKey) => {
      if (angles[aKey] === undefined) {
        return;
      }
      const aLon = Number(angles[aKey]);
      const isGoal = aKey === cityData.goal_angle;
      const tIn = polar(cx, cy, 174, aLon, ascLon);
      const tOut = polar(cx, cy, 179, aLon, ascLon);
      const lPos = polar(cx, cy, 190, aLon, ascLon);
      angleLabels += `<line x1="${tIn.x.toFixed(1)}" y1="${tIn.y.toFixed(1)}" x2="${tOut.x.toFixed(1)}" y2="${tOut.y.toFixed(1)}" stroke="${isGoal ? '#b77b18' : '#183e33'}" stroke-width="${isGoal ? 2 : 1.4}"/>`;
      angleLabels += `<text x="${lPos.x.toFixed(1)}" y="${lPos.y.toFixed(1)}" text-anchor="middle" dominant-baseline="central" font-size="9.5" font-weight="700" fill="${isGoal ? '#82550b' : '#183e33'}">${aKey}</text>`;
    });

    let aspectLines = '';
    visibleHits.forEach((h) => {
      if (h.angle_lon === undefined || h.planet_lon === undefined) {
        return;
      }
      const isSel = h.planet_key === activeKey;
      const tp = polar(cx, cy, 125, h.planet_lon, ascLon);
      const ap = polar(cx, cy, 146, h.angle_lon, ascLon);
      const color =
        h.nature === 'tense' ? '#a8322a' : h.nature === 'portal' ? '#205c96' : '#1b6644';
      aspectLines += `<line x1="${tp.x.toFixed(1)}" y1="${tp.y.toFixed(1)}" x2="${ap.x.toFixed(1)}" y2="${ap.y.toFixed(1)}" stroke="${color}" stroke-width="${isSel ? 2.5 : 1.2}" stroke-opacity="${isSel ? 0.92 : 0.35}" stroke-dasharray="${h.nature === 'tense' ? '4 3' : 'none'}"/>`;
    });

    // Planetas natais (anel interno com círculos e símbolos maiores)
    const natalPlotLons = spreadPlotLongitudes(natalPoints, 13);
    let natalSvg = '';
    natalPoints.forEach((p, idx) => {
      const pos = polar(cx, cy, 90, natalPlotLons[idx], ascLon);
      const hNum = p.house_num || houseForLon(p.longitude, cusps);
      const hTopic = HOUSE_TOPICS[hNum] ? HOUSE_TOPICS[hNum].short : '';
      natalSvg += '<g>';
      natalSvg += `<title>${escapeHtml(p.name)} natal · Casa ${hNum}${hTopic ? ` (${escapeHtml(hTopic)})` : ''}</title>`;
      natalSvg += `<circle cx="${pos.x.toFixed(1)}" cy="${pos.y.toFixed(1)}" r="11.5" fill="#edf3ef" stroke="#183e33" stroke-width="1.2"/>`;
      natalSvg += `<text x="${pos.x.toFixed(1)}" y="${pos.y.toFixed(1)}" text-anchor="middle" dominant-baseline="central" font-size="14" font-weight="700" fill="#172e2b">${p.glyph}</text>`;
      natalSvg += '</g>';
    });

    // Planetas em trânsito (anel externo clicável, círculos e símbolos ampliados)
    const skyPlotLons = spreadPlotLongitudes(skyPoints, 14);
    let skySvg = '';
    skyPoints.forEach((p, idx) => {
      const pos = polar(cx, cy, 125, skyPlotLons[idx], ascLon);
      const isSel = p.key === activeKey;
      const hNum = houseForLon(p.longitude, cusps);
      const hTopic = HOUSE_TOPICS[hNum] ? HOUSE_TOPICS[hNum].short : '';
      skySvg += `<g class="wheel-transit-node" data-crt-planet="${escapeHtml(p.key)}" style="cursor:pointer" tabindex="0" role="button" aria-label="${escapeHtml(p.name)} na Casa ${hNum}">`;
      skySvg += `<title>${escapeHtml(p.name)} em trânsito · Casa ${hNum}${hTopic ? ` (${escapeHtml(hTopic)})` : ''}</title>`;
      skySvg += `<circle cx="${pos.x.toFixed(1)}" cy="${pos.y.toFixed(1)}" r="${isSel ? 16 : 13.5}" fill="${isSel ? '#b77b18' : '#fbf4e4'}" stroke="#b77b18" stroke-width="${isSel ? 2.2 : 1.3}"/>`;
      skySvg += `<text x="${pos.x.toFixed(1)}" y="${pos.y.toFixed(1)}" text-anchor="middle" dominant-baseline="central" font-size="${isSel ? 16.5 : 15}" font-weight="700" fill="${isSel ? '#ffffff' : '#7e5109'}">${p.glyph}</text>`;
      skySvg += '</g>';
    });

    const centerLine1 = `Casa ${transitHouseNum || cityData.goal_house}`;
    const centerLine2 = cityData.month_year || formatMonthYear(cityData.iso_date);

    svgSlot.innerHTML = `
      <svg class="biwheel-svg" viewBox="-14 -14 408 408" role="img" aria-label="Mapa relocado de ${escapeHtml(cityData.city_label)} em ${escapeHtml(cityData.date_br)}">
        <circle cx="${cx}" cy="${cy}" r="146" fill="#f7faf8" stroke="#c7d5cf" stroke-width="1.2"/>
        ${wedges}
        ${zodiacBand}
        <circle cx="${cx}" cy="${cy}" r="174" fill="none" stroke="#183e33" stroke-width="1.4"/>
        <circle cx="${cx}" cy="${cy}" r="146" fill="none" stroke="#ffffff" stroke-width="1.2"/>
        <circle cx="${cx}" cy="${cy}" r="108" fill="none" stroke="#c69a45" stroke-width="1.1" stroke-dasharray="3 3"/>
        <circle cx="${cx}" cy="${cy}" r="52" fill="#ffffff" stroke="#c7d5cf" stroke-width="1.2"/>
        ${houseLines}
        ${angleLabels}
        ${aspectLines}
        ${natalSvg}
        ${skySvg}
        <text x="${cx}" y="${cy - 6}" text-anchor="middle" font-family="Georgia, serif" font-size="12" font-weight="700" fill="#183e33">${escapeHtml(centerLine1)}</text>
        <text x="${cx}" y="${cy + 11}" text-anchor="middle" font-size="11.5" fill="#506a64">${escapeHtml(centerLine2)}</text>
      </svg>
    `;

    if (inspectSlot) {
      if (activePlanet) {
        const pMeta = PLANET_FRIENDLY[activePlanet.key];
        const hInfo = HOUSE_TOPICS[transitHouseNum];
        const friendlyTone = pMeta ? pMeta.clientTone : '';
        const areaText = hInfo
          ? `Ativa ${hInfo.area} em ${cityData.city_label}.`
          : `Atua sobre o mapa relocado de ${cityData.city_label}.`;
        inspectSlot.innerHTML = `
          <h4>Na mandala: ${escapeHtml(activePlanet.glyph)} ${escapeHtml(activePlanet.name)} na Casa ${transitHouseNum}${hInfo ? ` (${escapeHtml(hInfo.short)})` : ''}</h4>
          <p>${escapeHtml(friendlyTone)} ${escapeHtml(areaText)}</p>
        `;
      } else {
        inspectSlot.innerHTML =
          '<p>Toque em um planeta dourado na mandala para ver qual área ele movimenta neste destino.</p>';
      }
    }
  }

  function renderGuidanceBand(curated) {
    const band = document.getElementById('crt-guidance-band');
    if (!band || !curated) {
      return;
    }

    const natalDesc = curated.natal_note
      ? escapeHtml(curated.natal_note)
      : `<strong>Objetivo:</strong> ${escapeHtml(curated.goal_label)}. <strong>Horizonte:</strong> ${escapeHtml(curated.horizon_label)}.`;

    const linesHtml =
      Array.isArray(curated.natal_lines) && curated.natal_lines.length > 0
        ? `<div class="crt-guidance-lines-wrap">
            <span class="crt-guidance-lines-label">Linhas do seu mapa próximas a este destino:</span>
            <div class="crt-guidance-lines">${curated.natal_lines
              .map((line) => `<span class="rt-pill rt-pill-neutral">${escapeHtml(line)}</span>`)
              .join('')}</div>
          </div>`
        : '';

    const timingAudioHtml =
      curated.timing_audio && curated.timing_audio.stream_url
        ? `<div class="client-audio-note" data-client-audio-key="city:${escapeHtml(curated.location_id)}">
            <div class="client-audio-note-head">
              <span class="client-audio-note-label">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <path d="M3 12h2"></path><path d="M7 8v8"></path><path d="M11 4v16"></path><path d="M15 8v8"></path><path d="M19 10v4"></path>
                </svg>
                Áudio do astrólogo
              </span>
              <span class="client-audio-note-duration">${escapeHtml(curated.timing_audio.duration_label || '00:00')}</span>
            </div>
            <audio controls preload="metadata" src="${escapeHtml(curated.timing_audio.stream_url)}"></audio>
          </div>`
        : '';

    band.innerHTML = `
      <div class="crt-guidance-top">
        <h2>Orientação do astrólogo para ${escapeHtml(curated.city_label)}</h2>
        <span class="rt-pill rt-pill-accent rt-tabular">Referência da consulta: ${escapeHtml(curated.date_br)}</span>
      </div>
      <p class="crt-guidance-body">${escapeHtml(curated.timing_note || curated.verdict.client_summary)}</p>
      ${timingAudioHtml}
      <div class="crt-guidance-meta">
        <span>${natalDesc}</span>
      </div>
      ${linesHtml}
    `;
  }

  function renderDestTabs() {
    document.querySelectorAll('[data-crt-city-id]').forEach((btn) => {
      const isActive = btn.getAttribute('data-crt-city-id') === selectedCityId;
      btn.classList.toggle('is-active', isActive);
      btn.setAttribute('aria-selected', isActive ? 'true' : 'false');
    });
  }

  function renderTimelineAndControls(curated, currentData) {
    const titleEl = document.getElementById('crt-explorer-title');
    const stripEl = document.getElementById('crt-climate-strip');
    const markerEl = document.getElementById('crt-consult-marker');
    const resetBtn = document.getElementById('crt-btn-reset-consult');

    if (titleEl) {
      titleEl.textContent = `Explorar o céu em ${curated.city_label}`;
    }

    const currentOffsetRaw = diffDaysIso(currentData.iso_date, TODAY_ISO);
    const clampedOffset = Math.max(0, Math.min(MAX_DAYS, currentOffsetRaw));
    if (sliderEl) {
      sliderEl.value = String(clampedOffset);
    }
    if (dateInputEl) {
      dateInputEl.value = currentData.iso_date;
    }

    const consultOffsetRaw = diffDaysIso(curated.iso_date, TODAY_ISO);
    if (markerEl) {
      if (consultOffsetRaw >= 0 && consultOffsetRaw <= MAX_DAYS) {
        markerEl.style.left = `${((consultOffsetRaw / MAX_DAYS) * 100).toFixed(2)}%`;
        markerEl.hidden = false;
      } else {
        markerEl.hidden = true;
      }
    }

    const timeline = getTwoYearTimeline(curated);
    let closestIdx = 0;
    let closestDist = Infinity;
    let consultIdx = -1;
    let consultDist = Infinity;

    timeline.forEach((block, idx) => {
      const dCur = Math.abs(block.offset - clampedOffset);
      if (dCur < closestDist) {
        closestDist = dCur;
        closestIdx = idx;
      }
      if (consultOffsetRaw >= 0 && consultOffsetRaw <= MAX_DAYS) {
        const dCon = Math.abs(block.offset - consultOffsetRaw);
        if (dCon < consultDist) {
          consultDist = dCon;
          consultIdx = idx;
        }
      }
    });

    if (stripEl) {
      stripEl.innerHTML = timeline
        .map((block, idx) => {
          const isCur = idx === closestIdx;
          const isCon = idx === consultIdx;
          const label = isCon
            ? `${block.monthYear}: ${block.pillLabel} (mês da consulta)`
            : `${block.monthYear}: ${block.pillLabel}`;
          return `
            <button
              type="button"
              class="crt-climate-cell is-${escapeHtml(block.status)}${isCur ? ' is-current' : ''}${isCon ? ' is-consult' : ''}"
              data-crt-month-iso="${escapeHtml(block.iso)}"
              title="${escapeHtml(label)}"
              aria-label="${escapeHtml(label)}"
            ></button>
          `;
        })
        .join('');
    }

    const atConsult = currentData.iso_date === curated.iso_date;
    if (resetBtn) {
      resetBtn.hidden = atConsult;
      resetBtn.title = `Voltar à data da consulta (${curated.date_br})`;
    }
  }

  function renderVerdictAndAspects(currentData) {
    const statusCard = document.getElementById('crt-sky-status-card');
    const aspectsSlot = document.getElementById('crt-aspects-slot');

    if (statusCard && currentData.verdict) {
      statusCard.className = `crt-sky-status-card is-${currentData.verdict.status}`;
      statusCard.innerHTML = `
        <div class="crt-sky-status-top">
          <h4>${escapeHtml(currentData.verdict.client_headline)}</h4>
          <span class="rt-pill rt-pill-${escapeHtml(currentData.verdict.status)}">${escapeHtml(currentData.verdict.pill_label)}</span>
        </div>
        <p>${escapeHtml(currentData.verdict.client_summary)}</p>
      `;
    }

    if (!aspectsSlot) {
      return;
    }

    const hits = isSimulating
      ? (currentData.angle_hits || []).slice(0, 3)
      : (currentData.included_angle_hits || []).slice(0, 3);

    if (hits.length > 0) {
      aspectsSlot.hidden = false;
      aspectsSlot.innerHTML = `
        <h4 class="crt-reading-section-title">O que está em destaque em ${escapeHtml(currentData.month_year)}</h4>
        <ul class="crt-aspect-list">
          ${hits
            .map((h) => {
              const isSel = selectedPlanetKey === h.planet_key;
              const badge =
                h.nature === 'harmonic'
                  ? 'O que favorece'
                  : h.nature === 'tense'
                  ? 'Pede atenção'
                  : 'Ponto de virada';
              const natalNames = (h.natal_aspects || []).map((na) => na.natal_name);
              const natalNote =
                natalNames.length > 0
                  ? `<p class="crt-aspect-natal"><strong>No seu mapa natal:</strong> ativa diretamente ${escapeHtml(natalNames.join(', '))}.</p>`
                  : '';
              return `
                <li class="crt-aspect-row${isSel ? ' is-selected' : ''}" data-crt-focus-planet="${escapeHtml(h.planet_key)}">
                  <div class="crt-aspect-row-head">
                    <span class="crt-aspect-row-title">${escapeHtml(h.planet_glyph || '')} ${escapeHtml(h.client_title)}</span>
                    <span class="rt-pill rt-pill-${escapeHtml(h.nature)}">${escapeHtml(badge)}</span>
                  </div>
                  <p class="crt-aspect-row-body">${escapeHtml(h.client_summary)}</p>
                  ${natalNote}
                </li>
              `;
            })
            .join('')}
        </ul>
      `;
      return;
    }

    aspectsSlot.innerHTML = '';
    aspectsSlot.hidden = true;
  }

  function renderAll() {
    const curated = curatedById[selectedCityId];
    if (!curated) {
      return;
    }
    renderDestTabs();
    renderGuidanceBand(curated);
    renderTimelineAndControls(curated, activeCityData);
    renderBiWheel(activeCityData);
    renderVerdictAndAspects(activeCityData);
  }

  function previewScrubOffset(dayOffset) {
    const curated = curatedById[selectedCityId];
    if (!curated) {
      return;
    }
    const clamped = Math.max(0, Math.min(MAX_DAYS, Math.round(dayOffset)));
    const targetIso = addDaysIso(TODAY_ISO, clamped);

    activeCityData.iso_date = targetIso;
    activeCityData.date_br = formatDateBR(targetIso);
    activeCityData.month_year = formatMonthYear(targetIso);
    isSimulating = targetIso !== curated.iso_date;

    if (ephemerisTrack && Array.isArray(activeCityData.sky_points)) {
      const cusps = activeCityData.cusps || [];
      activeCityData.sky_points.forEach((p) => {
        const interp = interpolateLongitude(p.key, clamped);
        if (interp) {
          p.longitude = interp.longitude;
          p.retrograde = interp.retrograde;
          const hNum = houseForLon(interp.longitude, cusps);
          if (hNum) {
            p.house_num = hNum;
          }
        }
      });
    }

    renderTimelineAndControls(curated, activeCityData);
    renderBiWheel(activeCityData);
  }

  function scheduleSimulateDate(targetIso) {
    if (fetchTimer) {
      clearTimeout(fetchTimer);
    }
    fetchTimer = setTimeout(() => {
      simulateDate(selectedCityId, targetIso);
    }, 180);
  }

  async function simulateDate(locationId, targetIso) {
    const curated = curatedById[locationId];
    if (!curated) {
      return;
    }

    if (targetIso === curated.iso_date) {
      isSimulating = false;
      activeCityData = cloneCityData(curated);
      selectedPlanetKey = null;
      renderAll();
      return;
    }

    const cacheKey = `${locationId}::${targetIso}`;
    if (simCache[cacheKey]) {
      isSimulating = true;
      activeCityData = cloneCityData(simCache[cacheKey]);
      renderAll();
      return;
    }

    if (fetchController) {
      fetchController.abort();
    }
    fetchController = new AbortController();

    try {
      const params = new URLSearchParams({
        location_id: locationId,
        date: targetIso,
      });
      const response = await fetch(`${apiUrl}?${params.toString()}`, {
        headers: { Accept: 'application/json' },
        signal: fetchController.signal,
      });
      const payload = await response.json();
      if (!response.ok) {
        showToast(payload.error || 'Não foi possível simular esta data.');
        return;
      }
      simCache[cacheKey] = payload;
      if (locationId === selectedCityId) {
        isSimulating = true;
        activeCityData = cloneCityData(payload);
        renderAll();
      }
    } catch (err) {
      if (err && err.name === 'AbortError') {
        return;
      }
      showToast('Erro de rede ao simular a data.');
    }
  }

  function selectCity(locationId) {
    if (!curatedById[locationId]) {
      return;
    }
    selectedCityId = locationId;
    isSimulating = false;
    activeCityData = cloneCityData(curatedById[locationId]);
    selectedPlanetKey = null;
    renderAll();
  }

  document.addEventListener('click', (event) => {
    const cityBtn = event.target.closest('[data-crt-city-id]');
    if (cityBtn) {
      selectCity(cityBtn.getAttribute('data-crt-city-id'));
      return;
    }

    const monthBtn = event.target.closest('[data-crt-month-iso]');
    if (monthBtn) {
      const targetIso = monthBtn.getAttribute('data-crt-month-iso');
      if (targetIso) {
        previewScrubOffset(diffDaysIso(targetIso, TODAY_ISO));
        simulateDate(selectedCityId, targetIso);
      }
      return;
    }

    if (event.target.closest('#crt-btn-prev-month')) {
      const curOff = diffDaysIso(activeCityData.iso_date, TODAY_ISO);
      const nextOff = Math.max(0, Math.min(MAX_DAYS, curOff - 30));
      const nextIso = addDaysIso(TODAY_ISO, nextOff);
      previewScrubOffset(nextOff);
      simulateDate(selectedCityId, nextIso);
      return;
    }

    if (event.target.closest('#crt-btn-next-month')) {
      const curOff = diffDaysIso(activeCityData.iso_date, TODAY_ISO);
      const nextOff = Math.max(0, Math.min(MAX_DAYS, curOff + 30));
      const nextIso = addDaysIso(TODAY_ISO, nextOff);
      previewScrubOffset(nextOff);
      simulateDate(selectedCityId, nextIso);
      return;
    }

    if (event.target.closest('#crt-btn-today')) {
      previewScrubOffset(0);
      simulateDate(selectedCityId, TODAY_ISO);
      return;
    }

    if (event.target.closest('#crt-btn-reset-consult')) {
      const curated = curatedById[selectedCityId];
      if (curated) {
        simulateDate(selectedCityId, curated.iso_date);
        showToast('Voltamos para a data da consulta.');
      }
      return;
    }

    const planetNode = event.target.closest('[data-crt-planet]');
    if (planetNode) {
      selectedPlanetKey = planetNode.getAttribute('data-crt-planet');
      renderBiWheel(activeCityData);
      renderVerdictAndAspects(activeCityData);
      return;
    }

    const aspectRow = event.target.closest('[data-crt-focus-planet]');
    if (aspectRow) {
      selectedPlanetKey = aspectRow.getAttribute('data-crt-focus-planet');
      renderBiWheel(activeCityData);
      renderVerdictAndAspects(activeCityData);
    }
  });

  if (sliderEl) {
    sliderEl.addEventListener('input', () => {
      const off = Number(sliderEl.value);
      previewScrubOffset(off);
      scheduleSimulateDate(addDaysIso(TODAY_ISO, off));
    });
  }

  if (dateInputEl) {
    dateInputEl.addEventListener('change', () => {
      if (!dateInputEl.value) {
        return;
      }
      const off = diffDaysIso(dateInputEl.value, TODAY_ISO);
      const clamped = Math.max(0, Math.min(MAX_DAYS, off));
      const clampedIso = addDaysIso(TODAY_ISO, clamped);
      previewScrubOffset(clamped);
      simulateDate(selectedCityId, clampedIso);
    });
  }

  window.addEventListener('hashchange', () => {
    const hashId = window.location.hash.replace('#', '');
    if (curatedById[hashId] && hashId !== selectedCityId) {
      selectCity(hashId);
    }
  });

  renderAll();
})();
