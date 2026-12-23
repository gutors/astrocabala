(function () {
  var root = document.getElementById('chart-switcher');
  if (!root) {
    return;
  }

  var triggerBtn = document.getElementById('switcher-trigger');
  var panel = document.getElementById('switcher-panel');
  var backdrop = document.getElementById('switcher-backdrop');
  var sheetCloseBtn = document.getElementById('switcher-sheet-close');
  var searchInput = document.getElementById('switcher-search');
  var clearBtn = document.getElementById('switcher-clear');
  var countEl = document.getElementById('switcher-count');
  var listbox = document.getElementById('switcher-listbox');
  var loadingBox = document.getElementById('switcher-loading');
  var errorBox = document.getElementById('switcher-error');
  var errorText = document.getElementById('switcher-error-text');
  var retryBtn = document.getElementById('switcher-retry');
  var emptyBox = document.getElementById('switcher-empty');
  var emptyText = document.getElementById('switcher-empty-text');
  var emptyResetBtn = document.getElementById('switcher-empty-reset');

  if (!triggerBtn || !panel || !searchInput || !listbox) {
    return;
  }

  var userId = root.getAttribute('data-user-id') || 'anon';
  var storageKey = 'astrocabala:recent-charts:' + userId;

  function detectCurrentChartId() {
    var attr = root.getAttribute('data-current-chart-id');
    if (attr && /^\d+$/.test(attr)) {
      return Number(attr);
    }
    var match = window.location.pathname.match(/^\/mapas\/(\d+)(?:\/|$)/);
    return match ? Number(match[1]) : null;
  }

  function buildTargetUrl(chartId) {
    var path = window.location.pathname;
    if (/^\/mapas\/\d+\/astrocartografia\/transitos\/?$/.test(path)) {
      return '/mapas/' + chartId + '/astrocartografia/transitos';
    }
    if (/^\/mapas\/\d+\/astrocartografia\/?$/.test(path)) {
      return '/mapas/' + chartId + '/astrocartografia';
    }
    if (/^\/mapas\/\d+\/transitos\/?$/.test(path)) {
      return '/mapas/' + chartId + '/transitos';
    }
    return '/mapas/' + chartId;
  }

  function loadRecentIds() {
    try {
      var raw = window.localStorage.getItem(storageKey);
      if (!raw) {
        return [];
      }
      var parsed = JSON.parse(raw);
      if (!Array.isArray(parsed)) {
        return [];
      }
      return parsed
        .map(Number)
        .filter(function (id) {
          return Number.isInteger(id) && id > 0;
        })
        .slice(0, 3);
    } catch (err) {
      return [];
    }
  }

  function recordRecentId(chartId) {
    if (!Number.isInteger(chartId) || chartId <= 0) {
      return;
    }
    var next = [chartId]
      .concat(
        loadRecentIds().filter(function (id) {
          return id !== chartId;
        })
      )
      .slice(0, 3);
    try {
      window.localStorage.setItem(storageKey, JSON.stringify(next));
    } catch (err) {
      // Ignora indisponibilidade de localStorage em modo privado.
    }
  }

  var currentChartId = detectCurrentChartId();
  if (currentChartId) {
    recordRecentId(currentChartId);
  }

  var state = {
    isOpen: false,
    isLoading: false,
    hasLoaded: false,
    loadError: '',
    items: [],
    visibleItems: [],
    query: '',
    highlightedIndex: 0
  };

  function normalizeText(str) {
    return String(str || '')
      .toLowerCase()
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '');
  }

  function escapeHtml(str) {
    return String(str || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function highlightMatch(text, rawQuery) {
    var safeText = String(text || '');
    var trimmed = rawQuery.trim();
    if (!trimmed) {
      return escapeHtml(safeText);
    }
    var normText = normalizeText(safeText);
    var normQuery = normalizeText(trimmed);
    var idx = normText.indexOf(normQuery);
    if (idx === -1) {
      return escapeHtml(safeText);
    }
    var before = escapeHtml(safeText.slice(0, idx));
    var match = escapeHtml(safeText.slice(idx, idx + normQuery.length));
    var after = escapeHtml(safeText.slice(idx + normQuery.length));
    return before + '<mark>' + match + '</mark>' + after;
  }

  function buildMetaText(item) {
    var parts = [];
    if (item.birth_label) {
      parts.push(item.birth_label);
    }
    if (item.location_label) {
      parts.push(item.location_label);
    }
    return parts.join(' · ');
  }

  function createItemMarkup(item, index, rawQuery) {
    var isCurrent = currentChartId !== null && item.chart_id === currentChartId;
    var isHighlighted = index === state.highlightedIndex;
    var metaText = buildMetaText(item);

    var classes = 'switcher-item';
    if (isCurrent) {
      classes += ' is-current';
    }
    if (isHighlighted) {
      classes += ' is-highlighted';
    }

    var asideHtml = isCurrent
      ? '<span class="switcher-current-badge">' +
        '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
        '<polyline points="20 6 9 17 4 12"></polyline>' +
        '</svg>' +
        '<span>Atual</span>' +
        '</span>'
      : '<svg class="switcher-arrow" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
        '<line x1="5" y1="12" x2="19" y2="12"></line>' +
        '<polyline points="12 5 19 12 12 19"></polyline>' +
        '</svg>';

    return (
      '<div class="switcher-item-row">' +
      '<button type="button" class="' + classes + '" role="option" id="switcher-opt-' + index + '" ' +
      'data-chart-id="' + item.chart_id + '" data-index="' + index + '" ' +
      'aria-selected="' + (isHighlighted ? 'true' : 'false') + '">' +
      '<span class="switcher-item-main">' +
      '<span class="switcher-item-name">' + highlightMatch(item.name || 'Sem nome', rawQuery) + '</span>' +
      (metaText
        ? '<span class="switcher-item-meta">' + highlightMatch(metaText, rawQuery) + '</span>'
        : '') +
      '</span>' +
      '<span class="switcher-item-aside">' + asideHtml + '</span>' +
      '</button>' +
      '<button type="button" class="switcher-edit-btn" data-edit-birth-chart="' + item.chart_id + '" ' +
      'aria-label="Editar dados de ' + escapeHtml(item.name || 'atendimento') + '" ' +
      'title="Editar dados de nascimento">' +
      '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
      '<path d="M12 20h9"></path>' +
      '<path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z"></path>' +
      '</svg>' +
      '</button>' +
      '</div>'
    );
  }

  function render() {
    var rawQuery = state.query;
    var normQuery = normalizeText(rawQuery.trim());
    clearBtn.hidden = rawQuery.length === 0;

    if (state.isLoading) {
      loadingBox.hidden = false;
      errorBox.hidden = true;
      emptyBox.hidden = true;
      listbox.hidden = true;
      countEl.hidden = true;
      searchInput.removeAttribute('aria-activedescendant');
      return;
    }

    loadingBox.hidden = true;

    if (state.loadError) {
      errorBox.hidden = false;
      errorText.textContent = state.loadError;
      emptyBox.hidden = true;
      listbox.hidden = true;
      countEl.hidden = true;
      searchInput.removeAttribute('aria-activedescendant');
      return;
    }

    errorBox.hidden = true;

    if (state.items.length === 0) {
      countEl.hidden = false;
      countEl.textContent = '0';
      listbox.hidden = true;
      emptyBox.hidden = false;
      emptyText.textContent = 'Nenhum atendimento salvo ainda.';
      emptyResetBtn.hidden = true;
      searchInput.removeAttribute('aria-activedescendant');
      return;
    }

    countEl.hidden = false;
    var html = '';
    var visible = [];

    if (!normQuery) {
      var recentIds = loadRecentIds();
      var byChartId = {};
      state.items.forEach(function (item) {
        byChartId[item.chart_id] = item;
      });

      var recentItems = [];
      recentIds.forEach(function (id) {
        if (byChartId[id]) {
          recentItems.push(byChartId[id]);
        }
      });

      var recentSet = {};
      recentItems.forEach(function (item) {
        recentSet[item.chart_id] = true;
      });

      var otherItems = state.items.filter(function (item) {
        return !recentSet[item.chart_id];
      });

      visible = recentItems.concat(otherItems);
      state.visibleItems = visible;

      if (state.highlightedIndex >= visible.length) {
        state.highlightedIndex = 0;
      }

      if (recentItems.length > 0) {
        html += '<div class="switcher-group-label">Recentes</div>';
        recentItems.forEach(function (item, idx) {
          html += createItemMarkup(item, idx, '');
        });
      }

      if (otherItems.length > 0) {
        if (recentItems.length > 0) {
          html += '<div class="switcher-group-label">Todos os atendimentos</div>';
        }
        otherItems.forEach(function (item, idx) {
          html += createItemMarkup(item, recentItems.length + idx, '');
        });
      }

      countEl.textContent = String(state.items.length);
      listbox.hidden = false;
      emptyBox.hidden = true;
      listbox.innerHTML = html;
    } else {
      visible = state.items.filter(function (item) {
        var haystack = normalizeText(
          (item.name || '') + ' ' + (item.birth_label || '') + ' ' + (item.location_label || '')
        );
        return haystack.indexOf(normQuery) !== -1;
      });

      state.visibleItems = visible;
      if (state.highlightedIndex >= visible.length) {
        state.highlightedIndex = 0;
      }

      countEl.textContent = visible.length + '/' + state.items.length;

      if (visible.length === 0) {
        listbox.replaceChildren();
        listbox.hidden = true;
        emptyBox.hidden = false;
        emptyText.innerHTML =
          'Nenhum mapa encontrado para <strong>"' + escapeHtml(rawQuery.trim()) + '"</strong>.';
        emptyResetBtn.hidden = false;
      } else {
        listbox.hidden = false;
        emptyBox.hidden = true;
        visible.forEach(function (item, idx) {
          html += createItemMarkup(item, idx, rawQuery);
        });
        listbox.innerHTML = html;
      }
    }

    if (state.visibleItems.length > 0) {
      searchInput.setAttribute(
        'aria-activedescendant',
        'switcher-opt-' + state.highlightedIndex
      );
    } else {
      searchInput.removeAttribute('aria-activedescendant');
    }
  }

  function scrollHighlightedIntoView() {
    var el = document.getElementById('switcher-opt-' + state.highlightedIndex);
    if (el) {
      el.scrollIntoView({ block: 'nearest' });
    }
  }

  function fetchAppointments(force) {
    if (state.isLoading || (state.hasLoaded && !force)) {
      return;
    }
    state.isLoading = true;
    state.loadError = '';
    render();

    window
      .fetch('/api/atendimentos', {
        method: 'GET',
        credentials: 'same-origin',
        headers: {
          Accept: 'application/json'
        }
      })
      .then(function (response) {
        if (response.status === 401) {
          throw new Error('Sessão expirada. Entre novamente para carregar os atendimentos.');
        }
        if (!response.ok) {
          throw new Error('Não foi possível carregar os atendimentos.');
        }
        return response.json();
      })
      .then(function (payload) {
        state.items = Array.isArray(payload.items) ? payload.items : [];
        state.hasLoaded = true;
        state.isLoading = false;
        state.loadError = '';
        render();
      })
      .catch(function (err) {
        state.isLoading = false;
        state.loadError =
          err && err.message
            ? err.message
            : 'Não foi possível carregar os atendimentos.';
        render();
      });
  }

  function navigateToChart(chartId) {
    var numericId = Number(chartId);
    if (!Number.isInteger(numericId) || numericId <= 0) {
      return;
    }
    recordRecentId(numericId);
    var targetUrl = buildTargetUrl(numericId);
    if (window.location.pathname === targetUrl) {
      closeSwitcher(false);
      return;
    }
    window.location.assign(targetUrl);
  }

  function openSwitcher() {
    if (state.isOpen) {
      return;
    }
    state.isOpen = true;
    state.query = '';
    state.highlightedIndex = 0;
    searchInput.value = '';

    triggerBtn.setAttribute('aria-expanded', 'true');
    panel.hidden = false;
    if (backdrop) {
      backdrop.hidden = false;
    }

    if (!state.hasLoaded) {
      fetchAppointments(false);
    } else {
      render();
    }

    window.requestAnimationFrame(function () {
      panel.classList.add('is-open');
      if (backdrop) {
        backdrop.classList.add('is-open');
      }
      searchInput.focus();
    });

    if (window.matchMedia('(max-width: 700px)').matches) {
      document.body.style.overflow = 'hidden';
    }
  }

  function closeSwitcher(returnFocus) {
    if (!state.isOpen) {
      return;
    }
    state.isOpen = false;
    triggerBtn.setAttribute('aria-expanded', 'false');
    panel.classList.remove('is-open');
    if (backdrop) {
      backdrop.classList.remove('is-open');
    }
    document.body.style.overflow = '';

    window.setTimeout(function () {
      if (!state.isOpen) {
        panel.hidden = true;
        if (backdrop) {
          backdrop.hidden = true;
        }
      }
    }, 180);

    if (returnFocus !== false) {
      triggerBtn.focus();
    }
  }

  triggerBtn.addEventListener('click', function () {
    if (state.isOpen) {
      closeSwitcher(true);
    } else {
      openSwitcher();
    }
  });

  if (backdrop) {
    backdrop.addEventListener('click', function () {
      closeSwitcher(true);
    });
  }

  if (sheetCloseBtn) {
    sheetCloseBtn.addEventListener('click', function () {
      closeSwitcher(true);
    });
  }

  document.addEventListener('click', function (event) {
    if (!state.isOpen) {
      return;
    }
    if (!panel.contains(event.target) && !triggerBtn.contains(event.target)) {
      closeSwitcher(false);
    }
  });

  searchInput.addEventListener('input', function () {
    state.query = searchInput.value;
    state.highlightedIndex = 0;
    render();
  });

  clearBtn.addEventListener('click', function () {
    state.query = '';
    state.highlightedIndex = 0;
    searchInput.value = '';
    render();
    searchInput.focus();
  });

  emptyResetBtn.addEventListener('click', function () {
    state.query = '';
    state.highlightedIndex = 0;
    searchInput.value = '';
    render();
    searchInput.focus();
  });

  retryBtn.addEventListener('click', function () {
    fetchAppointments(true);
  });

  listbox.addEventListener('click', function (event) {
    var btn = event.target.closest('.switcher-item');
    if (!btn) {
      return;
    }
    navigateToChart(btn.getAttribute('data-chart-id'));
  });

  listbox.addEventListener('mousemove', function (event) {
    var btn = event.target.closest('.switcher-item');
    if (!btn) {
      return;
    }
    var idx = Number(btn.getAttribute('data-index'));
    if (!Number.isNaN(idx) && idx !== state.highlightedIndex) {
      state.highlightedIndex = idx;
      var allOpts = listbox.querySelectorAll('.switcher-item');
      allOpts.forEach(function (opt, i) {
        var active = i === idx;
        opt.classList.toggle('is-highlighted', active);
        opt.setAttribute('aria-selected', active ? 'true' : 'false');
      });
      searchInput.setAttribute('aria-activedescendant', 'switcher-opt-' + idx);
    }
  });

  searchInput.addEventListener('keydown', function (event) {
    var total = state.visibleItems.length;
    if (event.key === 'ArrowDown') {
      event.preventDefault();
      if (total > 0) {
        state.highlightedIndex = (state.highlightedIndex + 1) % total;
        render();
        scrollHighlightedIntoView();
      }
    } else if (event.key === 'ArrowUp') {
      event.preventDefault();
      if (total > 0) {
        state.highlightedIndex = (state.highlightedIndex - 1 + total) % total;
        render();
        scrollHighlightedIntoView();
      }
    } else if (event.key === 'Enter') {
      if (event.isComposing || event.keyCode === 229) {
        return;
      }
      if (total > 0 && state.visibleItems[state.highlightedIndex]) {
        event.preventDefault();
        navigateToChart(state.visibleItems[state.highlightedIndex].chart_id);
      }
    } else if (event.key === 'Escape') {
      event.preventDefault();
      closeSwitcher(true);
    }
  });

  document.addEventListener('keydown', function (event) {
    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
      event.preventDefault();
      if (state.isOpen) {
        closeSwitcher(true);
      } else {
        openSwitcher();
      }
    } else if (event.key === 'Escape' && state.isOpen) {
      closeSwitcher(true);
    }
  });
})();
