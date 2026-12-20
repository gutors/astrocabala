(function () {
  'use strict';

  const dataEl = document.getElementById('astro-map-data');
  const mapEl = document.getElementById('astro-leaflet-map');
  if (!dataEl || !mapEl || typeof window.L === 'undefined') {
    return;
  }

  const mapData = JSON.parse(dataEl.textContent);
  const isClientMode = mapData.mode === 'client';
  const apiUrls = mapData.api_urls || {
    inspect: '/api/mapas/' + mapData.chart_id + '/astrocartografia/inspecionar',
    radar: '/api/mapas/' + mapData.chart_id + '/astrocartografia/radar',
    cities: '/api/astrocartografia/cidades',
    search: '/localidades',
    geometry: '/api/mapas/geometria/world',
  };
  const goalsById = {};
  for (const g of mapData.goals || []) {
    goalsById[g.id] = g;
  }

  const WORLD_OFFSETS = [-720, -360, 0, 360, 720];

  const GLYPHS = {
    sun: '\u2609',
    moon: '\u263D',
    mercury: '\u263F',
    venus: '\u2640\uFE0E',
    mars: '\u2642\uFE0E',
    jupiter: '\u2643',
    saturn: '\u2644',
    uranus: '\u2645',
    neptune: '\u2646',
    pluto: '\u2647',
    north_node: '\u260A',
    south_node: '\u260B',
  };

  function renderGlyphHtml(body, fallback) {
    const svg = mapData.body_glyph_svgs && mapData.body_glyph_svgs[body];
    if (svg) {
      return svg;
    }
    const text = GLYPHS[body] || fallback || '';
    return text ? escapeHtml(text) : '';
  }

  const state = {
    baseMode: 'tiles',
    activeAngles: new Set(['MC', 'IC', 'ASC', 'DSC']),
    activeBodies: new Set(mapData.bodies || []),
    activeGoalId: null,
    activeHorizon: 'moradia',
    allowedLineKeys: null,
    offlineGeometryLoaded: false,
    offlineGeometryLoading: false,
    tileErrorCount: 0,
    cityRequestSerial: 0,
    inspectSerial: 0,
    radarSerial: 0,
    radarScope: {
      type: 'initial',
      region: mapData.region || 'south_america',
      country: mapData.country || '',
    },
    lastInspect: null,
    lastInspectTarget: null,
    paranOrb: 2,
    selectedParanKey: null,
    relocatedIds: new Set((mapData.relocated_points || []).map((item) => item.id)),
    savedPlaces: Array.isArray(mapData.saved_places) ? mapData.saved_places.slice() : [],
  };

  function isLineVisible(body, angle) {
    if (state.allowedLineKeys !== null) {
      return state.allowedLineKeys.has(body + ':' + angle);
    }
    return state.activeBodies.has(body) && state.activeAngles.has(angle);
  }

  const map = window.L.map(mapEl, {
    center: [-15, -52],
    zoom: 4,
    minZoom: 2,
    maxZoom: 13,
    worldCopyJump: true,
    maxBounds: [
      [-82, -100000],
      [82, 100000],
    ],
    maxBoundsViscosity: 1.0,
    preferCanvas: true,
  });

  const tileLayer = window.L.tileLayer(
    'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
    {
      maxZoom: 19,
      className: 'astro-osm-tiles',
      attribution: '&copy; OpenStreetMap contributors',
    }
  );

  const offlineVectorGroup = window.L.layerGroup();
  const linesGroup = window.L.layerGroup().addTo(map);
  const paranBandGroup = window.L.layerGroup().addTo(map);
  const zenithsGroup = window.L.layerGroup().addTo(map);
  const paransGroup = window.L.layerGroup().addTo(map);
  const lineLabelsGroup = window.L.layerGroup().addTo(map);
  const citiesGroup = window.L.layerGroup().addTo(map);
  const specialMarkersGroup = window.L.layerGroup().addTo(map);
  const clickPinGroup = window.L.layerGroup().addTo(map);

  const statusLodEl = document.getElementById('astro-map-lod');
  const statusBaseEl = document.getElementById('astro-map-base-status');
  const inspectorTitleEl = document.getElementById('astro-inspector-title');
  const inspectorMetaEl = document.getElementById('astro-inspector-meta');
  const inspectorInfoBtnEl = document.getElementById('astro-inspector-info-btn');
  const inspectorReadingEl = document.getElementById('astro-inspector-reading');
  const inspectorListHeadEl = document.getElementById('astro-inspector-list-head');
  const inspectorListHintEl = document.getElementById('astro-inspector-list-hint');
  const inspectorListEl = document.getElementById('astro-inspector-list');
  const inspectorCrossingsEl = document.getElementById('astro-inspector-crossings');
  const inspectorActionsEl = document.getElementById('astro-inspector-actions');
  const radarHeadingEl = document.getElementById('astro-radar-heading');
  const radarLocationEl = document.getElementById('astro-radar-location');
  const radarModeNoteEl = document.getElementById('astro-radar-mode-note');
  const radarColDistanceEl = document.getElementById('astro-radar-col-distance');
  const radarTableWrapEl = document.getElementById('astro-radar-table-wrap');
  const radarBodyEl = document.getElementById('astro-radar-body');
  const radarNoteEl = document.getElementById('astro-radar-note');
  const radarEmptyEl = document.getElementById('astro-radar-empty');

  function escapeHtml(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function normalizeLon(lon) {
    return ((((lon + 180) % 360) + 360) % 360) - 180;
  }

  function unwrapLinePoints(points) {
    if (!points || points.length < 2) {
      return [];
    }
    const unwrapped = [];
    let shift = 0;
    let prevRawLon = null;
    for (const pt of points) {
      const lat = pt[0];
      const rawLon = pt[1];
      if (prevRawLon !== null) {
        const diff = rawLon - prevRawLon;
        if (diff > 180) {
          shift -= 360;
        } else if (diff < -180) {
          shift += 360;
        }
      }
      prevRawLon = rawLon;
      unwrapped.push([lat, rawLon + shift]);
    }
    return unwrapped;
  }

  function fitRegion(regionKey) {
    if (regionKey === 'world') {
      map.setView([15, 0], 2);
      return;
    }
    const info = mapData.regions && mapData.regions[regionKey];
    if (!info || !info.bbox) {
      return;
    }
    const [lonMin, lonMax, latMin, latMax] = info.bbox;
    map.fitBounds(
      [
        [latMin, lonMin],
        [latMax, lonMax],
      ],
      { padding: [16, 16] }
    );
  }

  function setBaseMode(mode) {
    state.baseMode = mode;
    const btnTiles = document.getElementById('astro-base-tiles');
    const btnOffline = document.getElementById('astro-base-offline');
    if (btnTiles) {
      btnTiles.classList.toggle('is-active', mode === 'tiles');
    }
    if (btnOffline) {
      btnOffline.classList.toggle('is-active', mode === 'offline');
    }

    if (mode === 'tiles') {
      if (map.hasLayer(offlineVectorGroup)) {
        map.removeLayer(offlineVectorGroup);
      }
      if (!map.hasLayer(tileLayer)) {
        tileLayer.addTo(map);
      }
      if (statusBaseEl) {
        statusBaseEl.textContent = 'Mapa detalhado (OpenStreetMap)';
      }
    } else {
      if (map.hasLayer(tileLayer)) {
        map.removeLayer(tileLayer);
      }
      ensureOfflineGeometry();
      if (!map.hasLayer(offlineVectorGroup)) {
        offlineVectorGroup.addTo(map);
      }
      if (statusBaseEl) {
        statusBaseEl.textContent = 'Mapa vetorial 100% offline (Natural Earth 50m)';
      }
    }
  }

  async function ensureOfflineGeometry() {
    if (state.offlineGeometryLoaded || state.offlineGeometryLoading) {
      return;
    }
    state.offlineGeometryLoading = true;
    try {
      const response = await fetch(apiUrls.geometry);
      if (!response.ok) {
        return;
      }
      const data = await response.json();
      const offsets = WORLD_OFFSETS;
      const features = [];
      for (const feature of data.features || []) {
        for (const polygon of feature.polygons || []) {
          for (const offset of offsets) {
            const latlngs = polygon.map((coord) => [coord[1], coord[0] + offset]);
            features.push(latlngs);
          }
        }
      }
      window.L.polygon(features, {
        color: '#9ab0a6',
        weight: 0.9,
        fillColor: '#f7f5ec',
        fillOpacity: 1,
        interactive: false,
      }).addTo(offlineVectorGroup);
      state.offlineGeometryLoaded = true;
    } finally {
      state.offlineGeometryLoading = false;
    }
  }

  tileLayer.on('tileerror', () => {
    state.tileErrorCount += 1;
    if (state.tileErrorCount >= 6 && state.baseMode === 'tiles') {
      setBaseMode('offline');
      if (statusBaseEl) {
        statusBaseEl.textContent = 'Sem acesso aos tiles — alternado automaticamente para vetorial offline';
      }
    }
  });

  function renderLines() {
    linesGroup.clearLayers();
    const offsets = WORLD_OFFSETS;

    for (const line of mapData.lines || []) {
      if (!isLineVisible(line.body, line.angle)) {
        continue;
      }
      const unwrapped = unwrapLinePoints(line.points);
      if (unwrapped.length < 2) {
        continue;
      }
      const tooltipHtml = isClientMode
        ? '<strong>' + escapeHtml(line.human_label || line.label) + '</strong>'
        : '<strong>' +
          escapeHtml(line.label) +
          '</strong> · ' +
          escapeHtml(line.angle_label) +
          ' (' +
          escapeHtml(line.profile_label || '') +
          ')';
      for (const offset of offsets) {
        const latlngs = unwrapped.map((pt) => [pt[0], pt[1] + offset]);
        const polyline = window.L.polyline(latlngs, {
          color: line.color,
          weight: Math.max(1.8, line.width * 1.25),
          dashArray: line.dash || null,
          opacity: 0.9,
          interactive: true,
        });
        polyline.bindTooltip(tooltipHtml, { sticky: true });
        polyline.on('mouseover', () => {
          polyline.setStyle({ weight: 4, opacity: 1 });
        });
        polyline.on('mouseout', () => {
          polyline.setStyle({ weight: Math.max(1.8, line.width * 1.25), opacity: 0.9 });
        });
        polyline.addTo(linesGroup);
      }
    }

    renderZeniths();
    renderLineLabels();
  }

  function renderZeniths() {
    zenithsGroup.clearLayers();
    const offsets = WORLD_OFFSETS;
    for (const zenith of mapData.zeniths || []) {
      if (!isLineVisible(zenith.body, 'MC')) {
        continue;
      }
      const glyphHtml = renderGlyphHtml(zenith.body, '\u25CE');
      const color = zenith.color || '#245c4a';
      for (const offset of offsets) {
        const latlng = [zenith.latitude, zenith.longitude + offset];
        const icon = window.L.divIcon({
          className: '',
          html:
            '<span class="astro-zenith-pin" style="color:' +
            escapeHtml(color) +
            '" title="' +
            escapeHtml(zenith.label) +
            '">' +
            glyphHtml +
            '</span>',
          iconSize: [24, 24],
          iconAnchor: [12, 12],
        });
        const marker = window.L.marker(latlng, { icon: icon, zIndexOffset: 250 });
        marker.bindTooltip(
          '<strong>' +
            escapeHtml(zenith.label) +
            '</strong> · pico da linha MC (' +
            Number(zenith.latitude).toFixed(2) +
            '°, ' +
            Number(zenith.longitude).toFixed(2) +
            '°)'
        );
        marker.on('click', (ev) => {
          window.L.DomEvent.stopPropagation(ev);
          inspectPoint(zenith.latitude, zenith.longitude, null, zenith.label, {
            updateRadar: true,
          });
        });
        marker.addTo(zenithsGroup);
      }
    }
  }

  function renderLineLabels() {
    lineLabelsGroup.clearLayers();
    const bounds = map.getBounds();
    const south = bounds.getSouth();
    const north = bounds.getNorth();
    const west = bounds.getWest();
    const east = bounds.getEast();
    const offsets = WORLD_OFFSETS;

    let idx = 0;
    for (const line of mapData.lines || []) {
      idx += 1;
      if (!isLineVisible(line.body, line.angle)) {
        continue;
      }
      for (const offset of offsets) {
        const inside = [];
        for (const pt of line.points || []) {
          const lat = pt[0];
          const lon = pt[1] + offset;
          if (lat >= south && lat <= north && lon >= west && lon <= east) {
            inside.push([lat, lon]);
          }
        }
        if (inside.length === 0) {
          continue;
        }
        const pickIndex = Math.min(
          inside.length - 1,
          Math.max(0, Math.floor((inside.length * ((idx % 5) + 2)) / 8))
        );
        const chosen = inside[pickIndex];
        const glyphHtml = renderGlyphHtml(line.body, '');
        const badgeHtml = isClientMode
          ? (glyphHtml ? glyphHtml + '<span aria-hidden="true">·</span>' : '') +
            '<span>' +
            escapeHtml((line.body_label || line.body) + ' · ' + line.angle) +
            '</span>'
          : (glyphHtml ? glyphHtml + ' ' : '') + '<span>' + escapeHtml(line.angle) + '</span>';
        const icon = window.L.divIcon({
          className: '',
          html:
            '<span class="astro-line-badge" style="color:' +
            escapeHtml(line.color) +
            '">' +
            badgeHtml +
            '</span>',
          iconSize: null,
        });
        window.L.marker(chosen, { icon: icon, interactive: false }).addTo(lineLabelsGroup);
      }
    }
  }

  function renderSpecialMarkers() {
    specialMarkersGroup.clearLayers();
    const offsets = WORLD_OFFSETS;

    if (mapData.birth_point) {
      const bp = mapData.birth_point;
      for (const offset of offsets) {
        const latlng = [bp.latitude, bp.longitude + offset];
        const marker = window.L.circleMarker(latlng, {
          radius: 6,
          color: '#ffffff',
          weight: 2,
          fillColor: '#183e33',
          fillOpacity: 1,
        });
        marker.bindTooltip('Nascimento: ' + escapeHtml(bp.name));
        marker.on('click', (ev) => {
          window.L.DomEvent.stopPropagation(ev);
          inspectPoint(bp.latitude, bp.longitude, null, bp.name + ' (Nascimento)', {
            updateRadar: true,
          });
        });
        marker.addTo(specialMarkersGroup);

        const labelIcon = window.L.divIcon({
          className: '',
          html: '<span class="astro-city-label is-natal">' + escapeHtml(bp.name) + '</span>',
          iconAnchor: [-8, 6],
        });
        window.L.marker(latlng, { icon: labelIcon, interactive: false }).addTo(specialMarkersGroup);
      }
    }

    for (const rel of mapData.relocated_points || []) {
      for (const offset of offsets) {
        const latlng = [rel.latitude, rel.longitude + offset];
        const marker = window.L.circleMarker(latlng, {
          radius: 6,
          color: '#ffffff',
          weight: 2,
          fillColor: '#b77b18',
          fillOpacity: 1,
        });
        marker.bindTooltip('Relocada: ' + escapeHtml(rel.name));
        marker.on('click', (ev) => {
          window.L.DomEvent.stopPropagation(ev);
          inspectPoint(rel.latitude, rel.longitude, rel.id, rel.name, {
            updateRadar: true,
          });
        });
        marker.addTo(specialMarkersGroup);

        const labelIcon = window.L.divIcon({
          className: '',
          html: '<span class="astro-city-label is-relocated">' + escapeHtml(rel.name) + '</span>',
          iconAnchor: [-8, 6],
        });
        window.L.marker(latlng, { icon: labelIcon, interactive: false }).addTo(specialMarkersGroup);
      }
    }
  }

  function formatLatPt(lat, digits) {
    const d = digits === undefined ? 1 : digits;
    return Number(Math.abs(lat)).toFixed(d).replace('.', ',') + '°\u00A0' + (lat >= 0 ? 'N' : 'S');
  }

  function formatLonPt(lon, digits) {
    const d = digits === undefined ? 1 : digits;
    return Number(Math.abs(lon)).toFixed(d).replace('.', ',') + '°\u00A0' + (lon >= 0 ? 'L' : 'O');
  }

  function paranKey(item) {
    return [
      item.body_a,
      item.angle_a,
      item.body_b,
      item.angle_b,
      Number(item.latitude).toFixed(3),
      Number(item.longitude).toFixed(3),
    ].join('|');
  }

  function bodyColorFor(body) {
    return (mapData.body_colors && mapData.body_colors[body]) || '#245c4a';
  }

  function paranDiamondHtml(item, extraClass) {
    const style =
      'background:linear-gradient(135deg,' +
      bodyColorFor(item.body_a) +
      ' 50%,' +
      bodyColorFor(item.body_b) +
      ' 50%)';
    return (
      '<span class="astro-paran-diamond' +
      (extraClass ? ' ' + extraClass : '') +
      '" style="' +
      escapeHtml(style) +
      '"></span>'
    );
  }

  function getActiveCrossings(payload) {
    if (!payload) {
      return [];
    }
    const raw = payload.crossings || [];
    if (isClientMode) {
      if (!state.activeGoalId) {
        return raw.slice();
      }
      const matched = raw.filter(
        (item) =>
          isLineVisible(item.body_a, item.angle_a) || isLineVisible(item.body_b, item.angle_b)
      );
      matched.sort((a, b) => {
        const bothA =
          isLineVisible(a.body_a, a.angle_a) && isLineVisible(a.body_b, a.angle_b) ? 0 : 1;
        const bothB =
          isLineVisible(b.body_a, b.angle_a) && isLineVisible(b.body_b, b.angle_b) ? 0 : 1;
        if (bothA !== bothB) {
          return bothA - bothB;
        }
        return Number(a.lat_diff_deg) - Number(b.lat_diff_deg);
      });
      return matched;
    }
    return raw.filter(
      (item) =>
        Number(item.lat_diff_deg) <= state.paranOrb + 1e-6 &&
        isLineVisible(item.body_a, item.angle_a) &&
        isLineVisible(item.body_b, item.angle_b)
    );
  }

  function clearParansOnMap() {
    paranBandGroup.clearLayers();
    paransGroup.clearLayers();
  }

  function renderParansOnMap(payload, activeCrossings, placeLabel) {
    clearParansOnMap();
    if (!payload || !activeCrossings || activeCrossings.length === 0) {
      return;
    }

    const lat = Number(payload.latitude);
    const orb = isClientMode ? Number(payload.paran_orb || 2) : state.paranOrb;
    const southEdge = Math.max(-85, lat - orb);
    const northEdge = Math.min(85, lat + orb);

    window.L.rectangle(
      [
        [southEdge, -1080],
        [northEdge, 1080],
      ],
      {
        stroke: false,
        fillColor: '#183e33',
        fillOpacity: 0.08,
        interactive: false,
      }
    ).addTo(paranBandGroup);

    for (const edge of [southEdge, northEdge]) {
      window.L.polyline(
        [
          [edge, -1080],
          [edge, 1080],
        ],
        {
          color: '#183e33',
          weight: 0.8,
          opacity: 0.32,
          interactive: false,
        }
      ).addTo(paranBandGroup);
    }

    window.L.polyline(
      [
        [lat, -1080],
        [lat, 1080],
      ],
      {
        color: '#172e2b',
        weight: 1.5,
        dashArray: '6,5',
        opacity: 0.82,
        interactive: false,
      }
    ).addTo(paranBandGroup);

    const bounds = map.getBounds();
    const west = bounds.getWest();
    const east = bounds.getEast();
    const labelLon = west + (east - west) * 0.02;
    const bandLabelText = isClientMode
      ? (placeLabel || formatLatPt(lat)) + ' · faixa de influência'
      : formatLatPt(lat) + ' · ±' + orb + '°';
    const bandLabelIcon = window.L.divIcon({
      className: '',
      html: '<span class="astro-paran-band-label">' + escapeHtml(bandLabelText) + '</span>',
      iconSize: null,
      iconAnchor: [0, 22],
    });
    window.L.marker([lat, labelLon], {
      icon: bandLabelIcon,
      interactive: false,
      zIndexOffset: 650,
    }).addTo(paranBandGroup);

    const itemsToDraw = isClientMode ? activeCrossings.slice(0, 5) : activeCrossings.slice(0, 8);
    for (const item of itemsToDraw) {
      const key = paranKey(item);
      const isSelected = state.selectedParanKey === key;
      const tooltipHtml = isClientMode
        ? '<strong>' +
          escapeHtml(item.human_label || item.label) +
          '</strong><br>Influência de fundo em ' +
          formatLatPt(item.latitude)
        : '<strong>' +
          escapeHtml(item.label) +
          '</strong> · ' +
          formatLatPt(item.latitude, 2) +
          ' (Δ ' +
          Number(item.lat_diff_km).toFixed(0) +
          ' km)';

      for (const offset of WORLD_OFFSETS) {
        const icon = window.L.divIcon({
          className: '',
          html:
            '<span class="astro-paran-pin-wrap">' +
            paranDiamondHtml(item, isSelected ? 'is-active' : '') +
            '</span>',
          iconSize: [22, 22],
          iconAnchor: [11, 11],
        });
        const marker = window.L.marker([item.latitude, item.longitude + offset], {
          icon: icon,
          zIndexOffset: isSelected ? 800 : 320,
        });
        marker.bindTooltip(tooltipHtml, { direction: 'top', offset: [0, -8] });
        marker.on('click', (ev) => {
          window.L.DomEvent.stopPropagation(ev);
          state.selectedParanKey = state.selectedParanKey === key ? null : key;
          renderCrossingsSection(payload, placeLabel);
        });
        marker.addTo(paransGroup);
      }
    }
  }

  function renderCrossingsSection(payload, placeLabel) {
    const activeCrossings = getActiveCrossings(payload);
    if (
      state.selectedParanKey &&
      !activeCrossings.some((item) => paranKey(item) === state.selectedParanKey)
    ) {
      state.selectedParanKey = null;
    }

    renderParansOnMap(payload, activeCrossings, placeLabel);

    if (!inspectorCrossingsEl) {
      return;
    }

    if (isClientMode) {
      const shown = activeCrossings.slice(0, 5);
      const orb = Number(payload.paran_orb || 2);
      const lat = Number(payload.latitude);
      let clientParansHtml = '';

      const chevronSvg =
        '<svg class="astro-crossing-chevron" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
        '<polyline points="6 9 12 15 18 9"></polyline>' +
        '</svg>';

      if (shown.length > 0) {
        clientParansHtml =
          '<div class="astro-crossings-box is-client">' +
          '<div class="astro-crossings-header">' +
          '<h4>Influências de fundo nesta faixa</h4>' +
          '</div>' +
          '<p class="astro-crossings-hint">' +
          'Toque em um item abaixo para ler a interpretação.' +
          '</p>' +
          shown
            .map((item) => {
              const key = paranKey(item);
              const isSelected = state.selectedParanKey === key;
              const diffKm = Math.round(Number(item.lat_diff_km || 0));
              const direction = Number(item.latitude) >= lat ? 'norte' : 'sul';
              const whereText =
                diffKm < 40
                  ? 'Passa praticamente sobre este lugar'
                  : 'A cerca de ' + diffKm + ' km ao ' + direction;
              return (
                '<button type="button" class="astro-crossing-item' +
                (isSelected ? ' is-active' : '') +
                '" data-paran-key="' +
                escapeHtml(key) +
                '" aria-expanded="' +
                (isSelected ? 'true' : 'false') +
                '">' +
                '<div class="astro-crossing-head">' +
                '<span class="astro-crossing-title">' +
                paranDiamondHtml(item, '') +
                '<span>' +
                escapeHtml(item.human_label || item.label) +
                '</span>' +
                '</span>' +
                chevronSvg +
                '</div>' +
                (isSelected
                  ? '<div class="astro-crossing-body">' +
                    '<p>' +
                    escapeHtml(item.human_summary || item.interpretation || '') +
                    '</p>' +
                    '<span class="astro-crossing-where">' +
                    escapeHtml(whereText) +
                    '</span>' +
                    '</div>'
                  : '') +
                '</button>'
              );
            })
            .join('') +
          (activeCrossings.length > 5
            ? '<p class="astro-crossings-hint">Mais ' +
              (activeCrossings.length - 5) +
              ' com efeito mais sutil nesta faixa.</p>'
            : '') +
          '</div>';
      }

      inspectorCrossingsEl.innerHTML = clientParansHtml;
    } else {
      const chevronSvg =
        '<svg class="astro-crossing-chevron" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
        '<polyline points="6 9 12 15 18 9"></polyline>' +
        '</svg>';
      const orbButtonsHtml =
        '<div class="astro-paran-orb-group" role="group" aria-label="Orbe de latitude dos parans">' +
        [1, 2]
          .map(
            (val) =>
              '<button type="button" class="astro-paran-orb-btn' +
              (state.paranOrb === val ? ' is-active' : '') +
              '" data-paran-orb="' +
              val +
              '">±' +
              val +
              '°</button>'
          )
          .join('') +
        '</div>';

      const shown = activeCrossings.slice(0, 8);
      const listHtml =
        shown.length === 0
          ? '<p class="astro-crossings-hint">Nenhum paran ativo dentro de ±' +
            state.paranOrb +
            '° desta latitude.</p>'
          : '<p class="astro-crossings-hint">' +
            'Faixa de ' +
            formatLatPt(payload.latitude) +
            ' (±' +
            state.paranOrb +
            '°) · clique em um paran para expandir a leitura:' +
            '</p>' +
            shown
              .map((item) => {
                const key = paranKey(item);
                const isSelected = state.selectedParanKey === key;
                return (
                  '<button type="button" class="astro-crossing-item' +
                  (isSelected ? ' is-active' : '') +
                  '" data-paran-key="' +
                  escapeHtml(key) +
                  '" aria-expanded="' +
                  (isSelected ? 'true' : 'false') +
                  '">' +
                  '<div class="astro-crossing-head">' +
                  '<span class="astro-crossing-title">' +
                  paranDiamondHtml(item, '') +
                  '<span>' +
                  escapeHtml(item.label) +
                  '</span>' +
                  '</span>' +
                  '<span class="astro-crossing-right">' +
                  '<span class="astro-crossing-meta">' +
                  formatLatPt(item.latitude) +
                  ' · Δ ' +
                  Number(item.lat_diff_km).toFixed(0) +
                  ' km</span>' +
                  chevronSvg +
                  '</span>' +
                  '</div>' +
                  (isSelected
                    ? '<div class="astro-crossing-body">' +
                      '<p>' +
                      escapeHtml(item.interpretation || '') +
                      '</p>' +
                      '<span class="astro-crossing-where">Cruzamento em ' +
                      formatLatPt(item.latitude, 2) +
                      ', ' +
                      formatLonPt(item.longitude, 2) +
                      '</span>' +
                      '</div>'
                    : '') +
                  '</button>'
                );
              })
              .join('');

      inspectorCrossingsEl.innerHTML =
        '<div class="astro-crossings-box">' +
        '<div class="astro-crossings-header">' +
        '<h4>Cruzamentos na mesma latitude (Parans)</h4>' +
        orbButtonsHtml +
        '</div>' +
        listHtml +
        '</div>';

      inspectorCrossingsEl.querySelectorAll('[data-paran-orb]').forEach((btn) => {
        btn.addEventListener('click', () => {
          const nextOrb = Number(btn.getAttribute('data-paran-orb'));
          if (nextOrb === 1 || nextOrb === 2) {
            state.paranOrb = nextOrb;
            renderCrossingsSection(payload, placeLabel);
          }
        });
      });
    }

    inspectorCrossingsEl.querySelectorAll('[data-paran-key]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const key = btn.getAttribute('data-paran-key');
        state.selectedParanKey = state.selectedParanKey === key ? null : key;
        renderCrossingsSection(payload, placeLabel);
      });
    });
  }

  function showClickPin(lat, lon) {
    clickPinGroup.clearLayers();
    const offsets = WORLD_OFFSETS;
    for (const offset of offsets) {
      window.L.circleMarker([lat, lon + offset], {
        radius: 6,
        color: '#ffffff',
        weight: 2,
        fillColor: '#b8322a',
        fillOpacity: 1,
        interactive: false,
      }).addTo(clickPinGroup);
      window.L.circleMarker([lat, lon + offset], {
        radius: 12,
        color: '#b8322a',
        weight: 1.2,
        fillOpacity: 0.12,
        interactive: false,
      }).addTo(clickPinGroup);
    }
  }

  function buildAddRelocatedUrl(locationId) {
    const params = new URLSearchParams();
    params.set('filter_applied', '1');
    params.set('method', mapData.method);
    params.set('region', mapData.region);
    params.set('radius_km', String(mapData.radius_km));
    if (mapData.country) {
      params.set('country', mapData.country);
    }
    for (const body of mapData.bodies || []) {
      params.append('bodies', body);
    }
    for (const relId of state.relocatedIds) {
      params.append('relocated_location_ids', relId);
    }
    params.set('add_relocated_id', locationId);
    return '/mapas/' + mapData.chart_id + '/astrocartografia?' + params.toString();
  }

  function renderReadingCards(selectedLine, activeZeniths) {
    if (!inspectorReadingEl) {
      return;
    }
    const cards = [];

    if (!isClientMode) {
      for (const z of activeZeniths || []) {
        const interp = z.interpretation || {};
        const glyphHtml = renderGlyphHtml(z.body, '\u25CE');
        cards.push(
          '<div class="astro-reading-card is-zenith">' +
            '<h4>' +
            glyphHtml +
            ' <span>' +
            escapeHtml(interp.title || z.label) +
            ' · ' +
            Number(z.distance_km).toFixed(0) +
            ' km</span></h4>' +
            '<span class="astro-reading-intensity">' +
            escapeHtml(interp.intensity || 'Zênite próximo') +
            '</span>' +
            '<p>' +
            escapeHtml(interp.summary || '') +
            '</p>' +
            '</div>'
        );
      }
    }

    if (selectedLine && selectedLine.interpretation) {
      const interp = selectedLine.interpretation;
      const glyphHtml = renderGlyphHtml(selectedLine.body, '');
      const profileId = interp.profile || 'fluxo';
      const profileLabel = interp.profile_label || 'Lazer';
      const cardTitleHtml = isClientMode
        ? (glyphHtml ? glyphHtml + ' ' : '') +
          '<span>' +
          escapeHtml(interp.human_title || selectedLine.line_label) +
          '</span>'
        : (glyphHtml ? glyphHtml + ' ' : '') +
          '<span>' +
          escapeHtml(
            (interp.title || selectedLine.line_label) +
              ' · ' +
              Number(selectedLine.distance_km).toFixed(1) +
              ' km'
          ) +
          '</span>';

      const profilePillHtml = isClientMode
        ? ''
        : '<span class="profile-pill is-' +
          escapeHtml(profileId) +
          '">' +
          escapeHtml(profileLabel) +
          '</span>';

      let horizonHtml = '';
      if (interp.horizon_guidance) {
        horizonHtml =
          '<div class="client-horizon-callout">' +
          '<strong>Neste horizonte:</strong> ' +
          escapeHtml(interp.horizon_guidance) +
          '</div>';
      }

      cards.push(
        '<div class="astro-reading-card">' +
          '<div class="astro-reading-head">' +
          '<h4>' +
          cardTitleHtml +
          '</h4>' +
          profilePillHtml +
          '</div>' +
          '<span class="astro-reading-intensity">' +
          escapeHtml(interp.intensity || '') +
          '</span>' +
          '<p>' +
          escapeHtml(interp.summary || '') +
          '</p>' +
          horizonHtml +
          '</div>'
      );
    }

    inspectorReadingEl.innerHTML = cards.join('');
  }

  function renderInspector(payload, fallbackTitle) {
    if (!inspectorTitleEl || !inspectorMetaEl || !inspectorListEl || !inspectorActionsEl) {
      return;
    }
    state.lastInspect = { payload: payload, fallbackTitle: fallbackTitle };

    const loc = payload.location;
    let metaText = '';
    if (loc) {
      const placeParts = [loc.name, loc.region, loc.country].filter(Boolean);
      inspectorTitleEl.textContent = placeParts.join(' · ');
      if (isClientMode) {
        metaText = payload.is_curated
          ? 'Cidade selecionada pelo seu astrólogo (validada nas 3 etapas).'
          : '';
      } else {
        const popText = loc.population
          ? ' · pop. ' + Number(loc.population).toLocaleString('pt-BR')
          : '';
        metaText =
          payload.latitude.toFixed(4) + '°, ' + payload.longitude.toFixed(4) + '°' + popText;
      }
    } else {
      inspectorTitleEl.textContent = fallbackTitle || 'Ponto clicado no mapa';
      metaText = isClientMode
        ? ''
        : payload.latitude.toFixed(4) + '°, ' + payload.longitude.toFixed(4) + '° · coordenada livre';
    }
    inspectorMetaEl.textContent = metaText;

    if (!isClientMode && inspectorInfoBtnEl) {
      inspectorInfoBtnEl.hidden = false;
      inspectorInfoBtnEl.title = metaText;
      inspectorInfoBtnEl.setAttribute('aria-expanded', 'false');
      inspectorMetaEl.hidden = true;
    } else {
      inspectorMetaEl.hidden = !metaText;
    }

    let filteredLines = (payload.lines || []).filter(
      (item) => Number(item.distance_km) <= 1000
    );
    if (!isClientMode) {
      filteredLines = filteredLines.filter((item) => isLineVisible(item.body, item.angle));
    } else if (state.allowedLineKeys && state.allowedLineKeys.size > 0 && state.activeGoalId) {
      const matchingGoal = filteredLines.filter((item) => isLineVisible(item.body, item.angle));
      if (matchingGoal.length > 0) {
        filteredLines = matchingGoal;
      }
    }

    const activeZeniths = !isClientMode
      ? (payload.zeniths || []).filter((item) => isLineVisible(item.body, 'MC'))
      : payload.zeniths || [];

    renderReadingCards(filteredLines[0] || null, activeZeniths);

    if (inspectorListHeadEl) {
      inspectorListHeadEl.hidden = false;
    }
    if (inspectorListHintEl) {
      inspectorListHintEl.hidden = filteredLines.length === 0;
    }

    if (filteredLines.length === 0) {
      inspectorListEl.innerHTML =
        '<li class="hint">Nenhuma linha ativa dentro de 1000 km para os filtros atuais.</li>';
    } else {
      const visibleLines = filteredLines.slice(0, isClientMode ? 6 : 10);
      inspectorListEl.innerHTML = visibleLines
        .map((item, idx) => {
          const color = (mapData.body_colors && mapData.body_colors[item.body]) || '#245c4a';
          const glyphHtml = renderGlyphHtml(item.body, '');
          const interp = item.interpretation || {};
          const selectedClass = idx === 0 ? ' class="is-selected"' : '';
          const lineNameHtml = isClientMode
            ? (glyphHtml ? glyphHtml + ' ' : '') +
              '<span>' +
              escapeHtml(interp.human_title || item.line_label) +
              '</span>'
            : (glyphHtml ? glyphHtml + ' ' : '') +
              '<span>' +
              escapeHtml(item.line_label) +
              '</span>';
          const rightSide = isClientMode
            ? '<span class="profile-pill is-' +
              escapeHtml(interp.profile || 'fluxo') +
              '">' +
              escapeHtml(interp.profile_label || 'Lazer') +
              '</span>'
            : '<span class="astro-inspector-dist">' +
              Number(item.distance_km).toFixed(1) +
              ' km</span>';
          return (
            '<li' +
            selectedClass +
            ' data-line-index="' +
            idx +
            '" title="Clique para ler a interpretação desta linha">' +
            '<span class="astro-inspector-line">' +
            '<span class="astro-chip-dot" style="background:' +
            escapeHtml(color) +
            '"></span>' +
            lineNameHtml +
            '</span>' +
            rightSide +
            '</li>'
          );
        })
        .join('');

      inspectorListEl.querySelectorAll('li[data-line-index]').forEach((li) => {
        li.addEventListener('click', () => {
          const idx = Number(li.getAttribute('data-line-index'));
          inspectorListEl
            .querySelectorAll('li[data-line-index]')
            .forEach((row) => row.classList.remove('is-selected'));
          li.classList.add('is-selected');
          renderReadingCards(visibleLines[idx] || null, activeZeniths);
        });
      });
    }

    const placeLabel = loc
      ? loc.name
      : fallbackTitle && fallbackTitle !== 'Ponto clicado no mapa'
        ? fallbackTitle
        : '';
    renderCrossingsSection(payload, placeLabel);

    inspectorActionsEl.innerHTML = '';
    if (isClientMode) {
      if (payload.is_curated && payload.curated_note) {
        const noteBox = document.createElement('div');
        noteBox.className = 'client-curated-note-box';
        noteBox.innerHTML =
          '<strong>Nota do seu astrólogo</strong>' +
          '<p>' +
          escapeHtml(payload.curated_note) +
          '</p>';
        inspectorActionsEl.appendChild(noteBox);
      }
      renderClientSaveControls(payload, fallbackTitle);
    } else if (loc && loc.id) {
      if (state.relocatedIds.has(loc.id)) {
        inspectorActionsEl.innerHTML =
          '<p class="hint" style="margin:0;font-size:12.5px">Esta cidade já está fixada na curadoria.</p>';
      } else if (state.relocatedIds.size < mapData.max_relocated_cities) {
        const csrfInput = document.querySelector('#astro-pdf-form input[name="csrf"]');
        if (csrfInput && csrfInput.value) {
          const form = document.createElement('form');
          form.method = 'post';
          form.action = '/mapas/' + mapData.chart_id + '/astrocartografia/cidades';
          form.style.margin = '0';

          const fields = {
            csrf: csrfInput.value,
            action: 'add',
            location_id: loc.id,
            method: mapData.method || 'in_mundo',
            region: mapData.region || 'south_america',
            redirect_anchor: 'mapas-relocados',
          };
          for (const [name, value] of Object.entries(fields)) {
            const hidden = document.createElement('input');
            hidden.type = 'hidden';
            hidden.name = name;
            hidden.value = value;
            form.appendChild(hidden);
          }

          const btn = document.createElement('button');
          btn.type = 'submit';
          btn.className = 'button';
          btn.style.fontSize = '13.5px';
          btn.style.padding = '8px 12px';
          btn.textContent =
            '+ Fixar na curadoria (' +
            state.relocatedIds.size +
            '/' +
            mapData.max_relocated_cities +
            ')';
          form.appendChild(btn);
          inspectorActionsEl.appendChild(form);
        } else {
          const link = document.createElement('a');
          link.className = 'button';
          link.style.fontSize = '13.5px';
          link.style.padding = '8px 12px';
          link.href = buildAddRelocatedUrl(loc.id);
          link.textContent =
            '+ Fixar na curadoria (' +
            state.relocatedIds.size +
            '/' +
            mapData.max_relocated_cities +
            ')';
          inspectorActionsEl.appendChild(link);
        }
      } else {
        inspectorActionsEl.innerHTML =
          '<p class="hint" style="margin:0;font-size:12.5px">Limite de ' +
          mapData.max_relocated_cities +
          ' cidades na curadoria atingido.</p>';
      }
    }
  }

  function renderRadar(payload) {
    if (!radarBodyEl || !radarTableWrapEl || !radarEmptyEl) {
      return;
    }
    const radius = payload.radius_km || mapData.radius_km;
    if (radarHeadingEl) {
      radarHeadingEl.textContent = 'Radar de Cidades';
    }
    if (radarLocationEl) {
      if (state.radarScope && state.radarScope.type === 'point') {
        radarLocationEl.textContent = state.radarScope.label || 'Ponto Local';
      } else {
        radarLocationEl.textContent = payload.title_scope || 'Ponto Local';
      }
    }

    const cities = payload.cities || [];
    const mode = payload.mode || 'lines';
    if (radarColDistanceEl) {
      radarColDistanceEl.textContent = mode === 'location' ? 'Distância do local' : 'Distância';
    }
    if (radarModeNoteEl) {
      if (mode === 'location' && cities.length > 0) {
        radarModeNoteEl.hidden = false;
        radarModeNoteEl.textContent =
          'Nenhuma linha ativa dentro de ' +
          radius +
          ' km neste local — exibindo cidades (pop. \u2265 100.000) mais próximas do local selecionado.';
      } else {
        radarModeNoteEl.hidden = true;
        radarModeNoteEl.textContent = '';
      }
    }
    if (cities.length === 0) {
      radarTableWrapEl.style.display = 'none';
      radarEmptyEl.style.display = '';
      radarEmptyEl.textContent =
        'Nenhuma cidade com população \u2265 100.000 encontrada dentro de ' +
        radius +
        ' km para os astros e filtros atuais.';
      return;
    }

    radarEmptyEl.style.display = 'none';
    radarTableWrapEl.style.display = '';
    radarBodyEl.innerHTML = cities
      .map((city) => {
        const regionCountry = [city.region, city.country].filter(Boolean).join(', ');
        return (
          '<tr>' +
          '<td>' +
          '<button type="button" class="astro-radar-focus" ' +
          'data-radar-id="' + escapeHtml(city.id) + '" ' +
          'data-radar-lat="' + escapeHtml(city.latitude) + '" ' +
          'data-radar-lon="' + escapeHtml(city.longitude) + '">' +
          escapeHtml(city.name) +
          '</button>' +
          '</td>' +
          '<td>' + escapeHtml(regionCountry) + '</td>' +
          '<td>' + escapeHtml(city.line_label) + '</td>' +
          '<td class="is-num">' +
          Number(city.distance_km).toFixed(1) +
          ' km</td>' +
          '</tr>'
        );
      })
      .join('');

    if (radarNoteEl) {
      const total = Number(payload.total || cities.length);
      if (total > 80) {
        radarNoteEl.style.display = '';
        radarNoteEl.textContent =
          'Exibindo as 80 cidades mais próximas de ' + total + ' encontradas.';
      } else {
        radarNoteEl.style.display = 'none';
        radarNoteEl.textContent = '';
      }
    }
  }

  async function refreshRadar(scope) {
    if (!radarBodyEl) {
      return;
    }
    const targetScope = scope || state.radarScope;
    state.radarScope = targetScope;
    const serial = ++state.radarSerial;

    const params = new URLSearchParams();
    params.set('radius_km', String(mapData.radius_km));
    if (isClientMode) {
      if (state.activeGoalId) {
        params.set('goal', state.activeGoalId);
      } else if (state.allowedLineKeys !== null) {
        params.set('line_keys_applied', '1');
        for (const key of state.allowedLineKeys) {
          params.append('line_keys', key);
        }
      }
    } else {
      params.set('method', mapData.method);
      params.set('filter_applied', '1');
      for (const body of state.activeBodies) {
        params.append('bodies', body);
      }
      params.set('angles_applied', '1');
      for (const angle of state.activeAngles) {
        params.append('angles', angle);
      }
    }

    if (targetScope.type === 'point') {
      params.set('lat', String(targetScope.lat));
      params.set('lon', String(normalizeLon(targetScope.lon)));
      if (targetScope.label) {
        params.set('label', targetScope.label);
      }
      if (targetScope.locationId) {
        params.set('location_id', targetScope.locationId);
      }
    } else if (targetScope.type === 'region') {
      params.set('region', targetScope.region);
    } else {
      if (targetScope.country) {
        params.set('country', targetScope.country);
      } else {
        params.set('region', targetScope.region || 'south_america');
      }
    }

    if (!apiUrls.radar) {
      return;
    }
    const response = await fetch(apiUrls.radar + '?' + params.toString());
    if (!response.ok || serial !== state.radarSerial) {
      return;
    }
    const payload = await response.json();
    renderRadar(payload);
  }

  async function inspectPoint(lat, lon, locationId, fallbackTitle, options) {
    const opts = options || {};
    const serial = ++state.inspectSerial;
    const safeLat = Math.max(-85, Math.min(85, Number(lat)));
    const normLon = normalizeLon(Number(lon));
    state.lastInspectTarget = {
      lat: safeLat,
      lon: normLon,
      locationId: locationId || null,
      fallbackTitle: fallbackTitle || '',
      options: opts,
    };
    state.selectedParanKey = null;
    clearParansOnMap();
    showClickPin(safeLat, normLon);

    if (inspectorMetaEl) {
      inspectorMetaEl.hidden = false;
      inspectorMetaEl.textContent = 'Calculando distâncias...';
    }
    if (inspectorInfoBtnEl) {
      inspectorInfoBtnEl.hidden = true;
      inspectorInfoBtnEl.setAttribute('aria-expanded', 'false');
    }

    const params = new URLSearchParams();
    if (!isClientMode) {
      params.set('method', mapData.method);
      params.set('filter_applied', '1');
      params.set('paran_orb', '2');
      for (const body of mapData.bodies || []) {
        params.append('bodies', body);
      }
    }
    if (state.activeGoalId) {
      params.set('goal', state.activeGoalId);
    }
    if (state.activeHorizon) {
      params.set('horizon', state.activeHorizon);
    }
    if (locationId) {
      params.set('location_id', locationId);
    } else {
      params.set('lat', String(safeLat));
      params.set('lon', String(normLon));
    }

    let payload = null;
    try {
      const response = await fetch(apiUrls.inspect + '?' + params.toString(), {
        headers: { Accept: 'application/json' },
      });
      if (serial !== state.inspectSerial) {
        return;
      }
      const contentType = response.headers.get('content-type') || '';
      if (!response.ok || !contentType.includes('application/json')) {
        let errorMsg = 'Não foi possível calcular as distâncias para este ponto. Tente novamente.';
        if (contentType.includes('application/json')) {
          try {
            const errJson = await response.json();
            if (errJson && errJson.error) {
              errorMsg = errJson.error;
            }
          } catch (_ignore) {
            // keep default error message
          }
        }
        if (inspectorMetaEl) {
          inspectorMetaEl.hidden = false;
          inspectorMetaEl.textContent = errorMsg;
        }
        return;
      }
      payload = await response.json();
    } catch (_err) {
      if (serial !== state.inspectSerial) {
        return;
      }
      if (inspectorMetaEl) {
        inspectorMetaEl.hidden = false;
        inspectorMetaEl.textContent =
          'Erro de conexão ao calcular as distâncias. Verifique o servidor e tente novamente.';
      }
      return;
    }

    if (serial !== state.inspectSerial || !payload) {
      return;
    }
    renderInspector(payload, fallbackTitle);

    if (opts.updateRadar) {
      const loc = payload.location;
      const pointLabel = loc
        ? [loc.name, loc.region, loc.country].filter(Boolean).join(' · ')
        : fallbackTitle && fallbackTitle !== 'Ponto clicado no mapa'
          ? fallbackTitle
          : 'Ponto Local';
      const resolvedLocationId = loc && loc.id ? loc.id : locationId || null;
      syncRelocatedSelection(resolvedLocationId);
      refreshRadar({
        type: 'point',
        lat: payload.latitude,
        lon: payload.longitude,
        label: pointLabel,
        locationId: resolvedLocationId,
      });
    }
  }

  async function refreshCities() {
    const serial = ++state.cityRequestSerial;
    const bounds = map.getBounds();
    const zoom = map.getZoom();
    const params = new URLSearchParams({
      min_lat: bounds.getSouth().toFixed(4),
      max_lat: bounds.getNorth().toFixed(4),
      min_lon: bounds.getWest().toFixed(4),
      max_lon: bounds.getEast().toFixed(4),
      zoom: String(zoom),
    });

    const response = await fetch(apiUrls.cities + '?' + params.toString());
    if (!response.ok || serial !== state.cityRequestSerial) {
      return;
    }
    const payload = await response.json();
    citiesGroup.clearLayers();

    if (statusLodEl) {
      statusLodEl.textContent =
        'Zoom ' +
        zoom +
        ' · ' +
        payload.cities.length +
        ' cidades visíveis (pop. \u2265 ' +
        Number(payload.min_population).toLocaleString('pt-BR') +
        ')';
    }

    const placedBoxes = [];
    const offsets = WORLD_OFFSETS;

    for (const city of payload.cities || []) {
      const isMajor = city.population >= 1000000;
      const radius = isMajor ? 4.2 : city.population >= 250000 ? 3.2 : 2.5;
      for (const offset of offsets) {
        const lon = city.longitude + offset;
        if (lon < bounds.getWest() - 2 || lon > bounds.getEast() + 2) {
          continue;
        }
        const latlng = [city.latitude, lon];
        const marker = window.L.circleMarker(latlng, {
          radius: radius,
          color: '#ffffff',
          weight: 1.2,
          fillColor: isMajor ? '#1d3557' : '#3d5a6c',
          fillOpacity: 0.9,
        });
        marker.on('click', (ev) => {
          window.L.DomEvent.stopPropagation(ev);
          inspectPoint(city.latitude, city.longitude, city.id, city.name, {
            updateRadar: true,
          });
        });
        marker.addTo(citiesGroup);

        const pt = map.latLngToContainerPoint(latlng);
        const box = {
          x1: pt.x + 4,
          y1: pt.y - 8,
          x2: pt.x + Math.min(130, city.name.length * 6.8 + 14),
          y2: pt.y + 8,
        };
        const overlaps = placedBoxes.some(
          (other) =>
            !(box.x2 < other.x1 || box.x1 > other.x2 || box.y2 < other.y1 || box.y1 > other.y2)
        );
        if (!overlaps) {
          placedBoxes.push(box);
          const labelClass = isMajor ? 'astro-city-label is-major' : 'astro-city-label';
          const labelIcon = window.L.divIcon({
            className: '',
            html: '<span class="' + labelClass + '">' + escapeHtml(city.name) + '</span>',
            iconAnchor: [-6, 6],
          });
          window.L.marker(latlng, { icon: labelIcon, interactive: false }).addTo(citiesGroup);
        }
      }
    }
  }

  let viewportTimer = null;
  function scheduleViewportUpdate() {
    if (viewportTimer) {
      clearTimeout(viewportTimer);
    }
    viewportTimer = setTimeout(() => {
      renderLineLabels();
      refreshCities();
      if (state.lastInspect && paranBandGroup.getLayers().length > 0) {
        const lastPayload = state.lastInspect.payload;
        const lastLoc = lastPayload.location;
        const lastLabel = lastLoc
          ? lastLoc.name
          : state.lastInspect.fallbackTitle &&
              state.lastInspect.fallbackTitle !== 'Ponto clicado no mapa'
            ? state.lastInspect.fallbackTitle
            : '';
        renderParansOnMap(lastPayload, getActiveCrossings(lastPayload), lastLabel);
      }
    }, 180);
  }

  map.on('moveend zoomend', scheduleViewportUpdate);
  map.on('click', (ev) => {
    inspectPoint(ev.latlng.lat, ev.latlng.lng, null, 'Ponto clicado no mapa', {
      updateRadar: true,
    });
  });

  // Goal filter (Layer 1 for Astrologer & Guided Mode for Client)
  const goalProfilesEl = document.getElementById('studio-goal-profiles');
  function syncGoalButtons(selectedGoalId) {
    document.querySelectorAll('[data-astro-goal]').forEach((el) => {
      const gid = el.getAttribute('data-astro-goal') || '';
      el.classList.toggle('is-active', gid === selectedGoalId);
    });
    document.querySelectorAll('[data-astro-goal-select]').forEach((select) => {
      select.value = selectedGoalId || '';
    });
    if (!goalProfilesEl) {
      return;
    }
    const goal = goalsById[selectedGoalId];
    if (!goal) {
      goalProfilesEl.hidden = true;
      goalProfilesEl.innerHTML = '';
      return;
    }
    const profileOrder = ['fluxo', 'construcao', 'transformacao'];
    const introHtml = isClientMode
      ? '<div class="studio-goal-profiles-intro">' +
        '<strong>Como ler estas linhas para ' +
        escapeHtml(goal.label) +
        ':</strong> ' +
        'o mapa abaixo destaca apenas as linhas ligadas a este objetivo, agrupadas pelo ' +
        '<strong>ritmo da experiência</strong> em cada lugar. Procure estes símbolos no mapa ' +
        'e clique em uma cidade próxima para ler a análise completa.' +
        '</div>'
      : '<div class="studio-goal-profiles-intro">' +
        '<strong>Linhas filtradas para ' +
        escapeHtml(goal.label) +
        ':</strong> agrupadas pelo perfil energético de atuação.' +
        '</div>';
    const colsHtml = profileOrder
      .map((profileId) => {
        const info = (mapData.energy_profiles && mapData.energy_profiles[profileId]) || {
          label: profileId,
        };
        const descText = isClientMode
          ? info.goal_guide || info.description || ''
          : info.description || '';
        const items = (goal.profiles && goal.profiles[profileId]) || [];
        const tags = items
          .map((item) => {
            const color = (mapData.body_colors && mapData.body_colors[item.body]) || '#245c4a';
            const cleanHuman = (item.human_label || item.label || '').replace(
              /\s*\([^)]+\)\s*$/,
              ''
            );
            const text = isClientMode
              ? cleanHuman + (item.angle ? ' (' + item.angle + ')' : '')
              : item.label;
            const glyphHtml = renderGlyphHtml(item.body, '');
            const glyphSpan = glyphHtml
              ? '<span class="studio-goal-line-glyph" style="color:' +
                escapeHtml(color) +
                '" aria-hidden="true">' +
                glyphHtml +
                '</span>'
              : '<span class="astro-chip-dot" style="background:' +
                escapeHtml(color) +
                '"></span>';
            return (
              '<span class="studio-goal-line-tag">' +
              glyphSpan +
              '<span>' +
              escapeHtml(text) +
              '</span>' +
              '</span>'
            );
          })
          .join('');
        return (
          '<div class="studio-goal-profile-col">' +
          '<span class="profile-pill is-' +
          escapeHtml(profileId) +
          '">' +
          escapeHtml(info.label) +
          '</span>' +
          (descText
            ? '<p class="studio-goal-profile-desc">' + escapeHtml(descText) + '</p>'
            : '') +
          '<div class="studio-goal-profile-lines">' +
          (tags || '<span class="hint" style="font-size:12px">—</span>') +
          '</div>' +
          '</div>'
        );
      })
      .join('');
    goalProfilesEl.innerHTML = introHtml + colsHtml;
    goalProfilesEl.hidden = false;
  }

  function applyGoal(goalId) {
    if (!goalId) {
      state.activeGoalId = null;
      state.allowedLineKeys = isClientMode ? new Set() : null;
      syncGoalButtons('');
    } else if (goalId === '__all__') {
      state.activeGoalId = null;
      state.allowedLineKeys = null;
      syncGoalButtons('__all__');
    } else {
      const goal = goalsById[goalId];
      if (!goal) {
        return;
      }
      state.activeGoalId = goalId;
      state.allowedLineKeys = new Set((goal.lines || []).map((item) => item.key));
      syncGoalButtons(goalId);
    }
    renderLines();
    if (state.lastInspect) {
      renderInspector(state.lastInspect.payload, state.lastInspect.fallbackTitle);
    }
    refreshRadar(state.radarScope);
  }

  document.querySelectorAll('[data-astro-goal]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const goalId = btn.getAttribute('data-astro-goal') || '';
      applyGoal(goalId);
    });
  });

  document.querySelectorAll('[data-astro-goal-select]').forEach((select) => {
    select.addEventListener('change', () => {
      applyGoal(select.value || '');
    });
  });

  if (inspectorInfoBtnEl && inspectorMetaEl) {
    inspectorInfoBtnEl.addEventListener('click', () => {
      const willOpen = inspectorMetaEl.hidden;
      inspectorMetaEl.hidden = !willOpen;
      inspectorInfoBtnEl.setAttribute('aria-expanded', willOpen ? 'true' : 'false');
    });
  }

  const mapLegendBtnEl = document.getElementById('astro-map-legend-btn');
  const mapLegendBoxEl = document.getElementById('astro-map-legend-box');
  const mapLegendCloseEl = document.getElementById('astro-map-legend-close');
  if (mapLegendBtnEl && mapLegendBoxEl) {
    const closeAstroMapLegend = () => {
      mapLegendBoxEl.hidden = true;
      mapLegendBtnEl.setAttribute('aria-expanded', 'false');
    };
    mapLegendBtnEl.addEventListener('click', (ev) => {
      ev.stopPropagation();
      const willOpen = mapLegendBoxEl.hidden;
      mapLegendBoxEl.hidden = !willOpen;
      mapLegendBtnEl.setAttribute('aria-expanded', willOpen ? 'true' : 'false');
    });
    if (mapLegendCloseEl) {
      mapLegendCloseEl.addEventListener('click', closeAstroMapLegend);
    }
    document.addEventListener('keydown', (ev) => {
      if (ev.key === 'Escape' && !mapLegendBoxEl.hidden) {
        closeAstroMapLegend();
      }
    });
  }

  const sectInfoBtnEl = document.getElementById('studio-sect-info-btn');
  const sectInfoPopoverEl = document.getElementById('studio-sect-info-popover');
  const sectInfoCloseEl = document.getElementById('studio-sect-info-close');
  if (sectInfoBtnEl && sectInfoPopoverEl) {
    const closeSectInfo = () => {
      sectInfoPopoverEl.hidden = true;
      sectInfoBtnEl.setAttribute('aria-expanded', 'false');
    };
    sectInfoBtnEl.addEventListener('click', (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
      const willOpen = sectInfoPopoverEl.hidden;
      if (willOpen) {
        const natalDetails = sectInfoBtnEl.closest('details');
        if (natalDetails && !natalDetails.open) {
          natalDetails.open = true;
        }
      }
      sectInfoPopoverEl.hidden = !willOpen;
      sectInfoBtnEl.setAttribute('aria-expanded', willOpen ? 'true' : 'false');
    });
    if (sectInfoCloseEl) {
      sectInfoCloseEl.addEventListener('click', closeSectInfo);
    }
    document.addEventListener('keydown', (ev) => {
      if (ev.key === 'Escape' && !sectInfoPopoverEl.hidden) {
        closeSectInfo();
      }
    });
  }

  // Attach corner drag resizer on textareas (matches edit.html mobile/touch standard)
  const attachTextareaCornerResizer = (area) => {
    if (!area || area.dataset.mobileResizerAttached === 'yes') {
      return;
    }
    area.dataset.mobileResizerAttached = 'yes';

    const minHeight = 84;
    const maxHeight = 520;
    const clampHeight = (val) => Math.max(minHeight, Math.min(maxHeight, Math.round(val)));

    const wrap = document.createElement('div');
    wrap.className = 'textarea-wrap';
    area.parentNode.insertBefore(wrap, area);
    wrap.appendChild(area);

    const handle = document.createElement('span');
    handle.className = 'textarea-corner-handle';
    handle.setAttribute('role', 'separator');
    handle.setAttribute('aria-orientation', 'horizontal');
    handle.setAttribute('aria-label', 'Redimensionar caixa de texto');
    handle.innerHTML =
      '<svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" aria-hidden="true">' +
      '<line x1="3" y1="11" x2="11" y2="3"></line>' +
      '<line x1="7" y1="11" x2="11" y2="7"></line>' +
      '</svg>';

    let dragStartY = 0;
    let dragStartHeight = minHeight;
    let activePointerId = null;

    handle.addEventListener('pointerdown', (event) => {
      activePointerId = event.pointerId;
      dragStartY = event.clientY;
      dragStartHeight = area.getBoundingClientRect().height || minHeight;
      if (handle.setPointerCapture) {
        handle.setPointerCapture(event.pointerId);
      }
      event.preventDefault();
    });

    handle.addEventListener('pointermove', (event) => {
      if (activePointerId !== event.pointerId) {
        return;
      }
      const nextHeight = clampHeight(dragStartHeight + (event.clientY - dragStartY));
      area.style.height = nextHeight + 'px';
    });

    const stopDrag = (event) => {
      if (activePointerId !== event.pointerId) {
        return;
      }
      activePointerId = null;
    };

    handle.addEventListener('pointerup', stopDrag);
    handle.addEventListener('pointercancel', stopDrag);

    wrap.appendChild(handle);
  };

  document.querySelectorAll('#astro-pdf-form textarea').forEach(attachTextareaCornerResizer);

  // Horizon selector guidance (Astrologer Studio & Client View)
  const horizonTipEl = document.getElementById('studio-horizon-tip');
  function selectHorizon(horizonKey, options) {
    const opts = options || {};
    const resolvedKey = horizonKey || 'moradia';
    state.activeHorizon = resolvedKey;
    document.querySelectorAll('[data-astro-horizon]').forEach((el) => {
      const isMatch = (el.getAttribute('data-astro-horizon') || '') === resolvedKey;
      el.classList.toggle('is-active', isMatch);
      if (isMatch && horizonTipEl) {
        horizonTipEl.textContent = el.getAttribute('data-horizon-tip') || '';
      }
    });
    if (!opts.skipReinspect && state.lastInspectTarget) {
      const target = state.lastInspectTarget;
      inspectPoint(
        target.lat,
        target.lon,
        target.locationId,
        target.fallbackTitle,
        target.options
      );
    }
  }

  document.querySelectorAll('[data-astro-horizon]').forEach((btn) => {
    btn.addEventListener('click', () => {
      selectHorizon(btn.getAttribute('data-astro-horizon') || 'moradia');
    });
  });

  // Client View: "Locais salvos" (save, list, focus, remove)
  const savedGridEl = document.getElementById('client-saved-grid');
  const savedEmptyEl = document.getElementById('client-saved-empty');
  const maxSavedPlaces = Number(mapData.max_saved_places || 30);

  function findSavedPlaceMatch(loc, lat, lon) {
    if (loc && loc.id) {
      return state.savedPlaces.find((item) => item.location_id === loc.id) || null;
    }
    const targetLat = Number(lat);
    const targetLon = Number(lon);
    return (
      state.savedPlaces.find(
        (item) =>
          !item.location_id &&
          Math.abs(Number(item.latitude) - targetLat) <= 0.005 &&
          Math.abs(Number(item.longitude) - targetLon) <= 0.005
      ) || null
    );
  }

  function renderSavedPlaceCardHtml(place) {
    const lines = Array.isArray(place.nearest_lines) ? place.nearest_lines.slice(0, 2) : [];
    const primaryLine = lines[0] || null;
    const pillHtml = primaryLine
      ? '<span class="profile-pill is-' +
        escapeHtml(primaryLine.profile || 'fluxo') +
        '">' +
        escapeHtml(primaryLine.profile_label || 'Lazer') +
        '</span>'
      : '';
    const goalBadgeHtml = place.goal_short_label
      ? '<span class="client-tag">' + escapeHtml(place.goal_short_label) + '</span>'
      : '';
    const horizonBadgeHtml =
      '<span class="client-tag">' +
      escapeHtml(place.horizon_short_label || 'Moradia') +
      '</span>';
    const linesHtml = lines.length
      ? '<div class="client-city-lines-box">' +
        '<div class="client-city-lines-head">' +
        '<span class="client-city-lines-title">Principais linhas planetárias neste local</span>' +
        '<span class="client-city-lines-hint">Planeta · Área da vida ativada (Ritmo)</span>' +
        '</div>' +
        '<ul class="client-city-lines">' +
        lines
          .map((line) => {
            const bodyKey = line.body || (line.key ? String(line.key).split(':')[0] : '');
            const glyph = bodyKey ? renderGlyphHtml(bodyKey) : '';
            const glyphHtml = glyph
              ? '<span class="client-line-glyph" aria-hidden="true">' + glyph + '</span>'
              : '';
            return '<li>' + glyphHtml + '<strong>' + escapeHtml(line.human_label || '') + '</strong></li>';
          })
          .join('') +
        '</ul>' +
        '</div>'
      : '';
    const timing = place.timing || null;
    const timingId = place.timing_id || 'saved_' + String(place.id);
    const clientToken = mapData.client_token || '';
    const timingHtml =
      timing && timing.verdict
        ? '<div class="client-compact-timing">' +
          '<span class="client-compact-timing-title">Momento do Céu em ' +
          escapeHtml(place.name || '') +
          '</span>' +
          '<div class="client-compact-timing-row">' +
          '<span class="client-compact-timing-date">' +
          escapeHtml(timing.month_year || '') +
          '</span>' +
          '<div class="client-timing-status-wrap">' +
          '<span class="rt-pill rt-pill-' +
          escapeHtml(timing.verdict.status || 'neutral') +
          '">' +
          escapeHtml(timing.verdict.pill_label || 'Neutro') +
          '</span>' +
          '<button type="button" class="client-timing-info-btn" aria-label="Entender o status ' +
          escapeHtml(timing.verdict.pill_label || '') +
          '" aria-expanded="false" aria-controls="timing-info-' +
          escapeHtml(timingId) +
          '" data-timing-info-trigger="timing-info-' +
          escapeHtml(timingId) +
          '">i</button>' +
          '</div>' +
          '</div>' +
          '<div class="client-timing-popover" id="timing-info-' +
          escapeHtml(timingId) +
          '" role="region" aria-label="Explicação do status do céu" hidden>' +
          '<p class="client-timing-popover-title"><strong>' +
          escapeHtml(timing.verdict.pill_label || '') +
          '</strong> · Momento do céu em ' +
          escapeHtml(timing.month_year || '') +
          '</p>' +
          '<p class="client-timing-popover-text">' +
          escapeHtml(timing.verdict.client_summary || '') +
          '</p>' +
          '<button type="button" class="client-timing-popover-link" data-open-guide-section="guide-momento-do-ceu">Ver detalhes no guia →</button>' +
          '</div>' +
          '</div>'
        : '';
    const timingBtnHtml =
      timing && clientToken
        ? '<a class="rt-btn rt-btn-primary rt-btn-sm" href="/cliente/astrocartografia/' +
          encodeURIComponent(clientToken) +
          '/transitos#' +
          encodeURIComponent(timingId) +
          '" style="flex:1 1 auto">Ver momento do céu →</a>'
        : '';
    return (
      '<article class="client-city-card" data-saved-place-id="' +
      escapeHtml(String(place.id)) +
      '">' +
      '<div class="client-city-head">' +
      '<h3>' +
      escapeHtml(place.name || '') +
      '</h3>' +
      pillHtml +
      '</div>' +
      '<div class="client-city-badges">' +
      goalBadgeHtml +
      horizonBadgeHtml +
      '</div>' +
      linesHtml +
      timingHtml +
      '<div class="client-city-footer client-saved-footer">' +
      '<button type="button" class="client-focus-btn" data-saved-focus="' +
      escapeHtml(String(place.id)) +
      '">' +
      '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
      '<path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/>' +
      '<circle cx="12" cy="10" r="3"/>' +
      '</svg>' +
      'Ver no mapa' +
      '</button>' +
      timingBtnHtml +
      '<button type="button" class="client-remove-btn" data-saved-remove="' +
      escapeHtml(String(place.id)) +
      '">' +
      'Remover' +
      '</button>' +
      '</div>' +
      '</article>'
    );
  }

  function renderSavedPlacesSection() {
    if (!savedGridEl || !savedEmptyEl) {
      return;
    }
    if (!state.savedPlaces.length) {
      savedGridEl.innerHTML = '';
      savedGridEl.hidden = true;
      savedEmptyEl.hidden = false;
      return;
    }
    savedEmptyEl.hidden = true;
    savedGridEl.hidden = false;
    savedGridEl.innerHTML = state.savedPlaces.map(renderSavedPlaceCardHtml).join('');
  }

  function renderClientSaveControls(payload, fallbackTitle) {
    if (!inspectorActionsEl || !apiUrls.saved_places) {
      return;
    }
    const existingBox = inspectorActionsEl.querySelector('.client-save-box');
    if (existingBox) {
      existingBox.remove();
    }

    const box = document.createElement('div');
    box.className = 'client-save-box';

    const loc = payload.location || null;
    const matched = findSavedPlaceMatch(loc, payload.latitude, payload.longitude);
    if (matched) {
      box.innerHTML = '<div class="client-saved-badge">&#10003; Local salvo</div>';
      inspectorActionsEl.appendChild(box);
      return;
    }

    if (state.savedPlaces.length >= maxSavedPlaces) {
      box.innerHTML =
        '<p class="hint" style="margin:0;font-size:12.5px">Limite de ' +
        maxSavedPlaces +
        ' locais salvos atingido.</p>';
      inspectorActionsEl.appendChild(box);
      return;
    }

    let nameInput = null;
    if (!loc || !loc.id) {
      nameInput = document.createElement('input');
      nameInput.type = 'text';
      nameInput.maxLength = 120;
      nameInput.className = 'client-save-input';
      nameInput.placeholder = 'Nome opcional (ex.: Praia, bairro...)';
      nameInput.setAttribute('aria-label', 'Nome opcional para salvar este local');
      if (fallbackTitle && fallbackTitle !== 'Ponto clicado no mapa') {
        nameInput.value = fallbackTitle;
      }
      box.appendChild(nameInput);
    }

    const saveBtn = document.createElement('button');
    saveBtn.type = 'button';
    saveBtn.className = 'client-focus-btn client-save-btn';
    saveBtn.textContent = '+ Salvar local';

    const feedbackEl = document.createElement('p');
    feedbackEl.className = 'client-save-feedback';
    feedbackEl.hidden = true;

    saveBtn.addEventListener('click', async () => {
      if (saveBtn.disabled) {
        return;
      }
      saveBtn.disabled = true;
      saveBtn.textContent = 'Salvando...';
      feedbackEl.hidden = true;

      const requestBody = {
        latitude: Number(payload.latitude),
        longitude: Number(payload.longitude),
        goal_id: state.activeGoalId || '',
        horizon: state.activeHorizon || 'moradia',
      };
      if (loc && loc.id) {
        requestBody.location_id = loc.id;
      } else if (nameInput && nameInput.value.trim()) {
        requestBody.name = nameInput.value.trim();
      }

      try {
        const resp = await fetch(apiUrls.saved_places, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            Accept: 'application/json',
          },
          body: JSON.stringify(requestBody),
        });
        const data = await resp.json().catch(() => ({}));
        if (resp.status === 201 && data.place) {
          state.savedPlaces.unshift(data.place);
          renderSavedPlacesSection();
          renderClientSaveControls(payload, fallbackTitle);
          return;
        }
        if (resp.status === 409) {
          box.innerHTML = '<div class="client-saved-badge">&#10003; Local salvo</div>';
          return;
        }
        feedbackEl.textContent = data.error || 'Não foi possível salvar este local.';
        feedbackEl.hidden = false;
        saveBtn.disabled = false;
        saveBtn.textContent = '+ Salvar local';
      } catch (_err) {
        feedbackEl.textContent = 'Erro de conexão ao salvar o local.';
        feedbackEl.hidden = false;
        saveBtn.disabled = false;
        saveBtn.textContent = '+ Salvar local';
      }
    });

    box.appendChild(saveBtn);
    box.appendChild(feedbackEl);
    inspectorActionsEl.appendChild(box);
  }

  if (savedGridEl && isClientMode) {
    savedGridEl.addEventListener('click', async (event) => {
      const focusBtn = event.target.closest('[data-saved-focus]');
      if (focusBtn) {
        const placeId = Number(focusBtn.getAttribute('data-saved-focus'));
        const place = state.savedPlaces.find((item) => Number(item.id) === placeId);
        if (!place) {
          return;
        }
        selectHorizon(place.horizon || 'moradia', { skipReinspect: true });
        if (place.goal_id && goalsById[place.goal_id]) {
          applyGoal(place.goal_id);
        } else if (
          state.allowedLineKeys !== null &&
          state.allowedLineKeys.size === 0 &&
          place.nearest_lines &&
          place.nearest_lines.length
        ) {
          state.activeGoalId = null;
          state.allowedLineKeys = new Set(
            place.nearest_lines.map((item) => item.key).filter(Boolean)
          );
          syncGoalButtons('');
          renderLines();
        }
        mapEl.scrollIntoView({ behavior: 'smooth', block: 'center' });
        map.setView([Number(place.latitude), Number(place.longitude)], 6);
        inspectPoint(
          Number(place.latitude),
          Number(place.longitude),
          place.location_id || null,
          place.name || '',
          { updateRadar: true }
        );
        return;
      }

      const removeBtn = event.target.closest('[data-saved-remove]');
      if (removeBtn && apiUrls.saved_places) {
        if (removeBtn.disabled) {
          return;
        }
        const placeId = Number(removeBtn.getAttribute('data-saved-remove'));
        removeBtn.disabled = true;
        removeBtn.textContent = 'Removendo...';
        try {
          const resp = await fetch(apiUrls.saved_places + '/' + placeId, {
            method: 'DELETE',
            headers: { Accept: 'application/json' },
          });
          if (resp.ok || resp.status === 404) {
            state.savedPlaces = state.savedPlaces.filter((item) => Number(item.id) !== placeId);
            renderSavedPlacesSection();
            if (state.lastInspect) {
              renderClientSaveControls(
                state.lastInspect.payload,
                state.lastInspect.fallbackTitle
              );
            }
            return;
          }
          removeBtn.disabled = false;
          removeBtn.textContent = 'Remover';
        } catch (_err) {
          removeBtn.disabled = false;
          removeBtn.textContent = 'Remover';
        }
      }
    });
  }

  // Client View: "Ver no mapa" curated city cards
  document.querySelectorAll('[data-client-focus-city]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const cityId = btn.getAttribute('data-client-focus-city');
      const lat = Number(btn.getAttribute('data-city-lat'));
      const lon = Number(btn.getAttribute('data-city-lon'));
      const name = btn.getAttribute('data-city-name') || '';
      const rel = (mapData.relocated_points || []).find((item) => item.id === cityId);

      state.activeGoalId = null;
      if (rel && rel.nearest_line_keys && rel.nearest_line_keys.length) {
        state.allowedLineKeys = new Set(rel.nearest_line_keys);
      } else {
        state.allowedLineKeys = new Set();
      }
      syncGoalButtons('');
      renderLines();

      mapEl.scrollIntoView({ behavior: 'smooth', block: 'center' });
      map.setView([lat, lon], 6);
      inspectPoint(lat, lon, cityId, name, { updateRadar: true });
    });
  });

  // Guide Drawer (Astrologer or Client)
  function bindDrawer(openBtnId, closeBtnId, backdropId) {
    const openBtn = document.getElementById(openBtnId);
    const closeBtn = document.getElementById(closeBtnId);
    const backdrop = document.getElementById(backdropId);
    if (!backdrop) {
      return;
    }
    const close = () => {
      backdrop.hidden = true;
    };
    const open = () => {
      backdrop.hidden = false;
      if (closeBtn) {
        closeBtn.focus();
      }
    };
    if (openBtn) {
      openBtn.addEventListener('click', open);
    }
    if (closeBtn) {
      closeBtn.addEventListener('click', close);
    }
    backdrop.addEventListener('click', (ev) => {
      if (ev.target === backdrop) {
        close();
      }
    });
    document.addEventListener('keydown', (ev) => {
      if (ev.key === 'Escape' && !backdrop.hidden) {
        close();
      }
    });
  }
  bindDrawer('open-astrologer-guide', 'close-astrologer-guide', 'astrologer-guide-drawer');
  bindDrawer('open-client-guide', 'close-client-guide', 'client-guide-drawer');

  // Client timing status info popovers ("i" button) and jump to guide section (delegated for dynamic saved places)
  const closeAllTimingPopovers = (exceptId) => {
    document.querySelectorAll('[data-timing-info-trigger]').forEach((btn) => {
      const targetId = btn.getAttribute('data-timing-info-trigger');
      const popover = targetId ? document.getElementById(targetId) : null;
      if (targetId && targetId === exceptId) {
        return;
      }
      btn.setAttribute('aria-expanded', 'false');
      if (popover) {
        popover.hidden = true;
      }
    });
  };
  document.addEventListener('click', (ev) => {
    const infoBtn = ev.target.closest('[data-timing-info-trigger]');
    if (infoBtn) {
      ev.stopPropagation();
      const targetId = infoBtn.getAttribute('data-timing-info-trigger');
      const popover = targetId ? document.getElementById(targetId) : null;
      if (!popover) {
        return;
      }
      const willOpen = popover.hidden;
      closeAllTimingPopovers(willOpen ? targetId : null);
      popover.hidden = !willOpen;
      infoBtn.setAttribute('aria-expanded', willOpen ? 'true' : 'false');
      return;
    }

    const guideBtn = ev.target.closest('[data-open-guide-section]');
    if (guideBtn) {
      const sectionId = guideBtn.getAttribute('data-open-guide-section');
      const backdrop = document.getElementById('client-guide-drawer');
      closeAllTimingPopovers(null);
      if (!backdrop) {
        return;
      }
      backdrop.hidden = false;
      const target = sectionId ? document.getElementById(sectionId) : null;
      if (target) {
        requestAnimationFrame(() => {
          target.scrollIntoView({ behavior: 'smooth', block: 'start' });
        });
      }
      return;
    }

    if (!ev.target.closest('.client-compact-timing')) {
      closeAllTimingPopovers(null);
    }
  });
  document.addEventListener('keydown', (ev) => {
    if (ev.key === 'Escape') {
      closeAllTimingPopovers(null);
    }
  });

  // Client map legend popover ("i" button next to local search: ASC, DSC, MC, IC & Zenith)
  const mapLegendTrigger = document.getElementById('client-map-legend-trigger');
  const mapLegendPopover = document.getElementById('client-map-legend-popover');
  const mapLegendClose = document.getElementById('client-map-legend-close');
  if (mapLegendTrigger && mapLegendPopover) {
    const closeMapLegend = () => {
      mapLegendPopover.hidden = true;
      mapLegendTrigger.setAttribute('aria-expanded', 'false');
    };
    mapLegendTrigger.addEventListener('click', (ev) => {
      ev.stopPropagation();
      const willOpen = mapLegendPopover.hidden;
      mapLegendPopover.hidden = !willOpen;
      mapLegendTrigger.setAttribute('aria-expanded', willOpen ? 'true' : 'false');
    });
    if (mapLegendClose) {
      mapLegendClose.addEventListener('click', closeMapLegend);
    }
    document.addEventListener('keydown', (ev) => {
      if (ev.key === 'Escape' && !mapLegendPopover.hidden) {
        closeMapLegend();
      }
    });
  }

  // Copy exclusive client link buttons
  document.querySelectorAll('[data-copy-url]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const url = btn.getAttribute('data-copy-url');
      if (!url) {
        return;
      }
      const original = btn.textContent;
      try {
        if (navigator.clipboard && navigator.clipboard.writeText) {
          await navigator.clipboard.writeText(url);
        } else {
          const input = document.getElementById('client-share-url-input');
          if (input) {
            input.select();
            document.execCommand('copy');
          }
        }
        btn.textContent = 'Link copiado!';
        setTimeout(() => {
          btn.textContent = original;
        }, 2000);
      } catch (_err) {
        btn.textContent = original;
      }
    });
  });

  // Reusable city autocomplete component
  function bindCityAutocomplete(inputEl, resultsEl, onSelect) {
    if (!inputEl || !resultsEl) {
      return;
    }
    let searchSerial = 0;

    inputEl.addEventListener('input', async () => {
      const current = ++searchSerial;
      const query = inputEl.value.trim();
      resultsEl.innerHTML = '';
      if (query.length < 2) {
        resultsEl.classList.remove('is-open');
        return;
      }
      const response = await fetch(apiUrls.search + '?q=' + encodeURIComponent(query));
      if (!response.ok || current !== searchSerial) {
        return;
      }
      const rows = await response.json();
      if (!rows.length) {
        resultsEl.classList.remove('is-open');
        return;
      }
      for (const row of rows.slice(0, 10)) {
        const item = document.createElement('button');
        item.type = 'button';
        item.className = 'astro-map-search-item';
        const sub = [
          row.municipality && row.municipality !== row.name ? row.municipality : '',
          row.region,
          row.country,
        ]
          .filter(Boolean)
          .join(' · ');
        item.innerHTML =
          escapeHtml(row.name) + (sub ? '<small>' + escapeHtml(sub) + '</small>' : '');
        item.addEventListener('click', () => {
          resultsEl.classList.remove('is-open');
          onSelect(row);
        });
        resultsEl.appendChild(item);
      }
      resultsEl.classList.add('is-open');
    });

    inputEl.addEventListener('keydown', (ev) => {
      if (ev.key === 'Escape') {
        resultsEl.classList.remove('is-open');
      }
    });

    document.addEventListener('click', (ev) => {
      if (!inputEl.contains(ev.target) && !resultsEl.contains(ev.target)) {
        resultsEl.classList.remove('is-open');
      }
    });
  }

  // Quick city search on map
  const mapSearchInput = document.getElementById('astro-map-city-search');
  const mapSearchResults = document.getElementById('astro-map-city-results');
  bindCityAutocomplete(mapSearchInput, mapSearchResults, (row) => {
    mapSearchInput.value = row.name;
    map.setView([Number(row.latitude), Number(row.longitude)], 8);
    inspectPoint(Number(row.latitude), Number(row.longitude), row.id, row.name, {
      updateRadar: true,
    });
  });

  // Relocated city autocomplete (auto-submit on city selection)
  const relocatedForm = document.getElementById('relocated-add-form');
  const relocatedSearchInput = document.getElementById('relocated-search');
  const relocatedSearchResults = document.getElementById('relocated-search-results');
  const relocatedSelectedId = document.getElementById('relocated-selected-id');
  if (relocatedForm && relocatedSearchInput && relocatedSearchResults && relocatedSelectedId) {
    bindCityAutocomplete(relocatedSearchInput, relocatedSearchResults, (row) => {
      relocatedSearchInput.value = row.name;
      relocatedSelectedId.value = row.id;
      relocatedForm.submit();
    });

    relocatedForm.addEventListener('submit', (ev) => {
      if (!relocatedSelectedId.value) {
        ev.preventDefault();
        const firstOption = relocatedSearchResults.querySelector('.astro-map-search-item');
        if (firstOption) {
          firstOption.click();
        }
      }
    });
  }

  // Radar filters (radius + country autocomplete) synced with PDF form
  const radarRadiusInput = document.getElementById('radar-radius-input');
  const countrySearchInput = document.getElementById('pdf-country-search');
  const countrySearchResults = document.getElementById('pdf-country-results');
  const radarFiltersSummaryEl = document.getElementById('radar-filters-summary');
  const radarFiltersApplyBtn = document.getElementById('radar-filters-apply');
  const radarFiltersResetBtn = document.getElementById('radar-filters-reset');
  const pdfRadiusHidden = document.getElementById('pdf-radius-hidden');
  const pdfCountryHidden = document.getElementById('pdf-country-hidden');

  const updateRadarFiltersSummary = (radiusVal, countryVal) => {
    if (!radarFiltersSummaryEl) {
      return;
    }
    if (countryVal) {
      radarFiltersSummaryEl.textContent = `Raio: ${radiusVal} km · País: ${countryVal}`;
    } else {
      radarFiltersSummaryEl.textContent = `Raio: ${radiusVal} km · Todos os países (clique para ajustar)`;
    }
  };

  const applyRadarFilters = ({ forceDefaultScope = false } = {}) => {
    let parsedRadius = Number.parseInt(radarRadiusInput ? radarRadiusInput.value : String(mapData.radius_km), 10);
    if (!Number.isFinite(parsedRadius)) {
      parsedRadius = Number(mapData.radius_km) || 250;
    }
    parsedRadius = Math.max(10, Math.min(1000, parsedRadius));
    if (radarRadiusInput) {
      radarRadiusInput.value = String(parsedRadius);
    }
    const nextCountry = countrySearchInput ? countrySearchInput.value.trim() : '';

    mapData.radius_km = parsedRadius;
    mapData.country = nextCountry;
    if (pdfRadiusHidden) {
      pdfRadiusHidden.value = String(parsedRadius);
    }
    if (pdfCountryHidden) {
      pdfCountryHidden.value = nextCountry;
    }
    updateRadarFiltersSummary(parsedRadius, nextCountry);

    if (nextCountry) {
      refreshRadar({
        type: 'default',
        region: mapData.region || 'south_america',
        country: nextCountry,
      });
    } else if (forceDefaultScope || !state.radarScope || state.radarScope.type === 'default') {
      refreshRadar({
        type: 'default',
        region: mapData.region || 'south_america',
        country: null,
      });
    } else {
      refreshRadar(state.radarScope);
    }
  };

  if (radarFiltersApplyBtn) {
    radarFiltersApplyBtn.addEventListener('click', () => {
      applyRadarFilters({ forceDefaultScope: false });
    });
  }

  if (radarFiltersResetBtn) {
    radarFiltersResetBtn.addEventListener('click', () => {
      if (radarRadiusInput) {
        radarRadiusInput.value = '250';
      }
      if (countrySearchInput) {
        countrySearchInput.value = '';
      }
      if (countrySearchResults) {
        countrySearchResults.classList.remove('is-open');
      }
      applyRadarFilters({ forceDefaultScope: true });
    });
  }

  if (radarRadiusInput) {
    radarRadiusInput.addEventListener('keydown', (ev) => {
      if (ev.key === 'Enter') {
        ev.preventDefault();
        applyRadarFilters({ forceDefaultScope: false });
      }
    });
  }

  if (countrySearchInput && countrySearchResults) {
    let countrySerial = 0;

    countrySearchInput.addEventListener('input', async () => {
      const current = ++countrySerial;
      const query = countrySearchInput.value.trim();
      if (pdfCountryHidden) {
        pdfCountryHidden.value = query;
      }
      countrySearchResults.innerHTML = '';
      if (query.length < 2) {
        countrySearchResults.classList.remove('is-open');
        return;
      }
      const countriesUrl = apiUrls.countries || '/api/paises';
      const response = await fetch(countriesUrl + '?q=' + encodeURIComponent(query));
      if (!response.ok || current !== countrySerial) {
        return;
      }
      const countries = await response.json();
      if (!countries.length) {
        countrySearchResults.classList.remove('is-open');
        return;
      }
      for (const countryName of countries) {
        const item = document.createElement('button');
        item.type = 'button';
        item.className = 'astro-map-search-item';
        item.textContent = countryName;
        item.addEventListener('click', () => {
          countrySearchInput.value = countryName;
          countrySearchResults.classList.remove('is-open');
          applyRadarFilters({ forceDefaultScope: true });
        });
        countrySearchResults.appendChild(item);
      }
      countrySearchResults.classList.add('is-open');
    });

    countrySearchInput.addEventListener('keydown', (ev) => {
      if (ev.key === 'Escape') {
        countrySearchResults.classList.remove('is-open');
      } else if (ev.key === 'Enter') {
        ev.preventDefault();
        countrySearchResults.classList.remove('is-open');
        applyRadarFilters({ forceDefaultScope: true });
      }
    });

    document.addEventListener('click', (ev) => {
      if (!countrySearchInput.contains(ev.target) && !countrySearchResults.contains(ev.target)) {
        countrySearchResults.classList.remove('is-open');
      }
    });
  }

  // Multi-region selection shortcuts (0 to 4 regions allowed in PDF)
  const pdfForm = document.getElementById('astro-pdf-form');
  const selectAllRegionsBtn = document.getElementById('pdf-regions-select-all');
  const clearAllRegionsBtn = document.getElementById('pdf-regions-clear-all');
  if (pdfForm) {
    const regionBoxes = Array.from(pdfForm.querySelectorAll('input[name="regions"]'));
    const regionsSummaryEl = document.getElementById('pdf-regions-summary');
    const updateRegionsSummary = () => {
      if (!regionsSummaryEl) {
        return;
      }
      const checkedCount = regionBoxes.filter((box) => box.checked).length;
      if (checkedCount === 0) {
        regionsSummaryEl.textContent = 'Nenhum continente marcado (usando apenas o zoom das cidades)';
      } else if (checkedCount === 1) {
        regionsSummaryEl.textContent = '1 continente marcado';
      } else {
        regionsSummaryEl.textContent = `${checkedCount} continentes marcados`;
      }
    };
    regionBoxes.forEach((box) => {
      box.addEventListener('change', updateRegionsSummary);
    });
    if (selectAllRegionsBtn && regionBoxes.length) {
      selectAllRegionsBtn.addEventListener('click', () => {
        regionBoxes.forEach((box) => {
          box.checked = true;
        });
        updateRegionsSummary();
      });
    }
    if (clearAllRegionsBtn && regionBoxes.length) {
      clearAllRegionsBtn.addEventListener('click', () => {
        regionBoxes.forEach((box) => {
          box.checked = false;
        });
        updateRegionsSummary();
      });
    }

    const bodyBoxes = Array.from(pdfForm.querySelectorAll('input[name="bodies"]'));
    const bodiesSummaryEl = document.getElementById('pdf-bodies-summary');
    const resetBodiesBtn = document.getElementById('pdf-bodies-reset-default');

    const updateBodiesSummary = () => {
      if (!bodiesSummaryEl || !bodyBoxes.length) {
        return;
      }
      const planetBoxes = bodyBoxes.filter((box) => box.dataset.bodyGroup === 'planet');
      const nodeBoxes = bodyBoxes.filter((box) => box.dataset.bodyGroup === 'node');
      const checkedPlanets = planetBoxes.filter((box) => box.checked);
      const checkedNodes = nodeBoxes.filter((box) => box.checked);
      const totalPlanets = planetBoxes.length;

      if (checkedPlanets.length === totalPlanets && checkedNodes.length === 0) {
        bodiesSummaryEl.textContent = 'Padrão: 10 planetas (clique para alterar ou incluir nodos)';
      } else if (checkedPlanets.length === totalPlanets && checkedNodes.length > 0) {
        const nodeNames = checkedNodes.map((box) => box.dataset.bodyLabel || box.value).join(' e ');
        bodiesSummaryEl.textContent = `${totalPlanets} planetas + ${nodeNames}`;
      } else if (checkedNodes.length > 0) {
        const nodeNames = checkedNodes.map((box) => box.dataset.bodyLabel || box.value).join(' e ');
        bodiesSummaryEl.textContent = `${checkedPlanets.length} de ${totalPlanets} planetas + ${nodeNames}`;
      } else {
        bodiesSummaryEl.textContent = `${checkedPlanets.length} de ${totalPlanets} planetas selecionados`;
      }
    };

    if (bodyBoxes.length) {
      bodyBoxes.forEach((box) => {
        box.addEventListener('change', updateBodiesSummary);
      });
      updateBodiesSummary();
    }

    if (resetBodiesBtn && bodyBoxes.length) {
      resetBodiesBtn.addEventListener('click', () => {
        bodyBoxes.forEach((box) => {
          box.checked = box.dataset.bodyGroup === 'planet';
        });
        updateBodiesSummary();
      });
    }
  }

  // Relocated Charts selection (mobile segmented tabs + desktop card click -> sync Radar)
  const relocatedTabBtns = Array.from(document.querySelectorAll('[data-relocated-tab]'));
  const relocatedCards = Array.from(document.querySelectorAll('[data-relocated-card]'));

  function syncRelocatedSelection(targetId) {
    if (!relocatedCards.length) {
      return;
    }
    const hasMatch = Boolean(
      targetId && relocatedCards.some((card) => card.getAttribute('data-relocated-card') === targetId)
    );
    relocatedCards.forEach((card) => {
      const active = hasMatch && card.getAttribute('data-relocated-card') === targetId;
      card.classList.toggle('is-selected', active);
      if (hasMatch) {
        card.classList.toggle('is-active-mobile', active);
      }
    });
    if (hasMatch && relocatedTabBtns.length) {
      relocatedTabBtns.forEach((item) => {
        const active = item.getAttribute('data-relocated-tab') === targetId;
        item.classList.toggle('is-active', active);
        item.setAttribute('aria-pressed', active ? 'true' : 'false');
      });
    }
  }

  function selectRelocatedCity(targetId) {
    if (!targetId) {
      return;
    }
    syncRelocatedSelection(targetId);
    const card = relocatedCards.find((item) => item.getAttribute('data-relocated-card') === targetId);
    const relPoint = (mapData.relocated_points || []).find((item) => item.id === targetId);
    const lat = card
      ? Number(card.getAttribute('data-relocated-lat'))
      : relPoint
        ? Number(relPoint.latitude)
        : NaN;
    const lon = card
      ? Number(card.getAttribute('data-relocated-lon'))
      : relPoint
        ? Number(relPoint.longitude)
        : NaN;
    const label =
      (card && card.getAttribute('data-relocated-label')) ||
      (relPoint && relPoint.name) ||
      '';
    if (Number.isFinite(lat) && Number.isFinite(lon)) {
      inspectPoint(lat, lon, targetId, label, { updateRadar: true });
    }
  }

  if (relocatedTabBtns.length && relocatedCards.length) {
    relocatedTabBtns.forEach((btn) => {
      btn.addEventListener('click', () => {
        const targetId = btn.getAttribute('data-relocated-tab');
        selectRelocatedCity(targetId);
      });
    });
  }

  if (relocatedCards.length) {
    relocatedCards.forEach((card) => {
      card.addEventListener('click', (ev) => {
        if (ev.target.closest('form, button, a, input, select, textarea')) {
          return;
        }
        const targetId = card.getAttribute('data-relocated-card');
        selectRelocatedCity(targetId);
      });
    });
  }

  // Click city name in Radar table to fly on map (delegated for dynamic updates)
  if (radarBodyEl) {
    radarBodyEl.addEventListener('click', (ev) => {
      const btn = ev.target.closest('[data-radar-lat]');
      if (!btn) {
        return;
      }
      const lat = Number(btn.getAttribute('data-radar-lat'));
      const lon = Number(btn.getAttribute('data-radar-lon'));
      const locId = btn.getAttribute('data-radar-id');
      const name = btn.textContent.trim();
      mapEl.scrollIntoView({ behavior: 'smooth', block: 'center' });
      map.setView([lat, lon], 7);
      inspectPoint(lat, lon, locId, name, { updateRadar: false });
    });
  }

  // Initial render
  setBaseMode('tiles');
  renderLines();
  renderSpecialMarkers();
  map.invalidateSize();
  if (isClientMode) {
    fitRegion('world');
  } else {
    fitRegion(mapData.region || 'south_america');
    if (mapData.birth_point) {
      inspectPoint(
        mapData.birth_point.latitude,
        mapData.birth_point.longitude,
        null,
        mapData.birth_point.name + ' (Nascimento)'
      );
    }
  }
})();
